"""Radarr / Sonarr, pour un titre : changer de dossier (catégorie), recherche interactive des sources et téléchargement
de celle choisie. Réservé à l'administrateur principal."""

import asyncio

from app.database import SessionLocal
from app.models import MediaRequest
from app.services import tmdb_client
from app.services.arr_client import SEARCH_TIMEOUT, ArrClient
from app.services.errors import ServiceError
from tests.test_accounts import add_member, client, fresh, link_plex, login, setup_admin  # noqa: F401 (fixture)
from tests.test_arr import DOCS, FILMS, FakeArr, _configure


class TimedFake(FakeArr):
    """Retient aussi les paramètres d'URL et le délai d'attente de chaque appel."""

    def __init__(self, responses: dict, errors: dict | None = None):
        super().__init__(responses)
        self.errors = errors or {}
        self.timeouts: dict[str, float | None] = {}

    async def __call__(self, method, path, params=None, json=None, timeout=None):
        self.timeouts[path] = timeout
        if (method, path) in self.errors:
            self.calls.append((method, path, params, json))
            raise self.errors[(method, path)]
        return await super().__call__(method, path, params, json)


def _client(monkeypatch, kind, responses, errors=None):
    c = ArrClient(kind, "http://arr.test", "cle")
    fake = TimedFake(responses, errors)
    monkeypatch.setattr(c, "_req", fake)
    return c, fake


MOVIE = {"id": 9, "hasFile": True, "qualityProfileId": 4, "path": "/data/films/Matrix (1999)", "rootFolderPath": "/data/films",
         "movieFile": {"id": 77, "size": 2e9, "quality": {"quality": {"name": "Bluray-1080p"}}}}


# --- Dossier ---------------------------------------------------------------------------------


def test_movie_moved_to_another_folder_keeps_its_file_without_a_search(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE]})
    assert asyncio.run(c.movie_state(603))["root_folder"] == "/data/films"
    res = asyncio.run(c.change_movie_quality(603, 4, replace=False, root_folder="/data/docs/"))
    assert res == {"deleted": 0, "moved": True, "searching": False}
    [put] = [c for c in fake.calls if c[0] == "PUT"]
    assert put[1] == "/movie/9" and put[2] == {"moveFiles": "true"}
    assert put[3]["path"] == "/data/docs/Matrix (1999)" and put[3]["rootFolderPath"] == "/data/docs/"
    assert not fake.sent("POST", "/command")


def test_same_folder_is_not_a_move(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE]})
    assert asyncio.run(c.change_movie_quality(603, 5, replace=False, root_folder="/data/films/"))["moved"] is False
    [put] = [c for c in fake.calls if c[0] == "PUT"]
    assert put[2] is None and put[3]["path"] == MOVIE["path"]
    assert fake.sent("POST", "/command") == [{"name": "MoviesSearch", "movieIds": [9]}]  # qualité changée : recherche


def test_replaced_and_moved_deletes_the_file_before_moving(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE]})
    assert asyncio.run(c.change_movie_quality(603, 5, replace=True, root_folder="/data/4k"))["deleted"] == 1
    # Supprimé d'abord : Radarr le cherche encore à son ancien chemin
    assert [(m, p) for m, p, *_ in fake.calls if m in ("DELETE", "PUT")] == [("DELETE", "/moviefile/77"), ("PUT", "/movie/9")]


def test_series_moved_to_the_anime_folder_changes_its_type(monkeypatch):
    series = {"id": 5, "qualityProfileId": 6, "path": "/tv/Frieren", "seasons": [{"seasonNumber": 1, "monitored": True}]}
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [series]})
    assert asyncio.run(c.series_state(1))["root_folder"] == "/tv"  # déduit du chemin
    res = asyncio.run(c.change_series_quality(1, 6, replace=False, root_folder="/anime", series_type="anime"))
    assert res == {"deleted": 0, "moved": True, "searching": False}
    put = [c for c in fake.calls if c[0] == "PUT"][0]
    assert put[2] == {"moveFiles": "true"} and put[3]["path"] == "/anime/Frieren" and put[3]["seriesType"] == "anime"


