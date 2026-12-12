from collections.abc import Iterator

import logging
import secrets
import sqlite3

from sqlalchemy import Integer, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker, with_loader_criteria

from app.config import config

config.data_dir.mkdir(parents=True, exist_ok=True)

# SQLite (WAL) supporte bien les lectures concurrentes : réserve large, attente courte plutôt que 30 s de blocage
engine = create_engine(
    config.database_url,
    connect_args={"check_same_thread": False, "timeout": 15},
    pool_size=20,
    max_overflow=40,
    pool_timeout=10,
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


log = logging.getLogger(__name__)


class UserScoped:
    """Donnée personnelle d'un compte (watchlist, notes, historique, notifications, demandes).

    Toute requête ORM d'une session liée à un utilisateur (session.info["user_id"]) est filtrée
    automatiquement sur cet utilisateur, et les nouvelles lignes lui sont attribuées.
    Pour lire les données de tous les comptes (admin, tâches globales) :
    .execution_options(all_users=True).
    """

    # DEFAULT 1 : à la migration, les données existantes reviennent au premier compte (l'administrateur)
    user_id: Mapped[int] = mapped_column(Integer, index=True, default=1)


def bind_user(db: Session, user_id: int | None) -> Session:
    db.info["user_id"] = user_id
    return db


@event.listens_for(Session, "do_orm_execute")
def _scope_to_user(state):
    uid = state.session.info.get("user_id")
    if uid is None or state.execution_options.get("all_users"):
        return
    if (state.is_select and not state.is_column_load and not state.is_relationship_load) or state.is_update or state.is_delete:
        state.statement = state.statement.options(
            with_loader_criteria(UserScoped, lambda cls: cls.user_id == uid, include_aliases=True)
        )


@event.listens_for(Session, "before_flush")
def _assign_user(session, _ctx, _instances):
    uid = session.info.get("user_id")
    for obj in session.new:
        if isinstance(obj, UserScoped) and obj.user_id is None:
            if uid is None:
                raise RuntimeError(f"{type(obj).__name__} créé hors d'une session utilisateur")
            obj.user_id = uid


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _missing_columns(insp) -> Iterator[tuple]:
    """(table, colonne) des modèles absentes d'une table existante."""
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        existing = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name not in existing:
                yield table, col


def _add_missing_columns() -> None:
    """Migration légère : ajoute les colonnes apparues dans les modèles depuis la création de la base.

    create_all() ne modifie jamais une table existante ; sans ceci, une mise à jour
    de SynCiné casserait une base déjà en place.
    """
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, col in list(_missing_columns(insp)):
            ddl = f'ALTER TABLE {table.name} ADD COLUMN "{col.name}" {col.type.compile(dialect=engine.dialect)}'
            if col.default is not None and getattr(col.default, "is_scalar", False):
                v = col.default.arg
                literal = str(int(v)) if isinstance(v, bool) else ("'" + v.replace("'", "''") + "'" if isinstance(v, str) else str(v))
                ddl += f" DEFAULT {literal}"
            conn.execute(text(ddl))


def _encrypt_secrets() -> None:
    """Chiffre les jetons et clés encore en clair (base d'avant le chiffrement, ou colonne devenue chiffrée) :
    toute colonne de type EncryptedString, quelle que soit la table. Sans effet si tout est déjà chiffré."""
    from app.services.crypto import PREFIX, EncryptedString, encrypt

    done = 0
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            for col in (c.name for c in table.columns if isinstance(c.type, EncryptedString)):
                query = text(f'SELECT id, "{col}" FROM "{table.name}" WHERE "{col}" IS NOT NULL AND "{col}" != \'\' AND "{col}" NOT LIKE :p')
                for row_id, value in conn.execute(query, {"p": PREFIX + "%"}).all():
                    conn.execute(text(f'UPDATE "{table.name}" SET "{col}" = :v WHERE id = :id'), {"v": encrypt(value), "id": row_id})
                    done += 1
    if done:
        log.info("Jetons et clés chiffrés dans la base : %d valeur(s)", done)


# Tables dont la contrainte d'unicité inclut désormais l'utilisateur : SQLite ne sait pas
# modifier une contrainte, la table est reconstruite (données existantes -> compte n°1).
_REBUILD_FOR_USERS = ("media_state", "swipe_history", "watch_events")


def _needs_rebuild(insp, name: str) -> bool:
    if not insp.has_table(name):
        return False
    uniques = insp.get_unique_constraints(name)
    return bool(uniques) and not all("user_id" in u["column_names"] for u in uniques)


def _rebuild_for_users() -> None:
    """À lancer après _add_missing_columns() : l'ancienne table a alors toutes les colonnes (dont user_id = 1)."""
    insp = inspect(engine)
    for name in _REBUILD_FOR_USERS:
        if not _needs_rebuild(insp, name):
            continue
        old_cols = [c["name"] for c in insp.get_columns(name)]
        table = Base.metadata.tables[name]
        cols = [c for c in old_cols if c in table.c]
        common = ", ".join(f'"{c}"' for c in cols)
        # Colonnes à valeur par défaut serveur (dates) : une colonne ajoutée après coup peut être vide
        values = ", ".join(
            f'COALESCE("{c}", CURRENT_TIMESTAMP)' if table.c[c].server_default is not None else f'"{c}"' for c in cols
        )
        with engine.begin() as conn:
            conn.execute(text(f'ALTER TABLE "{name}" RENAME TO "{name}__old"'))
            for (idx,) in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=:t AND sql IS NOT NULL"), {"t": f"{name}__old"}
            ).all():
                conn.execute(text(f'DROP INDEX "{idx}"'))
            table.create(conn)
            conn.execute(text(f'INSERT INTO "{name}" ({common}) SELECT {values} FROM "{name}__old"'))
            conn.execute(text(f'DROP TABLE "{name}__old"'))
        log.info("Migration multi-comptes : table %s reconstruite", name)


