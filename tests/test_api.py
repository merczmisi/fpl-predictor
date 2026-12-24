class DummyResp:
    def __init__(self, json_data):
        self._json = json_data

    def raise_for_status(self):
        return None

    def json(self):
        return self._json


class DummyClient:
    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return DummyResp(self.mapping[url])


def test_get_player_ids_and_next_difficulty():
    from fpl_draft import api

    entry_url = "https://draft.premierleague.com/api/entry/1/event/2"
    elem_url = "https://draft.premierleague.com/api/element-summary/10"

    client = DummyClient(
        {
            entry_url: {"picks": [{"element": 10}]},
            elem_url: {"fixtures": [{"difficulty": 3}]},
        }
    )

    ids = api.get_player_ids(client, 1, 2)
    assert ids == [10]

    diff = api.get_next_match_difficulty(client, 10)
    assert diff == 3


def test_get_league_details():
    from fpl_draft import api

    league_url = "https://draft.premierleague.com/api/league/55729/details"
    client = DummyClient(
        {
            league_url: {
                "league": {"id": 55729, "name": "Test League"},
                "league_entries": [{"entry_id": 1, "entry_name": "Alpha"}],
                "matches": [{"event": 1, "league_entry_1": 1, "league_entry_2": 2}],
            }
        }
    )

    league = api.get_league_details(client, 55729)

    assert league["league"]["id"] == 55729
    assert league["league_entries"][0]["entry_name"] == "Alpha"
    assert league["matches"][0]["event"] == 1


def test_get_public_entry_uses_public_history_endpoint():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/entry/299995/history"
    payload = {"entry": {"id": 299995, "league_set": [55729]}, "history": []}
    client = DummyClient({url: payload})

    assert api.get_public_entry(client, 299995) == payload
    assert client.calls == [(url, {})]


def test_get_element_status():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/league/55729/element-status"
    client = DummyClient(
        {
            url: {
                "element_status": [
                    {"element": 414, "owner": None, "status": "a"},
                    {"element": 58, "owner": 299263, "status": "o"},
                ]
            }
        }
    )

    status = api.get_element_status(client, 55729)

    assert [s["owner"] for s in status] == [None, 299263]


def test_get_latest_player_ids_is_scoped_to_team_and_league():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/league/55729/element-status"
    client = DummyClient(
        {
            url: {
                "element_status": [
                    {"element": 414, "owner": 299263, "status": "o"},
                    {"element": 58, "owner": 299263, "status": "o"},
                    {"element": 10, "owner": 111, "status": "o"},
                ]
            }
        }
    )

    assert api.get_latest_player_ids(client, 299263, 55729) == [414, 58]


def test_get_latest_player_ids_rejects_duplicate_player_ids():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/league/55729/element-status"
    client = DummyClient(
        {
            url: {
                "element_status": [
                    {"element": 414, "owner": 299263, "status": "o"},
                    {"element": 414, "owner": 299263, "status": "o"},
                ]
            }
        }
    )

    try:
        api.get_latest_player_ids(client, 299263, 55729)
    except ValueError as exc:
        assert "duplicate player IDs" in str(exc)
    else:
        raise AssertionError("Expected duplicate ownership to be rejected")


def test_get_trades():
    from fpl_draft import api

    trades_url = "https://draft.premierleague.com/api/draft/league/55729/trades"
    client = DummyClient(
        {
            trades_url: {
                "trades": [
                    {
                        "event": 3,
                        "id": 124007,
                        "offered_entry": 293299,
                        "received_entry": 299580,
                        "state": "p",
                        "tradeitem_set": [{"element_in": 427, "element_out": 398}],
                    }
                ]
            }
        }
    )

    trades = api.get_trades(client, 55729)

    assert trades[0]["id"] == 124007
    assert trades[0]["tradeitem_set"][0]["element_in"] == 427


def test_get_trades_rejects_malformed_response():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/draft/league/55729/trades"
    client = DummyClient({url: {}})

    try:
        api.get_trades(client, 55729)
    except ValueError as exc:
        assert "Malformed trades response" in str(exc)
    else:
        raise AssertionError("Expected malformed trades to be rejected")


