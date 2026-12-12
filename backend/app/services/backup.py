"""Sauvegardes de la base SQLite (comptes, réglages, jetons des services, historique).

Copie cohérente même pendant l'utilisation (API de sauvegarde de SQLite, compatible WAL), compressée
en gzip dans DATA_DIR/backups, lisible par le seul propriétaire. Une sauvegarde automatique par jour
(réglable par l'administrateur), les plus anciennes au-delà du nombre à garder sont supprimées.

Avant une mise à jour qui modifie la base, init_db() en fait une copie à part (syncine-pre-update-<version>-…),
comme avant une restauration (syncine-pre-restore-…) : les KEEP_SPECIAL dernières sont gardées, hors de la rotation
des sauvegardes quotidiennes.

Restauration : `python -m app.cli restore <nom>` (ou `--pre-update`) dans le conteneur, puis redémarrage. La
restauration n'a lieu qu'au démarrage suivant (apply_pending_restore, avant toute connexion à la base). À la main,
conteneur arrêté : décompresser le fichier à la place de cinesync.db et supprimer cinesync.db-wal / cinesync.db-shm.
Voir docs/wiki/11-release-and-deploy.md.
"""

import gzip
import logging
import os
import re
import shutil
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

from app.config import config

log = logging.getLogger(__name__)

NAME_RE = re.compile(r"^syncine-(?:(pre-update)-(\d+\.\d+\.\d+)-|(pre-restore)-)?\d{8}-\d{6}(?:-\d+)?\.db\.gz$")
DEFAULT_KEEP = 7
KEEP_SPECIAL = 3  # sauvegardes « avant mise à jour » et « avant restauration » gardées (hors rotation quotidienne)
MAX_KEEP = 60
AUTO_EVERY = 23 * 3600  # sauvegarde automatique si la dernière date de plus de 23 h

last_error: str | None = None  # dernière erreur de sauvegarde automatique (affichée à l'admin)


def backup_dir() -> Path:
    return config.data_dir / "backups"


def _db_path() -> Path:
    return config.data_dir / "cinesync.db"


def _info(p: Path) -> dict:
    st = p.stat()
    m = NAME_RE.fullmatch(p.name)
    kind = (m and (m.group(1) or m.group(3))) or "regular"
    return {"name": p.name, "size": st.st_size, "created_at": datetime.fromtimestamp(st.st_mtime, UTC).isoformat(),
            "kind": kind, "version": m.group(2) if m else None}


def list_backups() -> list[dict]:
    """Sauvegardes, de la plus récente à la plus ancienne."""
    d = backup_dir()
    if not d.is_dir():
        return []
    files = [p for p in d.iterdir() if p.is_file() and not p.is_symlink() and NAME_RE.fullmatch(p.name)]
    return [_info(p) for p in sorted(files, key=lambda p: (p.stat().st_mtime, p.name), reverse=True)]


def path_of(name: str) -> Path | None:
    """Chemin d'une sauvegarde existante, si le nom est bien celui d'une sauvegarde (aucun autre fichier)."""
    if not NAME_RE.fullmatch(name or ""):
        return None
    p = backup_dir() / name
    return p if p.is_file() else None


def create(label: str = "") -> dict:
    """Nouvelle sauvegarde (bloquant : à lancer dans un thread). Renvoie ses informations.
    label : « pre-update-<version> » ou « pre-restore » pour les copies gardées à part."""
    d = backup_dir()
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    stem = f"syncine-{label + '-' if label else ''}{datetime.now():%Y%m%d-%H%M%S}"
    name, n = f"{stem}.db.gz", 1
    while (d / name).exists():
        n += 1
        name = f"{stem}-{n}.db.gz"
    raw, part = d / f".{name}.db", d / f".{name}.part"
    try:
        src = sqlite3.connect(_db_path(), timeout=30)
        dst = sqlite3.connect(raw)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        with open(raw, "rb") as f_in, gzip.open(part, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out, 1024 * 1024)
        os.chmod(part, 0o600)
        part.replace(d / name)
    finally:
        raw.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    return _info(d / name)


def _prune(items: list[dict], keep: int) -> int:
    for item in items[max(1, keep) :]:
        (backup_dir() / item["name"]).unlink(missing_ok=True)
    return max(len(items) - max(1, keep), 0)


def rotate(keep: int) -> int:
    """Ne garde que les `keep` sauvegardes ordinaires les plus récentes ; renvoie le nombre supprimé. Les copies
    d'avant une mise à jour ou une restauration ont leur propre limite (KEEP_SPECIAL)."""
    return _prune([b for b in list_backups() if b["kind"] == "regular"], keep)


