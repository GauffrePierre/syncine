"""La suite d'une série après une source choisie à la main : télécharger le reste, ou s'arrêter à cette saison."""

import asyncio
import copy

from app.services.arr_client import ArrClient
from tests.test_accounts import client, fresh, member, setup_admin  # noqa: F401 (fixture)

SERIES = {"id": 9, "tvdbId": 4242, "monitored": True, "monitorNewItems": "all", "seasons": [
    {"seasonNumber": 0, "monitored": False, "statistics": {"episodeFileCount": 0}},
    {"seasonNumber": 1, "monitored": True, "statistics": {"episodeFileCount": 10}},
    {"seasonNumber": 2, "monitored": True, "statistics": {"episodeFileCount": 0}},
    {"seasonNumber": 3, "monitored": True, "statistics": {"episodeFileCount": 2}},
]}


def _sonarr(monkeypatch):
    c = ArrClient("sonarr", "http://sonarr.test", "cle")
    calls = []

    async def req(method, path, params=None, json=None, timeout=None):
        calls.append((method, path, copy.deepcopy(json)))
        return [copy.deepcopy(SERIES)] if (method, path) == ("GET", "/series") else {}

    monkeypatch.setattr(c, "_req", req)
    return c, calls


def test_stop_at_this_season_keeps_only_it_and_the_seasons_with_files(monkeypatch):
    c, calls = _sonarr(monkeypatch)
    asyncio.run(c.follow_rest(4242, 1, download=False))
    [put] = [x for x in calls if x[0] == "PUT"]
    assert {s["seasonNumber"]: s["monitored"] for s in put[2]["seasons"]} == {0: False, 1: True, 2: False, 3: True}
    assert put[2]["monitorNewItems"] == "none" and not any(x[1] == "/command" for x in calls)  # rien n'est cherché


def test_download_the_rest_monitors_every_season_and_searches(monkeypatch):
    c, calls = _sonarr(monkeypatch)
    asyncio.run(c.follow_rest(4242, 1, download=True))
    put = next(x for x in calls if x[0] == "PUT")
    assert {s["seasonNumber"]: s["monitored"] for s in put[2]["seasons"]} == {0: False, 1: True, 2: True, 3: True}
    assert put[2]["monitorNewItems"] == "all"
    assert ("POST", "/command", {"name": "SeriesSearch", "seriesId": 9}) in calls


def test_only_the_main_admin_chooses(fresh):  # noqa: F811
    admin = client()
    setup_admin(admin)
    alice = member(admin)
    assert alice.post("/api/arr/title/tv/1/rest", json={"season": 1, "download": True}).status_code == 403
