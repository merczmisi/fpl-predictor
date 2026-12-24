import pandas as pd
import pytest

from fpl_draft.features import (
    build_suggested_lineup,
    compute_base_points,
    apply_fdr_multiplier,
    compute_expected_points_from_df,
    normalize_league_details,
    rank_players_by_position,
    sum_total_points_since_event,
)
from fpl_draft.storage import save_league_history, load_league_history, load_league_history_pivot


def test_build_suggested_lineup_maximizes_points_and_orders_bench():
    players = [
        {"id": 1, "element_type": 1, "expected_points": 5.0},
        {"id": 2, "element_type": 1, "expected_points": 3.0},
        {"id": 3, "element_type": 2, "expected_points": 8.0},
        {"id": 4, "element_type": 2, "expected_points": 7.0},
        {"id": 5, "element_type": 2, "expected_points": 6.0},
        {"id": 6, "element_type": 2, "expected_points": 5.0},
        {"id": 7, "element_type": 2, "expected_points": 4.0},
        {"id": 8, "element_type": 3, "expected_points": 9.0},
        {"id": 9, "element_type": 3, "expected_points": 8.0},
        {"id": 10, "element_type": 3, "expected_points": 7.0},
        {"id": 11, "element_type": 3, "expected_points": 6.0},
        {"id": 12, "element_type": 3, "expected_points": 5.0},
        {"id": 13, "element_type": 4, "expected_points": 10.0},
        {"id": 14, "element_type": 4, "expected_points": 9.0},
        {"id": 15, "element_type": 4, "expected_points": 4.0},
    ]

    lineup = build_suggested_lineup(pd.DataFrame(players))

    assert lineup["starting_ids"] == [1, 3, 4, 5, 6, 8, 9, 10, 11, 13, 14]
    assert lineup["sub_ids"] == [2, 12, 7, 15]
    assert lineup["formation"] == (4, 4, 2)
    assert lineup["maximum_expected_points"] == 80.0


def test_build_suggested_lineup_rejects_missing_predictions_and_resolves_ties():
    positions = [1, 1] + [2] * 5 + [3] * 5 + [4] * 3
    players = [
        {"id": player_id, "element_type": position, "expected_points": 5.0}
        for player_id, position in zip(range(1, 16), positions)
    ]

    missing = [dict(player) for player in players]
    missing[0]["expected_points"] = None
    with pytest.raises(ValueError, match="Missing or invalid predicted points"):
        build_suggested_lineup(pd.DataFrame(missing))

    tied = build_suggested_lineup(pd.DataFrame(players))
    assert tied["starting_ids"][:5] == [1, 3, 4, 5, 6]
    assert tied["sub_ids"] == [2, 12, 14, 15]


def test_sum_total_points_since_event_includes_given_event_and_later():
    history = [
        {"event": 1, "total_points": 8},
        {"event": 2, "total_points": 2},
        {"event": 3, "total_points": 5},
    ]

    assert sum_total_points_since_event(history, 2) == 7
    assert sum_total_points_since_event(history, 1) == 15
    assert sum_total_points_since_event(history, 4) == 0


def test_sum_total_points_since_event_handles_missing_values():
    history = [
        {"event": 1, "total_points": None},
        {"event": 2},
    ]

    assert sum_total_points_since_event(history, 1) == 0


def test_normalize_league_details():
    payload = {
        "league": {"id": 55729, "name": "Test League", "current_event": 99},
        "league_entries": [
            {"entry_id": 293299, "id": 295995, "entry_name": "Alpha"},
            {"entry_id": 299263, "id": 302017, "entry_name": "Beta"},
        ],
        "standings": [
            {
                "league_entry": 295995,
                "rank": 1,
                "total": 61,
                "points_for": 90,
                "points_against": 84,
            },
            {
                "league_entry": 302017,
                "rank": 2,
                "total": 58,
                "points_for": 81,
                "points_against": 78,
            },
        ],
    }
    game = {"current_event": 3}

    df = normalize_league_details(payload, game)

    assert list(df.columns) == [
        "league_id",
        "league_name",
        "gameweek",
        "entry_id",
        "entry_name",
        "position",
        "total",
        "points_for",
        "points_against",
    ]
    assert df.loc[df.entry_id == 293299, "position"].iloc[0] == 1
    assert df.loc[df.entry_id == 293299, "gameweek"].iloc[0] == 3
    assert df.loc[df.entry_id == 299263, "entry_name"].iloc[0] == "Beta"
    assert df.loc[df.entry_id == 293299, "points_for"].iloc[0] == 90
    assert df.loc[df.entry_id == 293299, "points_against"].iloc[0] == 84


