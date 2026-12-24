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

from fpl_draft.predict import (
    compute_expected_points_for_entry,
    compute_expected_points_for_entry_from_my_team,
    compute_expected_points_for_public_squad,
    get_public_traded_players,
    get_traded_players,
    get_traded_players_for_my_team,
)
from fpl_draft.api import (
    get_element_status,
    get_game,
    get_league_details,
    get_my_entry_set,
    get_predictions,
    resolve_draft_entry,
)
from fpl_draft.league_predictions import (
    league_expected_points,
    league_expected_points_summary,
    league_bench_points,
)
from fpl_draft.optimal_points import league_optimal_points, league_optimal_points_summary
from fpl_draft import storage
from fpl_draft.storage import load_league_expected_points, load_league_bench_points
logger = logging.getLogger(__name__)
browser_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fpl-browser")


app = FastAPI(title="FPL Draft API")

# Allow CORS from localhost dev servers (adjust in production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_instance_token = os.environ.get("FPL_INSTANCE_TOKEN", "unknown")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "instance": _instance_token}


def _auth_status() -> dict:
    """Report authentication as disabled for public API flows."""
    return {"connected": True, "mode": "disabled"}


@app.get("/auth/status")
async def auth_status() -> dict:
    return _auth_status()


@app.post("/auth/connect")
async def auth_connect() -> dict:
    """Authentication is not required by supported public flows."""
    return {"connected": True, "mode": "disabled"}


def _authenticated_client():
    """Return an unauthenticated client for legacy supported call paths."""
    return requests.Session()


def _compute_expected_points_my_team(event_id: int):
    client = _authenticated_client()
    return compute_expected_points_for_entry_from_my_team(client, event_id)


def _compute_expected_points(entry_id: int, event_id: Optional[int]):
    client = _authenticated_client()

    if event_id is None:
        game = get_game(client)
        event_id = (
            game["next_event"]
            if game["current_event_finished"]
            else game["current_event"]
        )

    return compute_expected_points_for_entry(client, entry_id, int(event_id))


def _fetch_bootstrap_dynamic_entry_set(entry_id: int):
    client = _authenticated_client()
    return get_my_entry_set(client)


def _fetch_league_details(league_id: int):
    return get_league_details(_public_client(), league_id)


def _public_client():
    return requests.Session()


def _resolve_public_team(entry_id: int, league_id: Optional[int]):
    return resolve_draft_entry(_public_client(), entry_id, league_id)


def _fetch_public_squad(entry_id: int, league_id: int, event_id: int):
    return compute_expected_points_for_public_squad(
        _public_client(),
        entry_id,
        league_id,
        event_id,
    )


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


def _fetch_traded_players_my_team(league_id: int, event_id: Optional[int]):
    client = _authenticated_client()
    return get_traded_players_for_my_team(client, league_id, event_id)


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
            detail=f"Draft API upstream failure: {exc}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Draft API unavailable: {exc}")
    except Exception as exc:
        logger.exception("Failed to resolve public Draft team")
        raise HTTPException(status_code=502, detail=f"Draft API upstream failure: {exc}")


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
                (record for record in records if record.get("suggested_sub_order", 0) > 0),
                key=lambda record: record["suggested_sub_order"],
            )
            formation = {
                2: sum(record["element_type"] == 2 for record in records if record["id"] in starting),
                3: sum(record["element_type"] == 3 for record in records if record["id"] in starting),
                4: sum(record["element_type"] == 4 for record in records if record["id"] in starting),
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
            raise HTTPException(status_code=404, detail="Public Draft team or league was not found.")
        raise HTTPException(status_code=502, detail=f"Draft API upstream failure: {exc}")
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Draft API unavailable: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to load public Draft squad")
        raise HTTPException(status_code=502, detail=f"Draft API upstream failure: {exc}")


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
        raise HTTPException(status_code=502, detail=f"Draft API unavailable: {exc}")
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

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        msg = str(exc)
        logger.exception("Failed to fetch game state")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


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
            detail=f"No predictions available for event {event_id}",
        )
    except Exception as exc:  # pragma: no cover - surface server errors as 500
        logger.exception("Failed to fetch predictions")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/expected_points/my_team")
async def expected_points_my_team(event_id: int):
    """Return expected points computed from the persistent `my-team` payload.

    Query parameters:
    - `event_id` (int): the gameweek/event id to compute expected points for.
    """

    try:
        loop = asyncio.get_running_loop()
        df = await loop.run_in_executor(
            browser_executor,
            _compute_expected_points_my_team,
            event_id,
        )

        # Convert DataFrame to JSON-serializable records
        records = df.fillna("").to_dict(orient="records")

        return {"data": records}

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        # Surface Draft API 403s more clearly
        msg = str(exc)
        logger.exception("Failed to compute expected points")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