# --- Sources ---------------------------------------------------------------------------------


RELEASES = [
    {"guid": "rejetee", "title": "Matrix.1999.2160p.REMUX", "indexerId": 2, "indexer": "Indexeur B", "approved": False, "rejections": ["Not enough seeders: 0. Minimum seeders: 1"],
     "quality": {"quality": {"name": "Remux-2160p", "resolution": 2160}}, "size": 60e9, "ageHours": 30, "protocol": "torrent", "seeders": 0},
    {"guid": "bonne", "title": "Matrix.1999.1080p.BluRay", "indexerId": 1, "indexer": "Indexeur A", "approved": True, "rejections": [],
     "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080}}, "size": 9e9, "age": 400, "protocol": "torrent", "seeders": 120, "leechers": 3,
     "languages": [{"id": 2, "name": "French"}], "customFormatScore": 25, "customFormats": [{"name": "VFF"}]},
    {"guid": "aussi", "title": "Matrix.1999.720p", "indexerId": 1, "indexer": "Indexeur A", "approved": True,
     "quality": {"quality": {"name": "HDTV-720p", "resolution": 720}}, "size": 3e9, "protocol": "usenet", "rejections": [{"reason": "x", "message": "Objet"}]},
]


def test_movie_sources_in_radarr_order_with_the_recommended_one(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE], ("GET", "/release"): RELEASES})
    res = asyncio.run(c.releases(603))
    assert fake.calls[-1][2] == {"movieId": 9} and fake.timeouts["/release"] == SEARCH_TIMEOUT
    assert res["recommended"] == "bonne"  # la première acceptée, pas la première de la liste
    first, good, third = res["results"]
    # Motifs traduits en modèles français (l'interface les traduit dans la langue du profil)
    assert first["rejections"] == [{"text": "Pas assez de seeders : {n} (minimum {min})", "params": {"n": "0", "min": "1"}}]
    assert not first["approved"] and first["rank"] == 0
    assert good["quality"] == "Bluray-1080p" and good["resolution"] == 1080 and good["age_hours"] == 400 * 24
    assert good["languages"] == ["French"] and good["score"] == 25 and good["formats"] == ["VFF"] and good["seeders"] == 120
    assert third["rejections"] == [{"text": "Objet", "params": {}}] and third["protocol"] == "usenet" and third["seeders"] is None


def test_series_sources_by_season_or_by_episode(monkeypatch):
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5}], ("GET", "/release"): [], ("GET", "/episode"): [
        {"id": 51, "seasonNumber": 2, "episodeNumber": 2, "title": "Deux", "hasFile": True}, {"id": 50, "seasonNumber": 2, "episodeNumber": 1, "title": "Un"}]})
    assert asyncio.run(c.releases(1, season=2)) == {"results": [], "recommended": None}
    assert fake.calls[-1][2] == {"seriesId": 5, "seasonNumber": 2}
    asyncio.run(c.releases(1, season=2, episode_id=51))
    assert fake.calls[-1][2] == {"episodeId": 51}
    assert asyncio.run(c.episodes(1, 2)) == [{"id": 50, "number": 1, "title": "Un", "has_file": False}, {"id": 51, "number": 2, "title": "Deux", "has_file": True}]


def test_rejection_reasons_are_translated_and_unknown_ones_kept():
    from app.services.arr_reasons import translate

    assert translate("WEBDL-720p is not wanted in profile") == {"text": "Qualité {quality} non voulue par le profil", "params": {"quality": "WEBDL-720p"}}
    assert translate("12.3 GB is larger than maximum allowed 10.0 GB (for 2h 0m)")["params"] == {"size": "12.3 GB", "max": "10.0 GB"}
    assert translate("Existing file meets cutoff: Bluray-1080p [VFF]")["params"] == {"quality": "Bluray-1080p"}
    assert translate("Original Language (English) is wanted, but found French")["text"].startswith("Langue originale")
    assert translate("Release is blocklisted")["text"] == "Source sur la liste de blocage"
    assert translate("Something new") == {"text": "Something new", "params": {}}


