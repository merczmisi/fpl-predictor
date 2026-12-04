# bench-tests: Tests: Bench-points calculation and API

**Status**: pending  
**Category**: testing  
**Epic**: Bench Points Feature

## Context

Comprehensive test coverage for bench-points feature across backend compute, API, and frontend layers.

## Test Cases

### Backend Unit Tests (`tests/test_bench_points.py` or added to `tests/test_league_predictions.py`)

- **Test: positions 12–15 sum correctly when no subs apply**
  - Mock picks (positions 1–15 with element IDs), player points DataFrame
  - Verify sum of positions 12–15 equals computed bench_points
  - Use reference DataFrame (small, deterministic)

- **Test: auto-sub moves bench player in; remaining bench sums correctly**
  - Auto-sub: position 15 → position 11 (starter with 0 mins out)
  - Incoming player (from bench) now at position 11
  - Remaining positions 12–15 sum excludes incoming player
  - Assert against reference DataFrame

- **Test: auto-sub removes bench player entirely**
  - Position 15 player subbed in and doesn't return
  - Bench positions 12–15 (without that player) sum correctly
  - Assert values match expected sum

- **Test: multiple subs in one gameweek**
  - 2–3 subs applied
  - Bench correctly excludes all incoming and outgoing players
  - Remaining positions 12–15 sum as expected

- **Test: bench points are zero or positive**
  - No negative values permitted
  - Log warning if negative encountered

- **Test: single bench_points value (not min/max)**
  - Verify bench column holds single integer/float, not range
  - Assert deterministic: same input → same output

### Backend Integration Test (`tests/test_league_predictions.py` pattern)

- **Test: picks → bench points → database save/load**
  - Mock `get_event_picks()` and `get_predictions()` with deterministic data
  - Call `league_expected_points()` (or bench-compute function)
  - Verify bench_points (single column) saved to `league_expected_points` table
  - Load from DB; confirm symmetry (save/load round-trip)
  - Finished gameweeks only

### HTTP Endpoint Test (FastAPI TestClient)

- **Test: `/league/bench-summary` returns 200 OK**
  - Request: `GET /league/{league_id}/bench-summary`
  - Response schema correct: `{"data": {gameweek: {league_entry_id: bench_points, ...}, ...}, "errors": {...}}`

- **Test: data keyed by event and league_entry_id**
  - All finished gameweeks present
  - In-progress/future gameweeks absent
  - Each entry has single bench_points value (not range)

- **Test: all league entries present in each event**
  - Verify complete coverage (no missing entries)

- **Test: error handling**
  - If one gameweek fails, others still returned (partial success)
  - Error object populated with failure details
  - Gameweek omitted if unable to fetch predictions

### Frontend Component Test (Jest snapshot or React Testing Library)

- **Test: LeaguePage renders bench data**
  - Mock `bench-summary` API response with single-value data
  - Render LeaguePage with bench data
  - Verify "Points left on bench" label appears under expected-points line

- **Test: bench values display correctly**
  - Format: "{bench_points}" (single value)
  - Centered alignment
  - Consistent styling with expected-points (not muted)

- **Test: bench row hidden if data unavailable**
  - Mock API failure or missing data
  - Verify row doesn't render

- **Test: mobile and desktop layouts**
  - Bench label readable on small screens
  - Alignment correct on both viewports
  - Single-value display renders clearly

## Acceptance Criteria

- [ ] All unit tests pass (positions, subs, edge cases)
- [ ] Integration test passes (save/load round-trip)
- [ ] HTTP endpoint test passes (schema, error handling)
- [ ] Component test passes (render, layout, error handling)
- [ ] All tests assert single-value bench_points (not min/max)
- [ ] Coverage ≥ 80% for new code
- [ ] Snapshot tests stable (reviewed and committed)
- [ ] Test data deterministic and documented

## Related

- Reference: spec "Testing Decisions" section and "Test prior art" (see `tests/test_league_predictions.py`, `tests/test_storage.py`)
- Blocks: completion of all other tickets
