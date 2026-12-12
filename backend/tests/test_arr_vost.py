"""Reportages en VOSTFR (services/arr_vost.py) : passé le délai réglé, une source VOSTFR refusée seulement pour sa
langue est prise, le score des formats recalculé sans les formats de langue ; jamais une VO sans sous-titres, ni une
source refusée pour une autre raison (taille, qualité)."""

import asyncio
import re
from datetime import timedelta

import pytest

from app.services import arr_night, arr_vost
from app.services.arr_client import ArrClient
from app.services.clock import utcnow

DAY = timedelta(days=1)
LANG = "French is wanted, but found English"
FORMATS = {"VOSTFR": -10000, "Langue insuffisante": -10000, "MULTi": 100, "Équipe GL0P": 1000}


def iso(delta: timedelta) -> str:
    return (utcnow() + delta).isoformat() + "Z"


def formats_of(title: str) -> list[str]:
    """Comme les formats de Pierre : VOSTFR, langue insuffisante (ni MULTi ni VF), MULTi, équipe GL0P."""
    out = []
    if re.search(r"\b(VOSTFR|VOST|SUBFRENCH|STFR)\b", title, re.I):
        out.append("VOSTFR")
    multi, vf = re.search(r"\bMULTI\b", title, re.I), re.search(r"\b(FRENCH|VFF|VF)\b", title, re.I)
    if not multi and not vf:
        out.append("Langue insuffisante")
    if multi:
        out.append("MULTi")
    if title.endswith("-GL0P"):
        out.append("Équipe GL0P")
    return out


def rel(guid, title, extra=(), weight=1101, seeders=100, **kw):
    score = sum(FORMATS[f] for f in formats_of(title))
    reasons = [f"Custom Formats X have score {score} below Movie's profile minimum 0"] if score < 0 else []
    return {"guid": guid, "indexerId": 1, "title": title, "customFormatScore": score, "qualityWeight": weight, "seeders": seeders,
            "protocol": "torrent", "approved": False, "rejections": reasons + [LANG] + list(extra), **kw}


class Arr:
    def __init__(self, releases, episodes=()):
        self.releases, self.episodes = releases, list(episodes)
        self.grabbed: list[dict] = []

    async def __call__(self, method, path, params=None, json=None, timeout=None):
        if method == "POST" and path == "/release":
            self.grabbed.append(json)
            return {}
        if path.startswith("/qualityprofile/"):
            return {"minFormatScore": 0, "formatItems": [{"name": k, "score": v} for k, v in FORMATS.items()]}
        if path == "/release":
            return self.releases
        if path == "/parse":
            return {"customFormats": [{"name": n} for n in formats_of(params["title"])]}
        if path == "/episode":
            return self.episodes
        if path == "/queue":
            return {"records": []}
        raise AssertionError(path)


def _client(monkeypatch, kind, fake) -> ArrClient:
    c = ArrClient(kind, "http://arr.test", "cle")
    monkeypatch.setattr(c, "_req", fake)
    return c


DOC = "You.Can.See.Everything.2026"


def test_a_documentary_gets_the_best_vostfr_source(monkeypatch):
    fake = Arr([
        rel("vo", f"{DOC}.1080p.WEB-NOSUBS"),  # VO sans sous-titres français : jamais
        rel("big", f"{DOC}.DOC.VOSTFR.1080p.WEB-CHORTLE", extra=["12.0 GB is larger than maximum allowed 6.0 GB"]),
        rel("4k", f"{DOC}.VOSTFR.2160p.WEB-SpK79", extra=["WEBRip-2160p is not wanted in profile"]),
        rel("dead", f"{DOC}.VOSTFR.1080p.WEB-GL0P", seeders=0),
        rel("bat", f"{DOC}.VOSTFR.1080p.WEBRip.x264-BATGirl", seeders=552),
        rel("gl0p", f"{DOC}.DOC.VOSTFR.1080p.WEBRip.x265-GL0P", seeders=236),  # +1000 sans les formats de langue
    ])
    sent = asyncio.run(arr_vost.movie(_client(monkeypatch, "radarr", fake), {"id": 2719, "title": "You Can See Everything", "qualityProfileId": 1}))
    assert sent == [f"{DOC}.DOC.VOSTFR.1080p.WEBRip.x265-GL0P"]
    assert fake.grabbed == [{"guid": "gl0p", "indexerId": 1, "movieId": 2719}]


