import asyncio

import pytest
import requests
from fastapi import HTTPException

from fpl_draft import api, storage
from fpl_draft.league_predictions import league_expected_points


def league():
    return {
        "league": {"draft_dt": "2026-08-18T19:30:00Z"},
        "league_entries": [
            {"id": 101, "entry_id": 1001},
            {"id": 102, "entry_id": 1002},
        ],
        "matches": [
            {"event": 7, "finished": True, "league_entry_1": 101, "league_entry_2": 102},
            {"event": 8, "finished": False, "league_entry_1": 101, "league_entry_2": 102},
        ],
    }


def feed(event):
    return {
        "gw": event,
        "season": "2026-27",
        "generated_at": "2026-10-16T13:30:28Z",
        "players": [{"id": i, "pred_total_points": i / 10} for i in range(1, 31)],
    }


def test_computes_first_eleven_and_caches_per_league_entry(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(api, "get_predictions", lambda event: calls.append(("feed", event)) or feed(event))

    def picks(client, entry, event):
        calls.append(("picks", entry, event))
        start = 1 if entry == 1001 else 16
        return [{"element": i, "multiplier": 5, "position": idx + 1} for idx, i in enumerate(range(start, start + 15))]

    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", lambda client, entry, event: [])
    db = tmp_path / "cache.sqlite"
    result = league_expected_points(None, 55, 7, db)
    assert result["errors"] == []
    assert result["data"][0]["league_entry"] == 101
    assert result["data"][0]["expected_points"] == pytest.approx(6.6)
    assert result["data"][1]["league_entry"] == 102
    assert result["data"][1]["expected_points"] == pytest.approx(23.1)
    assert calls == [("feed", 7), ("picks", 1001, 7), ("picks", 1002, 7)]

    calls.clear()
    assert league_expected_points(None, 55, 7, db) == result
    assert calls == []
    storage.save_league_expected_points(55, 7, 101, 1001, 999, None, db)
    assert storage.load_league_expected_points(55, 7, db)[101] == pytest.approx(6.6)


def test_missing_player_and_failed_request_are_not_cached(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(api, "get_predictions", lambda event: feed(event))

    def picks(client, entry, event):
        if entry == 1002:
            raise requests.ConnectionError("network unavailable")
        return [{"element": i, "position": idx + 1} for idx, i in enumerate(list(range(1, 11)) + [999])]

    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", lambda client, entry, event: [])
    db = tmp_path / "cache.sqlite"
    result = league_expected_points(None, 55, 7, db)
    assert result["data"] == []
    assert "999" in result["errors"][0]["detail"]
    assert "network unavailable" in result["errors"][1]["detail"]
    assert storage.load_league_expected_points(55, 7, db) == {}


def test_partial_results_are_cached_and_only_missing_entries_retried(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(api, "get_predictions", lambda event: feed(event))
    calls = []

    def picks(client, entry, event):
        calls.append(entry)
        if entry == 1002 and calls.count(1002) == 1:
            return [{"element": 1, "position": 1}]
        return [{"element": i, "position": i} for i in range(1, 12)]

    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", lambda client, entry, event: [])
    db = tmp_path / "cache.sqlite"
    first = league_expected_points(None, 55, 7, db)
    assert [row["league_entry"] for row in first["data"]] == [101]
    assert first["errors"][0]["league_entry"] == 102
    second = league_expected_points(None, 55, 7, db)
    assert [row["league_entry"] for row in second["data"]] == [101, 102]
    assert second["errors"] == []
    assert calls == [1001, 1002, 1002]


def test_rejects_unfinished_gameweek_and_wrong_feed(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    with pytest.raises(ValueError, match="No completed matches"):
        league_expected_points(None, 55, 8, tmp_path / "cache.sqlite")
    monkeypatch.setattr(api, "get_predictions", lambda event: {**feed(event), "season": "2025-26"})
    result = league_expected_points(None, 55, 7, tmp_path / "cache.sqlite")
    assert "does not match league season" in result["errors"][0]["detail"]
    monkeypatch.setattr(api, "get_predictions", lambda event: {**feed(event), "gw": 8})
    result = league_expected_points(None, 55, 7, tmp_path / "cache.sqlite")
    assert "does not match requested event" in result["errors"][0]["detail"]


def test_cached_entry_remains_visible_if_feed_becomes_unavailable(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    db = tmp_path / "cache.sqlite"
    storage.save_league_expected_points(55, 7, 101, 1001, 12.5, None, db)

    def fail(event):
        raise requests.ConnectionError("feed unavailable")

    monkeypatch.setattr(api, "get_predictions", fail)
    result = league_expected_points(None, 55, 7, db)
    assert result["data"] == [{"league_entry": 101, "expected_points": 12.5}]
    assert result["errors"] == [{"league_entry": 102, "detail": "feed unavailable"}]


def test_computes_bench_points_and_saves(monkeypatch, tmp_path):
    """Bench points computed from picks and auto-subs, saved to database."""
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(api, "get_predictions", lambda event: feed(event))
    
    def picks(client, entry, event):
        # 11 starters + 4 bench; positions 12-15 have players 12-15
        return [{"element": i, "position": i} for i in range(1, 16)]
    
    def auto_subs(client, entry, event):
        # No subs for this test: all bench players remain
        return []
    
    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", auto_subs)
    
    db = tmp_path / "cache.sqlite"
    result = league_expected_points(None, 55, 7, db)
    
    # Both entries should succeed
    assert len(result["data"]) == 2
    assert result["errors"] == []
    
    # Load from database with bench points
    cached = storage.load_league_expected_points_with_bench(55, 7, db)
    
    # Bench positions 12-15 have players 12-15 with pred_total_points 1.2, 1.3, 1.4, 1.5
    # Sum = 1.2 + 1.3 + 1.4 + 1.5 = 5.4, converted to int = 5
    for entry_id in [101, 102]:
        assert entry_id in cached
        assert cached[entry_id]["bench_points"] == 5


def test_bench_points_excludes_subbed_in_players(monkeypatch, tmp_path):
    """Bench points excludes players moved in by auto-subs."""
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(api, "get_predictions", lambda event: feed(event))
    
    def picks(client, entry, event):
        # Players 1-15 at positions 1-15
        return [{"element": i, "position": i} for i in range(1, 16)]
    
    def auto_subs(client, entry, event):
        # Player 15 (position 15/bench) subbed in to replace player 1
        # So position 15 is now empty, bench = positions 12-14
        # Sum of players 12-14 = 1.2 + 1.3 + 1.4 = 3.9 -> int = 3
        return [{"element_in": 15, "element_out": 1}]
    
    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", auto_subs)
    
    db = tmp_path / "cache.sqlite"
    result = league_expected_points(None, 55, 7, db)
    assert len(result["data"]) == 2
    assert result["errors"] == []
    
    cached = storage.load_league_expected_points_with_bench(55, 7, db)
    for entry_id in [101, 102]:
        assert cached[entry_id]["bench_points"] == 3


def test_endpoint_surfaces_missing_prediction_feed(monkeypatch):
    from webapi import app as app_module

    def fail(league_id, event_id):
        response = requests.Response()
        response.status_code = 404
        raise requests.HTTPError("missing feed", response=response)

    monkeypatch.setattr(app_module, "_fetch_league_expected_points", fail)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(app_module.league_expected_points_endpoint(55, 7))
    assert exc.value.status_code == 404
    assert "missing feed" in exc.value.detail