def test_files_already_there_for_a_movie_a_season_or_an_episode(monkeypatch):
    movie = {**MOVIE, "movieFile": {**MOVIE["movieFile"], "sceneName": "Matrix.1999.1080p.BluRay-GRP", "customFormatScore": 25,
                                    "customFormats": [{"name": "VFF"}], "languages": [{"name": "French"}, {"name": "English"}],
                                    "mediaInfo": {"videoCodec": "x265", "videoDynamicRangeType": "HDR10", "audioCodec": "DTS-HD MA", "audioChannels": 5.1}}}
    c, _ = _client(monkeypatch, "radarr", {("GET", "/movie"): [movie]})
    [f] = asyncio.run(c.files(603))
    assert f["name"] == "Matrix.1999.1080p.BluRay-GRP" and f["quality"] == "Bluray-1080p" and f["score"] == 25 and f["formats"] == ["VFF"]
    assert f["video"] == "x265 HDR10" and f["audio"] == "DTS-HD MA 5.1" and f["languages"] == ["French", "English"] and f["episodes"] == []
    eps = [{"id": 50, "seasonNumber": 2, "episodeNumber": 1, "episodeFileId": 700}, {"id": 51, "seasonNumber": 2, "episodeNumber": 2, "episodeFileId": 700},
           {"id": 52, "seasonNumber": 2, "episodeNumber": 3, "episodeFileId": 0}]
    files = [{"id": 700, "relativePath": "Season 02/Dark.S02E01E02.mkv", "quality": {"quality": {"name": "WEBDL-1080p"}}, "size": 4e9},
             {"id": 900, "relativePath": "Season 01/Dark.S01E01.mkv"}]
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5}], ("GET", "/episode"): eps, ("GET", "/episodefile"): files})
    [f] = asyncio.run(c.files(1, season=2))
    assert f["name"] == "Dark.S02E01E02.mkv" and f["episodes"] == [1, 2] and f["audio"] == ""
    assert asyncio.run(c.files(1, season=2, episode_id=52)) == []  # pas encore téléchargé
    assert [x["episodes"] for x in asyncio.run(c.files(1, season=2, episode_id=51))] == [[2]]


def test_grab_sends_the_chosen_source_and_explains_an_expired_one(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {})
    asyncio.run(c.grab("bonne", 1))
    assert fake.sent("POST", "/release") == [{"guid": "bonne", "indexerId": 1}]
    c, _ = _client(monkeypatch, "radarr", {}, errors={("POST", "/release"): ServiceError("radarr", "Erreur Radarr (404)", 404)})
    try:
        asyncio.run(c.grab("vieille", 1))
        raise AssertionError("source expirée acceptée")
    except ServiceError as e:
        assert e.status == 410 and "relance la recherche" in e.message


def test_grab_ties_an_unknown_source_to_the_title(monkeypatch):
    """Source au titre traduit (« Unknown Series ») : la série, ou l'épisode cherché, part avec elle."""
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 876}]})
    asyncio.run(c.grab("gl0p", 3, 454159))
    asyncio.run(c.grab("ep1", 3, 454159, episode_id=51))
    assert fake.sent("POST", "/release") == [{"guid": "gl0p", "indexerId": 3, "seriesId": 876},
                                             {"guid": "ep1", "indexerId": 3, "seriesId": 876, "episodeId": 51}]
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [{"id": 12}]})
    asyncio.run(c.grab("vf", 1, 603))
    assert fake.sent("POST", "/release") == [{"guid": "vf", "indexerId": 1, "movieId": 12}]
    unknown = ServiceError("sonarr", "Erreur Sonarr (404) : Unable to parse episodes in the release, will need to be manually provided", 404)
    c, _ = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 876}]}, errors={("POST", "/release"): unknown})
    try:
        asyncio.run(c.grab("gl0p", 3, 454159))
        raise AssertionError("erreur avalée")
    except ServiceError as e:
        assert e.status == 422 and "rattacher" in e.message


