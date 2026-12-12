"""Pourquoi un titre sorti n'est pas téléchargé : raisons de refus des sources, résumées par catégorie.

Chaque recherche interactive faite par SynCiné (recherche de nuit des demandes en attente d'une version qui convient,
« Choix de la source ») est résumée : nombre de sources trouvées, acceptées, et refusées par raison principale (une
seule par source, dans l'ordre de CATEGORIES : un titre non reconnu ou une langue refusée l'emporte sur la taille).
L'administrateur voit ce résumé dans l'onglet Demandes (« 12 refusées : 8 pas en français, 4 trop grosses »), avec
sa date. Gardé sur disque (DATA_DIR/arr_why.json), par titre de Radarr / Sonarr : « radarr:12 », « sonarr:34 ».
"""

import json
import logging
import os
import re

from app.config import config
from app.services.arr_client import _reason_text
from app.services.clock import utcnow

log = logging.getLogger(__name__)

KEEP = 1000  # titres gardés au plus (les plus récents)
SUBS = re.compile(r"\b(VOSTFR|VOST|SUBFRENCH|STFR)\b", re.I)

# (catégorie, test sur les raisons en minuscules) — la première qui convient
CATEGORIES = [
    ("unknown", lambda t, r: "unknown series" in t or "unknown movie" in t),
    ("language", lambda t, r: "is wanted, but found" in t or "langue" in t or bool(SUBS.search(r.get("title") or ""))),
    ("quality", lambda t, r: "not wanted in profile" in t),
    ("too_big", lambda t, r: "larger than maximum" in t),
    ("too_small", lambda t, r: "smaller than minimum" in t),
    ("blocklisted", lambda t, r: "blocklist" in t),
    ("seeders", lambda t, r: "seeders" in t),
    ("have", lambda t, r: "existing file" in t or "upgrade" in t or "cutoff" in t),
    ("score", lambda t, r: "custom format" in t and "below" in t),
    ("delay", lambda t, r: "delay" in t or bool(r.get("temporarilyRejected"))),
]


def category(r: dict) -> str | None:
    """Raison principale du refus d'une source (None : acceptée)."""
    if r.get("approved"):
        return None
    text = " | ".join(_reason_text(x) for x in r.get("rejections") or []).lower()
    return next((key for key, test in CATEGORIES if test(text, r)), "other")


def summary(found: list[dict]) -> dict:
    counts: dict[str, int] = {}
    accepted = 0
    for r in found:
        cat = category(r)
        if cat is None:
            accepted += 1
        else:
            counts[cat] = counts.get(cat, 0) + 1
    return {"at": utcnow().isoformat() + "Z", "total": len(found), "accepted": accepted,
            "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}


def _path():
    return config.data_dir / "arr_why.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def record(kind: str, arr_id: int, found: list[dict]) -> dict:
    """Résume une recherche et la garde pour le titre (remplace la précédente)."""
    s = summary(found)
    data = _load()
    data.pop(f"{kind}:{arr_id}", None)
    data[f"{kind}:{arr_id}"] = s
    data = dict(list(data.items())[-KEEP:])
    try:
        tmp = _path().with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        os.replace(tmp, _path())
    except OSError:
        log.warning("Raisons de refus non enregistrées", exc_info=True)
    return s


def of(kind: str, arr_id: int | None) -> dict | None:
    return _load().get(f"{kind}:{arr_id}") if arr_id else None
