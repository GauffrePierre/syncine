"""Sauvegarde avant une mise à jour qui modifie la base, et retour en arrière par la commande de secours."""

import gzip
import sqlite3

import pytest

from app import __version__, cli, database
from app.database import SessionLocal, engine, init_db
from app.models import User
from app.services import backup
from tests.test_accounts import client, fresh, setup_admin  # noqa: F401 (fixture)
from tests.test_backup import clean  # noqa: F401 (fixture)

CURRENT = database._version_number(__version__)


def _set_version(n: int) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql(f"PRAGMA user_version = {n}")


def _version() -> int:
    with engine.connect() as conn:
        return conn.exec_driver_sql("PRAGMA user_version").scalar()


def _kinds() -> list[str]:
    return sorted(b["kind"] for b in backup.list_backups())


def _username() -> str:
    with SessionLocal() as db:
        return db.get(User, 1).username


def test_version_numbers():
    assert database._version_number("1.7.0") == 10700 and database._version_number("2.10.3") == 21003
    assert database._version_number("1.8") == 10800 and database._version_number("dev") == 0


def test_nothing_to_save_on_a_new_install_or_a_plain_restart(fresh, clean):  # noqa: F811
    assert backup.list_backups() == [] and _version() == CURRENT  # nouvelle installation : version notée
    init_db()  # redémarrage sans changement
    assert backup.list_backups() == []


def test_a_new_version_saves_the_database_first_and_only_once(fresh, clean, tmp_path):  # noqa: F811
    setup_admin(client())
    _set_version(10600)  # base laissée par la 1.6.0
    init_db()
    [b] = backup.list_backups()
    assert (b["kind"], b["version"]) == ("pre-update", __version__) and b["name"].startswith(f"syncine-pre-update-{__version__}-")
    copy = tmp_path / "copie.db"
    copy.write_bytes(gzip.decompress((backup.backup_dir() / b["name"]).read_bytes()))
    con = sqlite3.connect(copy)
    assert con.execute("PRAGMA user_version").fetchone()[0] == 10600  # la base telle qu'avant la mise à jour
    assert con.execute("SELECT username FROM users WHERE id = 1").fetchone()[0] == "morgan"
    con.close()
    assert _version() == CURRENT and not database._migration_marker().exists()
    init_db()
    assert len(backup.list_backups()) == 1


def test_a_schema_change_saves_the_database_first_even_with_the_same_version(fresh, clean):  # noqa: F811
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE swipe_history")  # table apparue dans une version plus récente
    init_db()
    assert _kinds() == ["pre-update"]


def test_a_failed_migration_keeps_the_copy_made_before_it(fresh, clean, monkeypatch):  # noqa: F811
    _set_version(10600)

    def broken():
        raise RuntimeError("migration en échec")

    monkeypatch.setattr(database, "_encrypt_secrets", broken)
    for _ in range(3):  # le conteneur redémarre en boucle
        with pytest.raises(RuntimeError):
            init_db()
    assert _kinds() == ["pre-update"] and database._migration_marker().exists()
    monkeypatch.undo()  # version corrigée
    init_db()
    assert _kinds() == ["pre-update"] and not database._migration_marker().exists() and _version() == CURRENT


def test_copies_before_an_update_are_kept_apart_from_the_daily_rotation(fresh, clean):  # noqa: F811
    for patch in range(5):
        backup.before_update(f"1.7.{patch}")
    for _ in range(3):
        backup.create()
    assert backup.rotate(1) == 2
    assert _kinds() == ["pre-update"] * backup.KEEP_SPECIAL + ["regular"]
    name = backup.latest_pre_update()
    assert backup.path_of(name) is not None  # téléchargeable depuis l'espace administrateur
    assert backup.path_of("syncine-pre-update-1.7.0-../x.db.gz") is None


def test_restore_the_database_from_before_the_update(fresh, clean, capsys):  # noqa: F811
    setup_admin(client())
    _set_version(10600)
    init_db()
    with SessionLocal() as db:
        db.get(User, 1).username = "renomme"
        db.commit()
    assert cli.main(["restore", "--pre-update"]) == 0
    assert "prévue au prochain démarrage" in capsys.readouterr().out
    assert _username() == "renomme"  # rien ne change tant que SynCiné tourne
    engine.dispose()  # redémarrage : aucune connexion ouverte
    init_db()
    assert _username() == "morgan" and backup.pending_restore() is None
    from app.config import config

    assert not list(config.data_dir.glob(".restore.db*"))  # aucun fichier temporaire laissé dans les données
    # La base d'avant la restauration est gardée ; la base restaurée (1.6.0) est de nouveau sauvegardée puis migrée
    assert _kinds() == ["pre-restore", "pre-update", "pre-update"] and _version() == CURRENT


def test_an_unreadable_backup_leaves_the_database_alone(fresh, clean):  # noqa: F811
    setup_admin(client())
    backup.backup_dir().mkdir(parents=True, exist_ok=True)
    (backup.backup_dir() / "syncine-20260101-000000.db.gz").write_bytes(gzip.compress(b"pas une base"))
    (backup.backup_dir() / "syncine-20260102-000000.db.gz").write_bytes(b"pas du gzip")
    for name in ("syncine-20260101-000000.db.gz", "syncine-20260102-000000.db.gz"):
        assert cli.main(["restore", name]) == 0
        engine.dispose()
        init_db()
        assert _username() == "morgan" and backup.pending_restore() is None
    assert "pre-restore" not in _kinds()


def test_command_line_errors_and_list(fresh, clean, capsys):  # noqa: F811
    assert cli.main(["restore", "--pre-update"]) == 1  # aucune copie d'avant une mise à jour
    assert cli.main(["restore", "../cinesync.db"]) == 1
    assert backup.pending_restore() is None
    backup.create()
    assert cli.main(["backups"]) == 0
    assert "syncine-" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["restore"])  # un nom ou --pre-update


def test_a_development_version_still_gives_a_listed_copy(fresh, clean):  # noqa: F811
    info = backup.before_update("1.8.0-dev")
    assert info["kind"] == "pre-update" and info["version"] == "1.8.0" and backup.latest_pre_update() == info["name"]
