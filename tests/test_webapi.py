import asyncio
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from fpl_draft import storage


def test_auth_status_reports_disabled_mode(monkeypatch):
    monkeypatch.setenv("FPL_AUTH_DISABLED", "1")

    from webapi.app import auth_status

    assert asyncio.run(auth_status()) == {"connected": True, "mode": "disabled"}


def test_auth_connect_reports_disabled_mode(monkeypatch):
    monkeypatch.setenv("FPL_AUTH_DISABLED", "1")

    from webapi.app import auth_connect

    assert asyncio.run(auth_connect()) == {"connected": True, "mode": "disabled"}


def test_resolve_public_team_discovers_one_league(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url == "https://draft.premierleague.com/api/entry/123/history":
                return DummyResponse({
                    "entry": {"id": 123, "name": "Alpha", "league_set": [55729]},
                })
            if url == "https://draft.premierleague.com/api/league/55729/details":
                return DummyResponse({
                    "league": {"id": 55729, "name": "Test League"},
                    "league_entries": [{"entry_id": 123, "entry_name": "Alpha"}],
                })
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get("/draft/resolve?entry_id=123")

    assert response.status_code == 200
    assert response.json() == {
        "entry_id": 123,
        "entry_name": "Alpha",
        "leagues": [{"league_id": 55729, "league_name": "Test League"}],
        "selected_league_id": 55729,
    }


def test_resolve_public_team_reports_membership_mismatch(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url == "https://draft.premierleague.com/api/entry/123/history":
                return DummyResponse({
                    "entry": {"id": 123, "name": "Alpha", "league_set": [55729]},
                })
            if url == "https://draft.premierleague.com/api/league/55729/details":
                return DummyResponse({
                    "league": {"id": 55729, "name": "Test League"},
                    "league_entries": [{"entry_id": 456, "entry_name": "Beta"}],
                })
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get(
        "/draft/resolve?entry_id=123&league_id=55729"
    )

    assert response.status_code == 422
    assert "is not a member" in response.json()["detail"]


class DummyResponse:
    def __init__(self, payload):
        self.payload = payload
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


