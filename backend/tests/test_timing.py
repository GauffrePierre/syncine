"""Requêtes lentes notées dans les journaux : chemin seul, jamais les paramètres (texte cherché…)."""

import logging

import app.main as main
from tests.test_accounts import client, fresh, setup_admin  # noqa: F401 (fixture)


def test_slow_requests_are_logged_without_their_parameters(fresh, monkeypatch, caplog):  # noqa: F811
    admin = client()
    setup_admin(admin)
    monkeypatch.setattr(main, "SLOW_REQUEST", -1)  # tout est « lent »
    with caplog.at_level(logging.WARNING, logger="app.timing"):
        admin.get("/api/search?q=secret-recherche")
    lines = [r.getMessage() for r in caplog.records if r.name == "app.timing"]
    assert lines and lines[0].startswith("Requête lente : GET /api/search ")
    assert all("secret" not in line for line in lines)


def test_fast_requests_are_not_logged(fresh, caplog):  # noqa: F811
    with caplog.at_level(logging.WARNING, logger="app.timing"):
        client().get("/api/health")
    assert not [r for r in caplog.records if r.name == "app.timing"]