def test_added_without_automatic_search(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [], ("GET", "/movie/lookup/tmdb"): {"tmdbId": 603}})
    assert asyncio.run(c.add_movie(603, "/data/films", 4, search=False)) == "added"
    assert fake.sent("POST", "/movie")[0]["addOptions"] == {"searchForMovie": False}


# --- API -------------------------------------------------------------------------------------


def test_category_change_moves_the_title_and_relabels_its_requests(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    _configure(radarr_categories=[FILMS, DOCS])
    admin.post("/api/requests", json={"tmdb_id": 603, "media_type": "movie", "title": "Matrix"})
    with SessionLocal() as db:
        req = db.query(MediaRequest).execution_options(all_users=True).one()
        req.status, req.sent_to, req.sent_category = "sent", "radarr", "Films"
        db.commit()
    moves = []

    async def state(self, tmdb_id):
        return {"present": True, "quality_profile": 4, "root_folder": "/data/films/", "files": []}

    async def options(self):
        return {"root_folders": [], "quality_profiles": [{"id": 4, "name": "1080p"}, {"id": 5, "name": "4k"}]}

    async def change(self, tmdb_id, quality_profile, replace, root_folder=None, search=True):
        moves.append((quality_profile, replace, root_folder))
        return {"deleted": 0, "moved": True, "searching": False}

    monkeypatch.setattr(ArrClient, "movie_state", state)
    monkeypatch.setattr(ArrClient, "options", options)
    monkeypatch.setattr(ArrClient, "change_movie_quality", change)
    got = admin.get("/api/arr/title/movie/603").json()
    assert got["category"] == "films" and [c["id"] for c in got["categories"]] == ["films", "docs"]
    assert got["categories"][1] == {"id": "docs", "name": "Reportages", "root_folder": "/data/docs", "quality_profile": 4, "quality_name": "1080p"}
    r = admin.post("/api/arr/title/movie/603/quality", json={"quality_profile": 4, "replace": False, "category": "docs"})
    assert r.status_code == 200 and moves == [(4, False, "/data/docs")]
    with SessionLocal() as db:
        assert db.query(MediaRequest).execution_options(all_users=True).one().sent_category == "Reportages"
    assert admin.post("/api/arr/title/movie/603/quality", json={"quality_profile": 4, "category": "inconnue"}).status_code == 422


def test_sources_add_and_grab_for_the_main_admin_only(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    _configure()
    grabbed, added = [], []

    async def releases(self, external_id, season=None, episode_id=None):
        return {"results": [], "recommended": None, "asked": [external_id, season, episode_id]}

    async def grab(self, guid, indexer_id, external_id=None, episode_id=None):
        grabbed.append((guid, indexer_id, external_id, episode_id))

    async def add_movie(self, tmdb_id, root_folder, quality_profile, search=True):
        added.append((tmdb_id, root_folder, quality_profile, search))
        return "added"

    async def detail_raw(self, media_type, tmdb_id):
        return {"external_ids": {"tvdb_id": 81189}}

    monkeypatch.setattr(ArrClient, "releases", releases)
    monkeypatch.setattr(ArrClient, "grab", grab)
    monkeypatch.setattr(ArrClient, "add_movie", add_movie)
    monkeypatch.setattr(tmdb_client.TMDBClient, "detail_raw", detail_raw)
    assert admin.get("/api/arr/title/movie/603/releases").json()["asked"] == [603, None, None]
    assert admin.get("/api/arr/title/tv/1396/releases?season=2").status_code == 409  # Sonarr non configuré
    assert admin.post("/api/arr/title/movie/603/grab", json={"guid": "bonne", "indexer_id": 1}).json() == {"ok": True}
    assert admin.post("/api/arr/title/movie/603/add", json={}).json()["state"] == "added"
    assert grabbed == [("bonne", 1, 603, None)] and added == [(603, "/data/films", 4, False)]
    member = add_member(admin)
    link_plex(member["id"])
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    assert alice.get("/api/arr/title/movie/603/releases").status_code == 403
    assert alice.post("/api/arr/title/movie/603/grab", json={"guid": "x", "indexer_id": 1}).status_code == 403
    assert alice.post("/api/arr/title/movie/603/add", json={}).status_code == 403
    assert alice.get("/api/arr/title/tv/1396/episodes?season=1").status_code == 403
    assert alice.get("/api/arr/title/movie/603/files").status_code == 403
    assert grabbed == [("bonne", 1, 603, None)] and len(added) == 1


def test_adding_for_the_source_choice_records_the_request(fresh, monkeypatch):  # noqa: F811
    """Ajout depuis « Choix de la source » : demande enregistrée comme envoyée ; celle d'un membre est acceptée."""
    from app.models import Notification

    admin = client()
    setup_admin(admin)
    _configure(radarr_categories=[FILMS, DOCS])

    async def add_movie(self, tmdb_id, root_folder, quality_profile, search=True):
        return "added"

    monkeypatch.setattr(ArrClient, "add_movie", add_movie)
    poster = "https://image.tmdb.org/t/p/w342/abc.jpg"
    r = admin.post("/api/arr/title/movie/603/add", json={"category": "docs", "title": "Matrix", "year": 1999, "poster": poster})
    assert r.json()["state"] == "added"
    mine = admin.get("/api/requests?scope=all").json()["results"]
    assert [(x["tmdb_id"], x["status"], x["sent_to"], x["sent_category"], x["title"], x["poster"]) for x in mine] == [
        (603, "sent", "radarr", "Reportages", "Matrix", poster)]
    # Demande d'un membre en attente : acceptée par l'ajout, le membre est prévenu, pas de doublon
    member = add_member(admin)
    link_plex(member["id"])
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    alice.post("/api/requests", json={"tmdb_id": 27205, "media_type": "movie", "title": "Inception"})
    admin.post("/api/arr/title/movie/27205/add", json={"title": "Inception"})
    theirs = alice.get("/api/requests").json()["results"]
    assert [(x["tmdb_id"], x["status"], x["sent_category"]) for x in theirs] == [(27205, "sent", "Films")]
    assert len(admin.get("/api/requests?scope=all").json()["results"]) == 2
    with SessionLocal() as db:
        notes = db.query(Notification).execution_options(all_users=True).filter(Notification.user_id == member["id"]).all()
        assert [n.title for n in notes] == ["Inception"]


# --- Annuler une demande ---------------------------------------------------------------------


def test_title_already_in_radarr_is_not_searched_when_choosing_the_source(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [{"id": 9, "hasFile": False, "monitored": True}]})
    assert asyncio.run(c.add_movie(603, "/data/films", 4, search=False)) == "listed"
    assert not fake.sent("POST", "/command")
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5, "seasons": [{"seasonNumber": 1}]}]})
    assert asyncio.run(c.add_series(1, "/tv", 6, search=False)) == "listed"
    assert not fake.sent("POST", "/command")


