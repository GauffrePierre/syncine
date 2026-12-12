"""Recherche nocturne des films et épisodes manquants (Radarr / Sonarr).

Radarr et Sonarr ne cherchent un titre qu'à son ajout (ou à la main) ; ensuite ils ne prennent que ce qui passe dans
leur flux RSS. Une sortie publiée avant la date de disponibilité d'un film (refusée au passage dans le flux), ou un
épisode manqué, n'est donc jamais revue. Chaque nuit, dans la plage réglée par l'administrateur (désactivé par
défaut), SynCiné relance les recherches une à une :
- films surveillés, disponibles, sans fichier et absents de la file d'attente : d'abord ceux qui n'ont pas été
  cherchés depuis qu'ils sont disponibles (les plus récents d'abord), puis les autres pas cherchés depuis « days »
  jours (le plus ancien d'abord) ;
- épisodes manquants diffusés depuis plus de 24 h (le flux RSS s'occupe des plus récents), regroupés par saison
  (SeasonSearch, ou EpisodeSearch pour un seul épisode), les saisons cherchées il y a le plus longtemps d'abord.
Titres des demandes sans version qui convient (arr_track.NO_MATCH) : cherchés chaque nuit, en tête, en recherche
interactive plutôt qu'avec la commande (même nombre de requêtes aux indexeurs) : SynCiné garde les raisons des refus
(arr_why, montrées dans l'onglet Demandes) et envoie ce que Radarr / Sonarr acceptent, comme leur recherche l'aurait fait.
Radarr / Sonarr appliquent leurs règles habituelles (profils, formats, délais) : SynCiné ne choisit rien, sauf pour
une saison dont la recherche n'a rien donné : les sources au titre traduit ou original que Sonarr refuse comme
« Unknown Series » sont alors reprises par SynCiné, avec les règles de Sonarr (arr_titles) ; et pour un reportage,
passé le délai « vost » (heures, 0 = jamais), une source VOSTFR (arr_vost). Un reportage qui devient acceptable en
VOSTFR depuis sa dernière recherche passe en tête, sans attendre « days » jours.
Les indexeurs sont ménagés : une recherche à la fois, attente de sa fin, pause entre deux ; arrêt au nombre maximal
par nuit, à l'heure de fin, ou dès qu'un indexeur est coupé (alerte de santé de Radarr / Sonarr, trop de requêtes).
État (nuit déjà faite, avancement de la passe en cours, journal des dernières passes) : DATA_DIR/arr_night.json.
Un redémarrage pendant la passe ne perd pas la nuit : l'avancement est écrit après chaque recherche, et la passe
reprend au démarrage suivant si la plage n'est pas finie, avec le maximum restant (les titres déjà cherchés sont
écartés d'eux-mêmes : Radarr / Sonarr ont mis à jour leur date de dernière recherche). Sinon la nuit entre au
journal comme « interrompue ».
"""

import asyncio
import json
import logging
import os
import re
from datetime import datetime, time, timedelta

from app.config import config
from app.database import SessionLocal
from app.models import Notification
from app.services import messages
from app.services.arr_client import LABELS, SEARCH_TIMEOUT, ArrClient
from app.services.arr_queue import _parse
from app.services.clock import utcnow
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

# Valeurs proposées : les deux plages ne se chevauchent pas (une seule série de recherches à la fois)
DEFAULTS = {
    "radarr": {"enabled": False, "start": "00:00", "end": "00:55", "max": 30, "days": 7, "vost": 0},
    "sonarr": {"enabled": False, "start": "01:00", "end": "03:50", "max": 150, "days": 3, "vost": 0},
}
PAUSE = 60.0  # secondes entre deux recherches
POLL = 10.0  # secondes entre deux lectures de l'état d'une recherche
COMMAND_TIMEOUT = 300.0  # une recherche plus longue est laissée à Radarr / Sonarr, on passe à la suivante
KEEP = 14  # passes gardées dans le journal, par service
DONE = ("completed", "failed", "aborted", "cancelled")
_GRABS = re.compile(r"(\d+) reports? downloaded")
_HM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

# Remplaçables dans les tests
_sleep = asyncio.sleep
_clock = datetime.now  # heure locale du serveur (variable TZ)


