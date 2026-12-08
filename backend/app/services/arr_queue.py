"""Téléchargements Radarr / Sonarr bloqués : terminés, mais que Radarr / Sonarr n'arrivent pas à importer.

Un téléchargement peut rester des jours dans la file d'attente sans que rien ne bouge (mauvaise saison, faux film,
épisode absent du torrent, import manuel demandé…) : Radarr / Sonarr l'affichent, mais ne préviennent personne.
Vérifié toutes les heures : bloqué depuis plus de BLOCKED_AFTER, une alerte (cloche + push) part vers les
administrateurs qui gardent les alertes de services. Une seule alerte par téléchargement ; l'état est gardé dans
DATA_DIR/arr_blocked.json (un redémarrage ou une notification supprimée ne fait pas réalerter).
"""

import json
import logging
import os
from datetime import datetime, timedelta, timezone

from app.config import config
from app.database import SessionLocal
from app.models import Notification
from app.services import messages
from app.services.arr_client import LABELS, ArrClient
from app.services.clock import utcnow
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

BLOCKED_AFTER = timedelta(hours=24)
# Téléchargement terminé, import en attente d'une action (ou échec d'import en cours de traitement)
STUCK_STATES = ("importpending", "importblocked", "failedpending")
MESSAGE = "« {title} » est téléchargé mais {service} ne l'importe pas : {detail}"
NO_DETAIL = "import impossible"


def _state_path():
    return config.data_dir / "arr_blocked.json"


def _load() -> dict:
    try:
        return json.loads(_state_path().read_text())
    except (OSError, ValueError):
        return {}


def _save(state: dict) -> None:
    path = _state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, path)


def _parse(value: str | None) -> datetime | None:
    """Date ISO de Radarr / Sonarr -> UTC sans fuseau (format des dates de SynCiné)."""
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def _poster(media: dict) -> str | None:
    """Affiche TMDB seulement (les autres hébergeurs d'images ne sont pas utilisés par SynCiné)."""
    for img in media.get("images") or []:
        url = img.get("remoteUrl") or ""
        if img.get("coverType") == "poster" and url.startswith("https://image.tmdb.org/"):
            return url
    return None


async def blocked(client: ArrClient) -> list[dict]:
    """Téléchargements terminés et non importés de la file d'attente, un par téléchargement (un pack de saison
    occupe une ligne par épisode dans Sonarr)."""
    movie = client.kind == "radarr"
    params = {"page": 1, "pageSize": 1000, "includeMovie" if movie else "includeSeries": "true"}
    data = await client._req("GET", "/queue", params=params) or {}
    out: dict[str, dict] = {}
    for r in data.get("records") or []:
        if (r.get("status") or "").lower() != "completed" or (r.get("trackedDownloadState") or "").lower() not in STUCK_STATES:
            continue
        download_id = r.get("downloadId") or str(r.get("id") or "")
        if not download_id or download_id in out:
            continue
        media = r.get("movie" if movie else "series") or {}
        reasons = list(dict.fromkeys(m for s in r.get("statusMessages") or [] for m in s.get("messages") or [] if m))
        detail = " / ".join(reasons) or r.get("errorMessage") or NO_DETAIL
        out[download_id] = {
            "id": f"{client.kind}:{download_id}",
            "kind": client.kind,
            "release": r.get("title") or "",
            "title": media.get("title") or r.get("title") or "",
            "tmdb_id": int(media.get("tmdbId") or 0),
            "media_type": "movie" if movie else "tv",
            "poster": _poster(media),
            "added": _parse(r.get("added")),
            "detail": detail if len(detail) <= 200 else detail[:199] + "…",
        }
    return list(out.values())


def _clients(shared) -> list[ArrClient]:
    return [ArrClient(k, getattr(shared, f"{k}_url"), getattr(shared, f"{k}_api_key"))
            for k in LABELS if getattr(shared, f"{k}_url") and getattr(shared, f"{k}_api_key")]


async def check_blocked() -> dict:
    """Tâche périodique : alerte pour chaque téléchargement bloqué depuis plus de BLOCKED_AFTER."""
    from app.services.context import SHARED_ID, settings_for
    from app.services.health import _recipients

    with SessionLocal() as db:
        clients = _clients(settings_for(db, SHARED_ID).shared)
        if not clients:
            return {"blocked": 0, "created": 0}
        now = utcnow()
        old, state = _load(), {}
        items: list[dict] = []
        for client in clients:
            try:
                items += await blocked(client)
            except ServiceError as e:  # panne : déjà signalée par la santé des services ; on garde l'état
                log.info("File d'attente %s illisible : %s", client.label, e.message)
                state.update({k: v for k, v in old.items() if k.startswith(f"{client.kind}:")})
        created = 0
        for item in items:
            entry = old.get(item["id"]) or {"seen": now.isoformat(), "alerted": False}
            state[item["id"]] = entry
            since = item["added"] or datetime.fromisoformat(entry["seen"])
            if entry["alerted"] or now - since < BLOCKED_AFTER:
                continue
            entry["alerted"] = True
            text = messages.fields(MESSAGE, title=item["title"], service=LABELS[item["kind"]], detail=item["detail"])
            for rid in _recipients(db, item["kind"], SHARED_ID):
                db.add(Notification(user_id=rid, kind="download", service=item["kind"], tmdb_id=item["tmdb_id"],
                                    media_type=item["media_type"], title=item["title"], poster=item["poster"], **text))
                created += 1
            log.warning("Téléchargement bloqué dans %s : %s (%s)", LABELS[item["kind"]], item["release"], item["detail"])
        db.commit()
        _save(state)
    return {"blocked": len(items), "created": created}
