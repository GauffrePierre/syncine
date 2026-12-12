"""Suivi en direct des demandes envoyées à Radarr / Sonarr, jusqu'à leur arrivée dans la bibliothèque.

Toutes les minutes (rien à faire sans demande en cours) :
- file d'attente de Radarr / Sonarr (un appel chacun) : pourcentage et fin estimée des téléchargements ;
- état du titre dans Radarr / Sonarr : pas encore sorti, en recherche, fichier importé (série : épisodes téléchargés
  sur épisodes attendus) ;
- bibliothèque du serveur (Plex, Jellyfin, Emby) : la demande passe « available » dès que le titre y est (série : dès
  un premier épisode). Le membre est prévenu si SynCiné a vu la demande à une autre étape avant (les demandes déjà
  dans la bibliothèque au premier passage, ou après un redémarrage, passent « available » sans notification : pas
  d'avalanche de vieux messages). Une série incomplète reste suivie (« 8/10 épisodes ») FOLLOW_DAYS.
Un titre en recherche ou pas encore sorti n'est relu que toutes les SLOW_EVERY secondes (il peut attendre des mois) ;
la file d'attente, elle, est lue chaque minute : un téléchargement qui démarre est vu tout de suite.
Après l'import, SynCiné demande à Plex d'analyser le dossier du titre (il le voit en quelques secondes au lieu
d'attendre son analyse périodique), puis relit la bibliothèque à la minute suivante.

Étapes (stage) : searching (la première heure après l'envoi), no_match (sorti, mais aucune version qui convient :
date de sortie, dernière recherche, recherche de nuit active ou non, raisons des refus pour l'administrateur),
not_released (date), downloading (percent, eta), stuck (téléchargement à l'arrêt ou import bloqué ; message pour
l'administrateur), arriving, available. Gardées en mémoire
(PROGRESS, par id de demande), recalculées après un redémarrage. Les membres voient l'étape, le pourcentage, l'heure
estimée et le nombre d'épisodes : rien d'autre de Radarr / Sonarr (ni indexeur, ni qualité, ni chemins).
"""

import logging
import time
from datetime import timedelta

from sqlalchemy import and_, or_, select

from app.database import SessionLocal
from app.models import MediaRequest, Notification, User
from app.services import messages
from app.services import arr_why
from app.services.arr_client import ArrClient
from app.services.arr_night import _available_since, config_of
from app.services.arr_queue import _parse
from app.services.clock import utcnow
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

FOLLOW_DAYS = 30  # série disponible mais incomplète : suivie encore ce temps après sa dernière mise à jour
SCAN_AGAIN = 600  # secondes : titre importé que la bibliothèque ne montre toujours pas, nouvelle analyse
SCAN_MAX = 3
RELOAD_EVERY = 55  # secondes entre deux relectures forcées de la bibliothèque Plex
SLOW_EVERY = 600  # secondes : titre en recherche ou pas encore sorti, relu à ce rythme
WAITING = ("searching", "not_released", "no_match")
SEARCH_GRACE = timedelta(hours=1)  # envoyée depuis moins longtemps : Radarr / Sonarr cherchent encore
ADMIN_ONLY = ("why", "message")  # détails de Radarr / Sonarr, montrés à l'administrateur seulement
IMPORTING = ("importpending", "importing", "importblocked")

PROGRESS: dict[int, dict] = {}  # id de demande -> étape visible
_complete: set[int] = set()  # séries complètes : plus suivies (jusqu'au prochain redémarrage)
_scans: dict[int, list[float]] = {}
_checked: dict[int, tuple[float, int]] = {}  # demande -> (dernière lecture, id du titre dans Radarr / Sonarr)
# Titres (id Radarr / Sonarr) des demandes sans version qui convient : cherchés chaque nuit en recherche interactive
NO_MATCH: dict[str, set[int]] = {"radarr": set(), "sonarr": set()}
_last_reload = float("-inf")  # jamais relue (time.monotonic() peut être petit juste après le démarrage de la machine)


def progress_of(request_id: int | None, admin: bool = True) -> dict | None:
    p = PROGRESS.get(request_id) if request_id else None
    return p if p is None or admin else {k: v for k, v in p.items() if k not in ADMIN_ONLY}


