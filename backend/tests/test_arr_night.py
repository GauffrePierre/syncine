"""Recherche nocturne des films et épisodes manquants : quoi chercher, dans quel ordre, quand s'arrêter, une passe par
nuit, résumé aux administrateurs, réglages réservés à l'administrateur principal."""

import asyncio
import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Notification, UserSettings
from app.services import arr_night
from app.services.arr_client import ArrClient
from app.services.clock import utcnow
from app.services.errors import ServiceError
from tests.test_accounts import add_member, client, fresh, link_plex, login, setup_admin  # noqa: F401 (fixture)


def iso(delta: timedelta) -> str:
    return (utcnow() + delta).isoformat() + "Z"


DAY = timedelta(days=1)


class FakeArr:
    """Réponses par (méthode, chemin) ; une commande lancée se termine avec `message` ; appels enregistrés."""

    def __init__(self, responses: dict, message: str = "Completed. 1 reports downloaded.", down_after: int | None = None):
        self.responses, self.message, self.down_after = responses, message, down_after
        self.calls: list[tuple] = []
        self.commands: list[dict] = []

    async def __call__(self, method, path, params=None, json=None, timeout=None):
        self.calls.append((method, path, params))
        if method == "POST" and path == "/command":
            self.commands.append(json)
            return {"id": len(self.commands), "status": "queued"}
        if path.startswith("/command/"):
            return {"status": "completed", "message": self.message}
        if path == "/health":
            down = self.down_after is not None and len(self.commands) >= self.down_after
            other = {"source": "RemovedMovieCheck", "type": "error", "message": "Film retiré de TMDb"}
            return [other] + ([{"source": "IndexerStatusCheck", "type": "warning", "message": "Indexers unavailable due to failures: X"}] if down else [])
        value = self.responses.get((method, path))
        return value(params) if callable(value) else value


def _client(monkeypatch, kind, responses, **kw):
    c = ArrClient(kind, "http://arr.test", "cle")
    fake = FakeArr(responses, **kw)
    monkeypatch.setattr(c, "_req", fake)
    return c, fake


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    async def instant(_seconds):
        return None

    monkeypatch.setattr(arr_night, "_sleep", instant)
    arr_night._state_path().unlink(missing_ok=True)
    yield
    arr_night._state_path().unlink(missing_ok=True)


def movie(mid, title, **kw):
    return {"id": mid, "title": title, "year": 2026, "monitored": True, "hasFile": False, "isAvailable": True,
            "minimumAvailability": "released", **kw}


# --- Plage horaire ----------------------------------------------------------------------------


def test_night_window_including_across_midnight():
    cfg = {"start": "00:00", "end": "00:55"}
    assert arr_night.night_of(cfg, datetime(2026, 12, 9, 0, 30)) == "2026-12-09"
    assert arr_night.night_of(cfg, datetime(2026, 12, 9, 0, 55)) is None
    late = {"start": "23:30", "end": "02:00"}
    assert arr_night.night_of(late, datetime(2026, 12, 8, 23, 45)) == "2026-12-08"
    assert arr_night.night_of(late, datetime(2026, 12, 9, 1, 0)) == "2026-12-08"  # même nuit après minuit
    assert arr_night.night_of(late, datetime(2026, 12, 9, 12, 0)) is None


def test_settings_fall_back_to_the_suggested_values():
    class Shared:
        radarr_night = json.dumps({"enabled": True, "max": 10, "start": "25:00"})
        sonarr_night = "pas du json"

    assert arr_night.config_of(Shared, "radarr") == {"enabled": True, "start": "00:00", "end": "00:55", "max": 10, "days": 7, "vost": 0}
    assert arr_night.config_of(Shared, "sonarr") == arr_night.DEFAULTS["sonarr"]


# --- Quoi chercher ------------------------------------------------------------------------------


