"""Qualité des fichiers (Plex) sur la fiche, et changement de qualité d'un titre dans Radarr / Sonarr."""

import asyncio

from app.services import media_quality
from app.services.arr_client import ArrClient
from tests.test_accounts import add_member, client, fresh, link_plex, login, setup_admin  # noqa: F401 (fixture)
from tests.test_arr import FakeArr, _configure


# --- Lecture de la qualité (Plex) ------------------------------------------------------------


def _media(res, codec, streams, size=4e9):
    return {"videoResolution": res, "videoCodec": codec, "container": "mkv", "bitrate": 25000, "Part": [{"size": size, "Stream": streams}]}


def test_movie_versions_best_first_with_hdr_and_audio():
    uhd = _media("4k", "hevc", [
        {"streamType": 1, "codec": "hevc", "DOVIPresent": True},
        {"streamType": 2, "codec": "eac3", "channels": 6, "default": True, "language": "English", "extendedDisplayTitle": "English (EAC3 5.1 Atmos)"},
        {"streamType": 2, "codec": "dca", "profile": "ma", "channels": 8, "audioChannelLayout": "7.1(side)", "selected": True, "language": "Français"},
        {"streamType": 3, "language": "Français"}, {"streamType": 3, "language": "English"},
    ])
    hd = _media("1080", "h264", [{"streamType": 1, "codec": "h264", "colorTrc": "bt709"}, {"streamType": 2, "codec": "ac3", "channels": 2}], 2e9)
    q = media_quality.movie({"Media": [hd, uhd]})
    best, other = q["versions"]
    assert (best["resolution"], best["hdr"], best["video_codec"], best["container"], best["size_gb"], best["bitrate_mbps"]) == ("4K", "Dolby Vision", "HEVC", "MKV", 4.0, 25.0)
    assert best["audio"][0] == {"codec": "DTS-HD MA", "channels": "7.1", "atmos": False, "language": "Français"}  # piste choisie d'abord
    assert best["audio"][1]["atmos"] and best["subtitles"] == ["English", "Français"]
    assert (other["resolution"], other["hdr"], other["video_codec"], other["audio"][0]["channels"]) == ("1080p", None, "H.264", "2.0")


def test_series_grouped_by_quality_with_seasons_and_details():
    ep = lambda rk, season, res: {"ratingKey": rk, "parentIndex": season, "Media": [{"videoResolution": res, "videoCodec": "hevc", "audioCodec": "eac3",
                                                                                     "audioChannels": 6, "Part": [{"size": 2e9}]}]}
    leaves = [ep("1", 1, "1080"), ep("2", 1, "1080"), ep("3", 2, "4k"), ep("4", 2, "4k"), ep("5", 2, "4k")]
    assert media_quality.samples(leaves) == ["3", "1"]  # le groupe le plus fréquent d'abord
    details = {"3": {"Media": [_media("4k", "hevc", [{"streamType": 1, "colorTrc": "smpte2084"}, {"streamType": 2, "codec": "truehd", "channels": 8, "language": "English"}])]}}
    q = media_quality.series(leaves, details)
    uhd, hd = q["versions"]
    assert q["episodes"] == 5
    assert (uhd["resolution"], uhd["hdr"], uhd["episodes"], uhd["seasons"], uhd["size_gb"], uhd["audio"][0]["codec"]) == ("4K", "HDR10", 3, [2], 6.0, "TrueHD")
    assert (hd["resolution"], hd["episodes"], hd["seasons"], hd["audio"][0]["codec"], hd["audio"][0]["channels"]) == ("1080p", 2, [1], "Dolby Digital+", "5.1")


def test_member_without_plex_gets_no_quality(fresh):  # noqa: F811
    admin = client()
    setup_admin(admin)
    add_member(admin)
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    assert alice.get("/api/plex/quality/movie/603").json() == {"available": False}


# --- Changer la qualité (Radarr / Sonarr) ----------------------------------------------------


def _client(monkeypatch, kind, responses):
    c = ArrClient(kind, "http://arr.test", "cle")
    fake = FakeArr(responses)
    monkeypatch.setattr(c, "_req", fake)
    return c, fake


MOVIE = {"id": 9, "hasFile": True, "monitored": False, "qualityProfileId": 4, "movieFile": {"id": 77, "size": 2.3e9, "quality": {"quality": {"name": "WEBDL-1080p"}}}}