def _iso(d) -> str | None:
    return d.isoformat() + "Z" if d else None


async def _queue(client: ArrClient) -> dict[int, dict]:
    """Téléchargements en cours par id Radarr / Sonarr du titre : taille, reste, fin estimée. Un pack de saison occupe
    une ligne par épisode dans Sonarr : compté une fois."""
    movie = client.kind == "radarr"
    data = await client._req("GET", "/queue", params={"page": 1, "pageSize": 1000}) or {}
    out: dict[int, dict] = {}
    seen: set[str] = set()
    for r in data.get("records") or []:
        mid = r.get("movieId" if movie else "seriesId")
        if not mid:
            continue
        q = out.setdefault(mid, {"size": 0.0, "left": 0.0, "eta": None, "importing": False, "problem": None})
        if (r.get("trackedDownloadState") or "").lower() in IMPORTING:
            q["importing"] = True
        msgs = [m for s in r.get("statusMessages") or [] for m in s.get("messages") or []] + ([r["errorMessage"]] if r.get("errorMessage") else [])
        if (r.get("trackedDownloadStatus") or "").lower() in ("warning", "error") and msgs and not q["problem"]:
            q["problem"] = str(msgs[0])[:300]  # téléchargement à l'arrêt, import bloqué…
        key = r.get("downloadId") or str(r.get("id"))
        if key in seen:
            continue
        seen.add(key)
        q["size"] += float(r.get("size") or 0)
        q["left"] += float(r.get("sizeleft") or 0)
        eta = _parse(r.get("estimatedCompletionTime"))
        if eta and (q["eta"] is None or eta > q["eta"]):
            q["eta"] = eta
    return out


def _downloading(q: dict) -> dict:
    if q.get("problem"):
        return {"stage": "stuck", "message": q["problem"]}
    done = q["size"] - q["left"]
    percent = int(done * 100 / q["size"]) if q["size"] else 0
    if q["importing"] or (q["size"] and q["left"] <= 0):
        return {"stage": "arriving"}
    return {"stage": "downloading", "percent": max(0, min(percent, 99)), "eta": _iso(q["eta"])}


async def _movie(client: ArrClient, req: MediaRequest, queue: dict) -> tuple[dict, tuple] | None:
    found = await client._req("GET", "/movie", params={"tmdbId": req.tmdb_id}) or []
    if not found:
        return None  # retiré de Radarr
    m = found[0]
    _checked[req.id] = (time.monotonic(), m["id"])
    folder = (m.get("path"), m.get("rootFolderPath"))
    if m.get("hasFile"):
        return {"stage": "arriving"}, folder
    if q := queue.get(m["id"]):
        return _downloading(q), folder
    since = _available_since(m)
    if not m.get("isAvailable"):
        return {"stage": "not_released", "date": since.date().isoformat() if since else None}, folder
    return _no_match(req, "radarr", m["id"], since or _parse(m.get("inCinemas")), _parse(m.get("lastSearchTime"))), folder


def _sent_recently(req: MediaRequest) -> bool:
    sent = req.updated_at or req.created_at
    return bool(sent and utcnow() - sent < SEARCH_GRACE)


def _no_match(req: MediaRequest, kind: str, arr_id: int, since, last) -> dict:
    """Sorti, rien dans la file ni sur le disque : en recherche la première heure, ensuite « pas de version qui
    convient » (date de sortie, dernière recherche, raisons des refus de la dernière recherche interactive)."""
    if _sent_recently(req):
        return {"stage": "searching"}
    out = {"stage": "no_match", "since": _iso(since), "last_search": _iso(last)}
    if why := arr_why.of(kind, arr_id):
        out["why"] = why
    return out