def test_movies_available_since_their_last_search_go_first(monkeypatch):
    movies = [
        movie(1, "Récent jamais cherché", digitalRelease=iso(-3 * DAY)),
        movie(2, "Plus ancien, cherché avant sa sortie", digitalRelease=iso(-20 * DAY), physicalRelease=iso(-10 * DAY), lastSearchTime=iso(-30 * DAY)),
        movie(3, "Cherché il y a 10 jours", digitalRelease=iso(-100 * DAY), lastSearchTime=iso(-10 * DAY)),
        movie(4, "Cherché hier", digitalRelease=iso(-100 * DAY), lastSearchTime=iso(-DAY)),
        movie(5, "Cherché il y a 40 jours", digitalRelease=iso(-100 * DAY), lastSearchTime=iso(-40 * DAY)),
        movie(6, "Déjà téléchargé", hasFile=True),
        movie(7, "Pas surveillé", monitored=False),
        movie(8, "Pas encore disponible", isAvailable=False),
        movie(9, "Dans la file", digitalRelease=iso(-3 * DAY)),
        movie(10, "Au cinéma suffit", minimumAvailability="inCinemas", inCinemas=iso(-5 * DAY), lastSearchTime=iso(-6 * DAY)),
    ]
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): movies, ("GET", "/queue"): {"records": [{"movieId": 9}]}})
    items = asyncio.run(arr_night.candidates(c, 7))
    # Priorité : disponibles depuis la dernière recherche (les plus récents d'abord) ; puis > 7 jours (plus ancien d'abord)
    assert [i["label"].split(" (")[0] for i in items] == [
        "Récent jamais cherché", "Au cinéma suffit", "Plus ancien, cherché avant sa sortie", "Cherché il y a 40 jours", "Cherché il y a 10 jours"]
    assert items[0]["command"] == {"name": "MoviesSearch", "movieIds": [1]}


def test_missing_episodes_grouped_by_season(monkeypatch):
    show = {"title": "Severance", "monitored": True}

    def ep(eid, season, aired, last=None, **kw):
        return {"id": eid, "seriesId": 5, "seasonNumber": season, "monitored": True, "airDateUtc": iso(aired), "series": show,
                "lastSearchTime": iso(last) if last else None, **kw}

    pages = {1: [ep(1, 1, -40 * DAY), ep(2, 1, -39 * DAY, last=-10 * DAY)], 2: [
        ep(3, 2, -5 * DAY), ep(4, 2, -2 * timedelta(hours=10)),  # diffusé il y a moins de 24 h : laissé au flux RSS
        ep(5, 3, -60 * DAY, last=-DAY), ep(6, 4, -60 * DAY), ep(7, 4, -60 * DAY, monitored=False),
        {**ep(8, 5, -60 * DAY), "series": {"title": "Arrêtée", "monitored": False}}, ep(9, 6, -60 * DAY)]}

    def missing(params):
        return {"totalRecords": 9, "records": pages.get(params["page"], [])}

    c, fake = _client(monkeypatch, "sonarr", {("GET", "/wanted/missing"): missing, ("GET", "/queue"): {"records": [{"episodeId": 9}]}})
    items = asyncio.run(arr_night.candidates(c, 3))
    # S01 : 2 manquants (dernière recherche il y a 10 j) ; S02 et S04 : jamais cherchés ; S03 cherchée hier : ignorée
    assert {i["label"]: i["command"] for i in items} == {
        "Severance S02": {"name": "EpisodeSearch", "episodeIds": [3]},
        "Severance S04": {"name": "EpisodeSearch", "episodeIds": [6]},
        "Severance S01": {"name": "SeasonSearch", "seriesId": 5, "seasonNumber": 1},
    }
    assert items[-1]["label"] == "Severance S01"  # jamais cherchées d'abord
    assert [c[2]["page"] for c in fake.calls if c[1] == "/wanted/missing"] == [1, 2]


# --- Une passe ------------------------------------------------------------------------------------


def _night_clock(monkeypatch, times):
    it = iter(times)
    monkeypatch.setattr(arr_night, "_clock", lambda: next(it))