def test_save_and_load_league_history(tmp_path):
    db_path = tmp_path / "league_history.sqlite"
    payload = {
        "league": {"id": 55729, "name": "Test League", "current_event": 99},
        "league_entries": [
            {"entry_id": 293299, "id": 295995, "entry_name": "Alpha"},
            {"entry_id": 299263, "id": 302017, "entry_name": "Beta"},
        ],
        "standings": [
            {"league_entry": 295995, "rank": 1, "total": 61, "points_for": 90, "points_against": 84},
            {"league_entry": 302017, "rank": 2, "total": 58, "points_for": 81, "points_against": 78},
        ],
    }
    game = {"current_event": 3}

    df = normalize_league_details(payload, game)
    save_league_history(df, str(db_path))
    save_league_history(df, str(db_path))
    loaded = load_league_history(55729, str(db_path))

    assert loaded.loc[loaded.entry_id == 293299, "position"].iloc[0] == 1
    assert loaded.loc[loaded.entry_id == 293299, "entry_name"].iloc[0] == "Alpha"
    assert loaded["gameweek"].nunique() == 1
    assert len(loaded) == 2
    assert set(loaded.columns) == {
        "league_id",
        "league_name",
        "gameweek",
        "entry_id",
        "entry_name",
        "position",
        "total",
        "points_for",
        "points_against",
    }

    pivot = load_league_history_pivot(55729, str(db_path))
    assert list(pivot.index) == [3]
    assert set(pivot.columns) == {"Alpha", "Beta"}
    assert pivot.loc[3, "Alpha"] == 1


def test_feature_pipeline_simple():
    df = pd.DataFrame(
        [
            {
                "id": 1,
                "form": 2.0,
                "points_per_game": 4.0,
                "chance_of_playing_next_round": 100,
                "next_match_difficulty": 1,
            },
            {
                "id": 2,
                "form": 1.5,
                "points_per_game": 2.0,
                "chance_of_playing_next_round": 50,
                "next_match_difficulty": 5,
            },
        ]
    )

    df = compute_base_points(df)

    # base points
    assert df.loc[df.id == 1, "base_points"].iloc[0] == 0.6 * 2.0 + 0.4 * 4.0
    assert df.loc[df.id == 2, "base_points"].iloc[0] == 0.6 * 1.5 + 0.4 * 2.0

    df = apply_fdr_multiplier(df)

    # fixture adjusted (rounded to 2 decimals)
    val1 = round((0.6 * 2.0 + 0.4 * 4.0) * 1.15, 2)
    val2 = round((0.6 * 1.5 + 0.4 * 2.0) * 0.85, 2)

    assert df.loc[df.id == 1, "fixture_adjusted_points"].iloc[0] == val1
    assert df.loc[df.id == 2, "fixture_adjusted_points"].iloc[0] == val2

    df = compute_expected_points_from_df(df)

    exp1 = val1 * 100 / 100
    exp2 = round(val2 * 50 / 100, 2)

    assert df.loc[df.id == 1, "expected_points"].iloc[0] == exp1
    assert df.loc[df.id == 2, "expected_points"].iloc[0] == exp2


def test_rank_players_by_position_converts_api_values_and_sorts():
    df = pd.DataFrame(
        [
            {"id": 1, "web_name": "Keeper", "form": "5.0", "points_per_game": "3.0", "team": 1, "element_type": 1},
            {"id": 2, "web_name": "Defender", "form": "9.0", "points_per_game": "1.0", "team": 2, "element_type": 2},
            {"id": 3, "web_name": "Midfielder", "form": "4.0", "points_per_game": "6.0", "team": 3, "element_type": 3},
        ]
    )

    result = rank_players_by_position(df, "mid", n=20)

    assert list(result["id"]) == [3]
    assert result.loc[0, "element_type"] == "mid"
    assert result.loc[0, "base_points"] == pytest.approx(4.8)

    all_positions = rank_players_by_position(df, n=2)

    assert list(all_positions["id"]) == [2, 3]


def test_rank_players_by_position_rejects_invalid_position():
    try:
        rank_players_by_position(pd.DataFrame(), "str")
    except ValueError as exc:
        assert "Invalid position" in str(exc)
    else:
        raise AssertionError("Expected invalid positions to raise ValueError")
