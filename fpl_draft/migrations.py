"""Schema migrations for fpl_draft storage layer."""

import sqlite3
from pathlib import Path


def migrate_add_bench_points_to_league_expected_points(db_path: str | Path) -> None:
    """Add bench_points column to league_expected_points table.
    
    Migration: Add bench_points INTEGER column to league_expected_points.
    Sets existing rows to NULL (backfill can populate during compute phase).
    Creates table if it doesn't exist.
    """
    path = Path(db_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    
    conn = sqlite3.connect(str(path))
    try:
        cursor = conn.cursor()
        
        # Ensure table exists first
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS league_expected_points (
                league_id INTEGER NOT NULL,
                gameweek INTEGER NOT NULL,
                league_entry_id INTEGER NOT NULL,
                entry_id INTEGER NOT NULL,
                expected_points REAL NOT NULL,
                generated_at TEXT,
                PRIMARY KEY (league_id, gameweek, league_entry_id)
            )"""
        )
        
        # Check if column already exists
        cursor.execute("PRAGMA table_info(league_expected_points)")
        columns = {row[1] for row in cursor.fetchall()}
        
        if "bench_points" not in columns:
            cursor.execute(
                "ALTER TABLE league_expected_points ADD COLUMN bench_points INTEGER"
            )
        
        conn.commit()
    finally:
        conn.close()