def config_of(shared, kind: str) -> dict:
    """Réglages du service (JSON sur la ligne partagée), complétés par les valeurs proposées."""
    try:
        raw = json.loads(getattr(shared, f"{kind}_night") or "{}")
    except ValueError:
        raw = {}
    cfg = dict(DEFAULTS[kind])
    if isinstance(raw, dict):
        cfg.update({k: v for k, v in raw.items() if k in cfg})
    for k in ("start", "end"):
        if not isinstance(cfg[k], str) or not _HM.match(cfg[k]):
            cfg[k] = DEFAULTS[kind][k]
    return cfg


def _hm(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def night_of(cfg: dict, now: datetime) -> str | None:
    """Nuit en cours (date du début de la plage) si `now` est dans la plage ; None sinon. Une plage peut passer
    minuit (23:30 → 02:00)."""
    start, end, t = _hm(cfg["start"]), _hm(cfg["end"]), now.time()
    if start == end:
        return None
    if start < end:
        return now.date().isoformat() if start <= t < end else None
    if t >= start:
        return now.date().isoformat()
    return (now.date() - timedelta(days=1)).isoformat() if t < end else None


# --- Ce qui manque ------------------------------------------------------------------------------


def _available_since(movie: dict) -> datetime | None:
    """Date à laquelle le film est devenu disponible selon sa disponibilité minimale (None si inconnue)."""
    releases = [d for d in (_parse(movie.get("digitalRelease")), _parse(movie.get("physicalRelease"))) if d]
    availability = movie.get("minimumAvailability") or ""
    if availability == "released":
        return min(releases) if releases else None
    if availability == "inCinemas":
        return _parse(movie.get("inCinemas")) or (min(releases) if releases else None)
    return None


async def missing_movies(client: ArrClient, days: int, now: datetime, vost: int = 0, daily: set[int] = frozenset()) -> list[dict]:
    """Films à chercher, dans l'ordre. vost : délai (heures) après lequel un reportage est accepté en VOSTFR.
    daily : films des demandes sans version qui convient, cherchés chaque nuit (en tête, recherche interactive)."""
    from app.services import arr_vost

    queue = await client._req("GET", "/queue", params={"page": 1, "pageSize": 5000, "includeUnknownMovieItems": "false"}) or {}
    busy = {r.get("movieId") for r in queue.get("records") or [] if r.get("movieId")}  # téléchargement ou délai
    requested, first, others = [], [], []
    for m in await client._req("GET", "/movie") or []:
        if not m.get("monitored") or m.get("hasFile") or not m.get("isAvailable") or m.get("id") in busy:
            continue
        last, since = _parse(m.get("lastSearchTime")), _available_since(m)
        vost_at = arr_vost.due(since, _parse(m.get("added")), vost) if arr_vost.is_doc(m) else None
        item = {"label": f"{m.get('title') or '?'} ({m.get('year') or '?'})", "last": last, "since": since,
                "command": {"name": "MoviesSearch", "movieIds": [m["id"]]}, "vost": bool(vost_at and vost_at <= now),
                "movie": {"id": m["id"], "title": m.get("title"), "qualityProfileId": m.get("qualityProfileId")}}
        if m["id"] in daily:
            requested.append({**item, "interactive": True})
        elif since and (last is None or last < since):
            first.append(item)  # jamais cherché depuis qu'il est disponible
        elif item["vost"] and (last is None or last < vost_at):
            first.append(item)  # reportage acceptable en VOSTFR depuis sa dernière recherche
        elif last is None or last < now - timedelta(days=days):
            others.append(item)
    first.sort(key=lambda i: i["since"], reverse=True)
    others.sort(key=lambda i: i["last"] or datetime.min)
    return requested + first + others


async def missing_seasons(client: ArrClient, days: int, now: datetime, vost: int = 0, daily: set[int] = frozenset()) -> list[dict]:
    """Saisons (épisodes manquants regroupés) à chercher, dans l'ordre. vost : comme pour les films (reportages)."""
    from app.services import arr_vost

    queue = await client._req("GET", "/queue", params={"page": 1, "pageSize": 5000, "includeUnknownSeriesItems": "false"}) or {}
    busy = {r.get("episodeId") for r in queue.get("records") or [] if r.get("episodeId")}
    records, page = [], 1
    while True:
        data = await client._req("GET", "/wanted/missing", params={"page": page, "pageSize": 1000, "monitored": "true", "includeSeries": "true"}) or {}
        batch = data.get("records") or []
        records += batch
        if not batch or len(records) >= (data.get("totalRecords") or 0) or page >= 50:
            break
        page += 1
    groups: dict[tuple, dict] = {}
    for e in records:
        aired = _parse(e.get("airDateUtc"))
        if not (e.get("series") or {}).get("monitored") or not e.get("monitored") or e.get("id") in busy:
            continue
        if aired is None or aired > now - timedelta(hours=24):  # le flux RSS s'en charge
            continue
        g = groups.setdefault((e["seriesId"], e["seasonNumber"]), {
            "series": e["series"].get("title") or "?", "series_id": e["seriesId"], "season": e["seasonNumber"], "ids": [], "last": None,
            "doc": arr_vost.is_doc(e["series"]), "added": _parse(e["series"].get("added")), "aired": aired,
            "info": {"id": e["seriesId"], "title": e["series"].get("title"), "qualityProfileId": e["series"].get("qualityProfileId")}})
        g["ids"].append(e["id"])
        g["aired"] = max(g["aired"], aired)
        last = _parse(e.get("lastSearchTime"))
        if last and (g["last"] is None or last > g["last"]):
            g["last"] = last
    out = []
    for g in groups.values():
        vost_at = arr_vost.due(g["aired"], g["added"], vost) if g["doc"] else None
        vost_now = bool(vost_at and vost_at <= now)
        requested = g["series_id"] in daily
        if g["last"] and g["last"] >= now - timedelta(days=days) and not (vost_now and g["last"] < vost_at) and not requested:
            continue
        n = len(g["ids"])
        command = ({"name": "SeasonSearch", "seriesId": g["series_id"], "seasonNumber": g["season"]} if n > 1
                   else {"name": "EpisodeSearch", "episodeIds": g["ids"]})
        out.append({"label": f"{g['series']} S{g['season']:02d}", "missing": n, "last": g["last"], "since": None, "command": command,
                    "series_id": g["series_id"], "season": g["season"], "vost": vost_now, "series_info": g["info"], "interactive": requested})
    out.sort(key=lambda i: (not i["interactive"], i["last"] or datetime.min))
    return out


async def candidates(client: ArrClient, days: int, vost: int = 0) -> list[dict]:
    from app.services.arr_track import NO_MATCH

    now, daily = utcnow(), set(NO_MATCH.get(client.kind) or ())
    return await (missing_movies(client, days, now, vost, daily) if client.kind == "radarr" else missing_seasons(client, days, now, vost, daily))


# --- Une passe ------------------------------------------------------------------------------------


# Alertes de santé de Radarr / Sonarr quand un indexeur est mis en pause après des échecs (trop de requêtes, panne)
INDEXER_DOWN = ("IndexerStatusCheck", "IndexerLongTermStatusCheck")


async def indexer_down(client: ArrClient) -> str | None:
    """Indexeur coupé par Radarr / Sonarr : message de leur page de santé ; None si tous répondent. (Radarr 7 et
    Sonarr 4 n'ont plus /indexerstatus : leur santé le signale.)"""
    for h in await client._req("GET", "/health") or []:
        if h.get("source") in INDEXER_DOWN:
            return h.get("message") or h["source"]
    return None


async def run_command(client: ArrClient, body: dict) -> tuple[str, str]:
    """Lance une recherche et attend sa fin (COMMAND_TIMEOUT au plus) : (état, message de Radarr / Sonarr)."""
    started = await client._req("POST", "/command", json=body) or {}
    status, message, waited = started.get("status") or "", started.get("message") or "", 0.0
    while started.get("id") and status not in DONE and waited < COMMAND_TIMEOUT:
        await _sleep(POLL)
        waited += POLL
        state = await client._req("GET", f"/command/{started['id']}") or {}
        status, message = state.get("status") or status, state.get("message") or message
    return status or "sans réponse", message or status or "sans réponse"


async def interactive(client: ArrClient, item: dict, rescue=None) -> tuple[int, dict]:
    """Recherche interactive d'une demande sans version qui convient : raisons des refus gardées (arr_why), puis
    envoi de ce que Radarr / Sonarr acceptent (film : la première acceptée, leur préférée ; saison : les acceptées
    dans leur ordre, sans épisode en double) ; à défaut, reprises de SynCiné sur les mêmes sources (rescue).
    Renvoie (sources envoyées, reprises par raison)."""
    from app.services import arr_why

    if client.kind == "radarr":
        target = {"movieId": item["movie"]["id"]}
        found = await client._req("GET", "/release", params=target, timeout=SEARCH_TIMEOUT) or []
        arr_why.record("radarr", target["movieId"], found)
        picks = [r for r in found if r.get("approved") and r.get("guid")][:1]
    else:
        target = {"seriesId": item["series_id"]}
        found = await client._req("GET", "/release", params={**target, "seasonNumber": item["season"]}, timeout=SEARCH_TIMEOUT) or []
        arr_why.record("sonarr", target["seriesId"], found)
        picks, covered = [], set()
        for r in found:
            nums = set(r.get("mappedEpisodeNumbers") or r.get("episodeNumbers") or [])
            if r.get("approved") and r.get("guid") and nums and covered.isdisjoint(nums):
                picks.append(r)
                covered |= nums
    sent = 0
    for r in picks:
        try:
            await client._req("POST", "/release", json={"guid": r["guid"], "indexerId": r.get("indexerId"), **target}, timeout=60.0)
            sent += 1
        except ServiceError as e:
            log.info("Recherche nocturne %s : « %s » non envoyé (%s)", client.label, r.get("title"), e.message)
    if sent or rescue is None:
        return sent, {}
    return 0, await rescue(item, found)


def grabs(message: str) -> int:
    """Sorties envoyées au téléchargement, d'après le message de la recherche (« 2 reports downloaded »)."""
    m = _GRABS.search(message or "")
    return int(m.group(1)) if m else 0


async def night_pass(client: ArrClient, cfg: dict, night: str, still_enabled=lambda: True, already: int = 0,
                     on_search=lambda done, grabbed: None, rescue=None) -> dict:
    """Recherches de la nuit, une à une, jusqu'à la fin de la liste, du nombre maximal ou de la plage horaire.
    still_enabled : relu avant chaque recherche (désactivée en cours de nuit : arrêt).
    already : recherches déjà faites cette nuit avant un redémarrage (comptées dans le maximum).
    on_search : appelé après chaque recherche (enregistre l'avancement).
    rescue : recherche sans résultat -> sources reprises par SynCiné, comptées par raison ({"translated": n} ou
    {"vost": n} ; voir fallback())."""
    items = await candidates(client, cfg["days"], cfg.get("vost") or 0)
    left = max(cfg["max"] - already, 0)
    log.info("Recherche nocturne %s : %d à chercher (au plus %d cette nuit)", client.label, len(items), left)
    done, grabbed, stop = [], 0, "done"
    for item in items:
        if len(done) >= left:
            stop = "max"
            break
        if night_of(cfg, _clock()) != night:
            stop = "end"
            break
        if not still_enabled():
            stop = "disabled"
            break
        if await indexer_down(client):
            stop = "indexer"
            log.warning("Recherche nocturne %s arrêtée : un indexeur est coupé (trop de requêtes)", client.label)
            break
        if item.get("interactive"):
            n, extra = await interactive(client, item, rescue)
            entry = {"label": item["label"], "status": "completed", "grabbed": n, "interactive": True}
            if extra:
                entry.update(grabbed=sum(extra.values()), **extra)
            message = f"recherche interactive, {entry['grabbed']} envoyée(s)"
        else:
            status, message = await run_command(client, item["command"])
            n = grabs(message)
            entry = {"label": item["label"], "status": status, "grabbed": n}
        if not entry["grabbed"] and not item.get("interactive") and rescue is not None and (item.get("season") or item.get("vost")):
            await _sleep(PAUSE)
            if not await indexer_down(client) and (extra := await rescue(item)):
                entry.update(grabbed=sum(extra.values()), **extra)
        grabbed += entry["grabbed"]
        done.append(entry)
        on_search(done, grabbed)
        log.info("Recherche nocturne %s : %s : %s", client.label, item["label"], message)
        await _sleep(PAUSE)
    return {"night": night, "candidates": len(items), "searched": len(done), "grabbed": grabbed, "stop": stop, "items": done}


# --- État et tâche périodique -------------------------------------------------------------------


def _state_path():
    return config.data_dir / "arr_night.json"


def load_state() -> dict:
    try:
        data = json.loads(_state_path().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _update_state(kind: str, change) -> None:
    """Modifie la partie du service (relue juste avant : les deux services écrivent chacun la leur)."""
    state = load_state()
    state[kind] = change(state.get(kind) or {})
    path = _state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, default=str))
    os.replace(tmp, path)