def test_cancelled_movie_is_removed_from_radarr_only_without_file(monkeypatch):
    queue = [{"id": 31, "downloadId": "A"}, {"id": 32, "downloadId": "A"}, {"id": 33, "downloadId": "B"}]
    # Fichier déjà là : téléchargements arrêtés, film gardé mais plus surveillé, fichier intact
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [{"id": 9, "hasFile": True, "monitored": True}], ("GET", "/queue/details"): [queue[2]]})
    assert asyncio.run(c.withdraw(603)) == "kept"
    assert [(m, p) for m, p, *_ in fake.calls if m in ("DELETE", "PUT")] == [("DELETE", "/queue/33"), ("PUT", "/movie/9")]
    assert fake.sent("PUT", "/movie/9")[0]["monitored"] is False
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [{"id": 9, "hasFile": False}], ("GET", "/queue/details"): queue},
                      errors={("DELETE", "/queue/33"): ServiceError("radarr", "Erreur Radarr (404)", 404)})
    assert asyncio.run(c.withdraw(603)) == "removed"
    deletes = [(p, q) for m, p, q, _ in fake.calls if m == "DELETE"]
    # Un retrait par téléchargement (même si déjà parti), retiré du client, puis le film, fichiers et exclusions intacts
    assert deletes == [("/queue/31", {"removeFromClient": "true", "blocklist": "false"}), ("/queue/33", {"removeFromClient": "true", "blocklist": "false"}),
                       ("/movie/9", {"deleteFiles": "false", "addImportExclusion": "false"})]
    c, _ = _client(monkeypatch, "radarr", {("GET", "/movie"): []})
    assert asyncio.run(c.withdraw(603)) == "absent"


