"""Suivi en direct des demandes Radarr / Sonarr : étapes, pourcentage, analyse Plex après l'import, passage à
« disponible » avec notification, séries suivies jusqu'au dernier épisode, rien de Radarr / Sonarr chez les membres."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import MediaRequest, Notification
from app.services import arr_track
from app.services.clock import utcnow
from tests.test_accounts import client, fresh, member, setup_admin  # noqa: F401 (fixture)


def iso(hours: float) -> str:
    return (utcnow().replace(microsecond=0) + timedelta(hours=hours)).isoformat() + "Z"


class FakeArr:
    def __init__(self, kind, items, queue=()):
        self.kind, self.ready, self.items, self.queue = kind, True, items, list(queue)

    async def _req(self, method, path, params=None, json=None, timeout=None):
        if path == "/queue":
            return {"records": self.queue}
        if path == "/movie":
            return [m for m in self.items if m["tmdbId"] == params["tmdbId"]]
        if path == "/series":
            return [s for s in self.items if s["tvdbId"] == params["tvdbId"]]
        raise AssertionError(path)


class FakePlex:
    label = "Plex"

    def __init__(self):
        self.index_keys: dict = {}
        self.scans: list = []
        self.reloads = 0

    async def index(self):
        return dict(self.index_keys)

    async def refresh_library(self):
        self.reloads += 1

    async def scan(self, media_type, path=None, root=None):
        self.scans.append((media_type, path, root))
        return 1


class FakeTMDB:
    async def _get(self, path, ttl=0):
        return {"tvdb_id": 8000 + int(path.split("/")[2])}


class Ctx:
    def __init__(self, db, radarr, sonarr, plex):
        self.db, self.radarr, self.sonarr, self.plex, self.media, self.tmdb = db, radarr, sonarr, plex, plex, FakeTMDB()


@pytest.fixture
def env(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    alice = member(admin)
    arr_track.PROGRESS.clear()
    arr_track._complete.clear()
    arr_track._scans.clear()
    arr_track._checked.clear()
    monkeypatch.setattr(arr_track, "_last_reload", float("-inf"))
    monkeypatch.setattr(arr_track, "SLOW_EVERY", 0)  # chaque passe relit tout (voir le test du rythme)
    world = {"radarr": FakeArr("radarr", []), "sonarr": FakeArr("sonarr", []), "plex": FakePlex()}
    monkeypatch.setattr(arr_track, "_server_ctx", lambda db: Ctx(db, world["radarr"], world["sonarr"], world["plex"]))
    return admin, alice, world


def _request(user_id: int, media_type: str, tmdb_id: int, title: str, sent_to: str, status="sent") -> int:
    with SessionLocal() as db:
        r = MediaRequest(user_id=user_id, media_type=media_type, tmdb_id=tmdb_id, title=title, status=status, sent_to=sent_to)
        db.add(r)
        db.commit()
        return r.id


def movie(tmdb_id, mid, **kw):
    return {"id": mid, "tmdbId": tmdb_id, "title": "Film", "hasFile": False, "isAvailable": True, "path": f"/movies/Film {mid}",
            "rootFolderPath": "/movies", "minimumAvailability": "released", **kw}


def test_nothing_to_do_without_requests(env):
    assert asyncio.run(arr_track.track()) == {"tracked": 0}


def test_a_movie_goes_from_search_to_download_to_available(env):
    admin, alice, world = env
    rid = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [movie(603, 11, isAvailable=False, digitalRelease="2027-01-15T00:00:00Z")]
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "not_released", "date": "2027-01-15"}

    world["radarr"].items = [movie(603, 11)]
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "searching"}

    world["radarr"].queue = [{"movieId": 11, "downloadId": "a", "size": 4000, "sizeleft": 1000, "estimatedCompletionTime": iso(0.5),
                              "trackedDownloadState": "downloading", "indexer": "secret"}]
    asyncio.run(arr_track.track())
    p = arr_track.PROGRESS[rid]
    assert (p["stage"], p["percent"]) == ("downloading", 75) and p["eta"].endswith("Z")
    # Le membre voit l'étape et le pourcentage, rien d'autre de Radarr
    mine = alice.get("/api/requests").json()["results"][0]
    assert mine["progress"] == p and "indexer" not in str(mine)
    assert alice.get("/api/requests/progress").json() == {"movie:603": p}

    # Importé : Plex est prié d'analyser le dossier, la demande attend la bibliothèque
    world["radarr"].queue, world["radarr"].items = [], [movie(603, 11, hasFile=True)]
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "arriving", "server": "Plex"}
    assert world["plex"].scans == [("movie", "/movies/Film 11", "/movies")]
    asyncio.run(arr_track.track())
    assert len(world["plex"].scans) == 1  # pas une analyse par minute

    # Plex le voit : disponible, et le membre est prévenu
    world["plex"].index_keys = {("movie", 603): {}}
    out = asyncio.run(arr_track.track())
    assert out["available"] == 1 and world["plex"].reloads >= 1
    with SessionLocal() as db:
        assert db.get(MediaRequest, rid, execution_options={"all_users": True}).status == "available"
        [n] = db.execute(select(Notification).where(Notification.kind == "request").execution_options(all_users=True)).scalars()
        assert (n.user_id, n.message) == (2, "Ta demande « Matrix » est disponible sur Plex")
    asyncio.run(arr_track.track())  # film disponible : plus suivi
    assert rid not in arr_track.PROGRESS


def test_a_series_is_available_from_its_first_episode_and_followed_until_complete(env):
    admin, alice, world = env
    rid = _request(1, "tv", 100, "Série", "sonarr")
    series = {"id": 5, "tvdbId": 8100, "path": "/tv/Série", "rootFolderPath": "/tv", "statistics": {"episodeFileCount": 0, "episodeCount": 10}}
    world["sonarr"].items = [series]
    # Pack de saison : une ligne par épisode, même téléchargement
    world["sonarr"].queue = [{"seriesId": 5, "downloadId": "p", "size": 1000, "sizeleft": 600, "trackedDownloadState": "downloading"}] * 10
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "downloading", "percent": 40, "eta": None, "episodes": [0, 10]}

    series["statistics"]["episodeFileCount"] = 8
    world["sonarr"].queue = [{"seriesId": 5, "downloadId": "q", "size": 100, "sizeleft": 50, "trackedDownloadState": "downloading"}]
    world["plex"].index_keys = {("tv", 100): {}}
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "available", "percent": 50, "eta": None, "episodes": [8, 10]}

    series["statistics"]["episodeFileCount"] = 10
    world["sonarr"].queue = []
    asyncio.run(arr_track.track())
    assert rid not in arr_track.PROGRESS and rid in arr_track._complete  # complète : plus suivie


def test_a_service_down_keeps_the_last_step(env):
    admin, alice, world = env
    rid = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [movie(603, 11)]
    asyncio.run(arr_track.track())

    async def down(*a, **kw):
        from app.services.errors import ServiceError

        raise ServiceError("radarr", "Radarr injoignable")

    world["radarr"]._req = down
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "searching"}


def test_members_only_see_their_own_progress(env):
    admin, alice, world = env
    _request(1, "movie", 700, "Film de l'admin", "radarr")
    world["radarr"].items = [movie(700, 12)]
    world["radarr"].queue = [{"movieId": 12, "downloadId": "z", "size": 10, "sizeleft": 5, "trackedDownloadState": "downloading"}]
    asyncio.run(arr_track.track())
    assert alice.get("/api/requests/progress").json() == {}
    assert admin.get("/api/requests/progress").json() == {"movie:700": {"stage": "downloading", "percent": 50, "eta": None}}


def test_plex_path_is_found_from_the_root_folder_name():
    from app.services.plex_client import _plex_path

    assert _plex_path(["/data/movies"], "/movies/Dune (2021)", "/movies") == "/data/movies/Dune (2021)"
    assert _plex_path(["/movies"], "/movies/Dune (2021)", "/movies") == "/movies/Dune (2021)"
    assert _plex_path(["/data/films"], "/movies/Dune (2021)", "/movies") is None  # rien de sûr : toute la section


def test_old_requests_already_in_the_library_become_available_without_notifications(env):
    admin, alice, world = env
    rid = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [movie(603, 11, hasFile=True)]
    world["plex"].index_keys = {("movie", 603): {}}
    asyncio.run(arr_track.track())  # premier passage (ou après un redémarrage)
    with SessionLocal() as db:
        assert db.get(MediaRequest, rid, execution_options={"all_users": True}).status == "available"
        assert db.execute(select(Notification).where(Notification.kind == "request").execution_options(all_users=True)).first() is None


def test_waiting_titles_are_read_every_ten_minutes_but_a_download_is_seen_at_once(env, monkeypatch):
    admin, alice, world = env
    monkeypatch.setattr(arr_track, "SLOW_EVERY", 600)
    rid = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [movie(603, 11)]
    calls = []
    real = world["radarr"]._req

    async def counted(method, path, params=None, json=None, timeout=None):
        calls.append(path)
        return await real(method, path, params, json, timeout)

    world["radarr"]._req = counted
    asyncio.run(arr_track.track())
    asyncio.run(arr_track.track())
    assert calls.count("/movie") == 1 and calls.count("/queue") == 2 and arr_track.PROGRESS[rid] == {"stage": "searching"}
    world["radarr"].queue = [{"movieId": 11, "downloadId": "a", "size": 10, "sizeleft": 9, "trackedDownloadState": "downloading"}]
    asyncio.run(arr_track.track())
    assert calls.count("/movie") == 2 and arr_track.PROGRESS[rid]["stage"] == "downloading"


def test_an_unexpected_answer_for_one_request_does_not_stop_the_others(env):
    admin, alice, world = env
    bad = _request(2, "movie", 1, "Réponse bizarre", "radarr")
    good = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [{"tmdbId": 1}, movie(603, 11)]  # le premier n'a même pas d'id
    asyncio.run(arr_track.track())
    assert bad not in arr_track.PROGRESS and arr_track.PROGRESS[good] == {"stage": "searching"}


# --- Pas de version qui convient, téléchargement bloqué ---------------------------------------


def _sent_ago(rid: int, hours: float) -> None:
    with SessionLocal() as db:
        db.get(MediaRequest, rid).updated_at = utcnow() - timedelta(hours=hours)
        db.commit()


def test_a_released_title_without_a_good_version_is_told_apart_from_a_fresh_search(env, tmp_path, monkeypatch):
    from app.services import arr_why

    monkeypatch.setattr(arr_why, "_path", lambda: tmp_path / "arr_why.json")
    admin, alice, world = env
    rid = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [movie(603, 11, digitalRelease=iso(-240), lastSearchTime=iso(-20))]
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "searching"}  # envoyée il y a moins d'une heure
    _sent_ago(rid, 3)
    arr_why.record("radarr", 11, [
        {"title": "Matrix.1999.VOSTFR.1080p", "rejections": ["Custom Formats VOSTFR have score -10000 below Movie's profile minimum 0"]},
        {"title": "Matrix.1999.MULTi.1080p", "rejections": ["12.0 GB is larger than maximum allowed 6.0 GB"]},
        {"title": "Matrix.1999.MULTi.2160p", "rejections": ["WEBRip-2160p is not wanted in profile"]},
    ])
    asyncio.run(arr_track.track())
    p = arr_track.PROGRESS[rid]
    assert p["stage"] == "no_match" and p["since"].startswith(iso(-240)[:10]) and p["last_search"].startswith(iso(-20)[:10])
    assert p["night"] is False  # recherche de nuit désactivée : pas de nouvelle recherche automatique
    assert p["why"]["total"] == 3 and p["why"]["counts"] == {"language": 1, "too_big": 1, "quality": 1}
    assert arr_track.NO_MATCH["radarr"] == {11}
    # Le membre voit l'étape et les dates, pas les raisons de Radarr
    mine = alice.get("/api/requests").json()["results"][0]["progress"]
    assert mine["stage"] == "no_match" and "why" not in mine
    assert admin.get("/api/requests?scope=all").json()["results"][0]["progress"]["why"]["total"] == 3


def test_a_stalled_download_is_flagged_for_a_look(env):
    admin, alice, world = env
    rid = _request(2, "movie", 603, "Matrix", "radarr")
    world["radarr"].items = [movie(603, 11)]
    world["radarr"].queue = [{"movieId": 11, "size": 100, "sizeleft": 60, "trackedDownloadStatus": "warning", "trackedDownloadState": "downloading",
                              "statusMessages": [{"title": "x", "messages": ["The download is stalled with no connections"]}]}]
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid] == {"stage": "stuck", "message": "The download is stalled with no connections"}
    assert "message" not in alice.get("/api/requests").json()["results"][0]["progress"]
    world["radarr"].queue = [{"movieId": 11, "size": 100, "sizeleft": 60, "trackedDownloadStatus": "warning", "trackedDownloadState": "downloading"}]
    asyncio.run(arr_track.track())
    assert arr_track.PROGRESS[rid]["stage"] == "downloading"  # avertissement sans message (début du téléchargement)