def _create_special(label: str) -> dict:
    info = create(label)
    _prune([b for b in list_backups() if b["kind"] != "regular"], KEEP_SPECIAL)
    return info


def before_update(version: str) -> dict:
    """Copie de la base juste avant que la version `version` ne la modifie (voir database.init_db). Une version hors du
    format X.Y.Z (« 1.8.0-dev ») est ramenée à ses trois nombres : le nom doit rester reconnu (NAME_RE)."""
    m = re.match(r"\d+\.\d+\.\d+", version or "")
    return _create_special(f"pre-update-{m.group(0) if m else '0.0.0'}")


def latest_pre_update() -> str | None:
    return next((b["name"] for b in list_backups() if b["kind"] == "pre-update"), None)


# --- Restauration (appliquée au démarrage) -------------------------------------------------------


def _pending_path() -> Path:
    return config.data_dir / "restore-pending"


def request_restore(name: str) -> bool:
    """Prévoit la restauration de la sauvegarde `name` au prochain démarrage (commande python -m app.cli)."""
    if path_of(name) is None:
        return False
    fd = os.open(_pending_path(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(name)
    return True


def pending_restore() -> str | None:
    try:
        return _pending_path().read_text().strip() or None
    except OSError:
        return None


def _readable(path: Path) -> bool:
    try:
        # immutable : lecture seule stricte, sans fichiers -wal / -shm à côté (la copie est en mode WAL)
        con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
        try:
            ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            return ok and con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'").fetchone() is not None
        finally:
            con.close()
    except sqlite3.Error:
        return False


def apply_pending_restore() -> str | None:
    """Au démarrage, avant toute connexion à la base : remplace la base par la sauvegarde demandée, après avoir
    sauvegardé la base actuelle (syncine-pre-restore-…). Une sauvegarde illisible laisse la base telle quelle.
    Renvoie le nom de la sauvegarde restaurée."""
    name = pending_restore()
    if name is None:
        return None
    _pending_path().unlink(missing_ok=True)  # une seule tentative : pas de boucle si la sauvegarde est mauvaise
    src = path_of(name)
    if src is None:
        log.error("Restauration impossible : sauvegarde %s introuvable", name)
        return None
    db, tmp = _db_path(), config.data_dir / ".restore.db"
    try:
        with gzip.open(src, "rb") as f_in, open(tmp, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out, 1024 * 1024)
        if not _readable(tmp):
            log.error("Restauration impossible : %s n'est pas une base SynCiné lisible, base actuelle conservée", name)
            return None
        if db.exists():
            try:
                kept = _create_special("pre-restore")["name"]
                log.warning("Base actuelle sauvegardée avant la restauration : %s", kept)
            except (OSError, sqlite3.Error) as e:
                log.error("Base actuelle non sauvegardée avant la restauration (%s), restauration quand même", e)
        for suffix in ("-wal", "-shm"):
            Path(f"{db}{suffix}").unlink(missing_ok=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, db)
    except OSError as e:  # dont gzip.BadGzipFile
        log.error("Restauration impossible : %s (%s), base actuelle conservée", name, e)
        return None
    finally:
        for leftover in (tmp, Path(f"{tmp}-wal"), Path(f"{tmp}-shm")):
            leftover.unlink(missing_ok=True)
    log.warning("Base restaurée depuis la sauvegarde %s", name)
    return name


def delete(name: str) -> bool:
    p = path_of(name)
    if p is None:
        return False
    p.unlink()
    return True


def due() -> bool:
    """Pas de sauvegarde récente (moins de 23 h) ?"""
    items = list_backups()
    if not items:
        return True
    newest = backup_dir() / items[0]["name"]
    return time.time() - newest.stat().st_mtime >= AUTO_EVERY


def run_automatic(enabled: bool, keep: int) -> dict | None:
    """Tâche périodique : sauvegarde si activée et due, puis rotation. Une erreur est gardée pour l'admin."""
    global last_error
    if not enabled or not due():
        return None
    try:
        info = create()
        rotate(keep)
        last_error = None
        log.info("Sauvegarde automatique : %s", info["name"])
        return info
    except (OSError, sqlite3.Error) as e:
        last_error = f"{e.__class__.__name__}: {e}"
        log.error("Sauvegarde automatique impossible : %s", last_error)
        return None
