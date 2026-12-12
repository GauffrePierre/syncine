"""Sources Sonarr au titre traduit ou original (refusées comme « Unknown Series ») : reprises par SynCiné.

Sonarr ne reconnaît une série que sous son titre (souvent anglais) et ses alias de scène, et ne permet pas d'en
ajouter. Une saison publiée sous son titre français (« Le.Meurtre.de.JonBenet.Ramsey.S01… ») ou sous son titre
original est refusée comme « Unknown Series », dans ses recherches comme dans son flux RSS : l'épisode reste manquant.

SynCiné reprend ces sources quand Sonarr n'a rien pris :
- après la recherche de nuit d'une saison qui n'a rien donné (arr_night) ;
- FRESH_AFTER après l'envoi d'une demande de série toujours « en recherche » (une fois par demande).
Une recherche interactive de la saison donne les sources. Ne sont gardées que celles refusées pour la seule raison
« Unknown Series » dont le titre lu par Sonarr est le titre original de la série ou sa traduction dans une langue
des comptes (TMDB : traductions, et titres alternatifs des pays de ces langues). Sonarr ne les ayant pas évaluées,
SynCiné applique ses règles à sa place :
- qualité permise par le profil de la série ;
- taille minimale / maximale de la qualité (Mo par minute × durée des épisodes, comme Sonarr) ;
- score des formats personnalisés (formats lus par /parse, notés par le profil) au moins égal au minimum du profil ;
- liste noire de la série ; au moins une source (torrent).
Une saison complète n'est prise que si tous ses épisodes sont diffusés, surveillés, sans fichier et hors file
d'attente ; sinon épisode par épisode, pour ceux qui manquent. Préférence : qualité (ordre du profil), puis score des
formats, puis nombre de sources. La source part avec l'id de la série : Sonarr la rattache à la série.
"""

import json
import logging
import os
import re
import unicodedata
from datetime import timedelta

from sqlalchemy import select

from app.config import config
from app.database import SessionLocal
from app.models import MediaRequest, UserSettings
from app.services.arr_client import SEARCH_TIMEOUT, ArrClient, _reason_text
from app.services.arr_queue import _parse
from app.services.clock import utcnow
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

UNKNOWN = "unknown series"
MB = 1024 * 1024  # les tailles de Sonarr sont en Mio par minute
TMDB_TTL = 7 * 86400
FRESH_AFTER = timedelta(minutes=20)  # la recherche de Sonarr à l'ajout est finie depuis longtemps
FRESH_DAYS = 7  # demande plus ancienne : la recherche de nuit s'en charge
PER_RUN = 3  # demandes traitées par passage (une recherche interactive par saison : indexeurs ménagés)
_YEAR = re.compile(r"^(.*?)[\s.(\[]*((?:19|20)\d{2})[)\]]?$")