def test_movie_state_and_quality_change_replacing_the_file(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE]})
    assert asyncio.run(c.movie_state(603)) == {"present": True, "quality_profile": 4, "root_folder": None, "files": [{"quality": "WEBDL-1080p", "size_gb": 2.3}]}
    assert asyncio.run(c.change_movie_quality(603, 5, replace=True)) == {"deleted": 1, "moved": False, "searching": True}
    assert fake.sent("PUT", "/movie/9")[0]["qualityProfileId"] == 5
    assert [m for m, p, *_ in fake.calls if p == "/moviefile/77"] == ["DELETE"]
    assert fake.sent("POST", "/command") == [{"name": "MoviesSearch", "movieIds": [9]}]


def test_movie_quality_change_without_replacing_keeps_the_file(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE]})
    assert asyncio.run(c.change_movie_quality(603, 5, replace=False))["deleted"] == 0
    assert not [1 for m, *_ in fake.calls if m == "DELETE"]


def test_series_quality_change_only_touches_the_chosen_seasons(monkeypatch):
    series = {"id": 5, "qualityProfileId": 1, "seasons": [{"seasonNumber": 0}, {"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": False,
                                                                                                                       "statistics": {"episodeFileCount": 3, "totalEpisodeCount": 8}}]}
    files = [{"id": 11, "seasonNumber": 1}, {"id": 21, "seasonNumber": 2}, {"id": 22, "seasonNumber": 2}, {"id": 1, "seasonNumber": 0}]
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [series], ("GET", "/episodefile"): files})
    state = asyncio.run(c.series_state(1))
    assert state["seasons"] == [{"number": 1, "files": 0, "episodes": 0, "monitored": True}, {"number": 2, "files": 3, "episodes": 8, "monitored": False}]
    assert asyncio.run(c.change_series_quality(1, 6, replace=True, seasons=[2]))["deleted"] == 2
    body = fake.sent("PUT", "/series/5")[0]
    assert body["qualityProfileId"] == 6 and [s.get("monitored") for s in body["seasons"]] == [None, True, True]
    assert fake.sent("DELETE", "/episodefile/bulk") == [{"episodeFileIds": [21, 22]}]
    assert fake.sent("POST", "/command") == [{"name": "SeasonSearch", "seriesId": 5, "seasonNumber": 2}]


def test_whole_series_replaced_uses_one_series_search(monkeypatch):
    series = {"id": 5, "seasons": [{"seasonNumber": 1}, {"seasonNumber": 2}]}
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [series], ("GET", "/episodefile"): [{"id": 11, "seasonNumber": 1}, {"id": 1, "seasonNumber": 0}]})
    assert asyncio.run(c.change_series_quality(1, 6, replace=True))["deleted"] == 1  # pas les épisodes spéciaux
    assert fake.sent("POST", "/command") == [{"name": "SeriesSearch", "seriesId": 5}]


def test_quality_change_is_for_the_main_admin_only(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    _configure()
    changed = []

    async def change(self, tmdb_id, quality_profile, replace, root_folder=None, search=True):
        changed.append((tmdb_id, quality_profile, replace))
        return {"deleted": 1 if replace else 0}

    async def state(self, tmdb_id):
        return {"present": True, "quality_profile": 4, "files": []}

    async def options(self):
        return {"root_folders": [], "quality_profiles": [{"id": 4, "name": "1080p"}, {"id": 5, "name": "4k"}]}

    monkeypatch.setattr(ArrClient, "change_movie_quality", change)
    monkeypatch.setattr(ArrClient, "movie_state", state)
    monkeypatch.setattr(ArrClient, "options", options)
    got = admin.get("/api/arr/title/movie/603").json()
    assert got["service"] == "radarr" and got["current"] == {"id": 4, "name": "1080p"} and len(got["quality_profiles"]) == 2
    assert admin.post("/api/arr/title/movie/603/quality", json={"quality_profile": 5, "replace": True}).json() == {"deleted": 1}
    assert changed == [(603, 5, True)]
    member = add_member(admin)
    link_plex(member["id"])
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    assert alice.get("/api/arr/title/movie/603").status_code == 403
    assert alice.post("/api/arr/title/movie/603/quality", json={"quality_profile": 5}).status_code == 403
    assert changed == [(603, 5, True)]
