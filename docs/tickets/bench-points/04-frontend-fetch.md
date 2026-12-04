# bench-frontend-fetch: Frontend: Fetch bench data via bulk endpoint

**Status**: pending  
**Category**: frontend  
**Epic**: Bench Points Feature

## Context

Integrate bench-points fetching into LeaguePage load sequence. Fetch bench data from `/league/bench-summary` alongside league details and expected-points data.

## Requirements

- Fetch `/league/bench-summary` during LeaguePage mount or initial data load
- Key bench data by event and league_entry_id for fast lookup during render
- Integrate with existing league-view load pattern (likely in same Promise.all() as other data)
- Handle API errors gracefully: if bench endpoint fails, render page without bench data (don't block league display)
- Cache results on frontend to avoid re-fetches during subsequent renders or tab switches
- Support league_id parameter (passed from route or parent context)
- Transform response: `{gameweek: {league_entry_id: bench_points, ...}, ...}` → lookup structure

## Implementation Notes

- Bench endpoint design mirrors expected_points bulk call; reuse similar fetch/cache patterns
- Response keyed by event and entry: single bench_points value per entry (not range)
- Simpler response schema than expected_points (no min/max uncertainty)
- Transform response into convenient lookup structure (e.g., Map or nested object)
- Error handling: log and continue; don't throw
- Mobile and desktop: same fetch logic, rendering differences handled separately

## Acceptance Criteria

- [ ] Fetch triggered on LeaguePage mount
- [ ] Response data keyed by event and entry for O(1) lookup
- [ ] Integrated with existing Promise.all() pattern
- [ ] Error handling: logs gracefully, page renders without bench data
- [ ] Results cached to avoid re-fetches
- [ ] Network timing acceptable (not blocking initial render)
- [ ] Respects league_id from route params
- [ ] TypeScript types defined for response shape
- [ ] Handles single-value response (not range)

## Related

- Depends on: `bench-api-endpoint`
- Blocks: `bench-frontend-display`
- Reference: spec user stories 1, 3, 4; "Implementation Decisions" section
