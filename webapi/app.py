from __future__ import annotations

import asyncio
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from fpl_draft import storage
from fpl_draft.http import FPL_HTTP_TIMEOUT_SECONDS, TimeoutSession
from fpl_draft.api import (
    get_bootstrap_static,
    get_element_status,
    get_event_picks,
    get_event_fixtures,
    get_fixtures,
    get_game,
    get_league_details,
    get_predictions,
    resolve_draft_entry,
)
from fpl_draft.features import get_next_opponent, get_team_fixture_difficulty
from fpl_draft.league_predictions import (
    league_bench_points,
    league_bench_points_summary as calculate_bench_points_summary,
    league_expected_points,
    league_expected_points_summary,
)
from fpl_draft.optimal_points import (
    league_optimal_points,
    league_optimal_points_summary,
)
from fpl_draft.predict import (
    compute_expected_points_for_public_squad,
    get_public_traded_players,
)
from fpl_draft.rate_limit import (
    is_hosted_deployment,
    RateLimitMiddleware,
    validate_hosted_proxy_configuration,
)
from fpl_draft.storage import load_league_bench_points, load_league_expected_points

logger = logging.getLogger(__name__)
browser_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fpl-browser")


app = FastAPI(title="FPL Draft API")

_hosted = is_hosted_deployment()
_trusted_proxy_networks = validate_hosted_proxy_configuration()
app.add_middleware(
    RateLimitMiddleware,
    enabled=_hosted,
    trusted_proxy_networks=_trusted_proxy_networks,
)

# Allow CORS from localhost dev servers (adjust in production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def initialize_history_storage() -> None:
    """Fail startup instead of silently replacing unavailable hosted history."""
    validate_hosted_proxy_configuration()
    storage.initialize_database()


_instance_token = os.environ.get("FPL_INSTANCE_TOKEN", "unknown")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "instance": _instance_token}


def _fetch_league_details(league_id: int):
    return get_league_details(_public_client(), league_id)


def _public_client():
    return TimeoutSession()


def _upstream_error_detail(service: str, exc: Exception) -> str:
    if isinstance(exc, requests.Timeout):
        return (
            f"{service} timed out after {FPL_HTTP_TIMEOUT_SECONDS} seconds. "
            "Retry in a moment."
        )
    if isinstance(exc, requests.HTTPError):
        status = exc.response.status_code if exc.response is not None else None
        if status is not None:
            return f"{service} upstream failure (HTTP {status}). " "Retry in a moment."
    if isinstance(exc, requests.RequestException):
        return f"{service} unavailable. Retry in a moment."
    return f"{service} upstream failure. Retry in a moment."


def _resolve_public_team(entry_id: int, league_id: Optional[int]):
    return resolve_draft_entry(_public_client(), entry_id, league_id)


def _fetch_public_squad(entry_id: int, league_id: int, event_id: int):
    return compute_expected_points_for_public_squad(
        _public_client(),
        entry_id,
        league_id,
        event_id,
    )


def _fetch_public_lineup(entry_id: int, event_id: int):
    return get_event_picks(_public_client(), entry_id, event_id)


def _fetch_public_trades(entry_id: int, league_id: int):
    return get_public_traded_players(_public_client(), entry_id, league_id)


def _fetch_league_expected_points(league_id: int, event_id: int):
    return league_expected_points(_public_client(), league_id, event_id)


def _fetch_league_expected_points_summary(league_id: int):
    return league_expected_points_summary(_public_client(), league_id)


def _fetch_league_bench_points(league_id: int, event_id: int):
    return league_bench_points(_public_client(), league_id, event_id)


def _fetch_league_optimal_points(league_id: int, event_id: int):
    return league_optimal_points(_public_client(), league_id, event_id)


def _fetch_league_optimal_points_summary(league_id: int):
    return league_optimal_points_summary(_public_client(), league_id)


def _fetch_element_status(league_id: int):
    return get_element_status(_public_client(), league_id)


def _fetch_traded_players(entry_id: int, league_id: int, event_id: Optional[int]):
    return get_public_traded_players(_public_client(), entry_id, league_id)


def _fetch_game_state():
    return get_game(_public_client())