def test_pass_searches_one_at_a_time_and_counts_the_releases_sent(monkeypatch):
    movies = [movie(i, f"Film {i}", digitalRelease=iso(-i * DAY)) for i in range(1, 6)]
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): movies, ("GET", "/queue"): {"records": []}}, message="Completed. 2 reports downloaded.")
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    cfg = {**arr_night.DEFAULTS["radarr"], "max": 3}
    res = asyncio.run(arr_night.night_pass(c, cfg, "2026-12-09"))
    assert (res["candidates"], res["searched"], res["grabbed"], res["stop"]) == (5, 3, 6, "max")
    assert [cmd["movieIds"] for cmd in fake.commands] == [[1], [2], [3]]
    assert res["items"][0] == {"label": "Film 1 (2026)", "status": "completed", "grabbed": 2}


def test_pass_stops_at_the_end_of_the_window_or_when_an_indexer_is_cut(monkeypatch):
    movies = [movie(i, f"Film {i}", digitalRelease=iso(-i * DAY)) for i in range(1, 6)]
    responses = {("GET", "/movie"): movies, ("GET", "/queue"): {"records": []}}
    c, fake = _client(monkeypatch, "radarr", responses)
    _night_clock(monkeypatch, [datetime(2026, 12, 9, 0, 50), datetime(2026, 12, 9, 0, 54), datetime(2026, 12, 9, 0, 56)])
    res = asyncio.run(arr_night.night_pass(c, arr_night.DEFAULTS["radarr"], "2026-12-09"))
    assert (res["searched"], res["stop"]) == (2, "end")
    c, fake = _client(monkeypatch, "radarr", responses, down_after=1)
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    res = asyncio.run(arr_night.night_pass(c, arr_night.DEFAULTS["radarr"], "2026-12-09"))
    assert (res["searched"], res["stop"]) == (1, "indexer")
    assert arr_night.grabs("Completed. 0 reports downloaded.") == 0 and arr_night.grabs("failed") == 0


# --- Tâche de nuit -----------------------------------------------------------------------------


def _configure(**night):
    with SessionLocal() as db:
        s = db.get(UserSettings, 1)
        s.radarr_url, s.radarr_api_key = "http://radarr.test:7878", "cle-radarr"
        if night:
            s.radarr_night = json.dumps({**arr_night.DEFAULTS["radarr"], **night})
        db.commit()


def test_one_pass_per_night_and_a_summary_for_the_admins(fresh, monkeypatch):  # noqa: F811
    setup_admin(client())
    fake = FakeArr({("GET", "/movie"): [movie(1, "Film du soir", digitalRelease=iso(-3 * DAY))], ("GET", "/queue"): {"records": []}},
                   message="Completed. 1 reports downloaded.")

    async def req(self, method, path, params=None, json=None, timeout=None):
        return await fake(method, path, params, json, timeout)

    monkeypatch.setattr(ArrClient, "_req", req)
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    _configure()
    assert asyncio.run(arr_night.run("radarr")) is None  # désactivée par défaut
    _configure(enabled=True)
    entry = asyncio.run(arr_night.run("radarr"))
    assert (entry["night"], entry["searched"], entry["grabbed"], entry["stop"]) == ("2026-12-09", 1, 1, "done")
    assert asyncio.run(arr_night.run("radarr")) is None and len(fake.commands) == 1  # déjà faite cette nuit
    journal = arr_night.journal("radarr")
    assert journal["running"] is None and [e["night"] for e in journal["log"]] == ["2026-12-09"]
    with SessionLocal() as db:
        [n] = db.execute(select(Notification).where(Notification.kind == "download").execution_options(all_users=True)).scalars()
        assert (n.user_id, n.service, n.message) == (1, "radarr", "Recherche nocturne Radarr : 1 sortie envoyée au téléchargement")
    # Hors de la plage : rien
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 14, 0))
    assert asyncio.run(arr_night.run("radarr")) is None


def test_radarr_unreachable_ends_the_night_quietly(fresh, monkeypatch):  # noqa: F811
    setup_admin(client())

    async def down(self, method, path, params=None, json=None, timeout=None):
        raise ServiceError("radarr", "Radarr injoignable : ConnectError")

    monkeypatch.setattr(ArrClient, "_req", down)
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    _configure(enabled=True)
    # Radarr redémarre (mise à jour automatique) : rien n'est perdu, nouvel essai au tick suivant
    assert asyncio.run(arr_night.run("radarr")) is None
    state = arr_night.load_state()["radarr"]
    assert "night" not in state and state["progress"]["error"] == "Radarr injoignable : ConnectError"
    assert asyncio.run(arr_night.run("radarr")) is None  # toujours injoignable : on réessaie encore
    # Plage finie sans retour de Radarr : la nuit entre au journal, en erreur
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 7, 0))
    asyncio.run(arr_night.run("radarr"))
    [entry] = arr_night.journal("radarr")["log"]
    assert entry["stop"] == "error" and entry["error"] == "Radarr injoignable : ConnectError"


