# bench-api-endpoint: API: Implement /league/bench-summary endpoint

**Status**: done  
**Category**: backend  
**Epic**: Bench Points Feature

## Context

Create a new bulk HTTP endpoint that provides bench points for all finished gameweeks in a league in a single call, eliminating repeated API calls.

## Requirements

- Endpoint: `GET /league/{league_id}/bench-summary` or `POST /league/bench-summary` (mirror existing `/league/expected_points/bulk` pattern)
- Accepts league_id and optional list of gameweeks (default: all finished)
- Returns all bench points for all league entries in that scope
- Response structure: `{"data": {gameweek: {league_entry_id: bench_points, ...}, ...}, "errors": {...}}`
  - `data` keyed by event (gameweek number)
  - Each event maps league_entry_id to single bench_points value (integer or float)
  - `errors` object for failures (optional, included if any gameweek fails)
- Filters for finished gameweeks only (matches expected-points behavior)
- Omit in-progress or future gameweeks from response
- Load data from `league_expected_points` table (queried by league_id, gameweek, finished status)
- If backend unable to fetch predictions for a gameweek, omit from response (frontend renders available data)

## Implementation Notes

- Mirror existing `/league/expected_points/bulk` pattern for consistency
- Bulk endpoint avoids per-gameweek round-trips
- Designed to be called once per league view load
- Frontend caches results to avoid re-fetches during subsequent renders or tab switches
- Coordinate with Frontend team to align on response format
- Single value per entry (not range) simplifies response schema vs expected_points

## Acceptance Criteria

- [x] Endpoint registered in FastAPI router
- [x] Accepts league_id parameter
- [x] Returns 200 OK with correct response schema
- [x] Data keyed by event and league_entry_id
- [x] Only finished gameweeks included
- [x] All league entries present in each event
- [x] Values are single bench_points integers/floats (not ranges)
- [x] Database query efficient (single SELECT, not N queries)
- [x] Error handling: returns partial data if one gameweek fails
- [x] API documentation/OpenAPI updated
- [x] Null/missing values handled gracefully

## Related

- Depends on: `bench-backend-compute`, `bench-backend-schema`
- Blocks: `bench-frontend-fetch`
- Reference: spec sections "Implementation Decisions", user story 4, 9
