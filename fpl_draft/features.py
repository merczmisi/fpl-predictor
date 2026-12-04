from typing import Dict

import pandas as pd


POSITIONS = {
    1: "gk",
    2: "def",
    3: "mid",
    4: "fwd",
}


def get_next_opponent(
    team_id: int,
    fixtures: list[dict],
    team_names: Dict[int, str],
) -> str | None:
    """Resolve the name of the next opponent for ``team_id``.

    Scans ``fixtures`` (as returned by the event-fixtures endpoint) for the
    first fixture involving ``team_id`` and returns the opposing team's name,
    with " (H)"/" (A)" appended to indicate whether ``team_id`` plays at home
    or away.
    """
    for fixture in fixtures:
        home_team = fixture.get("team_h")
        away_team = fixture.get("team_a")
        if team_id == home_team:
            opponent = team_names.get(away_team)
            return f"{opponent} (H)"
        if team_id == away_team:
            opponent = team_names.get(home_team)
            return f"{opponent} (A)"
    return None


def get_fixture_started(team_id: int, fixtures: list[dict]) -> bool | None:
    """Return the `started` flag of the first fixture involving `team_id`.

    Returns `None` if no fixture for `team_id` is found in `fixtures`.
    """
    for fixture in fixtures:
        if team_id in (fixture.get("team_h"), fixture.get("team_a")):
            return fixture.get("started")
    return None


def get_team_fixture_difficulty(team_id: int, fixtures: list[dict]) -> int | None:
    """Return `team_id`'s difficulty for its fixture in `fixtures`.

    Expects fixtures shaped like the fantasy `fixtures` endpoint, i.e. with
    `team_h`/`team_a` and `team_h_difficulty`/`team_a_difficulty` fields.
    """
    for fixture in fixtures:
        if team_id == fixture.get("team_h"):
            return fixture.get("team_h_difficulty")
        if team_id == fixture.get("team_a"):
            return fixture.get("team_a_difficulty")
    return None


def sum_total_points_since_event(history: list[dict], event: int) -> int:
    """Sum `total_points` from `history` entries at or after `event`.

    Expects `history` shaped like the `element-summary` endpoint's
    `history` list, i.e. entries with `event` and `total_points` fields.
    """
    return sum(
        entry.get("total_points", 0) or 0
        for entry in history
        if entry.get("event", 0) >= event
    )


