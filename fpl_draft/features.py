from typing import Dict

import pandas as pd


POSITIONS = {
    1: "gk",
    2: "def",
    3: "mid",
    4: "fwd",
}

SUGGESTED_FORMATIONS = (
    (3, 4, 3),
    (3, 5, 2),
    (4, 3, 3),
    (4, 4, 2),
    (4, 5, 1),
    (5, 2, 3),
    (5, 3, 2),
    (5, 4, 1),
)


def build_suggested_lineup(players: pd.DataFrame | list[dict]) -> dict:
    """Build a deterministic maximum-points lineup for a complete Draft squad."""
    if isinstance(players, pd.DataFrame):
        rows = players.to_dict(orient="records")
    elif isinstance(players, list):
        rows = players
    else:
        raise ValueError("Malformed squad: expected a DataFrame or a list of players.")

    if len(rows) != 15:
        raise ValueError(
            f"Malformed squad: expected 15 players, received {len(rows)}."
        )
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Malformed squad: invalid player record.")

    normalized = []
    ids = []
    for row in rows:
        player_id = row.get("id")
        position = row.get("element_type")
        points = row.get("expected_points")
        if (
            not isinstance(player_id, int)
            or isinstance(player_id, bool)
            or player_id <= 0
        ):
            raise ValueError("Malformed squad: invalid player ID.")
        if (
            not isinstance(position, int)
            or isinstance(position, bool)
            or position not in (1, 2, 3, 4)
        ):
            raise ValueError(f"Malformed squad: invalid position for player {player_id}.")
        if (
            isinstance(points, bool)
            or not isinstance(points, (int, float))
            or pd.isna(points)
            or not float("-inf") < float(points) < float("inf")
        ):
            raise ValueError(f"Missing or invalid predicted points for player {player_id}.")
        ids.append(player_id)
        normalized.append(
            {"id": player_id, "element_type": position, "expected_points": float(points)}
        )

    if len(set(ids)) != 15:
        raise ValueError("Malformed squad: player IDs must be distinct.")

    by_position = {
        position: [row for row in normalized if row["element_type"] == position]
        for position in (1, 2, 3, 4)
    }
    counts = [len(by_position[position]) for position in (1, 2, 3, 4)]
    if counts != [2, 5, 5, 3]:
        raise ValueError(
            "Malformed squad: expected 2 goalkeepers, 5 defenders, "
            "5 midfielders and 3 forwards."
        )

    def ranked(rows_for_position):
        return sorted(
            rows_for_position,
            key=lambda row: (-row["expected_points"], row["id"]),
        )

    best = None
    for defenders, midfielders, forwards in SUGGESTED_FORMATIONS:
        ranked_gks = ranked(by_position[1])
        starting_gk = ranked_gks[0]
        reserve_gk = ranked_gks[1]
        starting = [
            starting_gk,
            *ranked(by_position[2])[:defenders],
            *ranked(by_position[3])[:midfielders],
            *ranked(by_position[4])[:forwards],
        ]
        starting_ids = {row["id"] for row in starting}
        maximum = sum(row["expected_points"] for row in starting)
        tie_key = tuple(sorted(starting_ids))
        candidate = (maximum, tie_key, defenders, midfielders, forwards, starting, reserve_gk)
        if (
            best is None
            or maximum > best[0]
            or (maximum == best[0] and tie_key < best[1])
        ):
            best = candidate

    maximum, _, defenders, midfielders, forwards, starting, reserve_gk = best
    starting_ids = {row["id"] for row in starting}
    outfield_sub_ids = [
        row["id"]
        for row in sorted(
            (row for row in normalized if row["element_type"] != 1 and row["id"] not in starting_ids),
            key=lambda row: (-row["expected_points"], row["id"]),
        )
    ]
    sub_ids = [reserve_gk["id"], *outfield_sub_ids]

    return {
        "starting_ids": [row["id"] for row in starting],
        "sub_ids": sub_ids,
        "formation": (defenders, midfielders, forwards),
        "maximum_expected_points": maximum,
    }


compute_suggested_lineup = build_suggested_lineup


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
        picks: List of pick dicts with 'element' (player ID) and 'position' (1-15).
        player_points: Series or DataFrame indexed by player ID with predicted points.
                      If DataFrame, uses 'pred_total_points' column; if Series, uses values directly.
        auto_subs: List of auto-sub dicts with 'element_in' and 'element_out' keys.

    Returns:
        Sum of predicted points for players remaining in bench positions (12-15)
        after auto-subs applied. Players with no prediction are treated as 0.
        Result is always >= 0.
    """
    # Build a dict: position -> element_id from picks
    picks_by_position = {pick.get("position"): pick.get("element") for pick in picks}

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
                # Series: access value directly
                points = player_points.loc[element_id]
            bench_total += points if pd.notna(points) else 0
        # If player not in points, treat as 0 (already added 0)

    return max(0, int(bench_total))
