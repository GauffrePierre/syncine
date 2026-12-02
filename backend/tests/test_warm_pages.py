"""Pages lourdes calculées d'avance par le serveur (cache TMDB à jour avant qu'on les ouvre)."""

import asyncio

from app.database import SessionLocal
from app.models import User
from app.routers import media, tonight
from app.scheduler import warm_pages
from app.services import suggestions
from app.services.context import ctx_for
from tests.test_accounts import client, fresh, setup_admin  # noqa: F401 (fixture)


def test_heavy_pages_are_computed_and_one_failure_does_not_stop_the_others(fresh, monkeypatch):  # noqa: F811
    setup_admin(client())
    done = []

    async def fake_tonight(**kw):
        assert kw["seen"] == "unseen" and kw["media_type"] == "all"
        done.append("tonight")

    async def broken_highlights(ctx):
        raise RuntimeError("TMDB en panne")

    async def fake_suggestions(ctx, media_type, limit):
        done.append("suggestions")

    monkeypatch.setattr(tonight, "tonight", fake_tonight)
    monkeypatch.setattr(media, "highlights", broken_highlights)
    monkeypatch.setattr(suggestions, "suggestions", fake_suggestions)
    with SessionLocal() as db:
        failed = asyncio.run(warm_pages(ctx_for(db, db.get(User, 1))))
    assert done == ["tonight", "suggestions"] and failed == ["highlights"]