async def _series(client: ArrClient, tmdb, req: MediaRequest, queue: dict) -> tuple[dict, tuple] | None:
    ext = await tmdb._get(f"/tv/{req.tmdb_id}/external_ids", ttl=7 * 86400) or {}
    if not ext.get("tvdb_id"):
        return None
    found = await client._req("GET", "/series", params={"tvdbId": ext["tvdb_id"]}) or []
    if not found:
        return None  # retirée de Sonarr
    sr = found[0]
    _checked[req.id] = (time.monotonic(), sr["id"])
    stats = sr.get("statistics") or {}
    have, total = int(stats.get("episodeFileCount") or 0), int(stats.get("episodeCount") or 0)
    folder = (sr.get("path"), sr.get("rootFolderPath"))
    q = queue.get(sr["id"])
    if q and (d := _downloading(q))["stage"] == "stuck":
        out = d
    elif have:
        out = {"stage": "arriving"}
        if q and (d := _downloading(q))["stage"] == "downloading":
            out.update(percent=d["percent"], eta=d["eta"])  # les épisodes suivants arrivent
    elif q:
        out = _downloading(q)
    elif not total:
        nxt = _parse(sr.get("nextAiring"))
        out = {"stage": "not_released", "date": nxt.date().isoformat() if nxt else None}
    elif _sent_recently(req):
        out = {"stage": "searching"}
    else:
        eps = await client._req("GET", "/episode", params={"seriesId": sr["id"]}) or []
        now = utcnow()
        missing = [e for e in eps if e.get("seasonNumber") and e.get("monitored") and not e.get("hasFile")
                   and (a := _parse(e.get("airDateUtc"))) is not None and a <= now]
        since = min((_parse(e["airDateUtc"]) for e in missing), default=None)
        last = max((d for e in missing if (d := _parse(e.get("lastSearchTime")))), default=None)
        out = _no_match(req, "sonarr", sr["id"], since, last)
    if total:
        out["episodes"] = [min(have, total), total]
    out["complete"] = bool(total) and have >= total and not q
    return out, folder


def _server_ctx(db):
    """Contexte de l'administrateur principal : connexions du serveur (Radarr, Sonarr, Plex, TMDB)."""
    from app.services.context import SHARED_ID, ctx_for

    admin = db.get(User, SHARED_ID)
    return ctx_for(db, admin) if admin is not None else None


def _server_name(ctx) -> str:
    return "Plex" if ctx.plex is not None else (ctx.jellyfin.label if getattr(ctx, "jellyfin", None) else "Plex")


async def _library(ctx, arriving: bool) -> dict:
    """Index de la bibliothèque du serveur ; relu tout de suite (au plus une fois par minute) quand un titre arrive."""
    global _last_reload
    if ctx.media is None:
        return {}
    if arriving and ctx.plex is not None and time.monotonic() - _last_reload > RELOAD_EVERY:
        _last_reload = time.monotonic()
        try:
            await ctx.plex.refresh_library()
        except ServiceError as e:
            log.info("Suivi des demandes : bibliothèque Plex non relue (%s)", e.message)
    try:
        return await ctx.media.index()
    except ServiceError:
        return {}


async def _scan(ctx, req: MediaRequest, folder: tuple) -> None:
    """Analyse Plex du dossier importé : une fois, puis toutes les SCAN_AGAIN secondes (SCAN_MAX fois au plus)."""
    done = _scans.setdefault(req.id, [])
    if ctx.plex is None or len(done) >= SCAN_MAX or (done and time.monotonic() - done[-1] < SCAN_AGAIN):
        return
    done.append(time.monotonic())
    try:
        await ctx.plex.scan(req.media_type, *folder)
    except ServiceError as e:
        log.info("Suivi des demandes : analyse Plex de « %s » impossible (%s)", req.title, e.message)


def _available(ctx, req: MediaRequest, notify: bool) -> None:
    req.status = "available"
    if not notify:
        return
    ctx.db.add(Notification(
        user_id=req.user_id, kind="request", tmdb_id=req.tmdb_id, media_type=req.media_type, title=req.title, poster=req.poster,
        **messages.fields("Ta demande « {title} » est disponible sur {server}", title=req.title, server=_server_name(ctx)),
    ))