def test_nothing_when_only_other_rejections_remain(monkeypatch):
    fake = Arr([rel("big", f"{DOC}.VOSTFR.1080p-X", extra=["12.0 GB is larger than maximum allowed 6.0 GB"])])
    assert asyncio.run(arr_vost.movie(_client(monkeypatch, "radarr", fake), {"id": 1, "qualityProfileId": 1})) == []
    assert not fake.grabbed


def doc_movie(mid, title, **kw):
    return {"id": mid, "title": title, "year": 2026, "monitored": True, "hasFile": False, "isAvailable": True, "qualityProfileId": 1,
            "minimumAvailability": "released", "genres": ["Documentary"], **kw}


def test_a_documentary_due_for_vostfr_since_its_last_search_goes_first(monkeypatch):
    class Movies:
        async def __call__(self, method, path, params=None, json=None, timeout=None):
            if path == "/queue":
                return {"records": []}
            return [
                doc_movie(1, "Fiction", genres=["Drama"], digitalRelease=iso(-18 * DAY), lastSearchTime=iso(-2 * DAY)),
                doc_movie(2, "Reportage", digitalRelease=iso(-18 * DAY), added=iso(-7 * DAY), lastSearchTime=iso(-7 * DAY)),
                doc_movie(3, "Reportage récent", digitalRelease=iso(-DAY), added=iso(-DAY), lastSearchTime=iso(-DAY)),
                doc_movie(4, "Reportage déjà cherché en VOSTFR", digitalRelease=iso(-18 * DAY), added=iso(-7 * DAY), lastSearchTime=iso(-DAY)),
            ]

    c = _client(monkeypatch, "radarr", Movies())
    items = asyncio.run(arr_night.candidates(c, 7, 72))
    assert [(i["label"].split(" (")[0], i["vost"]) for i in items] == [("Reportage", True)]  # 72 h après l'ajout, pas cherché depuis
    off = asyncio.run(arr_night.candidates(c, 7, 0))
    assert off == []  # réglage coupé : les reportages attendent comme les autres (cherchés il y a moins de 7 jours)


def test_the_night_falls_back_to_vostfr_for_a_due_documentary(monkeypatch):
    seen = []

    async def movie(client, m, found=None):
        seen.append(m["id"])
        return ["You.Can.See.Everything.VOSTFR-GL0P"]

    monkeypatch.setattr(arr_vost, "movie", movie)
    run = arr_night.fallback(ArrClient("radarr", "http://arr.test", "cle"))
    assert asyncio.run(run({"label": "Fiction", "vost": False, "movie": {"id": 1}})) == {}
    assert asyncio.run(run({"label": "Reportage", "vost": True, "movie": {"id": 2719}})) == {"vost": 1}
    assert seen == [2719]


@pytest.mark.parametrize("whole", [True, False])
def test_a_documentary_series_gets_a_vostfr_season_or_episodes(monkeypatch, whole):
    eps = [{"id": 500 + n, "seasonNumber": 1, "episodeNumber": n, "monitored": True, "hasFile": not whole and n == 1, "airDateUtc": iso(-5 * DAY)}
           for n in (1, 2, 3)]
    fake = Arr([
        rel("pack", "Docu.S01.VOSTFR.1080p.WEB-GL0P", fullSeason=True, seasonNumber=1, mappedSeasonNumber=1),
        rel("e2", "Docu.S01E02.VOSTFR.1080p.WEB-GL0P", fullSeason=False, seasonNumber=1, mappedSeasonNumber=1, mappedEpisodeNumbers=[2]),
        rel("e3", "Docu.S01E03.VOSTFR.1080p.WEB-X", fullSeason=False, seasonNumber=1, mappedSeasonNumber=1, mappedEpisodeNumbers=[3]),
    ], eps)
    asyncio.run(arr_vost.season(_client(monkeypatch, "sonarr", fake), {"id": 7, "title": "Docu", "qualityProfileId": 4}, 1))
    assert [g["guid"] for g in fake.grabbed] == (["pack"] if whole else ["e2", "e3"])
    assert all(g["seriesId"] == 7 for g in fake.grabbed)
