# bench-backend-schema: Database: Add bench_points column to league_expected_points

**Status**: done  
**Category**: backend  
**Epic**: Bench Points Feature

## Context

Extend `league_expected_points` table schema with bench-points column to store computed bench points alongside expected points.

## Requirements

- Add single column:
  - `bench_points` (numeric, non-null once populated)
- Maintain existing primary key: (league_id, gameweek, league_entry_id)
- Create migration (Alembic or equivalent)
- Update ORM model in `fpl_draft/models.py` or storage layer
- Ensure backwards compatibility with existing queries
- Document schema change in CHANGELOG or migration notes
- Use INTEGER

## Implementation Notes

- Single column (not min/max) since bench is deterministic and immutable
- Column values are immutable once a gameweek closes
- Handle existing rows: set to NULL or 0, or populate via backfill during migration

## Acceptance Criteria

- [X] Migration file created and applies cleanly
- [X] ORM model updated with new field
- [X] Table schema verified post-migration
- [X] Existing queries still work (no breaking changes)
- [X] Backfill script or migration handles existing rows
- [X] Column type and constraints documented
- [X] Rollback migration tested
- [X] Data type matches expected_points precision (integer or decimal)

## Related

- Blocks: `bench-backend-compute`
- Blocks: `bench-api-endpoint`
- Reference: spec sections "Implementation Decisions"
