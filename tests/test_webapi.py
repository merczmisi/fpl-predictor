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


def test_league_bench_summary_endpoint(monkeypatch, tmp_path):
    """Test /league/bench-summary returns cached bench data."""
    monkeypatch.setenv("FPL_AUTH_DISABLED", "1")
    
    from webapi.app import app
    with patch("webapi.app.load_league_bench_summary") as mock_load:
        mock_load.return_value = {
            7: {101: 12, 102: 8},
            8: {101: 15},
        }
        client = TestClient(app)
        response = client.get("/league/bench-summary?league_id=55")
    
    assert response.status_code == 200
    data = response.json()
    assert "data" in data
    assert data["data"] == {
        "7": {"101": 12, "102": 8},
        "8": {"101": 15},
    }


def test_league_bench_summary_empty_league(monkeypatch, tmp_path):
    """Test /league/bench-summary returns empty data for league with no bench points."""
    monkeypatch.setenv("FPL_AUTH_DISABLED", "1")
    
    db_path = tmp_path / "cache.sqlite"
    storage._ensure_expected_points_schema(storage._get_connection(db_path))
    
    with patch("fpl_draft.storage.DEFAULT_DB_PATH", str(db_path)):
        from webapi.app import app
        client = TestClient(app)
        response = client.get("/league/bench-summary?league_id=99")
    
    assert response.status_code == 200
    data = response.json()
    assert data["data"] == {}

