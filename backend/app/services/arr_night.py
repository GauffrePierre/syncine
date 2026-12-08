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
Radarr / Sonarr appliquent leurs règles habituelles (profils, formats, délais) : SynCiné ne choisit rien.
Les indexeurs sont ménagés : une recherche à la fois, attente de sa fin, pause entre deux ; arrêt au nombre maximal
par nuit, à l'heure de fin, ou dès qu'un indexeur est coupé (alerte de santé de Radarr / Sonarr, trop de requêtes).
État (nuit déjà faite, journal des dernières passes) : DATA_DIR/arr_night.json.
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
from app.services.arr_client import LABELS, ArrClient
from app.services.arr_queue import _parse
from app.services.clock import utcnow
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

# Valeurs proposées : les deux plages ne se chevauchent pas (une seule série de recherches à la fois)
DEFAULTS = {
    "radarr": {"enabled": False, "start": "00:00", "end": "00:55", "max": 30, "days": 7},
    "sonarr": {"enabled": False, "start": "01:00", "end": "03:50", "max": 150, "days": 3},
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


async def missing_movies(client: ArrClient, days: int, now: datetime) -> list[dict]:
    """Films à chercher, dans l'ordre."""
    queue = await client._req("GET", "/queue", params={"page": 1, "pageSize": 5000, "includeUnknownMovieItems": "false"}) or {}
    busy = {r.get("movieId") for r in queue.get("records") or [] if r.get("movieId")}  # téléchargement ou délai
    first, others = [], []
    for m in await client._req("GET", "/movie") or []:
        if not m.get("monitored") or m.get("hasFile") or not m.get("isAvailable") or m.get("id") in busy:
            continue
        last, since = _parse(m.get("lastSearchTime")), _available_since(m)
        item = {"label": f"{m.get('title') or '?'} ({m.get('year') or '?'})", "last": last, "since": since,
                "command": {"name": "MoviesSearch", "movieIds": [m["id"]]}}
        if since and (last is None or last < since):
            first.append(item)  # jamais cherché depuis qu'il est disponible
        elif last is None or last < now - timedelta(days=days):
            others.append(item)
    first.sort(key=lambda i: i["since"], reverse=True)
    others.sort(key=lambda i: i["last"] or datetime.min)
    return first + others


async def missing_seasons(client: ArrClient, days: int, now: datetime) -> list[dict]:
    """Saisons (épisodes manquants regroupés) à chercher, dans l'ordre."""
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
            "series": e["series"].get("title") or "?", "series_id": e["seriesId"], "season": e["seasonNumber"], "ids": [], "last": None})
        g["ids"].append(e["id"])
        last = _parse(e.get("lastSearchTime"))
        if last and (g["last"] is None or last > g["last"]):
            g["last"] = last
    out = []
    for g in groups.values():
        if g["last"] and g["last"] >= now - timedelta(days=days):
            continue
        n = len(g["ids"])
        command = ({"name": "SeasonSearch", "seriesId": g["series_id"], "seasonNumber": g["season"]} if n > 1
                   else {"name": "EpisodeSearch", "episodeIds": g["ids"]})
        out.append({"label": f"{g['series']} S{g['season']:02d}", "missing": n, "last": g["last"], "since": None, "command": command})
    out.sort(key=lambda i: i["last"] or datetime.min)
    return out


async def candidates(client: ArrClient, days: int) -> list[dict]:
    now = utcnow()
    return await (missing_movies(client, days, now) if client.kind == "radarr" else missing_seasons(client, days, now))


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


def grabs(message: str) -> int:
    """Sorties envoyées au téléchargement, d'après le message de la recherche (« 2 reports downloaded »)."""
    m = _GRABS.search(message or "")
    return int(m.group(1)) if m else 0


async def night_pass(client: ArrClient, cfg: dict, night: str, still_enabled=lambda: True) -> dict:
    """Recherches de la nuit, une à une, jusqu'à la fin de la liste, du nombre maximal ou de la plage horaire.
    still_enabled : relu avant chaque recherche (désactivée en cours de nuit : arrêt)."""
    items = await candidates(client, cfg["days"])
    log.info("Recherche nocturne %s : %d à chercher (au plus %d cette nuit)", client.label, len(items), cfg["max"])
    done, grabbed, stop = [], 0, "done"
    for item in items:
        if len(done) >= cfg["max"]:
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
        status, message = await run_command(client, item["command"])
        n = grabs(message)
        grabbed += n
        done.append({"label": item["label"], "status": status, "grabbed": n})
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


async def run(kind: str) -> dict | None:
    """Tâche périodique (toutes les 10 min) : dans la plage horaire, une passe par nuit et par service."""
    from app.services.context import SHARED_ID, settings_for

    with SessionLocal() as db:
        shared = settings_for(db, SHARED_ID).shared
        cfg, client = config_of(shared, kind), _client(shared, kind)
    if not cfg["enabled"] or client is None:
        return None
    night = night_of(cfg, _clock())
    if night is None or (load_state().get(kind) or {}).get("night") == night:
        return None
    started = utcnow().isoformat()
    # Nuit marquée dès le début : un redémarrage pendant la passe ne la relance pas
    _update_state(kind, lambda s: {**s, "night": night, "running": started})
    try:
        result = await night_pass(client, cfg, night, lambda: _enabled(kind))
    except ServiceError as e:
        log.info("Recherche nocturne %s interrompue : %s", client.label, e.message)
        result = {"night": night, "candidates": 0, "searched": 0, "grabbed": 0, "stop": "error", "error": e.message, "items": []}
    entry = {**result, "started": started, "finished": utcnow().isoformat()}
    _update_state(kind, lambda s: {**s, "running": None, "log": ([entry] + (s.get("log") or []))[:KEEP]})
    if result["grabbed"]:
        _notify(kind, result["grabbed"])
    return entry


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
    """Au démarrage : une passe interrompue (redémarrage) n'est plus « en cours ». La nuit reste marquée faite."""
    for kind in DEFAULTS:
        if (load_state().get(kind) or {}).get("running"):
            _update_state(kind, lambda s: {**s, "running": None})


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