def test_radarr_back_during_the_window_resumes_the_night(fresh, monkeypatch):  # noqa: F811
    setup_admin(client())
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    _configure(enabled=True)
    down = [True]
    fake = FakeArr({("GET", "/movie"): [movie(1, "Film", digitalRelease=iso(-3 * DAY))], ("GET", "/queue"): {"records": []}})

    async def req(self, method, path, params=None, json=None, timeout=None):
        if down[0]:
            raise ServiceError("radarr", "Radarr injoignable : ConnectError")
        return await fake(method, path, params, json, timeout)

    monkeypatch.setattr(ArrClient, "_req", req)
    assert asyncio.run(arr_night.run("radarr")) is None
    down[0] = False  # Radarr a fini de redémarrer
    entry = asyncio.run(arr_night.run("radarr"))
    assert (entry["searched"], entry["stop"]) == (1, "done") and "error" not in entry


def test_night_settings_and_journal_are_for_the_main_admin_only(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    _configure()
    night = {"enabled": True, "start": "02:00", "end": "04:00", "max": 20, "days": 5, "vost": 72}
    assert admin.put("/api/settings", json={"radarr_night": night}).json()["radarr_night"] == night
    assert admin.get("/api/settings").json()["sonarr_night"] == arr_night.DEFAULTS["sonarr"]
    assert admin.put("/api/settings", json={"radarr_night": {**night, "start": "2h"}}).status_code == 422
    assert admin.put("/api/settings", json={"radarr_night": {**night, "vost": -1}}).status_code == 422
    assert admin.get("/api/arr/radarr/night").json() == {"running": None, "log": []}
    fake = FakeArr({("GET", "/movie"): [movie(1, "Film du soir", digitalRelease=iso(-3 * DAY))], ("GET", "/queue"): {"records": []}})

    async def req(self, method, path, params=None, json=None, timeout=None):
        return await fake(method, path, params, json, timeout)

    monkeypatch.setattr(ArrClient, "_req", req)
    preview = admin.get("/api/arr/radarr/night/preview").json()
    assert preview["count"] == 1 and preview["max"] == 20 and preview["items"][0]["label"] == "Film du soir (2026)"
    assert not fake.commands  # l'aperçu ne lance rien
    member = add_member(admin)
    link_plex(member["id"])
    alice = login("alice", "provisoire1")
    alice.post("/api/auth/password", json={"new_password": "nouveau-mdp-alice"})
    assert alice.get("/api/settings").json()["radarr_night"] == {}
    assert alice.put("/api/settings", json={"radarr_night": night}).status_code == 403
    assert alice.get("/api/arr/radarr/night").status_code == 403
    assert alice.get("/api/arr/radarr/night/preview").status_code == 403


def test_not_found_stays_a_404_for_the_callers(monkeypatch):
    """Radarr / Sonarr qui répond 404 : erreur 404 (source expirée, téléchargement déjà parti…), pas une panne."""
    import httpx

    from app.services import arr_client

    responses = {"/api/v3/release": 404, "/api/v3/movie": 500}
    transport = httpx.MockTransport(lambda r: httpx.Response(responses[r.url.path], json={"message": "x"}))
    monkeypatch.setattr(arr_client, "http", lambda: httpx.AsyncClient(transport=transport))
    c = ArrClient("radarr", "http://arr.test", "cle")
    try:
        asyncio.run(c.grab("vieille", 1))
        raise AssertionError("pas d'erreur")
    except ServiceError as e:
        assert e.status == 410 and "relance la recherche" in e.message
    try:
        asyncio.run(c._req("GET", "/movie"))
        raise AssertionError("pas d'erreur")
    except ServiceError as e:
        assert e.status == 502


def test_disabled_during_the_night_stops_the_pass(monkeypatch):
    movies = [movie(i, f"Film {i}", digitalRelease=iso(-i * DAY)) for i in range(1, 4)]
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): movies, ("GET", "/queue"): {"records": []}})
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    answers = iter([True, False])
    res = asyncio.run(arr_night.night_pass(c, arr_night.DEFAULTS["radarr"], "2026-12-09", lambda: next(answers)))
    assert (res["searched"], res["stop"]) == (1, "disabled")