def test_cancelled_series_is_kept_in_sonarr_once_an_episode_is_there(monkeypatch):
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5, "monitored": True}], ("GET", "/episodefile"): [{"id": 1}],
                                              ("GET", "/queue/details"): [{"id": 40, "downloadId": "S"}]})
    assert asyncio.run(c.withdraw(1)) == "kept"
    assert [(m, p) for m, p, *_ in fake.calls if m in ("DELETE", "PUT")] == [("DELETE", "/queue/40"), ("PUT", "/series/5")]
    assert fake.sent("PUT", "/series/5")[0]["monitored"] is False
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5}], ("GET", "/episodefile"): [], ("GET", "/queue/details"): []})
    assert asyncio.run(c.withdraw(1)) == "removed"
    assert [(p, q) for m, p, q, _ in fake.calls if m == "DELETE"] == [("/series/5", {"deleteFiles": "false", "addImportListExclusion": "false"})]


def test_automatic_search_after_all(monkeypatch):
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [{"id": 9}]})
    asyncio.run(c.search(603))
    assert fake.sent("POST", "/command") == [{"name": "MoviesSearch", "movieIds": [9]}]
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5}]})
    asyncio.run(c.search(1))
    assert fake.sent("POST", "/command") == [{"name": "SeriesSearch", "seriesId": 5}]


def test_no_source_chosen_undoes_the_add(fresh, monkeypatch):  # noqa: F811
    """Ajout pour choisir la source, puis « Annuler » : titre retiré s'il venait d'être ajouté ; demande de l'admin
    supprimée, celle d'un membre de nouveau en attente."""
    admin = client()
    setup_admin(admin)
    _configure()
    withdrawn = []

    async def add_movie(self, tmdb_id, root_folder, quality_profile, search=True):
        return "added"

    async def withdraw(self, external_id):
        withdrawn.append(external_id)
        return "removed"

    monkeypatch.setattr(ArrClient, "add_movie", add_movie)
    monkeypatch.setattr(ArrClient, "withdraw", withdraw)
    r = admin.post("/api/arr/title/movie/603/add", json={"title": "Matrix"}).json()
    assert r["state"] == "added" and r["request_id"]
    assert admin.post("/api/arr/title/movie/603/undo", json={"request_id": r["request_id"], "remove": True}).json() == {"ok": True, "arr": "removed"}
    assert withdrawn == [603] and admin.get("/api/requests?scope=all").json()["results"] == []
    member = add_member(admin)
    link_plex(member["id"])
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    alice.post("/api/requests", json={"tmdb_id": 27205, "media_type": "movie", "title": "Inception"})
    r = admin.post("/api/arr/title/movie/27205/add", json={}).json()
    # Titre déjà présent avant (remove=False) : laissé dans Radarr
    assert admin.post("/api/arr/title/movie/27205/undo", json={"request_id": r["request_id"], "remove": False}).json()["arr"] is None
    assert withdrawn == [603]
    assert [(x["status"], x["sent_to"]) for x in alice.get("/api/requests").json()["results"]] == [("pending", "")]
    assert admin.post("/api/arr/title/movie/603/undo", json={"request_id": r["request_id"]}).status_code == 404  # autre titre
    assert alice.post("/api/arr/title/movie/27205/undo", json={"request_id": r["request_id"]}).status_code == 403


