import ipaddress

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fpl_draft import storage

from fpl_draft.rate_limit import (
    RateLimitMiddleware,
    SlidingWindowRateLimiter,
)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/auth/status"),
        ("POST", "/auth/connect"),
        ("GET", "/expected_points/my_team?event_id=4"),
        ("GET", "/expected_points?entry_id=123&event_id=4"),
        ("GET", "/traded_players/my_team?league_id=99"),
        ("GET", "/bootstrap_dynamic_entry_set?entry_id=123"),
    ],
)
def test_legacy_auth_routes_are_unavailable(method, path, monkeypatch):
    import requests

    from webapi.app import app

    def reject_upstream(*args, **kwargs):
        raise AssertionError("Removed routes must not contact the Draft API")

    monkeypatch.setattr(requests.Session, "get", reject_upstream)
    client = TestClient(app)
    response = client.request(method, path)

    # The static frontend mount returns 405 for unsupported methods.
    assert response.status_code in (404, 405)
    assert path.split("?")[0] not in client.get("/openapi.json").json()["paths"]


def test_resolve_public_team_discovers_one_league(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url == "https://draft.premierleague.com/api/entry/123/history":
                return DummyResponse(
                    {
                        "entry": {"id": 123, "name": "Alpha", "league_set": [55729]},
                    }
                )
            if url == "https://draft.premierleague.com/api/league/55729/details":
                return DummyResponse(
                    {
                        "league": {"id": 55729, "name": "Test League"},
                        "league_entries": [
                            {"entry_id": 123, "entry_name": "Alpha"},
                            {"entry_id": 456, "entry_name": "Beta"},
                        ],
                    }
                )
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get("/draft/resolve?entry_id=123")

    assert response.status_code == 200
    assert response.json() == {
        "entry_id": 123,
        "entry_name": "Alpha",
        "leagues": [{"league_id": 55729, "league_name": "Test League"}],
        "selected_league_id": 55729,
        "league_entries": [
            {"entry_id": 123, "entry_name": "Alpha"},
            {"entry_id": 456, "entry_name": "Beta"},
        ],
    }


def test_public_timeout_session_uses_15_second_timeout(monkeypatch):
    import requests

    from webapi import app as app_module
    from fpl_draft.http import TimeoutSession

    def timeout_request(self, method, url, **kwargs):
        assert kwargs["timeout"] == 15
        raise requests.Timeout("upstream stalled")

    monkeypatch.setattr(requests.Session, "request", timeout_request)
    monkeypatch.setattr(app_module, "_public_client", TimeoutSession)

    response = TestClient(app_module.app).get("/game_state")

    assert response.status_code == 502
    assert "timed out after 15 seconds" in response.json()["detail"]
    assert "Retry in a moment" in response.json()["detail"]


def test_player_fixtures_use_event_metadata_and_player_team_ids(monkeypatch):
    from webapi import app as app_module

    client = object()
    monkeypatch.setattr(app_module, "_public_client", lambda: client)
    monkeypatch.setattr(
        app_module,
        "get_bootstrap_static",
        lambda actual_client: {
            "teams": [
                {"id": 1, "name": "Arsenal"},
                {"id": 2, "name": "Liverpool"},
                {"id": 3, "name": "Chelsea"},
            ],
            "elements": [
                {"id": 10, "team": 1},
                {"id": 20, "team": 2},
                {"id": 30, "team": 3},
            ],
        } if actual_client is client else pytest.fail("Wrong client"),
    )
    monkeypatch.setattr(
        app_module,
        "get_event_fixtures",
        lambda actual_client, event: [{"team_h": 1, "team_a": 2}]
        if actual_client is client and event == 7 else pytest.fail("Wrong event"),
    )
    monkeypatch.setattr(
        app_module,
        "get_fixtures",
        lambda actual_client, event: [
            {"team_h": 1, "team_a": 2, "team_h_difficulty": 5, "team_a_difficulty": 2}
        ] if actual_client is client and event == 7 else pytest.fail("Wrong event"),
    )

    response = TestClient(app_module.app).get("/draft/player-fixtures?event_id=7")

    assert response.status_code == 200
    assert response.json() == {"data": {
        "10": {"next_opponent": "Liverpool (H)", "next_match_difficulty": 5},
        "20": {"next_opponent": "Arsenal (A)", "next_match_difficulty": 2},
        "30": {"next_opponent": None, "next_match_difficulty": None},
    }}


def test_player_fixtures_report_upstream_failure(monkeypatch):
    import requests
    from webapi import app as app_module

    def fail(event_id):
        raise requests.Timeout("upstream stalled")

    monkeypatch.setattr(app_module, "_fetch_player_fixtures", fail)
    response = TestClient(app_module.app).get("/draft/player-fixtures?event_id=7")

    assert response.status_code == 502
    assert "Fixture data timed out" in response.json()["detail"]


def test_resolve_public_team_reports_actionable_http_failure(monkeypatch):
    import requests

    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            response = requests.Response()
            response.status_code = 503
            raise requests.HTTPError("upstream unavailable", response=response)

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get("/draft/resolve?entry_id=123")

    assert response.status_code == 502
    assert "HTTP 503" in response.json()["detail"]
    assert "Retry in a moment" in response.json()["detail"]


def test_game_state_uses_public_client_without_auth(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            assert url == "https://draft.premierleague.com/api/game"
            return DummyResponse(
                {
                    "current_event": 4,
                    "next_event": 5,
                    "current_event_finished": False,
                }
            )

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get("/game_state")

    assert response.status_code == 200
    assert response.json() == {
        "current_event": 4,
        "next_event": 5,
        "current_event_finished": False,
    }


def test_resolve_public_team_reports_membership_mismatch(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url == "https://draft.premierleague.com/api/entry/123/history":
                return DummyResponse(
                    {
                        "entry": {"id": 123, "name": "Alpha", "league_set": [55729]},
                    }
                )
            if url == "https://draft.premierleague.com/api/league/55729/details":
                return DummyResponse(
                    {
                        "league": {"id": 55729, "name": "Test League"},
                        "league_entries": [{"entry_id": 456, "entry_name": "Beta"}],
                    }
                )
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get(
        "/draft/resolve?entry_id=123&league_id=55729"
    )

    assert response.status_code == 422
    assert "is not a member" in response.json()["detail"]


def test_public_squad_uses_team_and_league_without_auth(monkeypatch):
    from webapi import app as app_module

    calls = {}

    def fake_fetch(entry_id, league_id, event_id):
        calls.update(entry_id=entry_id, league_id=league_id, event_id=event_id)

        class Result:
            def fillna(self, value):
                return self

            def to_dict(self, orient):
                return [{"id": 414, "expected_points": 7.25}]

        return Result()

    monkeypatch.setattr(app_module, "_fetch_public_squad", fake_fetch)

    response = TestClient(app_module.app).get(
        "/draft/squad?entry_id=123&league_id=55729&event_id=4"
    )

    assert response.status_code == 200
    assert response.json() == {
        "data": [{"id": 414, "expected_points": 7.25}],
        "entry_id": 123,
        "league_id": 55729,
    }
    assert calls == {"entry_id": 123, "league_id": 55729, "event_id": 4}


def test_public_lineup_returns_event_picks(monkeypatch):
    from webapi import app as app_module

    calls = {}

    def fake_fetch(entry_id, event_id):
        calls.update(entry_id=entry_id, event_id=event_id)
        return [{"element": 414, "position": 1}]

    monkeypatch.setattr(app_module, "_fetch_public_lineup", fake_fetch)

    response = TestClient(app_module.app).get(
        "/draft/lineup?entry_id=123&event_id=4"
    )

    assert response.status_code == 200
    assert response.json() == {"data": [{"element": 414, "position": 1}]}
    assert calls == {"entry_id": 123, "event_id": 4}


def test_public_squad_fetch_uses_public_client(monkeypatch):
    import pandas as pd

    from fpl_draft import api, predict
    from webapi import app as app_module

    public_client = object()

    def get_player_ids(client, entry_id, league_id):
        assert client is public_client
        assert (entry_id, league_id) == (123, 99)
        return list(range(1, 16))

    def get_bootstrap(client):
        assert client is public_client
        return {"elements": [{"id": player_id} for player_id in range(1, 16)]}

    def build_predictions(client, player_ids, event_id):
        assert client is public_client
        assert player_ids == list(range(1, 16))
        assert event_id == 4
        return pd.DataFrame([{"id": 1, "expected_points": 5.0}])

    monkeypatch.setattr(app_module, "_public_client", lambda: public_client)
    monkeypatch.setattr(api, "get_latest_player_ids", get_player_ids)
    monkeypatch.setattr(api, "get_bootstrap_static", get_bootstrap)
    monkeypatch.setattr(predict, "_build_expected_points_dataframe", build_predictions)

    response = TestClient(app_module.app).get(
        "/draft/squad?entry_id=123&league_id=99&event_id=4"
    )

    assert response.status_code == 200
    assert response.json()["data"] == [{"id": 1, "expected_points": 5.0}]


def test_public_trades_use_selected_league_and_current_squad_without_auth(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url == "https://draft.premierleague.com/api/league/99/element-status":
                return DummyResponse(
                    {
                        "element_status": [
                            {"element": 1, "owner": 123},
                            {"element": 2, "owner": 456},
                        ]
                    }
                )
            if url == "https://draft.premierleague.com/api/draft/league/99/trades":
                return DummyResponse(
                    {
                        "trades": [
                            {
                                "event": 4,
                                "offered_entry": 123,
                                "received_entry": 456,
                                "response_time": "2026-09-10T20:49:51Z",
                                "tradeitem_set": [{"element_in": 1, "element_out": 10}],
                            },
                            {
                                "event": 5,
                                "offered_entry": 456,
                                "received_entry": 789,
                                "tradeitem_set": [{"element_in": 1, "element_out": 30}],
                            },
                        ]
                    }
                )
            if url == "https://draft.premierleague.com/api/bootstrap-static":
                return DummyResponse(
                    {"elements": [{"id": 10, "web_name": "Former Player"}]}
                )
            if url == "https://draft.premierleague.com/api/element-summary/1":
                return DummyResponse({"history": [{"event": 4, "total_points": 5}]})
            if url == "https://draft.premierleague.com/api/element-summary/10":
                return DummyResponse({"history": [{"event": 4, "total_points": 2}]})
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get("/draft/trades?entry_id=123&league_id=99")

    assert response.status_code == 200
    assert response.json() == {
        "data": [
            {
                "player_id": 1,
                "traded_with": 10,
                "traded_with_name": "Former Player",
                "event": 4,
                "traded_at": "2026-09-10T20:49:51Z",
                "points_since_trade": 5,
                "traded_with_points_since_trade": 2,
            }
        ]
    }


def test_public_trades_reports_malformed_upstream_data(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url.endswith("/element-status"):
                return DummyResponse({"element_status": [{"element": 1, "owner": 123}]})
            if url.endswith("/trades"):
                return DummyResponse({})
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    response = TestClient(app_module.app).get("/draft/trades?entry_id=123&league_id=99")

    assert response.status_code == 502
    assert "Malformed trades response" in response.json()["detail"]


def test_league_views_use_explicit_league_and_public_client(monkeypatch):
    from webapi import app as app_module

    class PublicClient:
        def get(self, url):
            if url == "https://draft.premierleague.com/api/league/99/details":
                return DummyResponse(
                    {
                        "league": {"id": 99, "name": "Selected League"},
                        "league_entries": [],
                        "matches": [],
                    }
                )
            if url == "https://draft.premierleague.com/api/league/99/element-status":
                return DummyResponse(
                    {
                        "element_status": [{"element": 1, "owner": 123}],
                    }
                )
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(app_module, "_public_client", lambda: PublicClient())

    details = TestClient(app_module.app).get("/league/details?league_id=99")
    ownership = TestClient(app_module.app).get("/league/element_status?league_id=99")

    assert details.status_code == 200
    assert details.json()["league"]["id"] == 99
    assert ownership.status_code == 200
    assert ownership.json() == {"data": [{"element": 1, "owner": 123}]}


def test_traded_players_view_uses_explicit_team_and_league(monkeypatch):
    from webapi import app as app_module

    public_client = object()
    calls = {}

    def fake_public_trades(client, entry_id, league_id):
        calls.update(client=client, entry_id=entry_id, league_id=league_id)
        return [{"player_id": 1, "traded_with": 10}]

    monkeypatch.setattr(app_module, "_public_client", lambda: public_client)
    monkeypatch.setattr(app_module, "get_public_traded_players", fake_public_trades)

    response = TestClient(app_module.app).get(
        "/traded_players?entry_id=123&league_id=99"
    )

    assert response.status_code == 200
    assert response.json() == {
        "data": [{"player_id": 1, "traded_with": 10}],
    }
    assert calls == {
        "client": public_client,
        "entry_id": 123,
        "league_id": 99,
    }


class DummyResponse:
    def __init__(self, payload):
        self.payload = payload
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def _rate_limited_app(limit=2):
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/game_state")
    def game_state():
        return {"current_event": 4}

    @app.get("/assets/app.js")
    def static_asset():
        return {"asset": True}

    app.add_middleware(
        RateLimitMiddleware,
        enabled=True,
        trusted_proxy_networks=(),
        limit=limit,
    )
    return app


def test_hosted_rate_limit_returns_retry_guidance():
    client = TestClient(_rate_limited_app())

    assert client.get("/game_state").status_code == 200
    assert client.get("/game_state").status_code == 200

    response = client.get("/game_state")
    assert response.status_code == 429
    assert response.headers["retry-after"].isdigit()
    assert "Retry in" in response.json()["detail"]
    assert response.headers["x-ratelimit-limit"] == "2"
    assert response.headers["x-ratelimit-remaining"] == "0"


def test_hosted_rate_limit_keeps_clients_separate():
    limiter = SlidingWindowRateLimiter(limit=1)

    allowed, remaining, _ = limiter.check("198.51.100.10", now=100)
    assert allowed and remaining == 0
    allowed, _, _ = limiter.check("198.51.100.11", now=100)
    assert allowed

    allowed, _, retry_after = limiter.check("198.51.100.10", now=101)
    assert not allowed
    assert retry_after == 59


def test_hosted_rate_limit_exempts_health_and_static_assets():
    client = TestClient(_rate_limited_app(limit=1))

    assert client.get("/health").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/assets/app.js").status_code == 200

    assert client.get("/game_state").status_code == 200
    assert client.get("/game_state").status_code == 429


def test_hosted_rate_limit_ignores_untrusted_forwarding_information():
    app = _rate_limited_app(limit=1)
    client = TestClient(app)

    first = client.get("/game_state", headers={"X-Forwarded-For": "203.0.113.1"})
    second = client.get("/game_state", headers={"X-Forwarded-For": "203.0.113.2"})

    assert first.status_code == 200
    assert second.status_code == 429


def test_trusted_proxy_uses_leftmost_forwarded_client_ip():
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        enabled=True,
        trusted_proxy_networks=(ipaddress.ip_network("10.0.0.0/8"),),
        limit=1,
    )

    @app.get("/game_state")
    def game_state():
        return {"current_event": 17}

    client = TestClient(app, client=("10.1.2.3", 50000))

    first = client.get(
        "/game_state",
        headers={"X-Forwarded-For": "203.0.113.10, 37.76.47.14"},
    )
    second = client.get(
        "/game_state",
        headers={"X-Forwarded-For": "203.0.113.10, 37.76.47.14"},
    )

    assert first.status_code == 200
    assert second.status_code == 429


def test_local_app_does_not_rate_limit(monkeypatch):
    for name in (
        "RAILWAY_VOLUME_MOUNT_PATH",
        "RAILWAY_ENVIRONMENT",
        "RAILWAY_PROJECT_ID",
        "RAILWAY_SERVICE_ID",
    ):
        monkeypatch.delenv(name, raising=False)

    from fpl_draft.rate_limit import is_hosted_deployment

    assert not is_hosted_deployment()


def test_hosted_proxy_configuration_fails_safely(monkeypatch):
    from fpl_draft.rate_limit import validate_hosted_proxy_configuration

    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.delenv("FPL_TRUSTED_PROXY_CIDRS", raising=False)
    monkeypatch.delenv("FPL_RAILWAY_CLIENT_IP_VERIFIED", raising=False)
    with pytest.raises(RuntimeError, match="FPL_RAILWAY_CLIENT_IP_VERIFIED"):
        validate_hosted_proxy_configuration()

    monkeypatch.setenv("FPL_RAILWAY_CLIENT_IP_VERIFIED", "true")
    with pytest.raises(RuntimeError, match="FPL_TRUSTED_PROXY_CIDRS"):
        validate_hosted_proxy_configuration()

    monkeypatch.setenv("FPL_TRUSTED_PROXY_CIDRS", "127.0.0.0/8")
    assert validate_hosted_proxy_configuration()
