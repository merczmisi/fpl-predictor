"""Tests for bench points computation."""

import pandas as pd
import pytest

from fpl_draft.features import compute_bench_points


class TestBenchPointsComputation:
    """Test suite for bench points calculation with auto-subs handling."""

    def test_no_subs_sum_positions_12_to_15(self):
        """Bench points = sum of player points at positions 12-15 when no subs applied."""
        picks = [
            {"element": 1},  # position 1
            {"element": 2},  # position 2
            {"element": 3},  # position 3
            {"element": 4},  # position 4
            {"element": 5},  # position 5
            {"element": 6},  # position 6
            {"element": 7},  # position 7
            {"element": 8},  # position 8
            {"element": 9},  # position 9
            {"element": 10}, # position 10
            {"element": 11}, # position 11
            {"element": 12}, # position 12 (bench)
            {"element": 13}, # position 13 (bench)
            {"element": 14}, # position 14 (bench)
            {"element": 15}, # position 15 (bench)
        ]
        player_points = pd.DataFrame([
            {"id": 1, "pred_total_points": 10},
            {"id": 2, "pred_total_points": 8},
            {"id": 12, "pred_total_points": 5},
            {"id": 13, "pred_total_points": 6},
            {"id": 14, "pred_total_points": 7},
            {"id": 15, "pred_total_points": 4},
        ]).set_index("id")
        auto_subs = []

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 22  # 5 + 6 + 7 + 4


    def test_auto_sub_moves_bench_player_to_starting_position(self):
        """Auto-sub removes player from bench; incoming player no longer counts."""
        picks = [
            {"element": 1},  # position 1 (will be subbed out)
            {"element": 2},  # position 2
            {"element": 3},  # position 3
            {"element": 4},  # position 4
            {"element": 5},  # position 5
            {"element": 6},  # position 6
            {"element": 7},  # position 7
            {"element": 8},  # position 8
            {"element": 9},  # position 9
            {"element": 10}, # position 10
            {"element": 11}, # position 11
            {"element": 12}, # position 12 (bench)
            {"element": 13}, # position 13 (bench)
            {"element": 14}, # position 14 (bench)
            {"element": 15}, # position 15 (bench, will be subbed in)
        ]
        player_points = pd.DataFrame([
            {"id": 1, "pred_total_points": 10},
            {"id": 2, "pred_total_points": 8},
            {"id": 12, "pred_total_points": 5},
            {"id": 13, "pred_total_points": 6},
            {"id": 14, "pred_total_points": 7},
            {"id": 15, "pred_total_points": 4},
        ]).set_index("id")
        auto_subs = [{"element_in": 15, "element_out": 1}]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 18


    def test_auto_sub_removes_player_entirely(self):
        """Auto-sub removes bench player; remaining bench positions sum correctly."""
        picks = [
            {"element": 1},  # position 1 (will be subbed out)
            {"element": 2},  # position 2
            {"element": 3},  # position 3
            {"element": 4},  # position 4
            {"element": 5},  # position 5
            {"element": 6},  # position 6
            {"element": 7},  # position 7
            {"element": 8},  # position 8
            {"element": 9},  # position 9
            {"element": 10}, # position 10
            {"element": 11}, # position 11
            {"element": 12}, # position 12 (bench)
            {"element": 13}, # position 13 (bench)
            {"element": 14}, # position 14 (bench)
            {"element": 15}, # position 15 (bench, will be subbed in)
        ]
        player_points = pd.DataFrame([
            {"id": 1, "pred_total_points": 10},
            {"id": 2, "pred_total_points": 8},
            {"id": 12, "pred_total_points": 5},
            {"id": 13, "pred_total_points": 6},
            {"id": 14, "pred_total_points": 7},
            {"id": 15, "pred_total_points": 4},
        ]).set_index("id")
        auto_subs = [{"element_in": 15, "element_out": 1}]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 18


    def test_multiple_auto_subs(self):
        """Multiple subs applied; bench excludes all moved-in and moved-out players."""
        picks = [
            {"element": 1},  # position 1 (will be subbed out)
            {"element": 2},  # position 2 (will be subbed out)
            {"element": 3},  # position 3
            {"element": 4},  # position 4
            {"element": 5},  # position 5
            {"element": 6},  # position 6
            {"element": 7},  # position 7
            {"element": 8},  # position 8
            {"element": 9},  # position 9
            {"element": 10}, # position 10
            {"element": 11}, # position 11
            {"element": 12}, # position 12 (bench, will be subbed in)
            {"element": 13}, # position 13 (bench, will be subbed in)
            {"element": 14}, # position 14 (bench)
            {"element": 15}, # position 15 (bench)
        ]
        player_points = pd.DataFrame([
            {"id": 1, "pred_total_points": 10},
            {"id": 2, "pred_total_points": 8},
            {"id": 12, "pred_total_points": 5},
            {"id": 13, "pred_total_points": 6},
            {"id": 14, "pred_total_points": 7},
            {"id": 15, "pred_total_points": 4},
        ]).set_index("id")
        auto_subs = [
            {"element_in": 15, "element_out": 1},
            {"element_in": 14, "element_out": 2},
        ]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 11


    def test_bench_points_zero_or_positive(self):
        """Bench points must be non-negative (no data error)."""
        picks = [
            {"element": 1},
            {"element": 2},
            {"element": 3},
            {"element": 4},
            {"element": 5},
            {"element": 6},
            {"element": 7},
            {"element": 8},
            {"element": 9},
            {"element": 10},
            {"element": 11},
            {"element": 12},
        ]
        player_points = pd.DataFrame([
            {"id": 1, "pred_total_points": 10},
            {"id": 12, "pred_total_points": 5},
        ]).set_index("id")
        auto_subs = []

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench >= 0


    def test_all_bench_subbed_in(self):
        """All bench players subbed in; bench points = 0."""
        picks = [
            {"element": 1},
            {"element": 2},
            {"element": 3},
            {"element": 4},
            {"element": 5},
            {"element": 6},
            {"element": 7},
            {"element": 8},
            {"element": 9},
            {"element": 10},
            {"element": 11},
            {"element": 12},
            {"element": 13},
            {"element": 14},
            {"element": 15},
        ]
        player_points = pd.DataFrame([
            {"id": i, "pred_total_points": i * 2} for i in range(1, 16)
        ]).set_index("id")
        auto_subs = [
            {"element_in": 12, "element_out": 1},
            {"element_in": 13, "element_out": 2},
            {"element_in": 14, "element_out": 3},
            {"element_in": 15, "element_out": 4},
        ]

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 0


    def test_missing_player_in_points_treated_as_zero(self):
        """If a bench player has no prediction, treat as 0 points."""
        picks = [
            {"element": 1},
            {"element": 2},
            {"element": 3},
            {"element": 4},
            {"element": 5},
            {"element": 6},
            {"element": 7},
            {"element": 8},
            {"element": 9},
            {"element": 10},
            {"element": 11},
            {"element": 12},
            {"element": 13},
        ]
        player_points = pd.DataFrame([
            {"id": 1, "pred_total_points": 10},
            {"id": 12, "pred_total_points": 5},
        ]).set_index("id")
        auto_subs = []

        bench = compute_bench_points(picks, player_points, auto_subs)

        assert bench == 5
