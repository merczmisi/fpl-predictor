import asyncio

import pytest
import requests
from fastapi import HTTPException

from fpl_draft import api, storage
from fpl_draft.league_predictions import (
    league_bench_points_summary,
    league_expected_points,
    league_expected_points_summary,
)


def league():
    return {
        "league": {"draft_dt": "2026-08-18T19:30:00Z"},
        "league_entries": [
            {"id": 101, "entry_id": 1001},
            {"id": 102, "entry_id": 1002},
        ],
        "matches": [
            {
                "event": 7,
                "finished": True,
                "league_entry_1": 101,
                "league_entry_2": 102,
            },
            {
                "event": 8,
                "finished": False,
                "league_entry_1": 101,
                "league_entry_2": 102,
            },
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
    monkeypatch.setattr(
        api,
        "get_predictions",
        lambda event: calls.append(("feed", event)) or feed(event),
    )

    def picks(client, entry, event):
        calls.append(("picks", entry, event))
        start = 1 if entry == 1001 else 16
        return [
            {"element": i, "multiplier": 5, "position": idx + 1}
            for idx, i in enumerate(range(start, start + 15))
        ]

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


def test_prediction_timeout_is_reported_and_not_cached(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())

    def fail(event):
        raise requests.Timeout("prediction feed stalled")

    monkeypatch.setattr(api, "get_predictions", fail)
    db = tmp_path / "cache.sqlite"

    result = league_expected_points(None, 55, 7, db)

    assert "prediction feed stalled" in result["errors"][0]["detail"]
    assert storage.load_league_expected_points(55, 7, db) == {}


def test_missing_player_and_failed_request_are_not_cached(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(api, "get_predictions", lambda event: feed(event))

    def picks(client, entry, event):
        if entry == 1002:
            raise requests.ConnectionError("network unavailable")
        return [
            {"element": i, "position": idx + 1}
            for idx, i in enumerate(list(range(1, 11)) + [999])
        ]

    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", lambda client, entry, event: [])
    db = tmp_path / "cache.sqlite"
    result = league_expected_points(None, 55, 7, db)
    assert result["data"] == []
    assert "999" in result["errors"][0]["detail"]
    assert "network unavailable" in result["errors"][1]["detail"]
    assert storage.load_league_expected_points(55, 7, db) == {}


def test_partial_results_are_cached_and_only_missing_entries_retried(
    monkeypatch, tmp_path
):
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
    monkeypatch.setattr(
        api, "get_predictions", lambda event: {**feed(event), "season": "2025-26"}
    )
    result = league_expected_points(None, 55, 7, tmp_path / "cache.sqlite")
    assert "does not match league season" in result["errors"][0]["detail"]
    monkeypatch.setattr(api, "get_predictions", lambda event: {**feed(event), "gw": 8})
    result = league_expected_points(None, 55, 7, tmp_path / "cache.sqlite")
    assert "does not match requested event" in result["errors"][0]["detail"]


def test_cached_entry_remains_visible_if_feed_becomes_unavailable(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    db = tmp_path / "cache.sqlite"
    storage.save_league_expected_points(55, 7, 101, 1001, 12.5, None, db)

    def fail(event):
        raise requests.ConnectionError("feed unavailable")

    monkeypatch.setattr(api, "get_predictions", fail)
    result = league_expected_points(None, 55, 7, db)
    assert result["data"] == [{"league_entry": 101, "expected_points": 12.5}]
    assert result["errors"] == [{"league_entry": 102, "detail": "feed unavailable"}]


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


def test_summary_computes_finished_gameweeks_and_retries_only_missing(
    monkeypatch, tmp_path
):
    details = league()
    details["matches"].extend(
        [
            {
                "event": 9,
                "finished": True,
                "league_entry_1": 101,
                "league_entry_2": 102,
            },
            {
                "event": 9,
                "finished": True,
                "league_entry_1": 101,
                "league_entry_2": 102,
            },
        ]
    )
    calls = []
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: details)
    monkeypatch.setattr(
        api,
        "get_predictions",
        lambda event: calls.append(("feed", event)) or feed(event),
    )

    failed = False

    def picks(client, entry, event):
        nonlocal failed
        calls.append(("picks", entry, event))
        if entry == 1002 and event == 9 and not failed:
            failed = True
            raise requests.ConnectionError("network unavailable")
        return [{"element": i, "position": i} for i in range(1, 12)]

    monkeypatch.setattr(api, "get_event_picks", picks)
    db = tmp_path / "cache.sqlite"
    first = league_expected_points_summary(None, 55, db)
    assert first["data"] == [
        {
            "league_id": 55,
            "gameweek": event,
            "league_entry_id": entry,
            "expected_points": pytest.approx(6.6),
        }
        for event, entry in [(7, 101), (7, 102), (9, 101)]
    ]
    assert first["errors"] == [
        {"gameweek": 9, "league_entry": 102, "detail": "network unavailable"}
    ]
    assert calls.count(("feed", 9)) == 1
    calls.clear()
    second = league_expected_points_summary(None, 55, db)
    assert second["errors"] == []
    assert len(second["data"]) == 4
    assert calls == [("feed", 9), ("picks", 1002, 9)]
    calls.clear()
    assert league_expected_points_summary(None, 55, db) == second
    assert calls == []


def test_summary_returns_empty_when_no_matches_finished(monkeypatch, tmp_path):
    monkeypatch.setattr(
        api, "get_league_details", lambda client, league_id: {"matches": []}
    )
    assert league_expected_points_summary(None, 55, tmp_path / "cache.sqlite") == {
        "data": [],
        "errors": [],
    }


def test_bench_summary_calculates_missing_finished_gameweeks(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(
        api,
        "get_event_live",
        lambda client, event: {
            "elements": {
                str(i): {"stats": {"total_points": i}}
                for i in range(1, 31)
            }
        },
    )

    def picks(client, entry, event):
        calls.append((entry, event))
        start = 1 if entry == 1001 else 16
        return [
            {"element": i, "position": idx + 1}
            for idx, i in enumerate(range(start, start + 15))
        ]

    monkeypatch.setattr(api, "get_event_picks", picks)
    monkeypatch.setattr(api, "get_event_auto_subs", lambda client, entry, event: [])
    db = tmp_path / "cache.sqlite"

    first = league_bench_points_summary(None, 55, db)

    assert first["errors"] == []
    assert first["data"] == [
        {
            "league_id": 55,
            "gameweek": 7,
            "league_entry_id": 101,
            "bench_points": 54.0,
        },
        {
            "league_id": 55,
            "gameweek": 7,
            "league_entry_id": 102,
            "bench_points": 114.0,
        },
    ]
    assert calls == [(1001, 7), (1002, 7)]

    calls.clear()
    assert league_bench_points_summary(None, 55, db) == first
    assert calls == []


def test_summary_endpoint_returns_full_result(monkeypatch):
    from fastapi.testclient import TestClient
    from webapi import app as app_module

    result = {
        "data": [{"gameweek": 7, "league_entry_id": 101, "expected_points": 12.5}],
        "errors": [{"gameweek": 8, "league_entry": 102, "detail": "missing feed"}],
    }
    monkeypatch.setattr(
        app_module, "_fetch_league_expected_points_summary", lambda league_id: result
    )
    response = TestClient(app_module.app).get(
        "/league/expected_points_summary?league_id=55"
    )
    assert response.status_code == 200
    assert response.json() == result


def test_bench_summary_endpoint_uses_calculation(monkeypatch):
    from fastapi.testclient import TestClient
    from webapi import app as app_module

    result = {
        "data": [{"gameweek": 7, "league_entry_id": 101, "bench_points": 54.0}],
        "errors": [],
    }
    monkeypatch.setattr(
        app_module,
        "_fetch_bench_points_summary",
        lambda league_id: result,
    )
    response = TestClient(app_module.app).get(
        "/league/bench_points_summary?league_id=55"
    )
    assert response.status_code == 200
    assert response.json() == result