def _enabled(kind: str) -> bool:
    from app.services.context import SHARED_ID, settings_for

    with SessionLocal() as db:
        return bool(config_of(settings_for(db, SHARED_ID).shared, kind)["enabled"])


def _client(shared, kind: str) -> ArrClient | None:
    url, key = getattr(shared, f"{kind}_url"), getattr(shared, f"{kind}_api_key")
    return ArrClient(kind, url, key) if url and key else None


def _log_entry(kind: str, entry: dict) -> None:
    """Ajoute la passe au journal ; l'avancement de la nuit n'a plus lieu d'être."""
    _update_state(kind, lambda s: {**{k: v for k, v in s.items() if k != "progress"}, "running": None,
                                   "log": ([entry] + (s.get("log") or []))[:KEEP]})
    if entry["grabbed"]:
        _notify(kind, entry["grabbed"])


def _interrupted(kind: str, night: str | None) -> dict | None:
    """Passe interrompue (redémarrage de SynCiné, ou Radarr / Sonarr injoignable) qui ne peut plus reprendre (plage
    finie, autre nuit, désactivée) : elle entre au journal telle qu'elle était."""
    p = (load_state().get(kind) or {}).get("progress")
    if not p or p.get("night") == night:
        return None
    entry = {"night": p["night"], "candidates": p.get("candidates", 0), "searched": len(p.get("items") or []),
             "grabbed": p.get("grabbed", 0), "stop": "error" if p.get("error") else "restart", "items": p.get("items") or [],
             "started": p.get("started"), "finished": (p.get("restarts") or [None])[-1] or utcnow().isoformat(),
             "restarts": p.get("restarts") or []}
    if p.get("error"):
        entry["error"] = p["error"]
    _log_entry(kind, entry)
    return entry


