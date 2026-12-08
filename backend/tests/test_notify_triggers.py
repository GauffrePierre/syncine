"""Quand prévenir : nouveaux épisodes (diffusion, plateformes, serveur Plex / Jellyfin) et titres de la watchlist (plateformes, serveur)."""

import asyncio
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from app import scheduler
from app.models import MediaState, Notification, UserSettings
from app.services.clock import utcnow
from tests.test_accounts import client, fresh, setup_admin  # noqa: F401 (fixture)

TODAY = date.today().isoformat()
NETFLIX = {"id": 8, "name": "Netflix", "logo": None}


class FakeTMDB:
    is_mock = False

    def __init__(self, on_netflix=()):
        self.on_netflix = set(on_netflix)

    async def _get(self, path, ttl=0, **params):
        return {"name": "Breaking Bad", "poster_path": None,
                "last_episode_to_air": {"air_date": TODAY, "season_number": 1, "episode_number": 2, "name": ""}}

    async def providers(self, media_type, tmdb_id, fresh=False):
        return {"flatrate": [NETFLIX]} if tmdb_id in self.on_netflix else {}


class FakePlex:
    async def index(self):
        return {("movie", 603): {"id": 603}}

    async def library(self):
        return [{"media_type": "tv", "id": 1396, "rating_key": "77", "title": "Breaking Bad"}]

    async def recent_episodes(self, days=2):
        return [{"show_key": "77", "season": 1, "episode": n, "added_at": 0} for n in (3, 4, 5)]


class FakeJellyfin(FakePlex):
    label = "Jellyfin"

    async def library(self):
        return [{"media_type": "tv", "id": 1396, "rating_key": "jf-show", "title": "Breaking Bad"}]

    async def recent_episodes(self, days=2):
        return [{"show_key": "jf-show", "season": 2, "episode": 1, "added_at": "2026-11-09T08:00:00Z"}]


def _ctx(db, via_ep=None, via_movie=None, platforms=(), tmdb=None, plex=None, jellyfin=None):
    s = db.get(UserSettings, 1)
    s.notify_episode_via = __import__("json").dumps(via_ep or ["air"])
    s.notify_movie_via = __import__("json").dumps(via_movie or ["platforms"])
    db.commit()
    return SimpleNamespace(db=db, settings=s, platforms=list(platforms), tmdb=tmdb or FakeTMDB(), plex=plex, media=plex or jellyfin)


def _messages(db):
    return sorted(n.message for n in db.query(Notification).all())


def test_settings_round_trip(fresh):  # noqa: F811
    admin = client()
    setup_admin(admin)
    s = admin.get("/api/settings").json()
    assert s["notify_episode_via"] == ["air"] and s["notify_movie_via"] == ["platforms"]
    s = admin.put("/api/settings", json={"notify_episode_via": ["plex", "platforms"], "notify_movie_via": ["plex"]}).json()
    assert s["notify_episode_via"] == ["platforms", "plex"] and s["notify_movie_via"] == ["plex"]
    assert admin.put("/api/settings", json={"notify_episode_via": ["sms"]}).status_code == 422
    assert s["notify_episode_when"] == ["each"]
    assert admin.put("/api/settings", json={"notify_episode_when": ["last", "first"]}).json()["notify_episode_when"] == ["first", "last"]
    assert admin.put("/api/settings", json={"notify_episode_when": ["parfois"]}).status_code == 422


def test_episode_triggers(db, monkeypatch):
    monkeypatch.setattr(scheduler, "stream_providers", lambda p: p.get("flatrate", []))
    db.add(MediaState(tmdb_id=1396, media_type="tv", watchlist_sources='["local"]'))
    db.commit()
    # Seulement « sur mes plateformes » : rien tant que la série n'y est pas
    asyncio.run(scheduler.episodes_one(_ctx(db, ["platforms"], platforms=[8])))
    assert _messages(db) == []
    asyncio.run(scheduler.episodes_one(_ctx(db, ["platforms"], platforms=[8], tmdb=FakeTMDB(on_netflix={1396}))))
    assert _messages(db) == ["Nouvel épisode de Breaking Bad sur Netflix : S01E02"]
    # Ajouté sur Plex
    asyncio.run(scheduler.episodes_one(_ctx(db, ["plex"], plex=FakePlex())))
    assert "Nouvel épisode de Breaking Bad sur Plex : S01E03 → S01E05" in _messages(db)  # regroupés
    # Pas de doublon au passage suivant
    asyncio.run(scheduler.episodes_one(_ctx(db, ["plex"], plex=FakePlex())))
    assert len(_messages(db)) == 2


