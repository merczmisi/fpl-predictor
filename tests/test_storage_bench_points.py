"""Tests for storage layer with bench_points schema."""

import tempfile
from pathlib import Path

import pytest

from fpl_draft.migrations import migrate_add_bench_points_to_league_expected_points
from fpl_draft.storage import (
    load_league_expected_points,
    load_league_expected_points_with_bench,
    save_league_expected_points,
    _ensure_expected_points_schema,
)


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.sqlite"
        yield db_path


def test_schema_includes_bench_points_column(temp_db):
    """Verify schema creation includes bench_points column."""
    import sqlite3

    conn = sqlite3.connect(str(temp_db))
    _ensure_expected_points_schema(conn)
    
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(league_expected_points)")
    columns = {row[1]: row[2] for row in cursor.fetchall()}  # name: type
    
    assert "bench_points" in columns
    assert columns["bench_points"] == "INTEGER"
    conn.close()


def test_save_and_load_expected_points_without_bench(temp_db):
    """Backward compatibility: save without bench_points, load old way."""
    save_league_expected_points(
        league_id=1,
        gameweek=1,
        league_entry_id=100,
        entry_id=100,
        expected_points=45.5,
        generated_at="2026-01-01T00:00:00",
        db_path=temp_db,
    )
    
    result = load_league_expected_points(
        league_id=1,
        gameweek=1,
        db_path=temp_db,
    )
    assert result[100] == 45.5


def test_save_and_load_with_bench_points(temp_db):
    """Save with bench_points, load with new function."""
    save_league_expected_points(
        league_id=1,
        gameweek=1,
        league_entry_id=100,
        entry_id=100,
        expected_points=45.5,
        generated_at="2026-01-01T00:00:00",
        db_path=temp_db,
        bench_points=12,
    )
    
    result = load_league_expected_points_with_bench(
        league_id=1,
        gameweek=1,
        db_path=temp_db,
    )
    assert result[100]["expected_points"] == 45.5
    assert result[100]["bench_points"] == 12


def test_bench_points_nullable_on_old_rows(temp_db):
    """Rows without bench_points (NULL) load correctly."""
    save_league_expected_points(
        league_id=1,
        gameweek=1,
        league_entry_id=100,
        entry_id=100,
        expected_points=45.5,
        generated_at="2026-01-01T00:00:00",
        db_path=temp_db,
        bench_points=None,
    )
    
    result = load_league_expected_points_with_bench(
        league_id=1,
        gameweek=1,
        db_path=temp_db,
    )
    assert result[100]["bench_points"] is None


def test_migration_adds_bench_points_to_existing_table(temp_db):
    """Migration safely adds column without dropping data."""
    import sqlite3

    # Create old schema (without bench_points)
    conn = sqlite3.connect(str(temp_db))
    conn.execute(
        """CREATE TABLE league_expected_points (
            league_id INTEGER NOT NULL,
            gameweek INTEGER NOT NULL,
            league_entry_id INTEGER NOT NULL,
            entry_id INTEGER NOT NULL,
            expected_points REAL NOT NULL,
            generated_at TEXT,
            PRIMARY KEY (league_id, gameweek, league_entry_id)
        )"""
    )
    conn.execute(
        "INSERT INTO league_expected_points VALUES (1, 1, 100, 100, 45.5, '2026-01-01')"
    )
    conn.commit()
    conn.close()

    # Run migration
    migrate_add_bench_points_to_league_expected_points(temp_db)

    # Verify data persists and column exists
    conn = sqlite3.connect(str(temp_db))
    cursor = conn.cursor()
    
    cursor.execute("PRAGMA table_info(league_expected_points)")
    columns = {row[1] for row in cursor.fetchall()}
    assert "bench_points" in columns
    
    cursor.execute(
        "SELECT league_entry_id, expected_points, bench_points FROM league_expected_points"
    )
    row = cursor.fetchone()
    assert row[0] == 100  # league_entry_id
    assert row[1] == 45.5  # expected_points
    assert row[2] is None  # bench_points (NULL)
    conn.close()


def test_migration_idempotent(temp_db):
    """Running migration twice is safe."""
    import sqlite3

    # First run
    migrate_add_bench_points_to_league_expected_points(temp_db)
    
    # Second run (should not error)
    migrate_add_bench_points_to_league_expected_points(temp_db)
    
    # Schema still correct
    conn = sqlite3.connect(str(temp_db))
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(league_expected_points)")
    columns = [row[1] for row in cursor.fetchall()]
    assert columns.count("bench_points") == 1
    conn.close()