def test_get_fixtures_by_event_id():
    from fpl_draft import api

    fixtures_url = "https://fantasy.premierleague.com/api/fixtures/"
    client = DummyClient(
        {
            fixtures_url: [
                {
                    "id": 41,
                    "event": 5,
                    "team_h": 4,
                    "team_a": 6,
                    "team_h_difficulty": 4,
                    "team_a_difficulty": 3,
                }
            ]
        }
    )

    fixtures = api.get_fixtures(client, event_id=5)

    assert fixtures[0]["id"] == 41
    assert fixtures[0]["team_h"] == 4
    assert client.calls == [(fixtures_url, {"params": {"event": 5}})]
    
def test_get_fixtures_by_future_flag():
    from fpl_draft import api

    fixtures_url = "https://fantasy.premierleague.com/api/fixtures/"
    client = DummyClient(
        {
            fixtures_url: [
                {
                    "id": 41,
                    "event": 5,
                    "team_h": 4,
                    "team_a": 6,
                    "team_h_difficulty": 4,
                    "team_a_difficulty": 3,
                }
            ]
        }
    )

    fixtures = api.get_fixtures(client, future=1)

    assert fixtures[0]["id"] == 41
    assert fixtures[0]["team_h"] == 4
    assert client.calls == [(fixtures_url, {"params": {"future": 1}})]


def test_get_predictions_uses_public_gameweek_file_without_auth(monkeypatch):
    from fpl_draft import api

    preferred_url = (
        "https://raw.githubusercontent.com/merczmisi/fpl_predict/main/"
        "predictions/gw_7_ffpundit.json"
    )
    expected_data = {"gw": 7, "players": [{"id": 411, "pred_total_points": 6.7}]}
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return DummyResp(expected_data)

    monkeypatch.setattr(api.requests, "get", fake_get)

    assert api.get_predictions(7) == expected_data
    assert calls == [(preferred_url, {"timeout": 15})]


def test_get_predictions_falls_back_to_plain_gameweek_file(monkeypatch):
    from fpl_draft import api

    preferred_url = (
        "https://raw.githubusercontent.com/merczmisi/fpl_predict/main/"
        "predictions/gw_7_ffpundit.json"
    )
    fallback_url = (
        "https://raw.githubusercontent.com/merczmisi/fpl_predict/main/"
        "predictions/gw_7.json"
    )
    fallback_data = {"gw": 7, "players": [{"id": 411, "pred_total_points": 6.7}]}
    calls = []

    class MissingResponse:
        status_code = 404

        def raise_for_status(self):
            import requests

            response = requests.Response()
            response.status_code = 404
            raise requests.HTTPError("404", response=response)

    monkeypatch.setattr(
        api.requests,
        "get",
        lambda url, **kwargs: (
            calls.append((url, kwargs))
            or (MissingResponse() if url == preferred_url else DummyResp(fallback_data))
        ),
    )

    assert api.get_predictions(7) == fallback_data
    assert calls == [
        (preferred_url, {"timeout": 15}),
        (fallback_url, {"timeout": 15}),
    ]


def test_get_bootstrap_dynamic_entry_set():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/bootstrap-dynamic"
    client = DummyClient({url: {"player": {"entry_set": [299995]}}})

    entry_set = api.get_my_entry_set(client)

    assert entry_set == [299995]


def test_get_game():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/game"
    game = {
        "current_event": 3,
        "current_event_finished": False,
        "next_event": 4,
        "processing_status": "n",
        "trades_time_for_approval": True,
        "waivers_processed": False,
    }
    client = DummyClient({url: game})

    result = api.get_game(client)

    assert result == game


def test_get_event_fixtures():
    from fpl_draft import api

    url = "https://draft.premierleague.com/api/event/3/fixtures"
    fixtures = [
        {
            "id": 29,
            "event": 3,
            "team_a": 6,
            "team_h": 1,
            "kickoff_time": "2026-09-06T15:30:00Z",
        }
    ]
    client = DummyClient({url: fixtures})

    result = api.get_event_fixtures(client, 3)

    assert result == fixtures