async def track() -> dict:
    """Tâche planifiée (toutes les minutes) : étape de chaque demande en cours, passage à « disponible »."""
    with SessionLocal() as db:
        since = utcnow() - timedelta(days=FOLLOW_DAYS)
        reqs = list(db.execute(
            select(MediaRequest).where(
                MediaRequest.sent_to.in_(("radarr", "sonarr")),
                or_(MediaRequest.status == "sent",
                    and_(MediaRequest.status == "available", MediaRequest.media_type == "tv", MediaRequest.updated_at >= since)),
            ).execution_options(all_users=True)
        ).scalars())
        reqs = [r for r in reqs if r.id not in _complete]
        for gone in (set(PROGRESS) | set(_scans) | set(_checked)) - {r.id for r in reqs}:
            PROGRESS.pop(gone, None)
            _scans.pop(gone, None)
            _checked.pop(gone, None)
        if not reqs:
            return {"tracked": 0}
        ctx = _server_ctx(db)
        if ctx is None:
            return {"tracked": 0}
        clients = {"radarr": ctx.radarr, "sonarr": ctx.sonarr}
        settings = getattr(ctx, "settings", None)
        night = {kind: settings is not None and bool(config_of(settings, kind)["enabled"]) for kind in clients}
        queues: dict[str, dict | None] = {}
        for kind in {r.sent_to for r in reqs}:
            client = clients.get(kind)
            try:
                queues[kind] = await _queue(client) if client is not None and client.ready else None
            except ServiceError as e:
                log.info("Suivi des demandes : file %s illisible (%s)", kind, e.message)
                queues[kind] = None
            except Exception:  # noqa: BLE001 — réponse inattendue : ce service attend la minute suivante
                log.warning("Suivi des demandes : file %s inattendue", kind, exc_info=True)
                queues[kind] = None
        states: dict[int, tuple[dict, tuple]] = {}
        for r in reqs:
            queue = queues.get(r.sent_to)
            if queue is None:
                continue  # service absent ou en panne : l'étape précédente reste affichée
            prev, last = PROGRESS.get(r.id), _checked.get(r.id)
            if prev and last and prev["stage"] in WAITING and last[1] not in queue and time.monotonic() - last[0] < SLOW_EVERY:
                states[r.id] = (dict(prev), (None, None))  # rien ne bouge d'habitude : relu plus tard
                continue
            try:
                got = await (_movie(clients["radarr"], r, queue) if r.media_type == "movie" else _series(clients["sonarr"], ctx.tmdb, r, queue))
            except ServiceError as e:
                log.info("Suivi des demandes : « %s » illisible (%s)", r.title, e.message)
                continue
            except Exception:  # noqa: BLE001 — une demande à la réponse inattendue ne bloque pas le suivi des autres
                log.warning("Suivi des demandes : « %s » non suivi (réponse inattendue)", r.title, exc_info=True)
                continue
            if got is None:
                PROGRESS.pop(r.id, None)
            else:
                states[r.id] = got
        arriving = any(s["stage"] == "arriving" for s, _ in states.values())
        library = await _library(ctx, arriving) if arriving or any(r.status == "available" for r in reqs) else {}
        changed = 0
        for r in reqs:
            if r.id not in states:
                continue
            state, folder = states[r.id]
            in_library = (r.media_type, r.tmdb_id) in library
            if in_library and r.status == "sent":
                seen = r.id in PROGRESS and PROGRESS[r.id]["stage"] != "available"  # arrivée observée par SynCiné
                _available(ctx, r, notify=seen)
                changed += 1
            if r.status == "available":
                state = {**state, "stage": "available"}
            elif state["stage"] == "no_match":
                state["night"] = night.get(r.sent_to, False)  # nouvelle recherche cette nuit, ou aucune automatique
            elif state["stage"] == "arriving":
                state["server"] = _server_name(ctx)
                await _scan(ctx, r, folder)
            if state.pop("complete", False) and r.status == "available":
                _complete.add(r.id)
                PROGRESS.pop(r.id, None)
                continue
            PROGRESS[r.id] = state
        if changed:
            db.commit()
        for kind in NO_MATCH:
            NO_MATCH[kind] = {_checked[r.id][1] for r in reqs if r.sent_to == kind and r.id in _checked
                              and (PROGRESS.get(r.id) or {}).get("stage") == "no_match"}
        return {"tracked": len(states), "available": changed}
