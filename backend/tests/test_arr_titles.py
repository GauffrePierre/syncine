"""Sources Sonarr au titre traduit ou original (« Unknown Series ») reprises par SynCiné, avec les règles de Sonarr :
qualité du profil, taille, formats, liste noire, épisodes manquants ; après la recherche de nuit et pour une demande
fraîche."""

import asyncio
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.models import MediaRequest
from app.services import arr_night, arr_titles, arr_track
from app.services.arr_client import ArrClient
from app.services.clock import utcnow
from tests.test_accounts import client, fresh, setup_admin  # noqa: F401 (fixture)

GIB = 1024**3


def iso(hours: float) -> str:
    return (utcnow() + timedelta(hours=hours)).isoformat() + "Z"


def ep(n, has_file=False, aired=-48, monitored=True, runtime=55):
    return {"id": 500 + n, "seasonNumber": 1, "episodeNumber": n, "hasFile": has_file, "monitored": monitored,
            "airDateUtc": iso(aired), "runtime": runtime}


def rel(guid, title, series_title, size_gib, quality=3, full=True, episodes=(), rejections=("Unknown Series",), seeders=50):
    return {"guid": guid, "indexerId": 1, "title": title, "seriesTitle": series_title, "size": int(size_gib * GIB),
            "quality": {"quality": {"id": quality}}, "fullSeason": full, "seasonNumber": 1, "episodeNumbers": list(episodes),
            "rejections": list(rejections), "approved": False, "protocol": "torrent", "seeders": seeders}


FORMATS = {"VOSTFR": -10000, "MULTi": 100, "Équipe GL0P": 1000}


class Sonarr:
    """Faux Sonarr : une série de 6 épisodes de 55 min, profil 1080p (WEBDL-1080p, id 3, 35 Mo/min au plus)."""

    def __init__(self, episodes, releases, blocklist=(), queue=()):
        self.episodes, self.releases, self.blocklist, self.queue = episodes, releases, list(blocklist), list(queue)
        self.grabbed: list[dict] = []
        self.searched = 0

    async def __call__(self, method, path, params=None, json=None, timeout=None):
        if method == "POST" and path == "/release":
            self.grabbed.append(json)
            return {}
        if path == "/series/876":
            return {"id": 876, "title": "The Murder of JonBenét Ramsey", "year": 2026, "tmdbId": 270596, "qualityProfileId": 4, "runtime": 55}
        if path == "/series":
            return [{"id": 876}]
        if path == "/episode":
            return [e for e in self.episodes if not params.get("seasonNumber") or e["seasonNumber"] == params["seasonNumber"]]
        if path == "/queue":
            return {"records": [{"episodeId": i} for i in self.queue]}
        if path == "/release":
            self.searched += 1
            return self.releases
        if path == "/qualityprofile/4":
            return {"minFormatScore": 0, "items": [{"quality": {"id": 3}, "allowed": True}, {"quality": {"id": 18}, "allowed": False}],
                    "formatItems": [{"name": k, "score": v} for k, v in FORMATS.items()]}
        if path == "/qualitydefinition":
            return [{"quality": {"id": 3}, "minSize": 8, "maxSize": 35}, {"quality": {"id": 18}, "minSize": 20, "maxSize": 50}]
        if path == "/blocklist":
            return {"records": [{"sourceTitle": t} for t in self.blocklist]}
        if path == "/parse":
            title = params["title"]
            return {"customFormats": [{"name": n} for n in FORMATS if n.lower().replace("é", "e").split()[-1] in title.lower()]}
        raise AssertionError(path)


class TMDB:
    async def _get(self, path, ttl=0, **params):
        if path.endswith("/translations"):
            return {"translations": [{"iso_639_1": "fr", "data": {"name": "Le Meurtre de JonBenét Ramsey"}},
                                     {"iso_639_1": "de", "data": {"name": "Der Mord an JonBenét Ramsey"}}]}
        if path.endswith("/alternative_titles"):
            return {"results": [{"iso_3166_1": "FR", "title": "JonBenét : l'enquête"}]}
        if path.endswith("/external_ids"):
            return {"tvdb_id": 454159}
        return {"original_name": "The Murder of JonBenét Ramsey"}


def _sonarr(monkeypatch, fake) -> ArrClient:
    c = ArrClient("sonarr", "http://arr.test", "cle", [{"id": "series", "root_folder": "/data/series", "quality_profile": 4}])
    monkeypatch.setattr(c, "_req", fake)
    return c


