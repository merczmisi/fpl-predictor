"""Optimal completed-gameweek selections for Draft leagues."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import requests

from fpl_draft import api, storage

logger = logging.getLogger(__name__)
FORMATIONS = (
    (3, 4, 3),
    (3, 5, 2),
    (4, 3, 3),
    (4, 4, 2),
    (4, 5, 1),
    (5, 2, 3),
    (5, 3, 2),
    (5, 4, 1),
)


def compute_optimal_points(
    selection: dict, event_id: int, positions: dict[int, int], elements: dict
) -> int:
    """Maximize player points subject to the specified Draft formations."""
    picks = selection.get("picks")
    subs = selection.get("subs")
    if not isinstance(picks, list) or not isinstance(subs, list):
        raise ValueError("Selection must contain picks and subs lists.")
    if not all(isinstance(pick, dict) for pick in picks):
        raise ValueError("Invalid pick in selection.")
    by_position = {pick.get("position"): pick.get("element") for pick in picks}
    players = list(by_position.values())
    if (
        len(picks) != 15
        or set(by_position) != set(range(1, 16))
        or any(
            not isinstance(player, int) or isinstance(player, bool)
            for player in players
        )
        or len(set(players)) != 15
    ):
        raise ValueError("Expected 15 distinct players at positions 1-15.")

    starters = set(by_position[position] for position in range(1, 12))
    bench = set(by_position[position] for position in range(12, 16))
    for sub in subs:
        if not isinstance(sub, dict):
            raise ValueError("Invalid automatic substitution.")
        if sub.get("event") != event_id:
            continue
        player_out, player_in = sub.get("element_out"), sub.get("element_in")
        # Some FPL responses already place substituted players in their final positions.
        if player_out in starters and player_in in bench:
            starters.remove(player_out)
            starters.add(player_in)
            bench.remove(player_in)
            bench.add(player_out)
        elif player_out not in bench or player_in not in starters:
            raise ValueError("Automatic substitution does not match the selection.")

    scores: dict[int, list[int]] = {1: [], 2: [], 3: [], 4: []}
    for player in starters | bench:
        position = positions.get(player)
        if position not in scores:
            raise ValueError(f"Missing position for player {player}.")
        player_data = elements.get(str(player))
        if not isinstance(player_data, dict) or not isinstance(
            player_data.get("stats"), dict
        ):
            raise ValueError(f"Missing live points for player {player}.")
        points = player_data["stats"].get("total_points")
        if not isinstance(points, int) or isinstance(points, bool):
            raise ValueError(f"Invalid live points for player {player}.")
        scores[position].append(points)
    if [len(scores[position]) for position in range(1, 5)] != [2, 5, 5, 3]:
        raise ValueError(
            "Expected a squad of 2 goalkeepers, 5 defenders, 5 midfielders and 3 forwards."
        )
    for values in scores.values():
        values.sort(reverse=True)
    return scores[1][0] + max(
        sum(scores[2][:defenders])
        + sum(scores[3][:midfielders])
        + sum(scores[4][:forwards])
        for defenders, midfielders, forwards in FORMATIONS
    )


def _gameweek(
    client: Any,
    league_id: int,
    event_id: int,
    league: dict,
    db_path: str | Path,
    positions: dict[int, int] | None = None,
) -> tuple[dict, dict[int, int] | None]:
    matches = [
        match
        for match in league.get("matches", [])
        if match.get("event") == event_id and match.get("finished")
    ]
    if not matches:
        raise ValueError(f"No completed matches found for gameweek {event_id}.")
    entry_ids = {
        entry["id"]: entry["entry_id"]
        for entry in league.get("league_entries", [])
        if entry.get("id") is not None and entry.get("entry_id") is not None
    }
    participants = {
        match[key] for match in matches for key in ("league_entry_1", "league_entry_2")
    }
    cached = storage.load_league_optimal_points(league_id, event_id, db_path)
    missing = participants - cached.keys()
    errors = []
    if missing:
        try:
            if positions is None:
                bootstrap = api.get_bootstrap_static(client)
                raw_elements = bootstrap.get("elements")
                if not isinstance(raw_elements, list):
                    raise ValueError("Bootstrap data has invalid elements structure.")
                positions = {
                    element["id"]: element["element_type"]
                    for element in raw_elements
                    if isinstance(element, dict)
                    and "id" in element
                    and "element_type" in element
                }
            live = api.get_event_live(client, event_id)
            elements = live.get("elements")
            if not isinstance(elements, dict):
                raise ValueError("Live event data has invalid elements structure.")
        except (ValueError, requests.RequestException) as exc:
            logger.warning(
                "Cannot load optimal points for league %s, GW%s: %s",
                league_id,
                event_id,
                exc,
            )
            errors = [
                {"league_entry": entry, "detail": str(exc)} for entry in sorted(missing)
            ]
        else:
            for league_entry_id in sorted(missing):
                try:
                    if league_entry_id not in entry_ids:
                        raise ValueError(
                            "No Draft entry ID found for this league entry."
                        )
                    entry_id = entry_ids[league_entry_id]
                    selection = api.get_event_selection(client, entry_id, event_id)
                    total = compute_optimal_points(
                        selection, event_id, positions, elements
                    )
                    storage.save_league_optimal_points(
                        league_id, event_id, league_entry_id, entry_id, total, db_path
                    )
                except (ValueError, requests.RequestException) as exc:
                    logger.warning(
                        "Cannot calculate optimal points for league %s, GW%s, entry %s: %s",
                        league_id,
                        event_id,
                        league_entry_id,
                        exc,
                    )
                    errors.append({"league_entry": league_entry_id, "detail": str(exc)})
            cached = storage.load_league_optimal_points(league_id, event_id, db_path)
    return {
        "data": [
            {"league_entry": entry, "optimal_points": cached[entry]}
            for entry in sorted(participants & cached.keys())
        ],
        "errors": errors,
    }, positions


def league_optimal_points(
    client: Any,
    league_id: int,
    event_id: int,
    db_path: str | Path = storage.DEFAULT_DB_PATH,
) -> dict:
    league = api.get_league_details(client, league_id)
    return _gameweek(client, league_id, event_id, league, db_path)[0]


def league_optimal_points_summary(
    client: Any,
    league_id: int,
    db_path: str | Path = storage.DEFAULT_DB_PATH,
) -> dict:
    """Calculate missing results for every finished match, then return the full summary."""
    league = api.get_league_details(client, league_id)
    events = sorted(
        {match["event"] for match in league.get("matches", []) if match.get("finished")}
    )
    data, errors = [], []
    positions = None
    for event_id in events:
        result, positions = _gameweek(
            client, league_id, event_id, league, db_path, positions
        )
        data.extend(
            {
                "league_id": league_id,
                "gameweek": event_id,
                "league_entry_id": row["league_entry"],
                "optimal_points": row["optimal_points"],
            }
            for row in result["data"]
        )
        errors.extend({"gameweek": event_id, **error} for error in result["errors"])
    return {"data": data, "errors": errors}
