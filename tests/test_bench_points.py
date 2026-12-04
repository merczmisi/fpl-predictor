"""Tests for bench points computation."""

import pandas as pd
import pytest

from fpl_draft.features import compute_bench_points


class TestBenchPointsComputation:
    """Test suite for bench points calculation with auto-subs handling."""

    def test_no_subs_sum_positions_12_to_15(self):
        """Bench points = sum of player points at positions 12-15 when no subs applied."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
            {"element": 14, "position": 14},
            {"element": 15, "position": 15},
        ]
        player_points = pd.Series({
            1: 10, 2: 8, 12: 5, 13: 6, 14: 7, 15: 4
        })
        auto_subs = []

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 22  # 5 + 6 + 7 + 4


    def test_auto_sub_moves_bench_player_to_starting_position(self):
        """Auto-sub removes player from bench; incoming player no longer counts."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
            {"element": 14, "position": 14},
            {"element": 15, "position": 15},
        ]
        player_points = pd.Series({
            1: 10, 2: 8, 12: 5, 13: 6, 14: 7, 15: 4
        })
        # Filtered to current event only
        auto_subs = [{"element_in": 15, "element_out": 1, "event": 7}]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 18


    def test_auto_sub_removes_player_entirely(self):
        """Auto-sub removes bench player; remaining bench positions sum correctly."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
            {"element": 14, "position": 14},
            {"element": 15, "position": 15},
        ]
        player_points = pd.Series({
            1: 10, 2: 8, 12: 5, 13: 6, 14: 7, 15: 4
        })
        auto_subs = [{"element_in": 15, "element_out": 1, "event": 7}]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 18


    def test_multiple_auto_subs(self):
        """Multiple subs applied; bench excludes all moved-in and moved-out players."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
            {"element": 14, "position": 14},
            {"element": 15, "position": 15},
        ]
        player_points = pd.Series({
            1: 10, 2: 8, 12: 5, 13: 6, 14: 7, 15: 4
        })
        auto_subs = [
            {"element_in": 15, "element_out": 1, "event": 7},
            {"element_in": 14, "element_out": 2, "event": 7},
        ]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 11


    def test_bench_points_zero_or_positive(self):
        """Bench points must be non-negative (no data error)."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
        ]
        player_points = pd.Series({1: 10, 12: 5})
        auto_subs = []

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench >= 0


    def test_all_bench_subbed_in(self):
        """All bench players subbed in; bench points = 0."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
            {"element": 14, "position": 14},
            {"element": 15, "position": 15},
        ]
        player_points = pd.Series({i: i * 2 for i in range(1, 16)})
        auto_subs = [
            {"element_in": 12, "element_out": 1, "event": 7},
            {"element_in": 13, "element_out": 2, "event": 7},
            {"element_in": 14, "element_out": 3, "event": 7},
            {"element_in": 15, "element_out": 4, "event": 7},
        ]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 0


    def test_missing_player_in_points_treated_as_zero(self):
        """If a bench player has no prediction, treat as 0 points."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
        ]
        player_points = pd.Series({1: 10, 12: 5})
        auto_subs = []

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 5


    def test_ignores_subs_from_other_events(self):
        """Subs from other events are already filtered out before compute_bench_points is called."""
        picks = [
            {"element": 1, "position": 1},
            {"element": 2, "position": 2},
            {"element": 3, "position": 3},
            {"element": 4, "position": 4},
            {"element": 5, "position": 5},
            {"element": 6, "position": 6},
            {"element": 7, "position": 7},
            {"element": 8, "position": 8},
            {"element": 9, "position": 9},
            {"element": 10, "position": 10},
            {"element": 11, "position": 11},
            {"element": 12, "position": 12},
            {"element": 13, "position": 13},
            {"element": 14, "position": 14},
            {"element": 15, "position": 15},
        ]
        player_points = pd.Series({
            1: 10, 2: 8, 12: 5, 13: 6, 14: 7, 15: 4
        })
        # Only pass subs for current event (this filtering happens in league_predictions.py)
        # Subs from other events are already filtered out
        auto_subs = []  # No subs for current event

        bench = compute_bench_points(picks, player_points, auto_subs)

        # No subs for current event, so bench includes all 4 bench players
        assert bench == 22  # 5 + 6 + 7 + 4