def normalize_league_details(payload: dict, game: dict) -> pd.DataFrame:
    """Convert a draft league-details payload into a tidy standings DataFrame.

    The returned rows are one per league participant for the current gameweek,
    with columns that map directly to a position-over-time chart. The gameweek
    comes from the Draft game payload's ``current_event`` field.
    """
    league = payload.get("league") or {}
    league_entries = payload.get("league_entries") or []
    standings = payload.get("standings") or []

    if not standings and not league_entries:
        return pd.DataFrame(
            columns=[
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
        )

    entry_meta_by_internal_id = {}
    for entry in league_entries:
        public_entry_id = entry.get("entry_id")
        internal_id = entry.get("id")
        entry_name = entry.get("entry_name")

        if public_entry_id is not None:
            entry_meta_by_internal_id[int(public_entry_id)] = {
                "entry_name": entry_name,
                "entry_id": int(public_entry_id),
            }

        if internal_id is not None:
            entry_meta_by_internal_id[int(internal_id)] = {
                "entry_name": entry_name,
                "entry_id": int(public_entry_id) if public_entry_id is not None else int(internal_id),
            }

    rows = []
    gameweek = game["current_event"]

    for item in standings:
        standing_entry_id = item.get("league_entry") or item.get("entry_id")
        if standing_entry_id is None:
            continue

        standing_entry_id = int(standing_entry_id)
        entry_meta = entry_meta_by_internal_id.get(standing_entry_id) or {}

        entry_name = (
            entry_meta.get("entry_name")
            or item.get("entry_name")
            or item.get("league_entry_name")
        )
        resolved_entry_id = (
            entry_meta.get("entry_id")
            or item.get("entry_id")
            or item.get("league_entry")
            or standing_entry_id
        )

        rows.append(
            {
                "league_id": league.get("id"),
                "league_name": league.get("name"),
                "gameweek": gameweek,
                "entry_id": int(resolved_entry_id),
                "entry_name": entry_name,
                "position": item.get("rank"),
                "total": item.get("total"),
                "points_for": item.get("points_for"),
                "points_against": item.get("points_against"),
            }
        )

    df = pd.DataFrame(rows)

    required = [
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

    for col in required:
        if col not in df.columns:
            df[col] = None

    return df[required]


def compute_base_points(df: pd.DataFrame) -> pd.DataFrame:
    """Compute `base_points` = 0.6*form + 0.4*points_per_game.

    Returns a new DataFrame (the same object modified) with `base_points` column.
    """
    df["base_points"] = (
        0.6 * df["form"] + 0.4 * df["points_per_game"]
    )
    return df


def rank_players_by_position(
    df: pd.DataFrame, position: str | None = None, n: int = 20
) -> pd.DataFrame:
    """Return the top ``n`` players ranked by form and points per game."""
    if position is not None:
        position = position.lower()
        valid_positions = set(POSITIONS.values())
        if position not in valid_positions:
            choices = ", ".join(sorted(valid_positions))
            raise ValueError(f"Invalid position '{position}'. Choose from: {choices}")

    if n < 0:
        raise ValueError("n must be non-negative")

    ranked = df.copy()
    for column in ("form", "points_per_game"):
        ranked[column] = pd.to_numeric(ranked[column], errors="coerce")

    ranked = compute_base_points(ranked)
    ranked["element_type"] = pd.to_numeric(
        ranked["element_type"], errors="coerce"
    ).map(POSITIONS)

    if position is not None:
        ranked = ranked[ranked["element_type"] == position]

    columns = [
        "id",
        "web_name",
        "base_points",
        "team",
        "element_type",
        "form",
        "points_per_game",
    ]
    return (
        ranked
        .sort_values("base_points", ascending=False, na_position="last")
        .head(n)
        .reindex(columns=columns)
        .reset_index(drop=True)
    )


def apply_fdr_multiplier(
    df: pd.DataFrame, multiplier_map: Dict[int, float] | None = None
) -> pd.DataFrame:
    """Apply fixture difficulty multiplier based on `next_match_difficulty`.

    Adds `fdr_multiplier` and `fixture_adjusted_points` (rounded to 2 decimals).
    """
    if multiplier_map is None:
        multiplier_map = {
            1: 1.15,
            2: 1.08,
            3: 1.00,
            4: 0.92,
            5: 0.85,
        }

    df["fdr_multiplier"] = df["next_match_difficulty"].map(
        lambda v: multiplier_map.get(int(v)) if pd.notna(v) else None
    )

    df["fixture_adjusted_points"] = (
        df["base_points"] * df["fdr_multiplier"]
    ).round(2)

    return df


def compute_expected_points_from_df(df: pd.DataFrame) -> pd.DataFrame:
    """Compute `expected_points` using `fixture_adjusted_points` and
    `chance_of_playing_next_round`.

    Missing `chance_of_playing_next_round` is treated as 100.
    """
    df["expected_points"] = (
        df["fixture_adjusted_points"]
        * df["chance_of_playing_next_round"].fillna(100)
        / 100
    ).round(2)

    return df


def compute_bench_points(
    picks: list[dict],
    player_points,
    auto_subs: list[dict],
) -> int:
    """Compute bench points from picks and auto-subs.

    Args:
        picks: List of pick dicts with 'element' (player ID). Array index + 1 is position (1-15).
        player_points: Series or DataFrame indexed by player ID with predicted points.
                      If DataFrame, uses 'pred_total_points' column; if Series, uses values.
        auto_subs: List of auto-sub dicts with 'element_in' and 'element_out' keys.

    Returns:
        Sum of predicted points for players remaining in bench positions (12-15)
        after auto-subs applied. Players with no prediction are treated as 0.
        Result is always >= 0.
    """
    # Build a dict: position -> element_id from picks
    # Position is 1-indexed: picks[0] is position 1, picks[14] is position 15
    picks_by_position = {}
    for idx, pick in enumerate(picks):
        position = idx + 1
        element_id = pick.get("element")
        if element_id is not None:
            picks_by_position[position] = element_id

    # Identify which elements are moved in and out by auto-subs
    elements_in = {sub.get("element_in") for sub in auto_subs if sub.get("element_in") is not None}
    elements_out = {sub.get("element_out") for sub in auto_subs if sub.get("element_out") is not None}

    # Bench positions after subs: 12-15, excluding elements that were moved in
    bench_elements = []
    for position in range(12, 16):
        element_id = picks_by_position.get(position)
        if element_id is not None and element_id not in elements_in:
            bench_elements.append(element_id)

    # Sum predicted points for bench players
    bench_total = 0
    for element_id in bench_elements:
        if element_id in player_points.index:
            # Handle both Series and DataFrame
            if isinstance(player_points, pd.DataFrame):
                points = player_points.loc[element_id, "pred_total_points"]
            else:
                points = player_points.loc[element_id]
            bench_total += points if pd.notna(points) else 0
        # If player not in points, treat as 0 (already added 0)

    return max(0, int(bench_total))