def test_the_scheduled_tick_runs_one_pass_in_the_background(monkeypatch):
    started = []

    async def run(kind):
        started.append(kind)
        await asyncio.sleep(0.05)

    monkeypatch.setattr(arr_night, "run", run)

    async def scenario():
        await arr_night.tick("radarr")
        await arr_night.tick("radarr")  # déjà en cours : rien de plus
        await asyncio.sleep(0.1)
        await arr_night.tick("radarr")  # terminée : relancée (run décide ensuite s'il y a une nuit à faire)
        await asyncio.sleep(0.1)

    asyncio.run(scenario())
    assert started == ["radarr", "radarr"]


def test_a_pass_interrupted_by_a_restart_is_no_longer_running():
    arr_night._update_state("sonarr", lambda s: {**s, "night": "2026-12-09", "running": "2026-12-09T00:01:00"})
    arr_night.clear_running()
    state = arr_night.load_state()["sonarr"]
    assert arr_night.journal("sonarr")["running"] is None and "night" not in state  # à reprendre si la plage dure encore
    assert state["progress"]["night"] == "2026-12-09" and len(state["progress"]["restarts"]) == 1


class Killed(Exception):
    """Le conteneur s'arrête en pleine passe."""


def _arr(monkeypatch, movies, message="Completed. 1 reports downloaded.", kill_at=None):
    fake = FakeArr({("GET", "/movie"): movies, ("GET", "/queue"): {"records": []}}, message=message)

    async def req(self, method, path, params=None, json=None, timeout=None):
        if kill_at is not None and method == "POST" and path == "/command" and len(fake.commands) == kill_at:
            raise Killed()
        return await fake(method, path, params, json, timeout)

    monkeypatch.setattr(ArrClient, "_req", req)
    return fake


def test_a_restart_during_the_window_resumes_the_night_within_its_maximum(fresh, monkeypatch):  # noqa: F811
    setup_admin(client())
    _configure(enabled=True, max=3)
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    movies = [movie(i, f"Film {i}", digitalRelease=iso(-i * DAY)) for i in range(1, 6)]
    _arr(monkeypatch, movies, kill_at=2)
    with pytest.raises(Killed):
        asyncio.run(arr_night.run("radarr"))
    progress = arr_night.load_state()["radarr"]["progress"]  # écrit après chaque recherche
    assert [i["label"] for i in progress["items"]] == ["Film 1 (2026)", "Film 2 (2026)"] and progress["grabbed"] == 2
    arr_night.clear_running()  # démarrage suivant
    # Radarr a noté la recherche des deux premiers : ils ne sont plus candidats
    fake = _arr(monkeypatch, movies[2:])
    entry = asyncio.run(arr_night.run("radarr"))
    assert [c["movieIds"] for c in fake.commands] == [[3]]  # maximum 3 : une seule recherche de plus
    assert (entry["searched"], entry["grabbed"], entry["stop"], len(entry["restarts"])) == (3, 3, "max", 1)
    state = arr_night.load_state()["radarr"]
    assert "progress" not in state and state["running"] is None and state["night"] == "2026-12-09"
    assert asyncio.run(arr_night.run("radarr")) is None  # nuit faite
    with SessionLocal() as db:
        [n] = db.execute(select(Notification).where(Notification.kind == "download").execution_options(all_users=True)).scalars()
        assert n.message == "Recherche nocturne Radarr : 3 sorties envoyées au téléchargement"  # un seul résumé, toute la nuit