FR = "Le.Meurtre.de.JonBenet.Ramsey.S01.MULTi.VFF.1080p.WEB.EAC3.5.1"


def test_titles_are_compared_without_accents_case_or_year():
    assert arr_titles.clean("Le Meurtre de JonBenét Ramsey") == arr_titles.clean("Le.Meurtre.de.Jonbenet.Ramsey") == "lemeurtredejonbenetramsey"
    assert arr_titles.split_year("Le Meurtre de JonBenet Ramsey 2026") == ("Le Meurtre de JonBenet Ramsey", 2026)
    assert arr_titles.split_year("1883") == ("1883", None)
    accepted = asyncio.run(arr_titles.titles(TMDB(), 270596, {"fr-FR"}))
    assert accepted == {"themurderofjonbenetramsey", "lemeurtredejonbenetramsey", "jonbenetlenquete"}  # pas l'allemand


def test_a_season_under_its_french_title_is_taken_with_sonarr_rules(monkeypatch):
    releases = [
        rel("known", "The.Murder.Of.JonBenet.Ramsey.S01.1080p-FRQC", "The Murder Of JonBenet Ramsey 2026", 16.3,
            rejections=["16.3 GB is larger than maximum allowed 11.3 GB"]),  # reconnue : Sonarr a déjà décidé
        rel("big", f"{FR}.x264-GL0P", "Le Meurtre de JonBenet Ramsey", 15.1),  # plus de 35 Mo/min × 330 min
        rel("4k", f"{FR}.2160p-Amen", "Le Meurtre de JonBenet Ramsey", 9, quality=18),  # qualité hors profil
        rel("vost", "Le.Meurtre.de.JonBenet.Ramsey.S01.VOSTFR.1080p-XX", "Le Meurtre de JonBenet Ramsey", 5),  # format éliminatoire
        rel("other", f"{FR}.H265-OLD", "Le Meurtre de JonBenet Ramsey 1996", 6),  # autre série, même titre
        rel("dead", f"{FR}.H265-NOSEED", "Le Meurtre de JonBenet Ramsey", 6, seeders=0),
        rel("av1", f"{FR}.AV1-BYOR", "Le Meurtre de JonBenet Ramsey", 5.7, seeders=94),
        rel("gl0p", f"{FR}.H265-GL0P", "Le Meurtre de JonBenet Ramsey", 7.5, seeders=291),  # +1000 : équipe préférée
    ]
    fake = Sonarr([ep(n) for n in range(1, 7)], releases)
    sent = asyncio.run(arr_titles.rescue(_sonarr(monkeypatch, fake), TMDB(), 876, 1, {"fr-FR"}))
    assert sent == [f"{FR}.H265-GL0P"]
    assert fake.grabbed == [{"guid": "gl0p", "indexerId": 1, "seriesId": 876}]


def test_missing_episodes_only_when_the_season_is_partly_there(monkeypatch):
    releases = [
        rel("pack", f"{FR}.H265-GL0P", "Le Meurtre de JonBenet Ramsey", 7),  # reprendrait l'épisode 1, déjà là
        rel("e2", "Le.Meurtre.de.JonBenet.Ramsey.S01E02.MULTi.1080p-BYOR", "Le Meurtre de JonBenet Ramsey", 1.2, full=False, episodes=[2]),
        rel("e2b", "Le.Meurtre.de.JonBenet.Ramsey.S01E02.1080p-XX", "Le Meurtre de JonBenet Ramsey", 1.2, full=False, episodes=[2], seeders=5),
        rel("e3", "Le.Meurtre.de.JonBenet.Ramsey.S01E03.MULTi.1080p-BAD", "Le Meurtre de JonBenet Ramsey", 1.2, full=False, episodes=[3]),
        rel("e4", "Le.Meurtre.de.JonBenet.Ramsey.S01E04.MULTi.1080p-Q", "Le Meurtre de JonBenet Ramsey", 1.2, full=False, episodes=[4]),
        rel("e6", "Le.Meurtre.de.JonBenet.Ramsey.S01E06.MULTi.1080p-Q", "Le Meurtre de JonBenet Ramsey", 1.2, full=False, episodes=[6]),
    ]
    episodes = [ep(1, has_file=True), ep(2), ep(3), ep(4), ep(5), ep(6, aired=+20)]  # 5 : en téléchargement ; 6 : pas encore diffusé
    fake = Sonarr(episodes, releases, blocklist=["Le.Meurtre.de.JonBenet.Ramsey.S01E03.MULTi.1080p-BAD"], queue=[505])
    asyncio.run(arr_titles.rescue(_sonarr(monkeypatch, fake), TMDB(), 876, 1, {"fr-FR"}))
    assert [g["guid"] for g in fake.grabbed] == ["e2", "e4"]


