"""Cache des réponses TMDB sur disque : survit au cache mémoire, réponse périmée servie puis rafraîchie."""

import asyncio
import time

import httpx
import pytest

from app.services import disk_cache, tmdb_client
from app.services.cache import MISS, TTLCache, cache


@pytest.fixture(autouse=True)
def empty_caches():
    cache.clear()
    disk_cache.clear()
    yield
    cache.clear()
    disk_cache.clear()


def test_fresh_stale_and_too_old_entries(monkeypatch):
    disk_cache.set(("tmdb", "k", "/movie/1"), {"id": 1}, 3600)
    assert disk_cache.get(("tmdb", "k", "/movie/1")) == ({"id": 1}, True)
    now = time.time()
    monkeypatch.setattr(disk_cache.time, "time", lambda: now + 3600 + 10)  # durée de vie passée
    assert disk_cache.get(("tmdb", "k", "/movie/1")) == ({"id": 1}, False)
    monkeypatch.setattr(disk_cache.time, "time", lambda: now + 3600 + disk_cache.MAX_STALE + 10)  # bien trop vieille
    assert disk_cache.get(("tmdb", "k", "/movie/1")) is None
    assert disk_cache.prune() == 1


class FakeHttp:
    def __init__(self):
        self.calls = []

    async def get(self, url, params=None, headers=None):
        self.calls.append(url)
        return httpx.Response(200, json={"id": int(url.rsplit("/", 1)[1]), "title": f"v{len(self.calls)}"})


def _client(monkeypatch) -> tuple[tmdb_client.TMDBClient, FakeHttp]:
    fake = FakeHttp()
    monkeypatch.setattr(tmdb_client, "http", lambda: fake)
    return tmdb_client.TMDBClient("cle-de-test"), fake


def test_answer_survives_the_memory_cache(monkeypatch):
    c, fake = _client(monkeypatch)
    assert asyncio.run(c._get("/movie/603", ttl=86400))["title"] == "v1"
    cache.clear()  # redémarrage, ou réponse sortie du cache mémoire
    assert asyncio.run(c._get("/movie/603", ttl=86400))["title"] == "v1"
    assert len(fake.calls) == 1


def test_short_lived_answers_stay_in_memory_only(monkeypatch):
    c, fake = _client(monkeypatch)
    asyncio.run(c._get("/movie/603", ttl=600))
    cache.clear()
    asyncio.run(c._get("/movie/603", ttl=600))
    assert len(fake.calls) == 2


def test_stale_answer_is_served_at_once_then_refreshed(monkeypatch):
    c, fake = _client(monkeypatch)
    asyncio.run(c._get("/movie/603", ttl=86400))
    cache.clear()
    now = time.time()
    monkeypatch.setattr(disk_cache.time, "time", lambda: now + 86400 + 60)

    async def stale_then_refresh():
        first = await c._get("/movie/603", ttl=86400)  # tout de suite, sans attendre TMDB
        assert len(fake.calls) == 1
        await asyncio.gather(*tmdb_client._tasks)
        return first

    assert asyncio.run(stale_then_refresh())["title"] == "v1"
    assert len(fake.calls) == 2  # rafraîchie en arrière-plan
    assert disk_cache.get(("tmdb", c._keyhash, "/movie/603", (("language", "fr-FR"),)))[0]["title"] == "v2"


def test_unreadable_cache_file_falls_back_to_tmdb(monkeypatch):
    c, fake = _client(monkeypatch)
    disk_cache.reset()
    monkeypatch.setattr(disk_cache, "_db", lambda: None)  # fichier impossible à ouvrir
    assert asyncio.run(c._get("/movie/603", ttl=86400))["title"] == "v1"
    cache.clear()
    assert asyncio.run(c._get("/movie/603", ttl=86400))["title"] == "v2"


def test_memory_cache_keeps_recently_used_entries_and_can_spare_a_service():
    small = TTLCache(maxsize=2)
    small.set(("tmdb", 1), "a", 60)
    small.set(("tmdb", 2), "b", 60)
    small.get(("tmdb", 1))  # servie récemment
    small.set(("plex", 3), "c", 60)  # place faite : la moins récemment servie part
    assert small.get(("tmdb", 2)) is MISS and small.get(("tmdb", 1)) == "a"
    small.clear(keep=("tmdb",))
    assert small.get(("tmdb", 1)) == "a" and small.get(("plex", 3)) is MISS