def test_watchlist_title_added_on_plex(db):
    db.add(MediaState(tmdb_id=603, media_type="movie", title="Matrix", watchlist_sources='["local"]', availability_checked_at=utcnow() - timedelta(days=1)))
    db.commit()
    ctx = _ctx(db, via_movie=["plex"], plex=FakePlex())
    asyncio.run(scheduler.availability_one(ctx))
    assert _messages(db) == ["Matrix est maintenant disponible sur Plex"]
    asyncio.run(scheduler.availability_one(ctx))
    assert len(_messages(db)) == 1


def test_jellyfin_server_triggers(db):
    db.add(MediaState(tmdb_id=1396, media_type="tv", watchlist_sources='["local"]'))
    db.add(MediaState(tmdb_id=603, media_type="movie", title="Matrix", watchlist_sources='["local"]', availability_checked_at=utcnow() - timedelta(days=1)))
    db.commit()
    # « Ajouté sur le serveur » vaut aussi pour Jellyfin / Emby, avec le nom du serveur
    asyncio.run(scheduler.episodes_one(_ctx(db, ["plex"], jellyfin=FakeJellyfin())))
    asyncio.run(scheduler.availability_one(_ctx(db, via_movie=["plex"], jellyfin=FakeJellyfin())))
    assert _messages(db) == ["Matrix est maintenant disponible sur Jellyfin", "Nouvel épisode de Breaking Bad sur Jellyfin : S02E01"]


def test_watchlist_title_notified_once(db, monkeypatch):
    """Une alerte à l'arrivée du titre, pas une par plateforme ajoutée ensuite ; de nouveau après une absence totale."""
    monkeypatch.setattr(scheduler, "stream_providers", lambda p: p.get("flatrate", []))
    db.add(MediaState(tmdb_id=603, media_type="movie", title="Matrix", watchlist_sources='["local"]', availability_checked_at=utcnow() - timedelta(days=1)))
    db.commit()
    nowhere, netflix = FakeTMDB(), FakeTMDB(on_netflix={603})
    asyncio.run(scheduler.availability_one(_ctx(db, via_movie=["platforms"], platforms=[8], tmdb=nowhere)))
    assert _messages(db) == []
    asyncio.run(scheduler.availability_one(_ctx(db, via_movie=["platforms"], platforms=[8], tmdb=netflix)))
    assert _messages(db) == ["Matrix est maintenant disponible sur Netflix"]
    # Arrive aussi sur Plex : déjà disponible, pas de deuxième alerte
    asyncio.run(scheduler.availability_one(_ctx(db, via_movie=["platforms", "plex"], platforms=[8], tmdb=netflix, plex=FakePlex())))
    assert len(_messages(db)) == 1
    # Plus disponible nulle part, puis de retour : nouvelle alerte
    asyncio.run(scheduler.availability_one(_ctx(db, via_movie=["platforms"], platforms=[8], tmdb=nowhere)))
    asyncio.run(scheduler.availability_one(_ctx(db, via_movie=["platforms"], platforms=[8], tmdb=netflix)))
    assert len(_messages(db)) == 2


def test_jellyfin_recent_episodes(monkeypatch):
    from datetime import timezone

    from app.services.jellyfin_client import JellyfinClient

    now = datetime.now(timezone.utc)
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.0000000Z")  # noqa: E731

    async def fake_req(self, method, path, ttl=0, token=None, json=None, **params):
        assert path == "/Items" and params["IncludeItemTypes"] == "Episode" and params["SortBy"] == "DateCreated"
        return {"Items": [
            {"SeriesId": "s1", "ParentIndexNumber": 1, "IndexNumber": 4, "DateCreated": iso(now - timedelta(hours=3))},
            {"SeriesId": "s1", "ParentIndexNumber": 1, "IndexNumber": 3, "DateCreated": iso(now - timedelta(days=5))},
        ]}

    monkeypatch.setattr(JellyfinClient, "_req", fake_req)
    eps = asyncio.run(JellyfinClient("http://jf.test", "k", "u1").recent_episodes(days=2))
    assert [(e["show_key"], e["season"], e["episode"]) for e in eps] == [("s1", 1, 4)]