def test_no_search_when_nothing_is_missing(monkeypatch):
    fake = Sonarr([ep(1, has_file=True), ep(2, aired=+20)], [rel("x", FR, "Le Meurtre de JonBenet Ramsey", 5)])
    assert asyncio.run(arr_titles.rescue(_sonarr(monkeypatch, fake), TMDB(), 876, 1, {"fr-FR"})) == []
    assert fake.searched == 0 and not fake.grabbed


def test_the_night_takes_translated_titles_when_sonarr_found_nothing(monkeypatch):
    monkeypatch.setattr(arr_night, "_sleep", lambda _s: asyncio.sleep(0))
    calls = []

    class Night:
        async def __call__(self, method, path, params=None, json=None, timeout=None):
            if method == "POST" and path == "/command":
                return {"id": 1, "status": "queued"}
            if path == "/command/1":
                return {"status": "completed", "message": "Completed. 0 reports downloaded."}
            if path == "/queue":
                return {"records": []}
            if path == "/wanted/missing":
                return {"records": [{"id": 500 + n, "seriesId": 876, "seasonNumber": 1, "monitored": True, "airDateUtc": iso(-48),
                                     "series": {"title": "The Murder of JonBenét Ramsey", "monitored": True}} for n in (1, 2)],
                        "totalRecords": 2}
            if path == "/health":
                return []
            raise AssertionError(path)

    c = ArrClient("sonarr", "http://arr.test", "cle")
    monkeypatch.setattr(c, "_req", Night())
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 13, 1, 10))

    async def rescue(item):
        calls.append((item["series_id"], item["season"]))
        return {"translated": 1}

    res = asyncio.run(arr_night.night_pass(c, arr_night.DEFAULTS["sonarr"], "2026-12-13", rescue=rescue))
    assert calls == [(876, 1)]
    assert res["grabbed"] == 1 and res["items"] == [{"label": "The Murder of JonBenét Ramsey S01", "status": "completed", "grabbed": 1, "translated": 1}]


@pytest.fixture
def world(fresh, monkeypatch, tmp_path):  # noqa: F811
    admin = client()
    setup_admin(admin)
    monkeypatch.setattr(arr_titles, "_state_path", lambda: tmp_path / "arr_titles.json")
    arr_track.PROGRESS.clear()
    fake = Sonarr([ep(n) for n in range(1, 7)], [rel("gl0p", f"{FR}.H265-GL0P", "Le Meurtre de JonBenet Ramsey", 7.5)])
    sonarr = _sonarr(monkeypatch, fake)

    class Ctx:
        tmdb = TMDB()

    Ctx.sonarr = sonarr
    monkeypatch.setattr(arr_track, "_server_ctx", lambda db: Ctx())
    yield fake
    arr_track.PROGRESS.clear()


def _request(minutes_ago: int) -> int:
    with SessionLocal() as db:
        r = MediaRequest(user_id=1, media_type="tv", tmdb_id=270596, title="The Murder of JonBenét Ramsey", status="sent", sent_to="sonarr")
        db.add(r)
        db.commit()
        r.updated_at = utcnow() - timedelta(minutes=minutes_ago)
        db.commit()
        return r.id


def test_a_fresh_request_still_searching_gets_one_try(world):
    rid = _request(minutes_ago=5)
    arr_track.PROGRESS[rid] = {"stage": "searching"}
    assert asyncio.run(arr_titles.fresh()) == {"checked": 0}  # Sonarr cherche encore de lui-même
    with SessionLocal() as db:
        db.get(MediaRequest, rid).updated_at = utcnow() - timedelta(minutes=30)
        db.commit()
    assert asyncio.run(arr_titles.fresh()) == {"checked": 1, "sent": 1}
    assert world.grabbed == [{"guid": "gl0p", "indexerId": 1, "seriesId": 876}]
    assert asyncio.run(arr_titles.fresh()) == {"checked": 0}  # une seule fois par demande


def test_a_request_already_downloading_is_left_alone(world):
    rid = _request(minutes_ago=30)
    arr_track.PROGRESS[rid] = {"stage": "downloading", "percent": 10}
    assert asyncio.run(arr_titles.fresh()) == {"checked": 0} and world.searched == 0
