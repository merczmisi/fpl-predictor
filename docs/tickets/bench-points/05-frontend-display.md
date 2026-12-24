# bench-frontend-display: Frontend: Display bench points in LeaguePage

**Status**: done  
**Category**: frontend  
**Epic**: Bench Points Feature

## Context

Render bench points under the starting-11 expected points line in LeaguePage for each team-match row. Display format: "Points left on bench: 11" (single value, deterministic). Clean and unambiguous since bench is immutable.

## Requirements

- Display bench points under expected-points line in results view
- Format: `Points left on bench: {bench_points (team1) - bench_points (team2)}`
- Styling: centered, matches expected-points for visual consistency
- Label: "Points left on bench"
- Apply to each team-match row (all finished gameweeks)
- Mobile and desktop: same label and format, adjust alignment as needed
- Hide bench row if no bench data available (e.g., API fetch failed)
- Consistency: use same font, spacing, and visual weight patterns as expected-points display
- Clean, unambiguous presentation since bench is deterministic (not a range)

## Implementation Notes

- Bench data already keyed by event and league_entry_id from fetch layer
- Single integer/float value
- Reuse expected-points display component structure or create sibling component
- Conditional render: only if bench data present for that gameweek/entry
- CSS: consistent color palette and spacing (not muted secondary style—same weight as expected points)
- Alignment: centered (matches expected-points display)
- Test with 1 gameweek, multiple teams, and edge cases (zero bench, missing data)

## Acceptance Criteria

- [X] Bench row renders under expected-points line
- [X] Correct label: "Points left on bench"
- [X] Format: single value "{bench_points}" (not min–max range)
- [X] Centered alignment
- [X] Styling consistent with expected-points (not muted/secondary)
- [X] Mobile layout tested (no overlap, readable)
- [X] Desktop layout tested
- [X] Doesn't render if bench data unavailable
- [X] Single-value display renders correctly (not range)
- [X] Component/page-level tests pass (snapshot or RTL)

## Related

- Depends on: `bench-frontend-fetch`
- Reference: spec sections "Implementation Decisions", user stories 1, 2, 3, 7, 8