class SeasonTMDB(FakeTMDB):
    """Dernier épisode diffusé aujourd'hui : numéro, nombre d'épisodes de la saison, date de sortie de la saison."""

    def __init__(self, episode, count, season_air="2026-01-01", episode_type="standard"):
        super().__init__()
        self.episode, self.count, self.season_air, self.episode_type = episode, count, season_air, episode_type

    async def _get(self, path, ttl=0, **params):
        return {"name": "Breaking Bad", "poster_path": None,
                "seasons": [{"season_number": 1, "episode_count": self.count, "air_date": self.season_air}],
                "last_episode_to_air": {"air_date": TODAY, "season_number": 1, "episode_number": self.episode, "name": "", "episode_type": self.episode_type}}


def _when(db, when, tmdb, via=("air",), plex=None):
    from app.models import Notification as N

    db.query(N).delete()
    db.commit()
    s = db.get(UserSettings, 1)
    s.notify_episode_when = __import__("json").dumps(when)
    db.commit()
    asyncio.run(scheduler.episodes_one(_ctx(db, list(via), tmdb=tmdb, plex=plex)))
    return _messages(db)


def test_which_episodes_to_notify(db):
    db.add(MediaState(tmdb_id=1396, media_type="tv", watchlist_sources='["local"]'))
    db.commit()
    assert db.get(UserSettings, 1).episode_when == ["each"]  # par défaut : chaque épisode
    middle = SeasonTMDB(episode=2, count=8)
    assert _when(db, ["each"], middle) == ["Nouvel épisode de Breaking Bad : S01E02"]
    assert _when(db, ["first"], middle) == [] and _when(db, ["last"], middle) == [] and _when(db, ["season"], middle) == []
    assert _when(db, ["first"], SeasonTMDB(episode=1, count=8)) == ["Premier épisode de la saison 1 de Breaking Bad : S01E01"]
    finale = SeasonTMDB(episode=8, count=8)
    assert _when(db, ["last"], finale) == ["Dernier épisode de la saison 1 de Breaking Bad : S01E08"]
    assert _when(db, ["season"], finale) == ["Saison 1 de Breaking Bad complète : 8 épisodes"]
    assert _when(db, ["first", "last"], finale) == ["Dernier épisode de la saison 1 de Breaking Bad : S01E08"]
    # Finale annoncée par TMDB même si le nombre d'épisodes n'est pas à jour
    assert _when(db, ["last"], SeasonTMDB(episode=6, count=10, episode_type="finale")) == ["Dernier épisode de la saison 1 de Breaking Bad : S01E06"]
    # Saison sortie d'un coup (tous les épisodes le même jour) : c'est à la fois son premier et son dernier épisode
    binge = SeasonTMDB(episode=10, count=10, season_air=TODAY)
    assert _when(db, ["first"], binge) == ["Premier épisode de la saison 1 de Breaking Bad : S01E01"]
    assert _when(db, ["season"], binge) == ["Saison 1 de Breaking Bad complète : 10 épisodes"]


def test_which_episodes_added_on_the_server(db):
    db.add(MediaState(tmdb_id=1396, media_type="tv", watchlist_sources='["local"]'))
    db.commit()
    plex = FakePlex()  # épisodes 3, 4 et 5 ajoutés
    assert _when(db, ["first"], SeasonTMDB(episode=5, count=5), via=("plex",), plex=plex) == []
    assert _when(db, ["last"], SeasonTMDB(episode=5, count=5), via=("plex",), plex=plex) == ["Dernier épisode de la saison 1 de Breaking Bad sur Plex : S01E05"]
    assert _when(db, ["season"], SeasonTMDB(episode=5, count=5), via=("plex",), plex=plex) == ["Saison 1 de Breaking Bad complète sur Plex : 5 épisodes"]
    assert _when(db, ["last"], SeasonTMDB(episode=5, count=10), via=("plex",), plex=plex) == []
