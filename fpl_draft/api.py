"""Lightweight wrappers around FPL/Draft HTTP endpoints.

FPL endpoint wrappers accept a `client` object with a `.get(url, **kwargs)`
method that returns a `requests.Response`-like object. The public prediction
feed is fetched separately without FPL authorization.
"""

from __future__ import annotations
from typing import Any

import requests

from fpl_draft.http import FPL_HTTP_TIMEOUT_SECONDS

DRAFT_API_URL = "https://draft.premierleague.com"
FANTASY_API_URL = "https://fantasy.premierleague.com"
PREDICTIONS_URL = (
    "https://raw.githubusercontent.com/merczmisi/fpl_predict/main/predictions"
)


def get_my_team(client: Any, entry_id: int) -> dict:
    url = f"{DRAFT_API_URL}/api/entry/{entry_id}/my-team"
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def get_event_selection(client: Any, entry_id: int, event_id: int) -> dict:
    """Return picks and automatic substitutions in one request."""
    url = f"{DRAFT_API_URL}/api/entry/{entry_id}/event/{event_id}"
    response = client.get(url)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError(f"Invalid selection for entry {entry_id}, event {event_id}.")
    return body


def get_event_picks(client: Any, entry_id: int, event_id: int) -> list[dict]:
    """Return an entry's picks for a Draft event in API order."""
    url = f"{DRAFT_API_URL}/api/entry/{entry_id}/event/{event_id}"
    response = client.get(url)
    response.raise_for_status()
    picks = response.json().get("picks", [])
    if not isinstance(picks, list) or not all(isinstance(pick, dict) for pick in picks):
        raise ValueError(f"Invalid picks for entry {entry_id}, event {event_id}.")
    return picks


def get_event_auto_subs(client: Any, entry_id: int, event_id: int) -> list[dict]:
    """Return an entry's auto-substitutions for a Draft event.

    Note: This reuses the same endpoint as get_event_picks() and should be called
    after picks to avoid duplicate network requests. Both are fetched from
    GET /api/entry/{entry_id}/event/{event_id}.
    """
    url = f"{DRAFT_API_URL}/api/entry/{entry_id}/event/{event_id}"
    response = client.get(url)
    response.raise_for_status()
    subs = response.json().get("subs", [])
    if not isinstance(subs, list) or not all(isinstance(sub, dict) for sub in subs):
        raise ValueError(f"Invalid subs for entry {entry_id}, event {event_id}.")
    return subs


def get_player_ids(client: Any, entry_id: int, event_id: int) -> list[int]:
    return [pick.get("element") for pick in get_event_picks(client, entry_id, event_id)]


def get_my_team_ids(client: Any, entry_id: int) -> list[int]:
    url = f"{DRAFT_API_URL}/api/entry/{entry_id}/my-team"
    response = client.get(url)
    response.raise_for_status()

    body = response.json()

    picks = body.get("picks", [])

    return [pick.get("element") for pick in picks]


def get_bootstrap_static(client: Any) -> dict:
    url = f"{DRAFT_API_URL}/api/bootstrap-static"
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def get_game(client: Any) -> dict:
    """Return the current Draft game and event status."""
    url = f"{DRAFT_API_URL}/api/game"
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def get_public_entry(client: Any, entry_id: int) -> dict:
    """Return public data for a Draft team entry without account credentials."""
    url = f"{DRAFT_API_URL}/api/entry/{entry_id}/history"
    response = client.get(url)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("entry"), dict):
        raise ValueError(f"Malformed public response for Draft team ID {entry_id}.")
    return body


def resolve_draft_entry(
    client: Any, entry_id: int, league_id: int | None = None
) -> dict:
    """Resolve a Draft team to a Draft league and verify membership."""
    from fpl_draft.predict import resolve_draft_entry as resolve

    return resolve(client, entry_id, league_id)


def get_my_entry_set(client: Any) -> list[int]:
    """Fetch the draft `bootstrap-dynamic` payload and return `player.entry_set`.

    This is a thin wrapper so callers can unit-test against a small client stub.
    """
    url = f"{DRAFT_API_URL}/api/bootstrap-dynamic"
    response = client.get(url)
    response.raise_for_status()

    body = response.json()
    player = body.get("player") or {}

    return player.get("entry_set", [])