def test_a_restart_after_the_window_logs_the_night_as_interrupted(fresh, monkeypatch):  # noqa: F811
    setup_admin(client())
    _configure(enabled=True)
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    _arr(monkeypatch, [movie(i, f"Film {i}", digitalRelease=iso(-i * DAY)) for i in range(1, 4)], kill_at=1)
    with pytest.raises(Killed):
        asyncio.run(arr_night.run("radarr"))
    arr_night.clear_running()
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 7, 0))  # redémarré après la plage
    fake = _arr(monkeypatch, [])
    assert asyncio.run(arr_night.run("radarr")) is None and fake.commands == []
    [entry] = arr_night.journal("radarr")["log"]
    assert (entry["night"], entry["searched"], entry["grabbed"], entry["stop"]) == ("2026-12-09", 1, 1, "restart")
    assert "progress" not in arr_night.load_state()["radarr"]
    with SessionLocal() as db:
        [n] = db.execute(select(Notification).where(Notification.kind == "download").execution_options(all_users=True)).scalars()
        assert n.message == "Recherche nocturne Radarr : 1 sortie envoyée au téléchargement"
    # Le soir suivant, une nouvelle nuit
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 10, 0, 10))
    _arr(monkeypatch, [movie(9, "Film 9", digitalRelease=iso(-DAY))])
    assert asyncio.run(arr_night.run("radarr"))["night"] == "2026-12-10"


def test_waiting_requests_are_searched_every_night_interactively(monkeypatch, tmp_path):
    """Demande sans version qui convient : en tête chaque nuit, recherche interactive, raisons gardées, la source
    acceptée par Radarr envoyée ; sinon les mêmes sources passent aux reprises de SynCiné."""
    from app.services import arr_track, arr_why

    monkeypatch.setattr(arr_why, "_path", lambda: tmp_path / "arr_why.json")
    monkeypatch.setitem(arr_track.NO_MATCH, "radarr", {2})
    movies = [movie(1, "Autre", digitalRelease=iso(-3 * DAY)), movie(2, "Demandé", digitalRelease=iso(-30 * DAY), lastSearchTime=iso(-DAY))]
    found = [{"guid": "vost", "title": "Demande.VOSTFR", "rejections": ["Custom Formats VOSTFR have score -10000 below Movie's profile minimum 0"]},
             {"guid": "ok", "indexerId": 3, "title": "Demande.MULTi", "approved": True},
             {"guid": "ok2", "indexerId": 3, "title": "Demande.MULTi.2", "approved": True}]
    c, fake = _client(monkeypatch, "radarr", {("GET", "/movie"): movies, ("GET", "/queue"): {"records": []}, ("GET", "/release"): found})
    sent = []

    async def req(method, path, params=None, json=None, timeout=None):
        if method == "POST" and path == "/release":
            sent.append(json)
            return {}
        return await fake(method, path, params, json, timeout)

    monkeypatch.setattr(c, "_req", req)
    items = asyncio.run(arr_night.candidates(c, 7))
    assert [(i["label"], i.get("interactive", False)) for i in items] == [("Demandé (2026)", True), ("Autre (2026)", False)]
    monkeypatch.setattr(arr_night, "_clock", lambda: datetime(2026, 12, 9, 0, 10))
    res = asyncio.run(arr_night.night_pass(c, {**arr_night.DEFAULTS["radarr"], "max": 1}, "2026-12-09"))
    assert res["items"] == [{"label": "Demandé (2026)", "status": "completed", "grabbed": 1, "interactive": True}]
    assert sent == [{"guid": "ok", "indexerId": 3, "movieId": 2}] and not fake.commands
    assert arr_why.of("radarr", 2)["counts"] == {"language": 1} and arr_why.of("radarr", 2)["accepted"] == 2

    # Rien d'accepté : les sources déjà trouvées passent aux reprises (pas de seconde recherche)
    fake.responses[("GET", "/release")] = found[:1]
    seen = []

    async def rescue(item, got):
        seen.append(got)
        return {"vost": 1}

    n, extra = asyncio.run(arr_night.interactive(c, items[0], rescue))
    assert (n, extra) == (0, {"vost": 1}) and seen == [found[:1]]