async def run(kind: str) -> dict | None:
    """Tâche périodique (toutes les 10 min) : dans la plage horaire, une passe par nuit et par service, reprise après
    un redémarrage."""
    from app.services.context import SHARED_ID, settings_for

    with SessionLocal() as db:
        shared = settings_for(db, SHARED_ID).shared
        cfg, client = config_of(shared, kind), _client(shared, kind)
    night = night_of(cfg, _clock()) if cfg["enabled"] and client is not None else None
    _interrupted(kind, night)
    if night is None or (load_state().get(kind) or {}).get("night") == night:
        return None
    prev = (load_state().get(kind) or {}).get("progress") or {}  # même nuit (sinon déjà passée au journal)
    before, grabbed_before = prev.get("items") or [], prev.get("grabbed", 0)
    started = prev.get("started") or utcnow().isoformat()
    progress = {"night": night, "started": started, "candidates": prev.get("candidates", 0), "items": before,
                "grabbed": grabbed_before, "restarts": prev.get("restarts") or []}
    # Nuit marquée dès le début : elle n'est relancée qu'après un redémarrage (voir clear_running)
    _update_state(kind, lambda s: {**s, "night": night, "running": utcnow().isoformat(), "progress": progress})

    def saved(done: list, grabbed: int) -> None:
        _update_state(kind, lambda s: {**s, "progress": {**progress, "items": before + done, "grabbed": grabbed_before + grabbed}})

    try:
        result = await night_pass(client, cfg, night, lambda: _enabled(kind), len(before), saved, fallback(client))
        if not prev:
            progress["candidates"] = result["candidates"]
    except ServiceError as e:
        # Service injoignable (redémarrage, mise à jour automatique des conteneurs…) : la nuit n'est pas perdue, nouvel
        # essai au tick suivant tant que la plage dure ; sinon elle entre au journal en erreur (_interrupted)
        log.info("Recherche nocturne %s interrompue, nouvel essai dans 10 min : %s", client.label, e.message)
        _update_state(kind, lambda s: {**{k: v for k, v in s.items() if k != "night"}, "running": None,
                                       "progress": {**(s.get("progress") or progress), "error": e.message}})
        return None
    items = before + result["items"]
    entry = {**result, "candidates": progress["candidates"] or result["candidates"], "searched": len(items),
             "grabbed": grabbed_before + result["grabbed"], "items": items, "started": started, "finished": utcnow().isoformat()}
    if progress["restarts"]:
        entry["restarts"] = progress["restarts"]
    _log_entry(kind, entry)
    return entry