def get_element_summary(client: Any, player_id: int) -> dict:
    url = f"{DRAFT_API_URL}/api/element-summary/{player_id}"
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def get_event_fixtures(client: Any, event_id: int) -> list[dict]:
    """Return the fixtures for a draft event."""
    url = f"{DRAFT_API_URL}/api/event/{event_id}/fixtures"
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def get_next_match_difficulty(client: Any, player_id: int) -> int | None:
    """Return the difficulty of the next fixture, or None if unavailable."""
    data = get_element_summary(client, player_id)

    fixtures = data.get("fixtures") or []

    if not fixtures:
        return None

    first = fixtures[0]

    return first.get("difficulty")


def get_league_details(client: Any, league_id: int) -> dict:
    """Return the league details JSON for a draft league."""
    url = f"{DRAFT_API_URL}/api/league/{league_id}/details"
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def get_element_status(client: Any, league_id: int) -> list[dict]:
    """Return the `element_status` list (player ownership) for a draft league."""
    url = f"{DRAFT_API_URL}/api/league/{league_id}/element-status"
    response = client.get(url)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("element_status"), list):
        raise ValueError(
            f"Malformed ownership response for Draft league ID {league_id}."
        )

    status = body["element_status"]
    for record in status:
        if not isinstance(record, dict):
            raise ValueError(
                f"Malformed ownership response for Draft league ID {league_id}."
            )
        element_id = record.get("element")
        owner_id = record.get("owner")
        if not isinstance(element_id, int) or element_id <= 0:
            raise ValueError(
                f"Malformed ownership response for Draft league ID {league_id}."
            )
        if owner_id is not None and (not isinstance(owner_id, int) or owner_id <= 0):
            raise ValueError(
                f"Malformed ownership response for Draft league ID {league_id}."
            )
    return status


def get_latest_player_ids(client: Any, entry_id: int, league_id: int) -> list[int]:
    """Return player ids currently owned by `entry_id` in the league."""
    player_ids = [
        status["element"]
        for status in get_element_status(client, league_id)
        if status["owner"] == entry_id
    ]
    if len(set(player_ids)) != len(player_ids):
        raise ValueError(
            f"Malformed ownership response: Draft team ID {entry_id} has duplicate player IDs "
            f"in Draft league ID {league_id}."
        )
    return player_ids


def get_trades(client: Any, league_id: int) -> list[dict]:
    """Return the `trades` list for a draft league."""
    url = f"{DRAFT_API_URL}/api/draft/league/{league_id}/trades"
    response = client.get(url)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("trades"), list):
        raise ValueError(f"Malformed trades response for Draft league ID {league_id}.")
    if not all(isinstance(trade, dict) for trade in body["trades"]):
        raise ValueError(f"Malformed trades response for Draft league ID {league_id}.")
    return body["trades"]


def get_fixtures(
    client: Any,
    event_id: int | None = None,
    future: int | None = None,
) -> list[dict]:
    """Return fixtures filtered by either gameweek or future flag.

    Exactly one of `event_id` or `future` must be provided.
    """
    if (event_id is None) == (future is None):
        raise ValueError("Exactly one of event_id or future must be provided")

    url = f"{FANTASY_API_URL}/api/fixtures/"

    params = {"event": event_id} if event_id is not None else {"future": future}

    response = client.get(url, params=params)
    response.raise_for_status()
    return response.json()


def get_predictions(event_id: int) -> dict:
    """Fetch the public prediction model output for an event."""
    preferred_url = f"{PREDICTIONS_URL}/gw_{event_id}_ffpundit.json"
    fallback_url = f"{PREDICTIONS_URL}/gw_{event_id}.json"

    try:
        response = requests.get(preferred_url, timeout=FPL_HTTP_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.HTTPError as exc:
        if exc.response is None or exc.response.status_code != 404:
            raise
        response = requests.get(fallback_url, timeout=FPL_HTTP_TIMEOUT_SECONDS)
        response.raise_for_status()

    return response.json()


def get_event_live(client: Any, event_id: int) -> dict:
    """Return live event data with player total points."""
    url = f"{DRAFT_API_URL}/api/event/{event_id}/live"
    response = client.get(url)
    response.raise_for_status()
    return response.json()