@app.get("/draft/resolve")
async def resolve_public_team(entry_id: int, league_id: Optional[int] = None):
    """Resolve a public Draft team to a Draft league without authentication."""
    if entry_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft team ID.")
    if league_id is not None and league_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft league ID.")

    try:
        return await asyncio.get_running_loop().run_in_executor(
            None,
            _resolve_public_team,
            entry_id,
            league_id,
        )
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        if status == 404:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Draft team ID {entry_id} or Draft league ID "
                    f"{league_id or 'from discovery'} was not found."
                ),
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except requests.Timeout as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        logger.exception("Failed to resolve public Draft team")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/draft/squad")
async def public_squad(entry_id: int, league_id: int, event_id: int):
    """Return a selected team's current 15-player public Draft squad."""
    if entry_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft team ID.")
    if league_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft league ID.")
    if event_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft event ID.")

    try:
        loop = asyncio.get_running_loop()
        df = await loop.run_in_executor(
            None,
            _fetch_public_squad,
            entry_id,
            league_id,
            event_id,
        )
        records = df.fillna("").to_dict(orient="records")
        response = {
            "data": records,
            "entry_id": entry_id,
            "league_id": league_id,
        }
        if records and any("suggested_starting" in record for record in records):
            starting_records = sorted(
                (record for record in records if record.get("suggested_starting")),
                key=lambda record: (
                    record["element_type"],
                    -float(record["expected_points"]),
                    record["id"],
                ),
            )
            starting = [record["id"] for record in starting_records]
            substitutes = sorted(
                (
                    record
                    for record in records
                    if record.get("suggested_sub_order", 0) > 0
                ),
                key=lambda record: record["suggested_sub_order"],
            )
            formation = {
                2: sum(
                    record["element_type"] == 2
                    for record in records
                    if record["id"] in starting
                ),
                3: sum(
                    record["element_type"] == 3
                    for record in records
                    if record["id"] in starting
                ),
                4: sum(
                    record["element_type"] == 4
                    for record in records
                    if record["id"] in starting
                ),
            }
            response["lineup"] = {
                "starting_ids": starting,
                "sub_ids": [record["id"] for record in substitutes],
                "formation": [formation[2], formation[3], formation[4]],
            }
        return {
            **response,
        }
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        if status == 404:
            raise HTTPException(
                status_code=404, detail="Public Draft team or league was not found."
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to load public Draft squad")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/draft/lineup")
async def public_lineup(entry_id: int, event_id: int):
    """Return a team's selected players for a Draft event."""
    if entry_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft team ID.")
    if event_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft event ID.")

    try:
        data = await asyncio.get_running_loop().run_in_executor(
            None, _fetch_public_lineup, entry_id, event_id
        )
        return {"data": data}
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        if status == 404:
            raise HTTPException(
                status_code=404, detail="Draft team or event was not found."
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to load public Draft lineup")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/draft/trades")
async def public_trades(entry_id: int, league_id: int):
    """Return public trade details for a selected team's current squad."""
    if entry_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft team ID.")
    if league_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid Draft league ID.")

    try:
        data = await asyncio.get_running_loop().run_in_executor(
            None, _fetch_public_trades, entry_id, league_id
        )
        return {"data": data}
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/game_state")
async def game_state():
    """Return the Draft game/event status so callers can resolve the active event id."""

    try:
        loop = asyncio.get_running_loop()
        game = await loop.run_in_executor(None, _fetch_game_state)

        return {
            "current_event": game.get("current_event"),
            "next_event": game.get("next_event"),
            "current_event_finished": game.get("current_event_finished"),
        }

    except requests.RequestException as exc:
        logger.warning("Failed to fetch game state: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        msg = str(exc)
        logger.exception("Failed to fetch game state")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/predictions")
async def predictions(event_id: int):
    """Return the public model predictions for every player in a gameweek."""

    try:
        loop = asyncio.get_running_loop()
        body = await loop.run_in_executor(None, get_predictions, event_id)
        return {"gw": body.get("gw"), "data": body.get("players") or []}
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(
            status_code=404 if status == 404 else 502,
            detail=(
                f"No predictions available for event {event_id}. " "Retry in a moment."
            ),
        )
    except requests.RequestException as exc:
        logger.warning("Failed to fetch predictions: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Prediction feed", exc),
        )
    except Exception as exc:
        logger.exception("Failed to fetch predictions")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Prediction feed", exc),
        )


def _fetch_player_fixtures(event_id: int) -> dict:
    client = _public_client()
    bootstrap = get_bootstrap_static(client)
    fixtures = get_event_fixtures(client, event_id)
    difficulties = get_fixtures(client, event_id)
    team_names = {team["id"]: team["name"] for team in bootstrap["teams"]}
    by_team = {
        team_id: {
            "next_opponent": get_next_opponent(team_id, fixtures, team_names),
            "next_match_difficulty": get_team_fixture_difficulty(team_id, difficulties),
        }
        for team_id in team_names
    }
    return {player["id"]: by_team[player["team"]] for player in bootstrap["elements"]}


@app.get("/draft/player-fixtures")
async def player_fixtures(event_id: int):
    """Return fixture labels and difficulties for players in an event."""
    try:
        loop = asyncio.get_running_loop()
        return {"data": await loop.run_in_executor(None, _fetch_player_fixtures, event_id)}
    except Exception as exc:
        logger.exception("Failed to fetch player fixtures")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Fixture data", exc),
        )


