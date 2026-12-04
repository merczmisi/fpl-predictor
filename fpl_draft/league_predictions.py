"""Compute and cache expected points for completed league matchups."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import requests

from fpl_draft import api, storage
from fpl_draft.features import compute_bench_points
from fpl_draft.predict import _prediction_points

logger = logging.getLogger(__name__)


def league_expected_points(
    client: Any,
    league_id: int,
    event_id: int,
    db_path: str | Path = storage.DEFAULT_DB_PATH,
) -> dict:
    league = api.get_league_details(client, league_id)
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
        match[key]
        for match in matches
        for key in ("league_entry_1", "league_entry_2")
    }
    cached = storage.load_league_expected_points(league_id, event_id, db_path)
    missing = participants - cached.keys()
    errors = []
    if missing:
        try:
            feed = api.get_predictions(event_id)
            draft_dt = (league.get("league") or {}).get("draft_dt")
            if not isinstance(draft_dt, str) or len(draft_dt) < 7:
                raise ValueError("League draft date is unavailable; cannot verify prediction season.")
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
                "Cannot load predictions for league %s, GW%s: %s", league_id, event_id, exc
            )
            return {
                "data": [
                    {"league_entry": entry, "expected_points": cached[entry]}
                    for entry in sorted(participants & cached.keys())
                ],
                "errors": [
                    {"league_entry": entry, "detail": str(exc)} for entry in sorted(missing)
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
                    or any(not isinstance(player, int) or isinstance(player, bool) for player in starters)
                    or len(set(starters)) != 11
                ):
                    raise ValueError("Expected 11 distinct starting player IDs.")
                if len(picks) < 15:
                    logger.warning(
                        "Entry %s has %d picks, expected 15 (11 starters + 4 bench).",
                        entry_id, len(picks),
                    )
                missing_players = sorted(set(starters) - set(points.index))
                if missing_players:
                    raise ValueError(
                        "Missing predictions for player IDs: "
                        + ", ".join(map(str, missing_players))
                    )
                total = float(points.loc[starters].sum())
                
                # Compute bench points
                auto_subs = api.get_event_auto_subs(client, entry_id, event_id)
                # Filter subs to only current event
                current_event_subs = [sub for sub in auto_subs if sub.get("event") == event_id]
                bench_elements = [
                    pick.get("element")
                    for pick in picks
                    if 12 <= pick.get("position", 0) <= 15
                ]
                bench = compute_bench_points(picks, points, current_event_subs)
                logger.debug(
                    "League entry %s GW%s: expected=%s, bench=%s, picks=%d, event_subs=%d (from %d total)",
                    league_entry_id, event_id, total, bench, len(picks), len(current_event_subs), len(auto_subs),
                )
                # Check if bench players are in predictions
                missing_bench = [e for e in bench_elements if e not in points.index]
                if missing_bench:
                    logger.warning(
                        "Bench players missing from predictions (entry %s, GW%s): %s",
                        league_entry_id, event_id, missing_bench,
                    )
                
                storage.save_league_expected_points(
                    league_id, event_id, league_entry_id, entry_id, total,
                    feed.get("generated_at"), db_path, bench_points=bench,
                )
            except (ValueError, requests.RequestException) as exc:
                logger.warning(
                    "Cannot calculate expected points for league %s, GW%s, entry %s: %s",
                    league_id, event_id, league_entry_id, exc,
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
