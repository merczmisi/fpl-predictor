"""Lightweight wrappers around FPL/Draft HTTP endpoints.

FPL endpoint wrappers accept a `client` object with a `.get(url, **kwargs)`
method that returns a `requests.Response`-like object. The public prediction
feed is fetched separately without FPL authorization.
"""

from __future__ import annotations
from typing import Any

import requests


DRAFT_API_URL = "https://draft.premierleague.com"
FANTASY_API_URL = "https://fantasy.premierleague.com"
DEFAULT_LEAGUE_ID = 55729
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
    entry_payload = get_public_entry(client, entry_id)
    entry = entry_payload["entry"]
    entry_name = entry.get("name") or entry.get("entry_name")

    discovered = entry.get("league_set")
    if league_id is None:
        if not isinstance(discovered, list) or not all(
            isinstance(value, int) and value > 0 for value in discovered
        ):
            raise ValueError(
                "Automatic league discovery is unavailable or returned malformed data."
            )
        discovered = list(dict.fromkeys(discovered))
        if not discovered:
            raise ValueError(
                "Automatic league discovery found no Draft leagues."
            )
        if len(discovered) > 1:
            leagues = []
            for candidate_id in discovered:
                details = get_league_details(client, candidate_id)
                league = details.get("league") if isinstance(details, dict) else None
                if not isinstance(league, dict) or not isinstance(league.get("id"), int):
                    raise ValueError(
                        f"Malformed response while resolving Draft league ID {candidate_id}."
                    )
                leagues.append({
                    "league_id": candidate_id,
                    "league_name": league.get("name") or f"Draft league {candidate_id}",
                })
            return {
                "entry_id": entry_id,
                "entry_name": entry_name,
                "leagues": leagues,
                "selected_league_id": None,
            }
        league_id = discovered[0]

    if not isinstance(league_id, int) or league_id <= 0:
        raise ValueError("Invalid Draft league ID.")

    details = get_league_details(client, league_id)
    league = details.get("league") if isinstance(details, dict) else None
    league_entries = details.get("league_entries") if isinstance(details, dict) else None
    if not isinstance(league, dict) or not isinstance(league.get("id"), int):
        raise ValueError(f"Malformed response for Draft league ID {league_id}.")
    if not isinstance(league_entries, list):
        raise ValueError(f"Malformed response for Draft league ID {league_id}.")
    if league.get("id") != league_id:
        raise ValueError(f"Malformed response for Draft league ID {league_id}.")

    member_ids = []
    for participant in league_entries:
        if not isinstance(participant, dict):
            raise ValueError(f"Malformed response for Draft league ID {league_id}.")
        participant_id = participant.get("entry_id")
        if not isinstance(participant_id, int) or participant_id <= 0:
            raise ValueError(f"Malformed response for Draft league ID {league_id}.")
        member_ids.append(participant_id)

    if entry_id not in member_ids:
        raise ValueError(
            f"Draft team ID {entry_id} is not a member of Draft league ID {league_id}."
        )

    return {
        "entry_id": entry_id,
        "entry_name": entry_name,
        "leagues": [{
            "league_id": league_id,
            "league_name": league.get("name") or f"Draft league {league_id}",
        }],
        "selected_league_id": league_id,
    }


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
    return response.json().get("element_status", [])


def get_latest_player_ids(
    client: Any, entry_id: int, league_id: int = DEFAULT_LEAGUE_ID
) -> list[int]:
    """Return player ids currently owned by `entry_id` in the league."""
    return [
        status.get("element")
        for status in get_element_status(client, league_id)
        if status.get("owner") == entry_id
    ]


def get_trades(client: Any, league_id: int) -> list[dict]:
    """Return the `trades` list for a draft league."""
    url = f"{DRAFT_API_URL}/api/draft/league/{league_id}/trades"
    response = client.get(url)
    response.raise_for_status()
    return response.json().get("trades", [])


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
    url = f"{PREDICTIONS_URL}/gw_{event_id}_ffpundit.json"
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    return response.json()


def get_event_live(client: Any, event_id: int) -> dict:
    """Return live event data with player total points."""
    url = f"{DRAFT_API_URL}/api/event/{event_id}/live"
    response = client.get(url)
    response.raise_for_status()
    return response.json()