@app.get("/league/details")
async def league_details(league_id: int):
    """Return league standings/entries for a draft league id.

    Query parameters:
    - `league_id` (int): draft league id.
    """

    try:
        loop = asyncio.get_running_loop()
        payload = await loop.run_in_executor(
            browser_executor,
            _fetch_league_details,
            league_id,
        )

        return payload

    except requests.RequestException as exc:
        logger.warning("Failed to fetch league details: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        msg = str(exc)
        logger.exception("Failed to fetch league details")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/expected_points")
async def league_expected_points_endpoint(league_id: int, event_id: int):
    """Return cached starting-11 predictions for completed league matches."""
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            browser_executor, _fetch_league_expected_points, league_id, event_id
        )
    except requests.HTTPError as exc:
        logger.warning("Failed to fetch league predictions: %s", exc)
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(
            status_code=404 if status == 404 else 502,
            detail=f"Unable to fetch gameweek {event_id} data: {exc}",
        )
    except ValueError as exc:
        logger.warning("Invalid league predictions for GW%s: %s", event_id, exc)
        raise HTTPException(status_code=422, detail=str(exc))
    except requests.RequestException as exc:
        logger.warning("Failed to fetch league expected points: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        logger.exception("Failed to fetch league expected points")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/expected_points_summary")
async def league_expected_points_summary_endpoint(league_id: int):
    """Return starting-11 predictions for all completed league matches."""
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            browser_executor, _fetch_league_expected_points_summary, league_id
        )
    except requests.RequestException as exc:
        logger.warning("Failed to fetch league expected points summary: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        logger.warning("Invalid league expected points summary: %s", exc)
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to fetch league expected points summary")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/bench_points")
async def league_bench_points_endpoint(league_id: int, event_id: int):
    """Return cached bench points for completed league matches."""
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            browser_executor, _fetch_league_bench_points, league_id, event_id
        )
    except requests.HTTPError as exc:
        logger.warning("Failed to fetch league bench points: %s", exc)
        status = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(
            status_code=404 if status == 404 else 502,
            detail=f"Unable to fetch gameweek {event_id} data: {exc}",
        )
    except ValueError as exc:
        logger.warning("Invalid league bench points for GW%s: %s", event_id, exc)
        raise HTTPException(status_code=422, detail=str(exc))
    except requests.RequestException as exc:
        logger.warning("Failed to fetch league bench points: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        logger.exception("Failed to fetch league bench points")
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/optimal_points")
async def league_optimal_points_endpoint(league_id: int, event_id: int):
    """Return optimal scores for completed matches in one gameweek."""
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            browser_executor, _fetch_league_optimal_points, league_id, event_id
        )
    except requests.RequestException as exc:
        logger.warning("Failed to fetch league optimal points: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/optimal_points_summary")
async def league_optimal_points_summary_endpoint(league_id: int):
    """Calculate and return optimal scores for every finished match."""
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            browser_executor, _fetch_league_optimal_points_summary, league_id
        )
    except requests.RequestException as exc:
        logger.warning("Failed to fetch league optimal points summary: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/element_status")
async def league_element_status(league_id: int):
    """Return per-player ownership (`owner` entry id or null) for a draft league."""

    try:
        loop = asyncio.get_running_loop()
        data = await loop.run_in_executor(
            browser_executor, _fetch_element_status, league_id
        )
        return {"data": data}

    except requests.RequestException as exc:
        logger.warning("Failed to fetch element status: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        msg = str(exc)
        logger.exception("Failed to fetch element status")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/traded_players")
async def traded_players(entry_id: int, league_id: int, event_id: Optional[int] = None):
    """Return trade history for players currently on `entry_id`'s squad.

    Query parameters:
    - `entry_id` (int): public entry id.
    - `league_id` (int): draft league id.
    - `event_id` (int, optional): unused by the underlying lookup, kept for API symmetry.
    """

    try:
        loop = asyncio.get_running_loop()
        results = await loop.run_in_executor(
            browser_executor,
            _fetch_traded_players,
            entry_id,
            league_id,
            event_id,
        )

        return {"data": results}

    except requests.RequestException as exc:
        logger.warning("Failed to fetch traded players: %s", exc)
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )
    except Exception as exc:
        msg = str(exc)
        logger.exception("Failed to fetch traded players")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(
            status_code=502,
            detail=_upstream_error_detail("Draft API", exc),
        )


@app.get("/league/bench_points_summary")
async def league_bench_points_summary(league_id: int):
    """Return bench points summary for all finished games across all gameweeks.

    Returns a list of bench point records including league_id, gameweek, league_entry_id, and bench_points.
    """
    try:
        loop = asyncio.get_running_loop()
        summary = await loop.run_in_executor(
            browser_executor,
            lambda: _fetch_bench_points_summary(league_id),
        )
        return summary
    except Exception as exc:
        msg = str(exc)
        logger.exception("Failed to fetch bench points summary")
        raise HTTPException(status_code=500, detail=msg)


def _fetch_bench_points_summary(league_id: int) -> dict:
    """Calculate missing bench points and return the full summary."""
    return calculate_bench_points_summary(
        _public_client(),
        league_id,
    )


if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    frontend_dist = Path(sys._MEIPASS) / "frontend" / "dist"
else:
    frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
