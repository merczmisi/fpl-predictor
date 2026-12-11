import sqlite3

import pytest
import requests
from fastapi.testclient import TestClient

from fpl_draft import api, storage
from fpl_draft.optimal_points import (
    compute_optimal_points,
    league_optimal_points,
    league_optimal_points_summary,
)


def selection():
    return {
        "picks": [{"element": i, "position": i} for i in range(1, 16)],
        "subs": [{"element_out": 2, "element_in": 13, "event": 7}],
    }


def positions():
    return {
        1: 1,
        12: 1,
        2: 2,
        3: 2,
        4: 2,
        5: 2,
        13: 2,
        6: 3,
        7: 3,
        8: 3,
        9: 3,
        14: 3,
        10: 4,
        11: 4,
        15: 4,
    }


def live():
    points = {
        1: 1,
        12: 8,
        2: -3,
        3: -3,
        4: -3,
        5: -3,
        13: 10,
        6: 10,
        7: 10,
        8: 10,
        9: 10,
        14: 10,
        10: 0,
        11: 0,
        15: -10,
    }
    return {
        "elements": {
            str(i): {"stats": {"total_points": value}} for i, value in points.items()
        }
    }


def league():
    return {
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
                "finished": True,
                "league_entry_1": 101,
                "league_entry_2": 102,
            },
            {
                "event": 9,
                "finished": False,
                "league_entry_1": 101,
                "league_entry_2": 102,
            },
        ],
    }


def test_optimal_selection_obeys_formations_and_handles_subs_and_negative_points():
    picks = selection()
    picks["picks"].reverse()
    # 3-5-2: goalkeeper 8, defenders 10 - 3 - 3, midfielders 50, forwards 0.
    assert compute_optimal_points(picks, 7, positions(), live()["elements"]) == 62
    # API responses with auto-subs already reflected in positions must also work.
    for pick in picks["picks"]:
        if pick["element"] == 2:
            pick["position"] = 13
        elif pick["element"] == 13:
            pick["position"] = 2
    assert compute_optimal_points(picks, 7, positions(), live()["elements"]) == 62


def test_missing_points_and_invalid_subs_are_rejected():
    elements = live()["elements"]
    del elements["15"]
    with pytest.raises(ValueError, match="Missing live points for player 15"):
        compute_optimal_points(selection(), 7, positions(), elements)
    bad = selection()
    bad["subs"] = [{"event": 7, "element_out": 2, "element_in": 3}]
    with pytest.raises(ValueError, match="Automatic substitution"):
        compute_optimal_points(bad, 7, positions(), live()["elements"])


