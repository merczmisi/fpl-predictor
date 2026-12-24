import pandas as pd

from fpl_draft.predict import (
    compute_expected_points_for_entry,
    compute_expected_points_for_entry_from_my_team,
    count_earned_points,
    get_players_on_form_by_position,
    get_traded_players,
)


class DummyResponse:
    def __init__(self, data):
        self._data = data
        self.status_code = 200

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


class DummyClient:
    def get(self, url, **kwargs):
        # Player picks for event
        if "/api/entry/" in url and "/event/" in url:
            return DummyResponse({"picks": [{"element": 1}, {"element": 2}]})

        # Bootstrap static
        if "bootstrap-static" in url:
            return DummyResponse(
                {
                    "elements": [
                        {
                            "id": 1,
                            "form": "5.0",
                            "points_per_game": "3.0",
                            "chance_of_playing_next_round": "100",
                            "team": 1,
                        },
                        {
                            "id": 2,
                            "form": "2.0",
                            "points_per_game": "1.0",
                            "chance_of_playing_next_round": "100",
                            "team": 2,
                        },
                    ],
                    "teams": [
                        {"id": 1, "name": "Arsenal", "code": 3},
                        {"id": 2, "name": "Chelsea", "code": 8},
                        {"id": 3, "name": "Liverpool", "code": 14},
                    ],
                }
            )

        if "event/4/fixtures" in url:
            return DummyResponse(
                [
                    {"team_h": 1, "team_a": 3},
                    {"team_h": 2, "team_a": 1},
                ]
            )

        # Future fixtures (fantasy API) -> per-team difficulty
        if url.endswith("/api/fixtures/"):
            return DummyResponse(
                [{"team_h": 1, "team_a": 2, "team_h_difficulty": 1, "team_a_difficulty": 3}]
            )

        raise AssertionError(f"Unexpected URL: {url}")


def test_compute_expected_points_simple(monkeypatch):
    from fpl_draft import api

    monkeypatch.setattr(
        api,
        "get_predictions",
        lambda event_id: {
            "gw": event_id,
            "players": [
                {"id": 1, "pred_total_points": 7.31},
                {"id": 2, "pred_total_points": 2.45},
            ],
        },
    )
    client = DummyClient()

    df = compute_expected_points_for_entry(client, entry_id=999, event_id=4)

    assert list(df["id"]) == [1, 2]
    assert list(df["next_opponent"]) == ["Liverpool (H)", "Arsenal (H)"]
    vals = list(df["expected_points"].astype(float).round(2))
    assert vals == [7.31, 2.45]


def test_get_players_on_form_by_position():
    class BootstrapClient:
        def get(self, url, **kwargs):
            return DummyResponse(
                {
                    "elements": [
                        {"id": 1, "web_name": "A", "form": "2", "points_per_game": "4", "team": 1, "element_type": 2},
                        {"id": 2, "web_name": "B", "form": "8", "points_per_game": "1", "team": 2, "element_type": 3},
                    ]
                }
            )

    result = get_players_on_form_by_position(BootstrapClient(), "mid")

    assert list(result["id"]) == [2]
    assert result.loc[0, "base_points"] == 5.2


def test_compute_expected_points_for_my_team_resolves_entry_with_explicit_event(
    monkeypatch,
):
    from fpl_draft import api

    monkeypatch.setattr(
        api,
        "get_predictions",
        lambda event_id: {
            "gw": event_id,
            "players": [
                {"id": 1, "pred_total_points": 7.31},
                {"id": 2, "pred_total_points": 2.45},
            ],
        },
    )

    class MyTeamClient(DummyClient):
        def get(self, url, **kwargs):
            if url.endswith("/api/bootstrap-dynamic"):
                return DummyResponse({"player": {"entry_set": [999]}})
            if url.endswith("/api/entry/999/my-team"):
                return DummyResponse({"picks": [{"element": 1}, {"element": 2}]})
            return super().get(url, **kwargs)

    df = compute_expected_points_for_entry_from_my_team(MyTeamClient(), event_id=4)

    assert list(df["next_opponent"]) == ["Liverpool (H)", "Arsenal (H)"]
    assert list(df["expected_points"]) == [7.31, 2.45]


