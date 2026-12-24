# Schema Changelog

## 2026-12-04: Add bench_points column to league_expected_points

**Migration**: `fpl_draft.migrations.migrate_add_bench_points_to_league_expected_points`

**Changes**:
- Added `bench_points INTEGER` column to `league_expected_points` table
- Column is nullable on existing rows; backfill during compute phase
- Primary key remains `(league_id, gameweek, league_entry_id)`

**API changes**:
- `save_league_expected_points()` accepts optional `bench_points` parameter (default None)
- `load_league_expected_points()` unchanged; returns expected_points only
- Added `load_league_expected_points_with_bench()` to fetch both expected and bench points

**Backward compatibility**:
- Existing calls to `save_league_expected_points()` work unchanged (bench_points=None)
- Existing queries against `load_league_expected_points()` work unchanged
- Migration is idempotent; safe to run on existing databases

**Type**: INTEGER (matches expected_points precision)