def fallback(client: ArrClient):
    """Reprise d'une recherche sans résultat : Sonarr, sources au titre traduit (arr_titles) ; puis, pour un reportage
    passé le délai « vost », une source VOSTFR (arr_vost). Une erreur ne coupe pas la nuit."""
    from app.services import arr_titles, arr_vost

    translated = arr_titles.night_rescue(client) if client.kind == "sonarr" else None

    async def run(item: dict, found: list[dict] | None = None) -> dict:
        """found : sources d'une recherche interactive déjà faite (sinon, nouvelle recherche)."""
        if translated is not None and item.get("season") and (n := await translated(item, found)):
            return {"translated": n}
        if not item.get("vost"):
            return {}
        try:
            sent = await (arr_vost.movie(client, item["movie"], found) if client.kind == "radarr"
                          else arr_vost.season(client, item["series_info"], item["season"], found))
        except ServiceError as e:
            log.info("Reportage en VOSTFR : %s non repris (%s)", item.get("label"), e.message)
            return {}
        except Exception:  # noqa: BLE001 — la nuit continue avec le titre suivant
            log.warning("Reportage en VOSTFR : %s non repris (réponse inattendue)", item.get("label"), exc_info=True)
            return {}
        return {"vost": len(sent)} if sent else {}

    return run


