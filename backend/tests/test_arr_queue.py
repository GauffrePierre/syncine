"""Téléchargements Radarr / Sonarr bloqués : une alerte par téléchargement, après 24 h, aux administrateurs seulement."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Notification, UserSettings
from app.services import arr_queue
from app.services.arr_client import ArrClient
from app.services.clock import utcnow
from tests.test_accounts import add_member, client, fresh, setup_admin  # noqa: F401 (fixture)

OLD = (utcnow() - timedelta(days=2)).isoformat() + "Z"
RECENT = (utcnow() - timedelta(hours=2)).isoformat() + "Z"


def _row(download_id, title, added=OLD, state="importPending", status="completed", messages=("Invalid season or episode",), **media):
    return {"downloadId": download_id, "title": title, "status": status, "trackedDownloadState": state, "added": added,
            "statusMessages": [{"title": f"{title}.mkv", "messages": list(messages)}], **media}


@pytest.fixture
def arr(fresh, monkeypatch):  # noqa: F811
    """Administrateur avec Radarr et Sonarr configurés ; files d'attente à remplir, appels enregistrés."""
    setup_admin(client())
    with SessionLocal() as db:
        s = db.get(UserSettings, 1)
        s.radarr_url, s.radarr_api_key = "http://radarr.test:7878", "cle-radarr"
        s.sonarr_url, s.sonarr_api_key = "http://sonarr.test:8989", "cle-sonarr"
        db.commit()
    arr_queue._state_path().unlink(missing_ok=True)
    queues = {"radarr": [], "sonarr": []}
    calls = []

    async def fake_req(self, method, path, params=None, json=None):
        calls.append((self.kind, method, path, params))
        return {"records": queues[self.kind]}

    monkeypatch.setattr(ArrClient, "_req", fake_req)
    yield queues, calls
    arr_queue._state_path().unlink(missing_ok=True)


def _alerts() -> list[Notification]:
    with SessionLocal() as db:
        return list(db.execute(select(Notification).where(Notification.kind == "download").execution_options(all_users=True)).scalars())


def test_season_pack_stuck_for_two_days_gives_one_alert(arr):
    queues, calls = arr
    series = {"series": {"title": "Loups garous", "tmdbId": 270963}}
    queues["sonarr"] = [_row("ABC", "Loups-Garous.2024.Multi.WEB.1080p", **series) for _ in range(8)]  # une ligne par épisode
    assert asyncio.run(arr_queue.check_blocked()) == {"blocked": 1, "created": 1}
    [n] = _alerts()
    assert (n.user_id, n.service, n.media_type, n.tmdb_id, n.title) == (1, "sonarr", "tv", 270963, "Loups garous")
    assert n.message == "« Loups garous » est téléchargé mais Sonarr ne l'importe pas : Invalid season or episode"
    assert ("sonarr", "GET", "/queue", {"page": 1, "pageSize": 1000, "includeSeries": "true"}) in calls
    # Toujours bloqué l'heure suivante : pas de seconde alerte, même si la première a été supprimée
    with SessionLocal() as db:
        db.delete(db.get(Notification, n.id))
        db.commit()
    assert asyncio.run(arr_queue.check_blocked()) == {"blocked": 1, "created": 0}
    assert _alerts() == []


def test_recent_downloads_and_normal_states_are_not_alerts(arr):
    queues, _ = arr
    queues["radarr"] = [
        _row("R1", "Film.Recent", added=RECENT, movie={"title": "Récent", "tmdbId": 1}),
        _row("R2", "Film.En.Cours", status="downloading", state="downloading", movie={"title": "En cours", "tmdbId": 2}),
        _row("R3", "Film.Importe", state="imported", movie={"title": "Importé", "tmdbId": 3}),
    ]
    assert asyncio.run(arr_queue.check_blocked()) == {"blocked": 1, "created": 0}
    assert _alerts() == []


def test_without_grab_date_the_first_sighting_counts(arr, monkeypatch):
    queues, _ = arr
    queues["radarr"] = [_row("R1", "Steps.2026", added=None, state="importBlocked", messages=("Manual Import required.",),
                             movie={"title": "Steps", "tmdbId": 42, "images": [{"coverType": "poster", "remoteUrl": "https://image.tmdb.org/t/p/original/x.jpg"}]})]
    assert asyncio.run(arr_queue.check_blocked())["created"] == 0
    later = utcnow() + timedelta(hours=25)
    monkeypatch.setattr(arr_queue, "utcnow", lambda: later)
    assert asyncio.run(arr_queue.check_blocked())["created"] == 1
    [n] = _alerts()
    assert (n.service, n.media_type, n.tmdb_id, n.poster) == ("radarr", "movie", 42, "https://image.tmdb.org/t/p/original/x.jpg")


def test_only_admins_who_keep_service_alerts_are_told(arr):
    queues, _ = arr
    admin = client()
    admin.post("/api/auth/login", json={"username": "Morgan", "password": "motdepasse-admin"})
    add_member(admin)
    queues["radarr"] = [_row("R1", "Film.Bloque", movie={"title": "Bloqué", "tmdbId": 7})]
    asyncio.run(arr_queue.check_blocked())
    assert [n.user_id for n in _alerts()] == [1]  # jamais le membre

    arr_queue._state_path().unlink()
    with SessionLocal() as db:
        db.get(UserSettings, 1).notify_services = False
        db.commit()
    assert asyncio.run(arr_queue.check_blocked())["created"] == 0


def test_unreadable_queue_keeps_what_was_known(arr, monkeypatch):
    from app.services.errors import ServiceError

    queues, _ = arr
    queues["sonarr"] = [_row("S1", "Serie.S01", added=None, series={"title": "Série", "tmdbId": 5})]
    asyncio.run(arr_queue.check_blocked())
    known = arr_queue._load()
    assert list(known) == ["sonarr:S1"]

    async def down(self, *a, **k):
        raise ServiceError(self.kind, "Sonarr injoignable")

    monkeypatch.setattr(ArrClient, "_req", down)
    assert asyncio.run(arr_queue.check_blocked()) == {"blocked": 0, "created": 0}
    assert arr_queue._load() == known  # la date de première apparition n'est pas perdue


def test_nothing_configured_does_nothing(fresh):  # noqa: F811
    setup_admin(client())
    assert asyncio.run(arr_queue.check_blocked()) == {"blocked": 0, "created": 0}
