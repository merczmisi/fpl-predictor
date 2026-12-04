# bench-backend-compute: Backend: Compute bench points in league_expected_points()

**Status**: pending  
**Category**: backend  
**Epic**: Bench Points Feature

## Context

Implement bench-points calculation during expected-points computation in `league_expected_points()` in `fpl_draft/league_predictions.py`.

## Requirements

- Bench points include only players in positions 12–15 _after_ FPL auto-subs applied
- When auto-sub occurs (starter with 0 mins swapped with bench player), incoming player moves to position 1–11 and does not count
- Only positions _remaining_ in 12–15 count toward bench points
- Compute bench points when picks are first fetched (zero extra network overhead)
- Store as single column `bench_points` in `league_expected_points` table
- Maintain primary key (league_id, gameweek, league_entry_id)
- Only process finished gameweeks (filter `finished: true`)
- Bench points are deterministic and immutable once a gameweek closes

## Implementation Notes

- Picks are fetched during expected-points call; no additional API overhead
- Snapshot at same moment for consistency
- Avoid redundant fetches; leverage existing caching infrastructure

## Acceptance Criteria

- [ ] Picks loaded from Draft API
- [ ] Subs list applied correctly to identify auto-subs
- [ ] Bench positions (12–15) sum correctly after subs applied
- [ ] Values are zero or positive (negative indicates data error; log warning)
- [ ] Database save succeeds with single bench_points column
- [ ] Finished gameweeks only (in-progress/future excluded)
- [ ] No extra network calls during computation
- [ ] Deterministic: same picks/subs always yield same bench_points

## Related

- Depends on: `bench-backend-schema`
- Blocks: `bench-api-endpoint`
- Reference: spec sections "Implementation Decisions" and "Testing Decisions"
- User stories: 1, 2, 5, 10