@app.get("/expected_points")
async def expected_points(entry_id: int, event_id: Optional[int] = None):
    """Return expected points for an entry as JSON.

    Query parameters:
    - `entry_id` (int): public entry id
    - `event_id` (int, optional): gameweek/event id. Defaults to the active gameweek when omitted.
    """

    try:
        loop = asyncio.get_running_loop()
        df = await loop.run_in_executor(
            browser_executor,
            _compute_expected_points,
            entry_id,
            event_id,
        )

        # Convert DataFrame to JSON-serializable records
        records = df.fillna("").to_dict(orient="records")

        return {"data": records}

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        # Surface Draft API 403s more clearly
        msg = str(exc)
        logger.exception("Failed to compute expected points")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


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

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        msg = str(exc)
        logger.exception("Failed to fetch league details")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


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
    except Exception as exc:
        logger.exception("Failed to fetch league expected points")
        raise HTTPException(status_code=500, detail=str(exc))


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
        raise HTTPException(status_code=502, detail=str(exc))
    except ValueError as exc:
        logger.warning("Invalid league expected points summary: %s", exc)
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to fetch league expected points summary")
        raise HTTPException(status_code=500, detail=str(exc))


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
    except Exception as exc:
        logger.exception("Failed to fetch league bench points")
        raise HTTPException(status_code=500, detail=str(exc))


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
        raise HTTPException(status_code=502, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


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
        raise HTTPException(status_code=502, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/league/element_status")
async def league_element_status(league_id: int):
    """Return per-player ownership (`owner` entry id or null) for a draft league."""

    try:
        loop = asyncio.get_running_loop()
        data = await loop.run_in_executor(
            browser_executor, _fetch_element_status, league_id
        )
        return {"data": data}

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        msg = str(exc)
        logger.exception("Failed to fetch element status")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


@app.get("/traded_players/my_team")
async def traded_players_my_team(league_id: int, event_id: Optional[int] = None):
    """Return trade history for players on the persistent `my-team` squad.

    Query parameters:
    - `league_id` (int): draft league id.
    - `event_id` (int, optional): unused by the underlying lookup, kept for API symmetry.
    """

    try:
        loop = asyncio.get_running_loop()
        results = await loop.run_in_executor(
            browser_executor,
            _fetch_traded_players_my_team,
            league_id,
            event_id,
        )

        return {"data": results}

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        msg = str(exc)
        logger.exception("Failed to fetch traded players")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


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

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        msg = str(exc)
        logger.exception("Failed to fetch traded players")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


@app.get("/bootstrap_dynamic_entry_set")
async def bootstrap_dynamic_entry_set(entry_id: int):
    """Fetch the Draft `bootstrap-dynamic` payload and return `player.entry_set`.

    Query parameters:
    - `entry_id` (int): retained team ID parameter.
    """

    try:
        loop = asyncio.get_running_loop()
        entry_set = await loop.run_in_executor(
            browser_executor,
            _fetch_bootstrap_dynamic_entry_set,
            entry_id,
        )

        return {"entry_set": entry_set}

    except Exception as exc:  # pragma: no cover - surface server errors as 500
        msg = str(exc)
        logger.exception("Failed to fetch bootstrap dynamic entry set")
        if "403" in msg or "Forbidden" in msg:
            raise HTTPException(
                status_code=502, detail=f"Upstream API returned 403 Forbidden: {msg}"
            )
        raise HTTPException(status_code=500, detail=msg)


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
        return {"data": summary}
    except Exception as exc:
        msg = str(exc)
        logger.exception("Failed to fetch bench points summary")
        raise HTTPException(status_code=500, detail=msg)


def _fetch_bench_points_summary(league_id: int) -> list[dict]:
    """Fetch bench points summary from cache for all gameweeks."""
    conn = storage._get_connection(storage.DEFAULT_DB_PATH)
    try:
        storage._ensure_bench_points_schema(conn)
        rows = conn.execute(
            """SELECT league_id, gameweek, league_entry_id, bench_points
               FROM league_bench_points
               WHERE league_id = ?
               ORDER BY gameweek DESC, league_entry_id ASC""",
            (league_id,),
        )
        return [
            {
                "league_id": row["league_id"],
                "gameweek": row["gameweek"],
                "league_entry_id": row["league_entry_id"],
                "bench_points": row["bench_points"],
            }
            for row in rows
        ]
    finally:
        conn.close()


if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    frontend_dist = Path(sys._MEIPASS) / "frontend" / "dist"
else:
    frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