def clean(title: str | None) -> str:
    """Titre comparable : sans accents, casse ni ponctuation (« JonBenét » = « Jonbenet »)."""
    t = unicodedata.normalize("NFKD", title or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower().replace("&", "and")
    return re.sub(r"[\W_]+", "", t)


def split_year(title: str) -> tuple[str, int | None]:
    """« Le Meurtre de JonBenet Ramsey 2026 » -> (titre, 2026). Un titre qui n'est qu'une année (« 1883 ») reste tel quel."""
    m = _YEAR.match((title or "").strip())
    if m and m.group(1).strip(" .-"):
        return m.group(1), int(m.group(2))
    return title, None


def languages() -> set[str]:
    """Langues des comptes (« fr-FR »…) : celles dans lesquelles un titre traduit est accepté."""
    with SessionLocal() as db:
        return {x for x in db.execute(select(UserSettings.language).distinct()).scalars() if x}


async def titles(tmdb, tmdb_id: int, langs: set[str]) -> set[str]:
    """Titres acceptés (nettoyés) : original, traductions et titres alternatifs dans les langues des comptes."""
    codes = {x.split("-")[0].lower() for x in langs}
    countries = {x.split("-")[1].upper() for x in langs if "-" in x}
    names = {(await tmdb._get(f"/tv/{tmdb_id}", ttl=TMDB_TTL) or {}).get("original_name")}
    for t in (await tmdb._get(f"/tv/{tmdb_id}/translations", ttl=TMDB_TTL, language=None) or {}).get("translations") or []:
        if t.get("iso_639_1") in codes:
            names.add((t.get("data") or {}).get("name"))
    for a in (await tmdb._get(f"/tv/{tmdb_id}/alternative_titles", ttl=TMDB_TTL, language=None) or {}).get("results") or []:
        if a.get("iso_3166_1") in countries:
            names.add(a.get("title"))
    return {c for c in (clean(n) for n in names if n) if c}


def _unknown_only(r: dict) -> bool:
    reasons = [_reason_text(x).strip().lower() for x in r.get("rejections") or []]
    return reasons == [UNKNOWN]


def _title_ok(r: dict, accepted: set[str], year: int | None) -> bool:
    name, y = split_year(r.get("seriesTitle") or "")
    if y and year and abs(y - year) > 1:
        return False  # même titre, autre série (remake…)
    return clean(name) in accepted


async def _rules(client: ArrClient, series: dict) -> dict:
    """Profil de la série (qualités permises et leur rang, notes des formats), tailles des qualités, liste noire."""
    prof = await client._req("GET", f"/qualityprofile/{series['qualityProfileId']}") or {}
    rank: dict[int, int] = {}
    for i, item in enumerate(prof.get("items") or []):
        if not item.get("allowed"):
            continue
        for q in [item.get("quality")] + [sub.get("quality") for sub in item.get("items") or []]:
            if q and q.get("id") is not None:
                rank[q["id"]] = i
    sizes = {d["quality"]["id"]: d for d in await client._req("GET", "/qualitydefinition") or [] if d.get("quality")}
    blocked = await client._req("GET", "/blocklist", params={"seriesIds": series["id"], "pageSize": 1000}) or {}
    return {"rank": rank, "sizes": sizes, "min_score": prof.get("minFormatScore") or 0,
            "scores": {f.get("name"): f.get("score") or 0 for f in prof.get("formatItems") or []},
            "blocked": {clean(b.get("sourceTitle")) for b in blocked.get("records") or []}}


def _size_ok(r: dict, quality_id: int, minutes: int, rules: dict) -> bool:
    d = rules["sizes"].get(quality_id) or {}
    size = r.get("size") or 0
    if d.get("maxSize") and size > d["maxSize"] * MB * minutes:
        return False
    return not (d.get("minSize") and size < d["minSize"] * MB * minutes)


async def wanted_episodes(client: ArrClient, series_id: int, season: int) -> tuple[list[dict], dict[int, dict]]:
    """Épisodes de la saison, et ceux à télécharger (numéro -> épisode) : surveillés, diffusés, sans fichier, hors file."""
    eps = [e for e in await client._req("GET", "/episode", params={"seriesId": series_id, "seasonNumber": season}) or []
           if e.get("seasonNumber") == season]
    queue = await client._req("GET", "/queue", params={"seriesIds": series_id, "pageSize": 1000}) or {}
    busy = {q.get("episodeId") for q in queue.get("records") or []}
    now = utcnow()
    wanted = {e["episodeNumber"]: e for e in eps if e.get("monitored") and not e.get("hasFile") and e.get("id") not in busy
              and (aired := _parse(e.get("airDateUtc"))) is not None and aired <= now}
    return eps, wanted


def choose(ok: list[tuple], wanted: dict, whole: bool) -> list[dict]:
    """Sources à prendre parmi les acceptables (clé de préférence, épisodes couverts, saison complète, source) :
    la meilleure saison complète si toute la saison manque, sinon les meilleures par épisode, sans doublon."""
    ok = sorted(ok, key=lambda x: x[0], reverse=True)
    packs = [x for x in ok if x[2]] if whole else []
    picks, covered = [], set()
    for _, nums, _full, r in packs[:1] or [x for x in ok if not x[2]]:
        if covered.isdisjoint(nums) and all(n in wanted for n in nums):
            picks.append(r)
            covered.update(nums)
    return picks


async def send(client: ArrClient, r: dict, series_id: int, why: str, label: str) -> bool:
    try:
        await client._req("POST", "/release", json={"guid": r["guid"], "indexerId": r.get("indexerId"), "seriesId": series_id}, timeout=60.0)
    except ServiceError as e:
        log.info("%s : « %s » non envoyé (%s)", why, r.get("title"), e.message)
        return False
    log.info("%s : « %s » envoyé au téléchargement (%s)", why, r.get("title"), label)
    return True


async def rescue(client: ArrClient, tmdb, series_id: int, season: int, langs: set[str], found: list[dict] | None = None) -> list[str]:
    """Une saison : sources au titre traduit acceptables, envoyées au téléchargement. Renvoie leurs noms.
    found : sources d'une recherche interactive de la saison déjà faite (sinon, nouvelle recherche)."""
    series = await client._req("GET", f"/series/{series_id}") or {}
    if not series.get("tmdbId") or season < 1:
        return []
    eps, wanted = await wanted_episodes(client, series_id, season)
    if not wanted:
        return []
    accepted = await titles(tmdb, series["tmdbId"], langs)
    if found is None:
        found = await client._req("GET", "/release", params={"seriesId": series_id, "seasonNumber": season}, timeout=SEARCH_TIMEOUT) or []
    found = [r for r in found if r.get("guid") and r.get("seasonNumber") == season and _unknown_only(r)
             and _title_ok(r, accepted, series.get("year"))]
    if not found:
        return []
    rules = await _rules(client, series)
    whole = len(wanted) == len(eps)  # saison entière à prendre : un pack convient
    runtime = series.get("runtime") or 0
    ok = []
    for r in found:
        nums = list(wanted) if r.get("fullSeason") else r.get("episodeNumbers") or []
        if not nums or (r.get("fullSeason") and not whole) or any(n not in wanted for n in nums):
            continue
        qid = ((r.get("quality") or {}).get("quality") or {}).get("id")
        minutes = sum(wanted[n].get("runtime") or runtime for n in nums)
        if qid not in rules["rank"] or not _size_ok(r, qid, minutes, rules) or clean(r.get("title")) in rules["blocked"]:
            continue
        if r.get("protocol") == "torrent" and not r.get("seeders"):
            continue
        parsed = await client._req("GET", "/parse", params={"title": r["title"]}) or {}
        score = sum(rules["scores"].get(f.get("name"), 0) for f in parsed.get("customFormats") or [])
        if score < rules["min_score"]:
            continue
        ok.append(((rules["rank"][qid], score, r.get("seeders") or 0), nums, bool(r.get("fullSeason")), r))
    label = f"{series.get('title')} S{season:02d}"
    return [r["title"] for r in choose(ok, wanted, whole) if await send(client, r, series_id, "Titre traduit", label)]


def missing_seasons(eps: list[dict]) -> list[int]:
    """Saisons avec des épisodes surveillés, diffusés et sans fichier."""
    now = utcnow()
    return sorted({e["seasonNumber"] for e in eps if e.get("seasonNumber") and e.get("monitored") and not e.get("hasFile")
                   and (aired := _parse(e.get("airDateUtc"))) is not None and aired <= now})


# --- Après la recherche de nuit -------------------------------------------------------------------


def night_rescue(client: ArrClient):
    """Pour arr_night : reprise d'une saison dont la recherche n'a rien donné (None sans TMDB)."""
    from app.services.arr_track import _server_ctx

    with SessionLocal() as db:
        ctx = _server_ctx(db)
    if ctx is None or getattr(ctx, "tmdb", None) is None:
        return None
    langs = languages()

    async def run(item: dict, found: list[dict] | None = None) -> int:
        try:
            return len(await rescue(client, ctx.tmdb, item["series_id"], item["season"], langs, found))
        except ServiceError as e:
            log.info("Titre traduit : %s non repris (%s)", item.get("label"), e.message)
        except Exception:  # noqa: BLE001 — la nuit continue avec la saison suivante
            log.warning("Titre traduit : %s non repris (réponse inattendue)", item.get("label"), exc_info=True)
        return 0

    return run


# --- Demandes toutes fraîches ---------------------------------------------------------------------


def _state_path():
    return config.data_dir / "arr_titles.json"


def _load() -> dict:
    try:
        data = json.loads(_state_path().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _mark(request_id: int) -> None:
    """Demande traitée (une fois, même sans résultat) ; les marques de plus de 30 jours sont oubliées."""
    limit = (utcnow() - timedelta(days=30)).isoformat()
    done = {k: v for k, v in _load().items() if v >= limit}
    done[str(request_id)] = utcnow().isoformat()
    path = _state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(done))
    os.replace(tmp, path)


async def fresh() -> dict:
    """Tâche planifiée (toutes les 10 min) : demandes de série encore « en recherche » FRESH_AFTER après l'envoi."""
    from app.services.arr_track import PROGRESS, _server_ctx

    done, now = _load(), utcnow()
    with SessionLocal() as db:
        reqs = db.execute(select(MediaRequest).where(
            MediaRequest.sent_to == "sonarr", MediaRequest.status == "sent", MediaRequest.media_type == "tv",
        ).execution_options(all_users=True)).scalars().all()
        todo = [r for r in reqs if str(r.id) not in done and r.updated_at and FRESH_AFTER <= now - r.updated_at <= timedelta(days=FRESH_DAYS)
                and (PROGRESS.get(r.id) or {}).get("stage") == "searching"][:PER_RUN]
        if not todo:
            return {"checked": 0}
        ctx = _server_ctx(db)
        client = ctx.sonarr if ctx is not None else None
        if client is None or not client.ready or getattr(ctx, "tmdb", None) is None:
            return {"checked": 0}
        langs, sent = languages(), 0
        for r in todo:
            _mark(r.id)
            try:
                ext = await ctx.tmdb._get(f"/tv/{r.tmdb_id}/external_ids", ttl=TMDB_TTL) or {}
                if not ext.get("tvdb_id"):
                    continue
                series_id = await client._series_id(ext["tvdb_id"])
                eps = await client._req("GET", "/episode", params={"seriesId": series_id}) or []
                for season in missing_seasons(eps):
                    sent += len(await rescue(client, ctx.tmdb, series_id, season, langs))
            except ServiceError as e:
                log.info("Titre traduit : « %s » non repris (%s)", r.title, e.message)
            except Exception:  # noqa: BLE001 — une demande à la réponse inattendue ne bloque pas les autres
                log.warning("Titre traduit : « %s » non repris (réponse inattendue)", r.title, exc_info=True)
        return {"checked": len(todo), "sent": sent}