def test_cancel_a_request_by_clicking_again(fresh, monkeypatch):  # noqa: F811
    """Membre : la sienne tant qu'elle est en attente. Administrateur : toute demande en cours ; envoyée à Radarr, le
    titre y est retiré (sans fichier), et le membre est prévenu."""
    from app.models import Notification

    admin = client()
    setup_admin(admin)
    _configure()
    removed = []

    async def withdraw(self, external_id):
        removed.append((self.kind, external_id))
        return "removed"

    monkeypatch.setattr(ArrClient, "withdraw", withdraw)
    member = add_member(admin)
    link_plex(member["id"])
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    mine = alice.post("/api/requests", json={"tmdb_id": 603, "media_type": "movie", "title": "Matrix"}).json()["request"]
    assert alice.post(f"/api/requests/{mine['id']}/cancel").json() == {"ok": True, "arr": None}
    assert alice.get("/api/requests").json()["results"] == [] and removed == []
    # Acceptée (envoyée à Radarr) : le membre ne peut plus l'annuler, l'administrateur si
    rid = alice.post("/api/requests", json={"tmdb_id": 27205, "media_type": "movie", "title": "Inception"}).json()["request"]["id"]
    with SessionLocal() as db:
        req = db.get(MediaRequest, rid, execution_options={"all_users": True})
        req.status, req.sent_to = "sent", "radarr"
        db.commit()
    assert alice.post(f"/api/requests/{rid}/cancel").status_code == 403
    # Celle d'un autre compte : introuvable pour un membre
    own = admin.post("/api/requests", json={"tmdb_id": 155, "media_type": "movie", "title": "The Dark Knight"}).json()["request"]
    assert alice.post(f"/api/requests/{own['id']}/cancel").status_code == 404
    assert admin.post(f"/api/requests/{rid}/cancel").json() == {"ok": True, "arr": "removed"}
    assert removed == [("radarr", 27205)]
    with SessionLocal() as db:
        notes = db.query(Notification).execution_options(all_users=True).filter(Notification.user_id == member["id"]).all()
        assert [n.message for n in notes] == ["Ta demande « Inception » a été annulée"]
        assert db.get(MediaRequest, rid, execution_options={"all_users": True}) is None
    assert admin.post(f"/api/requests/{rid}/cancel").status_code == 404


def test_new_series_waits_for_its_episodes_before_the_source_search(monkeypatch):
    calls = {"n": 0}
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [{"id": 5}]})

    async def req(method, path, params=None, json=None, timeout=None):
        if path == "/episode":
            calls["n"] += 1
            return [{"id": 1}] if calls["n"] == 3 else []
        return await fake(method, path, params, json, timeout)

    monkeypatch.setattr(c, "_req", req)
    assert asyncio.run(c.wait_for_episodes(1, tries=5, delay=0)) is True and calls["n"] == 3
    calls["n"] = -100
    assert asyncio.run(c.wait_for_episodes(1, tries=3, delay=0)) is False


def test_quality_changed_from_the_source_choice_starts_no_automatic_search(monkeypatch):
    """Depuis « Choix de la source » : profil changé, fichier gardé, pas de recherche (l'administrateur choisit)."""
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): [MOVIE]})
    assert asyncio.run(c.change_movie_quality(603, 5, replace=False, search=False)) == {"deleted": 0, "moved": False, "searching": False}
    assert fake.sent("PUT", "/movie/9")[0]["qualityProfileId"] == 5
    assert not fake.sent("POST", "/command") and not [m for m, *_ in fake.calls if m == "DELETE"]
    series = {"id": 5, "qualityProfileId": 1, "path": "/tv/Dark", "seasons": [{"seasonNumber": 1}]}
    c, fake = _client(monkeypatch, "sonarr", {("GET", "/series"): [series]})
    assert asyncio.run(c.change_series_quality(1, 6, replace=False, search=False))["searching"] is False
    assert not fake.sent("POST", "/command")