# --- Sauvegarde avant une mise à jour -------------------------------------------------------------
# La version qui a migré la base en dernier est gardée dans la base elle-même (PRAGMA user_version, entier
# majeur*10000 + mineur*100 + correctif) : une base restaurée garde la sienne.


def _version_number(version: str) -> int:
    try:
        major, minor, patch = (int(x) for x in (version.split(".") + ["0", "0"])[:3])
    except ValueError:
        return 0
    return major * 10000 + minor * 100 + patch


def _schema_pending(insp) -> bool:
    """La structure de la base doit-elle changer (table ou colonne nouvelle, table à reconstruire) ?"""
    if any(not insp.has_table(t.name) for t in Base.metadata.sorted_tables):
        return True
    return next(_missing_columns(insp), None) is not None or any(_needs_rebuild(insp, n) for n in _REBUILD_FOR_USERS)


def _migration_marker():
    return config.data_dir / ".migration"


def _backup_before_update(insp) -> str | None:
    """Copie de la base avant que cette version ne la modifie (autre version, ou structure à changer). Rien pour une
    nouvelle installation, ni si une migration précédente n'a pas abouti (démarrages en boucle) : la copie faite avant
    elle est la bonne, pas une base à moitié migrée. Une copie impossible n'empêche pas le démarrage."""
    from app import __version__
    from app.services import backup

    if not insp.get_table_names():
        return None
    with engine.connect() as conn:
        stored = conn.exec_driver_sql("PRAGMA user_version").scalar() or 0
    if stored == _version_number(__version__) and not _schema_pending(insp):
        return None
    marker = _migration_marker()
    if marker.exists():
        log.warning("Migration précédente inachevée : la sauvegarde faite avant elle est gardée (%s)", marker.read_text().strip())
        return None
    try:
        name = backup.before_update(__version__)["name"]
    except (OSError, sqlite3.Error) as e:
        log.error("Sauvegarde avant la mise à jour impossible : %s", e)
        return None
    marker.write_text(name)
    log.warning("Mise à jour de la base : copie %s faite avant (retour en arrière : python -m app.cli restore --pre-update)", name)
    return name


def _update_done() -> None:
    from app import __version__

    with engine.begin() as conn:
        conn.exec_driver_sql(f"PRAGMA user_version = {_version_number(__version__)}")
    _migration_marker().unlink(missing_ok=True)


# Code d'installation (création du compte administrateur), affiché dans les journaux du conteneur
setup_code: str | None = None


def init_db() -> None:
    """Crée les tables, migre une base existante et garantit un compte administrateur."""
    from app import models  # noqa: F401  (enregistre les modèles)
    from app.models import User, UserSettings

    from app.services import backup

    global setup_code
    if backup.apply_pending_restore():  # restauration demandée (python -m app.cli restore), avant toute connexion
        engine.dispose()
        _migration_marker().unlink(missing_ok=True)
    insp = inspect(engine)
    _backup_before_update(insp)
    legacy_events = insp.has_table("watch_events") and "user_id" not in {c["name"] for c in insp.get_columns("watch_events")}
    Base.metadata.create_all(engine)
    _add_missing_columns()
    _rebuild_for_users()
    _encrypt_secrets()
    if legacy_events:
        # Historique Plex d'avant les comptes : seuls les visionnages du propriétaire (accountID 1) sont à l'admin ;
        # ceux des autres comptes Plex attendent que l'admin les autorise (user_id 0)
        with engine.begin() as conn:
            conn.execute(text("UPDATE watch_events SET user_id = 0 WHERE source = 'plex' AND plex_account_id IS NOT NULL AND plex_account_id != 1"))
    with SessionLocal() as db:
        if db.get(User, 1) is None and db.query(User).count() == 0:
            # Premier démarrage (ou base mono-utilisateur d'avant les comptes) : l'admin reprend le n°1
            db.add(User(id=1, username="admin", role="admin"))
        if db.get(UserSettings, 1) is None:
            db.add(UserSettings(id=1, onboarding="pending"))  # nouvelle installation : assistant de démarrage
        db.commit()
        for u in db.query(User).all():
            if db.get(UserSettings, u.id) is None:
                db.add(UserSettings(id=u.id, onboarding="pending"))
        db.commit()
        # Mots de passe provisoires d'avant leur durée limitée : le délai court à partir de cette mise à jour
        from app.services.auth import temp_password_deadline

        for u in db.query(User).filter(User.must_change_password.is_(True), User.temp_password_until.is_(None), User.password_hash != ""):
            u.temp_password_until = temp_password_deadline()
        db.commit()
        _update_done()
        if setup_required(db):
            setup_code = "-".join(secrets.token_hex(2).upper() for _ in range(3))
            log.warning("Installation de SynCiné : code pour créer le compte administrateur -> %s", setup_code)


def setup_required(db: Session) -> bool:
    """Aucun administrateur ne peut encore se connecter (ni mot de passe, ni compte Plex)."""
    from app.config import config
    from app.models import User

    if config.cinesync_mode == "personal":
        return False
    admins = db.query(User).filter(User.role == "admin", User.active.is_(True)).all()
    return not any(a.password_hash or a.plex_user_id for a in admins)