_tasks: dict[str, asyncio.Task] = {}


async def tick(kind: str) -> None:
    """Tâche planifiée (toutes les 10 min) : lance la passe de la nuit en arrière-plan si elle ne tourne pas déjà. La
    tâche planifiée se termine aussitôt (une passe dure jusqu'à la fin de la plage, parfois des heures)."""
    task = _tasks.get(kind)
    if task is not None and not task.done():
        return
    _tasks[kind] = asyncio.create_task(run(kind))
    _tasks[kind].add_done_callback(_finished)


def _finished(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        log.error("Recherche nocturne en échec", exc_info=task.exception())


def clear_running() -> None:
    """Au démarrage : une passe interrompue par le redémarrage n'est plus « en cours ». Son avancement est gardé et la
    nuit n'est plus marquée faite : run() la reprend au tick suivant si la plage n'est pas finie, sinon la passe au
    journal comme interrompue."""
    now = utcnow().isoformat()
    for kind in DEFAULTS:
        if (load_state().get(kind) or {}).get("running"):
            _update_state(kind, lambda s: {**{k: v for k, v in s.items() if k != "night"}, "running": None,
                                           "progress": {**(s.get("progress") or {"night": s.get("night"), "items": [], "grabbed": 0}),
                                                        "restarts": ((s.get("progress") or {}).get("restarts") or []) + [now]}})


def _notify(kind: str, n: int) -> None:
    """Résumé de la nuit aux administrateurs qui gardent les alertes de services."""
    from app.services.context import SHARED_ID
    from app.services.health import _recipients

    key = ("Recherche nocturne {service} : {n} sorties envoyées au téléchargement" if n > 1
           else "Recherche nocturne {service} : 1 sortie envoyée au téléchargement")
    with SessionLocal() as db:
        text = messages.fields(key, service=LABELS[kind], n=n)
        for rid in _recipients(db, kind, SHARED_ID):
            db.add(Notification(user_id=rid, kind="download", service=kind, title=LABELS[kind], **text))
        db.commit()


def journal(kind: str) -> dict:
    """Pour l'administrateur : passe en cours (début) et dernières nuits."""
    s = load_state().get(kind) or {}
    return {"running": s.get("running"), "log": s.get("log") or []}

