## Problem Statement

In the league results view, users currently see only the expected points from their starting 11. They cannot see how many points were left unused on the bench during each finished gameweek. This omission prevents easy identification of teams that made poor bench decisions or had high-scoring bench players.

## Solution

Display points left on the bench (positions 12–15 after auto-subs) for each team under the starting-11 expected points line in the league results view. Introduce a new backend endpoint that provides bench points for all finished gameweeks in a league in a single bulk call, eliminating repeated API calls to the Draft picks endpoint.

## User Stories

1. As a league manager reviewing results, I want to see bench points for all teams in every finished gameweek, so I can spot bench-heavy performances and strategic decisions.

2. As a team owner, I want to see my bench points displayed alongside my starting-11 expected points, so I understand the full picture of my gameweek performance.

3. As a league member comparing my performance to others, I want to easily see how many points each team wasted on the bench, so I can identify if bench management contributed to my loss or win.

4. As a frontend application, I want to fetch bench points for all league entries and finished gameweeks in one bulk API call, so I minimize network requests and latency.

5. As the backend, I want to compute bench points when picks are first fetched (during expected-points calculation), so I avoid redundant fetches and leverage existing caching infrastructure.

6. As a database user, I want bench-points data persisted with the same guarantees as expected-points data, so it is immutable once a gameweek closes.

7. As a frontend developer, I want bench points rendered with consistent formatting to expected points (centered, ranged display like `5 - 7`), so the UI is predictable and professional.

8. As a user viewing results on mobile or desktop, I want bench points to be clearly labeled and visually distinct (e.g., under the starting-11 line with the label "Points left on bench"), so I never confuse it with other metrics.

9. As the API contract owner, I want the bench-summary endpoint to group data by event and entry in a standard shape, so frontend code is maintainable and consistent with existing patterns.

10. As a tester, I want to verify that only players remaining on the bench after auto-subs are counted, so edge cases (player subbed in then scores, player never subbed) are handled correctly.

## Implementation Decisions

- **Bench points include only players in positions 12–15 _after_ all FPL auto-subs have been applied.** Auto-subs occur when a starter has 0 playing minutes; FPL automatically swaps them with the first available bench player. After the swap, the incoming bench player is at an in-play position (1–11) and does not count toward bench points; only players _remaining_ in positions 12–15 count. This ensures bench points represent genuine waste.

- **Bench points are computed in the same function and pass as expected-points computation** (`league_expected_points()` in `fpl_draft/league_predictions.py`). The picks are already fetched from the Draft API during this call; computing bench points adds zero extra network overhead. Both values are snapshotted at the same moment, ensuring consistency.

- **Bench points are stored as a single `bench_points` column in the `league_expected_points` table.Bench_points is immutable and deterministic once a gameweek closes. No min/max uncertainty needed. The table schema already has league_id, gameweek, league_entry_id as the primary key; bench points fit into this structure without redesign.

- **A new HTTP endpoint `/league/bench-summary` returns all bench points for all finished gameweeks in a league in one bulk call,** mirroring the existing `/league/expected_points/bulk` pattern. Response structure: `{"data": {gameweek: {league_entry_id: bench_points, ...}, ...}, "errors": {...}}`. This avoids per-gameweek round-trips and aligns with league-view load patterns.

- **Frontend fetches bench data alongside league details and expected-points data,** using the bulk endpoint. Bench data is keyed by event and entry for easy lookup during result rendering.

- **Bench points are displayed on LeaguePage centered under the starting-11 expected points line, using the format `Points left on bench: 11` (single value).** The display is clean and unambiguous since bench is deterministic. Styling matches expected-points for visual consistency.

- **Only finished gameweeks are included.** The backend filters matches for `finished: true` before computing bench points, following existing expected-points behavior.

## Testing Decisions

Good tests for this feature verify external behavior: given a set of picks, subs, and player points, bench points are calculated correctly and exposed via the API.

**Backend unit tests** (new file `tests/test_bench_points.py` or added to existing `tests/test_league_predictions.py`):
- Mock picks (positions 1–15 with element IDs), player points DataFrame, and subs list.
- Test: positions 12–15 sum correctly when no subs apply.
- Test: auto-sub moves a player from position 15 to position 11; remaining bench (positions 12–15) sums correctly.
- Test: auto-sub removes a player from position 15 entirely; bench sums exclude the subbed-out player.
- Test: multiple subs in one gameweek; bench correctly excludes all incoming players and all outgoing players.
- Assert against a small reference DataFrame of player points.

**Backend integration test** (use existing `test_league_predictions.py` pattern with stubbed HTTP calls):
- Mock `get_event_picks()` and `get_predictions()` with deterministic data.
- Verify bench points are saved to the database alongside expected_points.
- Load from the database; confirm symmetry.

**HTTP endpoint test** (FastAPI TestClient):
- Test `/league/bench-summary` returns 200 with correct schema.
- Verify `data` keyed by event, entries keyed by league_entry_id.
- Confirm all finished gameweeks are present, in-progress gameweeks absent.

**Frontend component test** (Jest snapshot or React Testing Library):
- Mock the bench-summary API response.
- Render LeaguePage with bench data.
- Verify "Points left on bench" label and values appear under expected-points display for each team-match row.
- Spot-check formatting (centered, min–max range).

**Test prior art:** See `tests/test_league_predictions.py` for end-to-end picks→points patterns; see `tests/test_storage.py` for database save/load symmetry tests.

## Out of Scope

- Bench points for in-progress or future gameweeks (only finished GWs are supported).
- Forecasting or modeling bench points; this feature captures historical, immutable data only.
- Modifying auto-sub behavior or FPL's auto-sub logic; we consume what FPL provides.
- Changing expected-points display format or semantics.
- Optimizing for incomplete league histories (e.g., newly joined teams with no past GWs); they simply show no bench data for missing GWs.
- UI personalization or per-team bench-points thresholds.

## Further Notes

- The bulk endpoint is designed to be called once per league view load, caching results on the frontend to avoid re-fetches during subsequent renders or tab switches.
- Bench points are inherently zero or positive; negative values indicate a data error and should log a warning.
- The team names (entry_name) for display are already available in the league details and can be joined with bench-points data on the frontend.
- If the backend is unable to fetch or compute predictions for a gameweek (e.g., network failure), that gameweek is omitted from the bench-summary response; the frontend renders only the available data.