@pytest.mark.parametrize(
    "players",
    [
        (2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
        (2, 3, 4, 5, 13, 6, 7, 10, 11, 15),
    ],
    ids=["4-4-2", "5-2-3"],
)
def test_new_formations_can_produce_best_score(players):
    points = live()["elements"]
    for player in positions():
        points[str(player)]["stats"]["total_points"] = 0
    for player in players:
        points[str(player)]["stats"]["total_points"] = 10
    assert compute_optimal_points(selection(), 7, positions(), points) == 100


def test_legacy_cached_scores_are_recalculated(monkeypatch, tmp_path):
    db = tmp_path / "cache.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE league_optimal_points (
                league_id INTEGER NOT NULL, gameweek INTEGER NOT NULL,
                league_entry_id INTEGER NOT NULL, entry_id INTEGER NOT NULL,
                optimal_points INTEGER NOT NULL,
                PRIMARY KEY (league_id, gameweek, league_entry_id)
            )""")
        conn.executemany(
            "INSERT INTO league_optimal_points VALUES (?, ?, ?, ?, ?)",
            [(55, 7, 101, 1001, 1), (55, 7, 102, 1002, 2)],
        )
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(
        api,
        "get_bootstrap_static",
        lambda client: {
            "elements": [
                {"id": i, "element_type": position}
                for i, position in positions().items()
            ]
        },
    )
    monkeypatch.setattr(api, "get_event_live", lambda client, event: live())
    calls = []

    def get_selection(client, entry, event):
        calls.append(entry)
        if entry == 1001 and calls.count(entry) == 1:
            raise requests.ConnectionError("network unavailable")
        return selection()

    monkeypatch.setattr(api, "get_event_selection", get_selection)
    first = league_optimal_points(None, 55, 7, db)
    assert first["data"] == [{"league_entry": 102, "optimal_points": 62}]
    assert first["errors"] == [{"league_entry": 101, "detail": "network unavailable"}]
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT optimal_points FROM league_optimal_points WHERE league_entry_id = 101"
        ).fetchone() == (1,)
    result = league_optimal_points(None, 55, 7, db)
    assert result["data"] == [
        {"league_entry": 101, "optimal_points": 62},
        {"league_entry": 102, "optimal_points": 62},
    ]
    assert result["errors"] == []
    assert calls == [1001, 1002, 1001]
    assert storage.load_league_optimal_points(55, 7, db) == {101: 62, 102: 62}
    storage.save_league_optimal_points(55, 7, 101, 1001, 999, db)
    assert storage.load_league_optimal_points(55, 7, db)[101] == 62


def test_summary_populates_all_finished_gameweeks_and_reuses_cache(
    monkeypatch, tmp_path
):
    calls = []
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(
        api,
        "get_bootstrap_static",
        lambda client: calls.append("bootstrap")
        or {
            "elements": [
                {"id": i, "element_type": position}
                for i, position in positions().items()
            ]
        },
    )
    monkeypatch.setattr(
        api,
        "get_event_live",
        lambda client, event: calls.append(("live", event)) or live(),
    )
    monkeypatch.setattr(
        api,
        "get_event_selection",
        lambda client, entry, event: calls.append(("selection", entry, event))
        or selection(),
    )
    db = tmp_path / "cache.sqlite"
    result = league_optimal_points_summary(None, 55, db)
    assert result == {
        "data": [
            {
                "league_id": 55,
                "gameweek": event,
                "league_entry_id": entry,
                "optimal_points": 62,
            }
            for event in (7, 8)
            for entry in (101, 102)
        ],
        "errors": [],
    }
    assert calls.count("bootstrap") == 1
    assert calls.count(("live", 7)) == calls.count(("live", 8)) == 1
    assert len(calls) == 7
    calls.clear()
    assert league_optimal_points_summary(None, 55, db) == result
    assert league_optimal_points(None, 55, 7, db)["data"][0]["optimal_points"] == 62
    assert calls == []
    assert storage.load_league_bench_points(55, 7, db) == {}
    assert storage.load_league_expected_points(55, 7, db) == {}
    with pytest.raises(ValueError, match="No completed matches"):
        league_optimal_points(None, 55, 9, db)


def test_partial_results_report_errors_and_retry_only_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(
        api,
        "get_bootstrap_static",
        lambda client: {
            "elements": [
                {"id": i, "element_type": position}
                for i, position in positions().items()
            ]
        },
    )
    monkeypatch.setattr(api, "get_event_live", lambda client, event: live())
    calls = []

    def get_selection(client, entry, event):
        calls.append(entry)
        if entry == 1002 and calls.count(1002) == 1:
            raise requests.ConnectionError("network unavailable")
        return selection()

    monkeypatch.setattr(api, "get_event_selection", get_selection)
    db = tmp_path / "cache.sqlite"
    first = league_optimal_points(None, 55, 7, db)
    assert first["data"] == [{"league_entry": 101, "optimal_points": 62}]
    assert first["errors"] == [{"league_entry": 102, "detail": "network unavailable"}]
    assert len(league_optimal_points(None, 55, 7, db)["data"]) == 2
    assert calls == [1001, 1002, 1002]


def test_summary_reports_failures_for_each_finished_gameweek(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "get_league_details", lambda client, league_id: league())
    monkeypatch.setattr(
        api,
        "get_bootstrap_static",
        lambda client: {
            "elements": [
                {"id": i, "element_type": position}
                for i, position in positions().items()
            ]
        },
    )
    monkeypatch.setattr(api, "get_event_live", lambda client, event: {"elements": {}})
    monkeypatch.setattr(
        api, "get_event_selection", lambda client, entry, event: selection()
    )
    db = tmp_path / "cache.sqlite"
    result = league_optimal_points_summary(None, 55, db)
    assert result["data"] == []
    assert {
        (error["gameweek"], error["league_entry"]) for error in result["errors"]
    } == {(7, 101), (7, 102), (8, 101), (8, 102)}
    assert all("Missing live points" in error["detail"] for error in result["errors"])
    assert storage.load_league_optimal_points(55, 7, db) == {}


def test_selection_fetches_picks_and_subs_together():
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return selection()

    class Client:
        def __init__(self):
            self.urls = []

        def get(self, url):
            self.urls.append(url)
            return Response()

    client = Client()
    assert api.get_event_selection(client, 1001, 7) == selection()
    assert client.urls == ["https://draft.premierleague.com/api/entry/1001/event/7"]


def test_summary_endpoint_returns_full_result(monkeypatch):
    from webapi import app as app_module

    result = {
        "data": [{"gameweek": 7, "league_entry_id": 101, "optimal_points": 62}],
        "errors": [],
    }
    monkeypatch.setattr(
        app_module, "_fetch_league_optimal_points_summary", lambda league_id: result
    )
    response = TestClient(app_module.app).get(
        "/league/optimal_points_summary?league_id=55"
    )
    assert response.status_code == 200
    assert response.json() == result