# --- Limites de TMDB -------------------------------------------------------------------------


def test_requests_are_paced_below_tmdb_limits(monkeypatch):
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr(tmdb_client.asyncio, "sleep", fake_sleep)
    pace = tmdb_client._Pace(10)

    async def burst():
        for _ in range(5):
            await pace.wait()

    asyncio.run(burst())
    # 5 requêtes d'un coup à 10 par seconde : 0,1 s d'écart entre chacune, la dernière part 0,4 s après la première
    assert [round(s, 1) for s in slept] == [0.1, 0.2, 0.3, 0.4]


class Busy(FakeHttp):
    """TMDB répond une fois « trop de requêtes » (Retry-After: 1), puis normalement."""

    async def get(self, url, params=None, headers=None):
        self.calls.append(url)
        if len(self.calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"id": 603})


def test_too_many_requests_waits_then_tries_once_more(monkeypatch):
    fake = Busy()
    monkeypatch.setattr(tmdb_client, "http", lambda: fake)
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr(tmdb_client.asyncio, "sleep", fake_sleep)
    assert asyncio.run(tmdb_client.TMDBClient("cle")._get("/movie/603", ttl=60)) == {"id": 603}
    assert len(fake.calls) == 2 and 1 in slept


def test_background_work_uses_the_slower_pace(monkeypatch):
    c, fake = _client(monkeypatch)
    used = []
    monkeypatch.setattr(tmdb_client._background_pace, "wait", lambda: _record(used, "fond"))
    monkeypatch.setattr(tmdb_client._pace, "wait", lambda: _record(used, "global"))

    async def page_then_background():
        await c._get("/movie/1", ttl=60)
        tmdb_client.background.set(True)
        await c._get("/movie/2", ttl=60)

    asyncio.run(page_then_background())
    assert used == ["global", "fond", "global"]


async def _record(used, name):
    used.append(name)


# --- Profil de goûts et bibliothèque Plex ----------------------------------------------------


def test_taste_features_come_back_from_disk_with_numeric_ids(monkeypatch):
    from types import SimpleNamespace

    from app.services import taste

    calls = []

    async def features_raw(media_type, tmdb_id):
        calls.append(tmdb_id)
        return {"genres": [{"id": 18}], "credits": {"crew": [{"id": 7, "job": "Director", "name": "Réal"}], "cast": [{"id": 3, "name": "Actrice"}]}}

    ctx = SimpleNamespace(tmdb=SimpleNamespace(features_raw=features_raw))
    first = asyncio.run(taste.features(ctx, "movie", 1))
    cache.clear()  # redémarrage
    again = asyncio.run(taste.features(ctx, "movie", 1))
    assert again == first and again["makers"] == {7: "Réal"} and again["cast"] == {3: "Actrice"} and calls == [1]


def test_plex_library_is_served_at_once_then_reloaded_in_background(monkeypatch):
    from app.services import plex_client

    c = plex_client.PlexClient("http://plex.test:32400", "jeton")
    loads = []

    async def sections():
        return [{"id": "1", "type": "movie"}]

    async def identity():
        return {"machine_id": "m"}

    async def get(path, ttl=0, **params):
        loads.append(path)
        return {"Metadata": []}

    monkeypatch.setattr(c, "sections", sections)
    monkeypatch.setattr(c, "identity", identity)
    monkeypatch.setattr(c, "_get", get)

    async def scenario():
        await c.library()
        assert len(loads) == 1
        await c.library()  # encore fraîche : rien
        assert len(loads) == 1
        key = ("plex", "library", c.url, c._ns)
        fetched, items = cache.get(key)
        cache.set(key, (fetched - plex_client.LIBRARY_FRESH - 1, items), 60)  # vieille de plus de 10 min
        assert await c.library() == items and len(loads) == 1  # servie tout de suite
        await asyncio.gather(*plex_client._tasks)
        assert len(loads) == 2  # relue en arrière-plan

    asyncio.run(scenario())
