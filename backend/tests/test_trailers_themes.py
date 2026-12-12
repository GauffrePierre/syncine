"""Extraits vidéo et thèmes musicaux : bande-annonce seule d'un titre, thème Plex relayé (jamais le jeton, seulement
un chemin de thème), réglages par compte activés par défaut."""

import asyncio

import pytest

from app.database import SessionLocal
from app.models import UserSettings
from app.services import tmdb_client
from app.services.errors import ServiceError
from app.services.plex_client import PlexClient
from tests.test_accounts import client, fresh, link_plex, member, setup_admin  # noqa: F401 (fixture)


def test_trailer_alone_for_a_tile(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    assert admin.get("/api/tmdb/movie/603/trailer").json() == {"key": None}  # sans clé TMDB : rien, sans erreur

    async def detail_raw(self, media_type, tmdb_id):
        return {"videos": {"results": [
            {"site": "YouTube", "type": "Teaser", "key": "teaser"},
            {"site": "YouTube", "type": "Trailer", "key": "trailer-fr", "iso_639_1": "fr"},
        ]}}

    monkeypatch.setattr(tmdb_client.TMDBClient, "detail_raw", detail_raw)
    with SessionLocal() as db:
        db.get(UserSettings, 1).tmdb_api_key = "cle-tmdb"
        db.commit()
    assert admin.get("/api/tmdb/movie/603/trailer").json() == {"key": "trailer-fr"}


def test_trailer_and_theme_settings_are_per_account_and_on_by_default(fresh):  # noqa: F811
    admin = client()
    setup_admin(admin)
    alice = member(admin)
    s = alice.get("/api/settings").json()
    assert s["autoplay_trailers"] is True and s["play_themes"] is True
    alice.put("/api/settings", json={"play_themes": False, "autoplay_trailers": False})
    assert alice.get("/api/settings").json()["play_themes"] is False
    assert admin.get("/api/settings").json()["play_themes"] is True  # réglage de chacun


def test_theme_path_cannot_reach_another_resource():
    plex = PlexClient("http://plex.test:32400", "jeton")
    for path in ("/library/metadata/1/thumb/2", "/library/metadata/1/theme/2?X-Plex-Token=x", "/library/metadata/1/theme/../../identity",
                 "http://10.0.0.1/library/metadata/1/theme/2", "/identity", ""):
        with pytest.raises(ServiceError) as e:
            asyncio.run(plex.theme(path))
        assert e.value.status == 400


def test_theme_is_relayed_for_a_title_in_the_library(fresh, monkeypatch):  # noqa: F811
    admin = client()
    setup_admin(admin)
    link_plex(1)
    asked = []

    async def index(self):
        return {("tv", 1399): {"theme": "/library/metadata/42/theme/1700000000"}, ("tv", 7): {"theme": None}}

    async def theme(self, path):
        asked.append((path, self.token))
        return b"ID3-mp3", "audio/mpeg"

    monkeypatch.setattr(PlexClient, "index", index)
    monkeypatch.setattr(PlexClient, "theme", theme)
    r = admin.get("/api/plex/theme/tv/1399")
    assert r.status_code == 200 and r.content == b"ID3-mp3" and r.headers["content-type"] == "audio/mpeg"
    assert r.headers["content-security-policy"] == "sandbox" and "jeton" not in r.text
    assert asked == [("/library/metadata/42/theme/1700000000", "jeton-du-compte-1")]
    assert admin.get("/api/plex/theme/tv/7").status_code == 404  # pas de thème
    assert admin.get("/api/plex/theme/movie/1").status_code == 404  # pas dans la bibliothèque


def test_large_artwork_is_textless_and_high_definition():
    from app.services.tmdb_client import artwork, best_image

    backdrops = [
        {"file_path": "/titre.jpg", "iso_639_1": "en", "width": 3840, "vote_average": 9},  # avec le titre incrusté
        {"file_path": "/petite.jpg", "iso_639_1": None, "width": 1280, "vote_average": 8},
        {"file_path": "/hd.jpg", "iso_639_1": None, "width": 3840, "vote_average": 5.3},
        {"file_path": "/hd-mieux.jpg", "iso_639_1": None, "width": 1920, "vote_average": 5.6},
    ]
    assert best_image(backdrops, 1920) == "/hd-mieux.jpg"
    assert best_image([backdrops[0]], 1920) is None
    raw = {"backdrop_path": "/defaut.jpg", "images": {"backdrops": backdrops, "posters": [{"file_path": "/art.jpg", "iso_639_1": None, "width": 2000}]}}
    assert artwork(raw) == {"backdrop": "https://image.tmdb.org/t/p/original/hd-mieux.jpg", "poster_art": "https://image.tmdb.org/t/p/w780/art.jpg"}
    assert artwork({"backdrop_path": "/defaut.jpg"}) == {"backdrop": "https://image.tmdb.org/t/p/original/defaut.jpg", "poster_art": None}


def test_synopsis_in_the_users_language_else_english_with_the_original_beside():
    from app.services.tmdb_client import synopsis

    tr = {"translations": [{"iso_639_1": "en", "data": {"overview": "In English."}}, {"iso_639_1": "ko", "data": {"overview": "한국어 줄거리"}}]}
    assert synopsis({"overview": "En français.", "original_language": "ko", "translations": tr}, "fr") == {
        "overview": "En français.", "overview_version": "local", "overview_original": "한국어 줄거리"}
    # Pas traduit : l'anglais plutôt qu'un synopsis vide
    assert synopsis({"overview": "", "original_language": "ko", "translations": tr}, "fr")["overview"] == "In English."
    # Titre français vu en français : pas de VO à proposer
    assert synopsis({"overview": "Texte.", "original_language": "fr", "translations": tr}, "fr")["overview_original"] is None


def test_two_trailers_local_and_original():
    from app.services.tmdb_client import trailers

    videos = [
        {"site": "YouTube", "type": "Trailer", "key": "vo", "iso_639_1": "ko", "official": True},
        {"site": "YouTube", "type": "Trailer", "key": "vf", "iso_639_1": "fr"},
        {"site": "YouTube", "type": "Teaser", "key": "teaser-en", "iso_639_1": "en"},
    ]
    assert [(t["key"], t["version"]) for t in trailers(videos, "fr", "ko")] == [("vf", "local"), ("vo", "original")]
    assert [(t["key"], t["version"]) for t in trailers(videos, "fr", "fr")] == [("vf", "local")]  # film français
    assert [(t["key"], t["version"]) for t in trailers(videos[:1], "fr", "ko")] == [("vo", "original")]  # pas de VF : la VO seule
    assert trailers([], "fr", "ko") == []


def test_same_kind_of_trailer_prefers_high_definition():
    from app.services.tmdb_client import _pick_trailer

    videos = [
        {"site": "YouTube", "type": "Trailer", "key": "ancienne-360p", "iso_639_1": "fr", "size": 360},
        {"site": "YouTube", "type": "Trailer", "key": "hd", "iso_639_1": "fr", "size": 1080},
        {"site": "YouTube", "type": "Trailer", "key": "anglaise-4k", "iso_639_1": "en", "size": 2160, "official": True},
    ]
    assert _pick_trailer(videos, "fr")["key"] == "hd"  # la langue d'abord, puis la définition
