"""Cache sur disque des réponses de TMDB (data/cache.db), en plus du cache mémoire.

Le cache mémoire est petit (quelques milliers de réponses, perdues à chaque redémarrage) ; « Pour ce soir » ou
les suggestions en demandent des centaines par compte. Sur disque, les réponses survivent aux redémarrages et ne
coûtent presque pas de mémoire. Une réponse dont la durée de vie est passée reste servie jusqu'à MAX_STALE de plus,
le temps qu'elle soit rafraîchie en arrière-plan : la page ne fait jamais attendre pour des métadonnées.

Fichier jetable : rien de personnel (fiches publiques de TMDB), hors des sauvegardes, recréé s'il est supprimé ou
illisible. Une erreur du cache ne fait jamais échouer une requête.
"""

import json
import logging
import sqlite3
import threading
import time
import zlib
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

MAX_STALE = 7 * 86400  # au-delà de sa durée de vie, une réponse reste utilisable encore 7 jours
MAX_ROWS = 200_000  # garde-fou de taille (quelques centaines de Mo au plus)

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None
_path: Path | None = None
_broken = False


def _db() -> sqlite3.Connection | None:
    global _conn, _path, _broken
    if _conn is not None or _broken:
        return _conn
    from app.config import config

    _path = config.data_dir / "cache.db"
    try:
        _conn = sqlite3.connect(_path, check_same_thread=False, isolation_level=None)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA synchronous=OFF")  # perdre les dernières écritures en cas de coupure est sans gravité
        _conn.execute("CREATE TABLE IF NOT EXISTS entries (key TEXT PRIMARY KEY, stored REAL, expires REAL, value BLOB)")
    except sqlite3.Error as e:
        log.warning("Cache sur disque indisponible (%s) : cache mémoire seulement", e)
        _conn, _broken = None, True
    return _conn


def _key(key: tuple) -> str:
    return json.dumps(key, separators=(",", ":"), default=str)


def get(key: tuple) -> tuple[Any, bool] | None:
    """(valeur, encore valable) ; None si absente ou trop ancienne."""
    with _lock:
        db = _db()
        if db is None:
            return None
        try:
            row = db.execute("SELECT expires, value FROM entries WHERE key = ?", (_key(key),)).fetchone()
            if row is None or row[0] + MAX_STALE < time.time():
                return None
            return json.loads(zlib.decompress(row[1])), row[0] >= time.time()
        except (sqlite3.Error, zlib.error, ValueError) as e:
            log.debug("Entrée du cache illisible : %s", e)
            return None


def set(key: tuple, value: Any, ttl: float) -> None:  # noqa: A001 (même nom que le cache mémoire)
    blob = zlib.compress(json.dumps(value, separators=(",", ":")).encode(), 1)
    now = time.time()
    with _lock:
        db = _db()
        if db is None:
            return
        try:
            db.execute("INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?)", (_key(key), now, now + ttl, blob))
        except sqlite3.Error as e:
            log.debug("Écriture du cache impossible : %s", e)


def prune() -> int:
    """Retire les réponses trop anciennes, puis les plus vieilles au-delà de MAX_ROWS. Renvoie le nombre retiré."""
    with _lock:
        db = _db()
        if db is None:
            return 0
        try:
            n = db.execute("DELETE FROM entries WHERE expires + ? < ?", (MAX_STALE, time.time())).rowcount
            extra = db.execute("SELECT COUNT(*) FROM entries").fetchone()[0] - MAX_ROWS
            if extra > 0:
                n += db.execute("DELETE FROM entries WHERE key IN (SELECT key FROM entries ORDER BY stored LIMIT ?)", (extra,)).rowcount
            return n
        except sqlite3.Error as e:
            log.warning("Nettoyage du cache impossible : %s", e)
            return 0


def clear() -> None:
    with _lock:
        db = _db()
        if db is not None:
            try:
                db.execute("DELETE FROM entries")
            except sqlite3.Error:
                pass


def reset() -> None:
    """Ferme le fichier (tests : changement de dossier de données)."""
    global _conn, _broken
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn, _broken = None, False
