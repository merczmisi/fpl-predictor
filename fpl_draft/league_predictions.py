"""Compute and cache expected points for completed league matchups."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import requests

from fpl_draft import api, storage
from fpl_draft.predict import _prediction_points

logger = logging.getLogger(__name__)


def league_bench_points(
    client: Any,
    league_id: int,
    event_id: int,
    db_path: str | Path | None = None,
) -> dict:
    """Calculate and cache bench points for completed league matchups."""
    league = api.get_league_details(client, league_id)
    return _bench_points_gameweek(client, league_id, event_id, league, db_path)


def _bench_points_gameweek(
    client: Any,
    league_id: int,
    event_id: int,
    league: dict,
    db_path: str | Path | None,
) -> dict:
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
    cached = storage.load_league_bench_points(league_id, event_id, db_path)
    missing = participants - cached.keys()
    errors = []
    if missing:
        try:
            live_data = api.get_event_live(client, event_id)
            elements = live_data.get("elements", {})
            if not isinstance(elements, dict):
                raise ValueError("Live event data has invalid elements structure.")
        except (ValueError, requests.RequestException) as exc:
            logger.warning(
                "Cannot load live data for league %s, GW%s: %s",
                league_id,
                event_id,
                exc,
            )
            return {
                "data": [
                    {"league_entry": entry, "bench_points": cached[entry]}
                    for entry in sorted(participants & cached.keys())
                ],
                "errors": [
                    {"league_entry": entry, "detail": str(exc)}
                    for entry in sorted(missing)
                ],
            }
        for league_entry_id in sorted(missing):
            try:
                if league_entry_id not in entry_ids:
                    raise ValueError("No Draft entry ID found for this league entry.")
                entry_id = entry_ids[league_entry_id]
                picks = api.get_event_picks(client, entry_id, event_id)
                subs = api.get_event_auto_subs(client, entry_id, event_id)

                if len(picks) < 15:
                    logger.warning(
                        "Entry %s has %d picks, expected 15 (11 starters + 4 bench).",
                        entry_id,
                        len(picks),
                    )

                starting_positions = {pick.get("element") for pick in picks[:11]}
                bench_positions = {pick.get("element") for pick in picks[11:15]}

                for sub in subs:
                    if sub.get("event") == event_id:
                        element_out = sub.get("element_out")
                        element_in = sub.get("element_in")
                        if element_out in starting_positions:
                            starting_positions.discard(element_out)
                            bench_positions.add(element_out)
                        if element_in in bench_positions:
                            bench_positions.discard(element_in)
                            starting_positions.add(element_in)

                bench_total = 0.0
                for player_id in bench_positions:
                    player_data = elements.get(str(player_id), {})
                    stats = player_data.get("stats", {})
                    bench_total += float(stats.get("total_points", 0))

                storage.save_league_bench_points(
                    league_id,
                    event_id,
                    league_entry_id,
                    entry_id,
                    bench_total,
                    None,
                    db_path,
                )
            except (ValueError, requests.RequestException) as exc:
                logger.warning(
                    "Cannot calculate bench points for league %s, GW%s, entry %s: %s",
                    league_id,
                    event_id,
                    league_entry_id,
                    exc,
                )
                errors.append({"league_entry": league_entry_id, "detail": str(exc)})

        cached = storage.load_league_bench_points(league_id, event_id, db_path)

    return {
        "data": [
            {"league_entry": entry, "bench_points": cached[entry]}
            for entry in sorted(participants & cached.keys())
        ],
        "errors": errors,
    }


def league_bench_points_summary(
    client: Any,
    league_id: int,
    db_path: str | Path | None = None,
) -> dict:
    """Calculate missing bench points for every finished gameweek."""
    league = api.get_league_details(client, league_id)
    events = sorted(
        {match["event"] for match in league.get("matches", []) if match.get("finished")}
    )
    data, errors = [], []
    for event_id in events:
        result = _bench_points_gameweek(
            client, league_id, event_id, league, db_path
        )
        data.extend(
            {
                "league_id": league_id,
                "gameweek": event_id,
                "league_entry_id": row["league_entry"],
                "bench_points": row["bench_points"],
            }
            for row in result["data"]
        )
        errors.extend({"gameweek": event_id, **error} for error in result["errors"])
    return {"data": data, "errors": errors}


def league_expected_points(
    client: Any,
    league_id: int,
    event_id: int,
    db_path: str | Path | None = None,
) -> dict:
    league = api.get_league_details(client, league_id)
    return _expected_points_gameweek(client, league_id, event_id, league, db_path)


def _expected_points_gameweek(
    client: Any,
    league_id: int,
    event_id: int,
    league: dict,
    db_path: str | Path,
) -> dict:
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
    cached = storage.load_league_expected_points(league_id, event_id, db_path)
    missing = participants - cached.keys()
    errors = []
    if missing:
        try:
            feed = api.get_predictions(event_id)
            draft_dt = (league.get("league") or {}).get("draft_dt")
            if not isinstance(draft_dt, str) or len(draft_dt) < 7:
                raise ValueError(
                    "League draft date is unavailable; cannot verify prediction season."
                )
            year = int(draft_dt[:4])
            if int(draft_dt[5:7]) < 7:
                year -= 1
            season = f"{year}-{str(year + 1)[-2:]}"
            if feed.get("season") != season:
                raise ValueError(
                    f"Prediction season {feed.get('season')!r} does not match league season {season}."
                )
            points = _prediction_points(feed, event_id)
        except (ValueError, requests.RequestException) as exc:
            logger.warning(
                "Cannot load predictions for league %s, GW%s: %s",
                league_id,
                event_id,
                exc,
            )
            return {
                "data": [
                    {"league_entry": entry, "expected_points": cached[entry]}
                    for entry in sorted(participants & cached.keys())
                ],
                "errors": [
                    {"league_entry": entry, "detail": str(exc)}
                    for entry in sorted(missing)
                ],
            }
        for league_entry_id in sorted(missing):
            try:
                if league_entry_id not in entry_ids:
                    raise ValueError("No Draft entry ID found for this league entry.")
                entry_id = entry_ids[league_entry_id]
                picks = api.get_event_picks(client, entry_id, event_id)
                starters = [pick.get("element") for pick in picks[:11]]
                if (
                    len(starters) != 11
                    or any(
                        not isinstance(player, int) or isinstance(player, bool)
                        for player in starters
                    )
                    or len(set(starters)) != 11
                ):
                    raise ValueError("Expected 11 distinct starting player IDs.")
                if len(picks) < 15:
                    logger.warning(
                        "Entry %s has %d picks, expected 15 (11 starters + 4 bench).",
                        entry_id,
                        len(picks),
                    )
                missing_players = sorted(set(starters) - set(points.index))
                if missing_players:
                    raise ValueError(
                        "Missing predictions for player IDs: "
                        + ", ".join(map(str, missing_players))
                    )
                total = float(points.loc[starters].sum())

                storage.save_league_expected_points(
                    league_id,
                    event_id,
                    league_entry_id,
                    entry_id,
                    total,
                    feed.get("generated_at"),
                    db_path,
                )
            except (ValueError, requests.RequestException) as exc:
                logger.warning(
                    "Cannot calculate expected points for league %s, GW%s, entry %s: %s",
                    league_id,
                    event_id,
                    league_entry_id,
                    exc,
                )
                errors.append({"league_entry": league_entry_id, "detail": str(exc)})

        cached = storage.load_league_expected_points(league_id, event_id, db_path)

    return {
        "data": [
            {"league_entry": entry, "expected_points": cached[entry]}
            for entry in sorted(participants & cached.keys())
        ],
        "errors": errors,
    }


def league_expected_points_summary(
    client: Any,
    league_id: int,
    db_path: str | Path | None = None,
) -> dict:
    """Return expected points and errors for every finished gameweek."""
    league = api.get_league_details(client, league_id)
    events = sorted(
        {match["event"] for match in league.get("matches", []) if match.get("finished")}
    )
    data, errors = [], []
    for event_id in events:
        result = _expected_points_gameweek(client, league_id, event_id, league, db_path)
        data.extend(
            {
                "league_id": league_id,
                "gameweek": event_id,
                "league_entry_id": row["league_entry"],
                "expected_points": row["expected_points"],
            }
            for row in result["data"]
        )
        errors.extend({"gameweek": event_id, **error} for error in result["errors"])
    return {"data": data, "errors": errors}