def test_compute_expected_points_rejects_wrong_gameweek(monkeypatch):
    from fpl_draft import api

    monkeypatch.setattr(
        api,
        "get_predictions",
        lambda event_id: {"gw": event_id + 1, "players": []},
    )

    try:
        compute_expected_points_for_entry(DummyClient(), entry_id=999, event_id=4)
    except ValueError as exc:
        assert "does not match requested event 4" in str(exc)
    else:
        raise AssertionError("Expected a gameweek mismatch to be rejected")


def test_compute_expected_points_for_public_squad_requires_15_owned_players(monkeypatch):
    from fpl_draft import api
    from fpl_draft.predict import compute_expected_points_for_public_squad

    monkeypatch.setattr(
        api,
        "get_predictions",
        lambda event_id: {
            "gw": event_id,
            "players": [
                {"id": player_id, "pred_total_points": 1.0}
                for player_id in range(1, 16)
            ],
        },
    )

    class PublicSquadClient(DummyClient):
        def get(self, url, **kwargs):
            if "/element-status" in url:
                return DummyResponse({
                    "element_status": [
                        {"element": player_id, "owner": 123, "status": "o"}
                        for player_id in range(1, 15)
                    ]
                })
            return super().get(url, **kwargs)

    try:
        compute_expected_points_for_public_squad(
            PublicSquadClient(),
            entry_id=123,
            league_id=55729,
            event_id=4,
        )
    except ValueError as exc:
        assert "has 14 current players" in str(exc)
    else:
        raise AssertionError("Expected an incomplete public squad to be rejected")


def test_get_traded_players_drops_players_without_a_trade():
    class TradesClient:
        def get(self, url, **kwargs):
            if "/api/entry/" in url and "/my-team" in url:
                return DummyResponse({"picks": [{"element": 1}, {"element": 2}, {"element": 3}]})
            if "bootstrap-static" in url:
                return DummyResponse(
                    {
                        "elements": [
                            {"id": 10, "web_name": "Player Ten"},
                            {"id": 20, "web_name": "Player Twenty"},
                        ]
                    }
                )
            if "/api/draft/league/" in url and url.endswith("/trades"):
                return DummyResponse(
                    {
                        "trades": [
                            {
                                "event": 3,
                                "response_time": "2026-08-30T17:29:34.020960Z",
                                "tradeitem_set": [{"element_in": 1, "element_out": 10}],
                            },
                            {
                                "event": 4,
                                "response_time": "2026-09-10T20:49:51.085070Z",
                                "tradeitem_set": [{"element_in": 20, "element_out": 2}],
                            },
                        ]
                    }
                )
            if "/api/element-summary/" in url:
                history_by_player = {
                    1: [{"event": 3, "total_points": 4}, {"event": 4, "total_points": 6}],
                    10: [{"event": 3, "total_points": 1}, {"event": 4, "total_points": 2}],
                    2: [{"event": 4, "total_points": 5}],
                    20: [{"event": 4, "total_points": 3}],
                }
                player_id = int(url.rsplit("/", 1)[-1])
                return DummyResponse({"history": history_by_player[player_id]})
            raise AssertionError(f"Unexpected URL: {url}")

    result = get_traded_players(TradesClient(), entry_id=1, event_id=5, league_id=55729)

    assert result == [
        {
            "player_id": 1,
            "traded_with": 10,
            "traded_with_name": "Player Ten",
            "event": 3,
            "traded_at": "2026-08-30T17:29:34.020960Z",
            "points_since_trade": 10,
            "traded_with_points_since_trade": 3,
        },
        {
            "player_id": 2,
            "traded_with": 20,
            "traded_with_name": "Player Twenty",
            "event": 4,
            "traded_at": "2026-09-10T20:49:51.085070Z",
            "points_since_trade": 5,
            "traded_with_points_since_trade": 3,
        },
    ]


def test_count_earned_points_sums_from_given_event_onward():
    class ElementSummaryClient:
        def get(self, url, **kwargs):
            if "/api/element-summary/" in url:
                return DummyResponse(
                    {
                        "history": [
                            {"event": 1, "total_points": 8},
                            {"event": 2, "total_points": 2},
                            {"event": 3, "total_points": 5},
                        ]
                    }
                )
            raise AssertionError(f"Unexpected URL: {url}")

    assert count_earned_points(ElementSummaryClient(), player_id=277, event=2) == 7
