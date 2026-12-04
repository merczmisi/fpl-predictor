from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd


DEFAULT_DB_PATH = "~/.fpl/league_history.sqlite"


def _get_connection(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS league_history (
            league_id INTEGER NOT NULL,
            league_name TEXT,
            gameweek INTEGER NOT NULL,
            entry_id INTEGER NOT NULL,
            entry_name TEXT,
            position INTEGER,
            total INTEGER,
            points_for INTEGER,
            points_against INTEGER,
            PRIMARY KEY (league_id, gameweek, entry_id)
        )
        """
    )
    conn.commit()


def save_league_history(df: pd.DataFrame, db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Persist normalized league standings rows at the current gameweek snapshot."""
    if df.empty:
        return

    required = [
        "league_id",
        "league_name",
        "gameweek",
        "entry_id",
        "entry_name",
        "position",
        "total",
        "points_for",
        "points_against",
    ]

    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns for league history: {missing}")

    conn = _get_connection(db_path)
    try:
        _ensure_schema(conn)
        payload = df[required].copy()
        payload = payload.where(pd.notna(payload), None)

        sql = """
            INSERT INTO league_history (
                league_id,
                league_name,
                gameweek,
                entry_id,
                entry_name,
                position,
                total,
                points_for,
                points_against
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(league_id, gameweek, entry_id)
            DO UPDATE SET
                league_name = excluded.league_name,
                entry_name = excluded.entry_name,
                position = excluded.position,
                total = excluded.total,
                points_for = excluded.points_for,
                points_against = excluded.points_against
        """

        rows = [tuple(row) for row in payload.itertuples(index=False, name=None)]
        conn.executemany(sql, rows)
        conn.commit()
    finally:
        conn.close()


def load_league_history(league_id: int, db_path: str | Path = DEFAULT_DB_PATH) -> pd.DataFrame:
    """Load the stored history for a league into a tidy DataFrame."""
    conn = _get_connection(db_path)
    try:
        _ensure_schema(conn)
        df = pd.read_sql_query(
            """
            SELECT *
            FROM league_history
            WHERE league_id = ?
            ORDER BY gameweek ASC, position ASC
            """,
            conn,
            params=(league_id,),
        )
    finally:
        conn.close()

    return df


def load_league_history_pivot(
    league_id: int,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> pd.DataFrame:
    """Return the league-history table pivoted for charting.

    Rows are gameweeks; columns are entry names; values are positions.
    """
    df = load_league_history(league_id, db_path=db_path)
    if df.empty:
        return pd.DataFrame()

    pivot = df.pivot(index="gameweek", columns="entry_name", values="position").sort_index()
    return pivot


def load_league_expected_points(
    league_id: int, gameweek: int, db_path: str | Path = DEFAULT_DB_PATH
) -> dict[int, float]:
    """Load immutable completed-gameweek totals keyed by league-entry ID."""
    conn = _get_connection(db_path)
    try:
        _ensure_expected_points_schema(conn)
        rows = conn.execute(
            """SELECT league_entry_id, expected_points FROM league_expected_points
               WHERE league_id = ? AND gameweek = ?""",
            (league_id, gameweek),
        )
        return {row["league_entry_id"]: row["expected_points"] for row in rows}
    finally:
        conn.close()


def load_league_expected_points_with_bench(
    league_id: int, gameweek: int, db_path: str | Path = DEFAULT_DB_PATH
) -> dict[int, dict[str, Any]]:
    """Load completed-gameweek expected and bench points keyed by league-entry ID.
    
    Returns dict mapping league_entry_id to {expected_points, bench_points}.
    """
    conn = _get_connection(db_path)
    try:
        _ensure_expected_points_schema(conn)
        rows = conn.execute(
            """SELECT league_entry_id, expected_points, bench_points FROM league_expected_points
               WHERE league_id = ? AND gameweek = ?""",
            (league_id, gameweek),
        )
        return {
            row["league_entry_id"]: {
                "expected_points": row["expected_points"],
                "bench_points": row["bench_points"],
            }
            for row in rows
        }
    finally:
        conn.close()


def load_league_bench_summary(
    league_id: int, db_path: str | Path = DEFAULT_DB_PATH
) -> dict[int, dict[int, int | None]]:
    """Load bench points for all finished gameweeks in a league.
    
    Returns dict: {gameweek: {league_entry_id: bench_points, ...}, ...}
    Only gameweeks with at least one entry are included.
    """
    conn = _get_connection(db_path)
    try:
        _ensure_expected_points_schema(conn)
        rows = conn.execute(
            """SELECT gameweek, league_entry_id, bench_points FROM league_expected_points
               WHERE league_id = ? AND bench_points IS NOT NULL
               ORDER BY gameweek, league_entry_id""",
            (league_id,),
        )
        result = {}
        for row in rows:
            gw = row["gameweek"]
            if gw not in result:
                result[gw] = {}
            result[gw][row["league_entry_id"]] = row["bench_points"]
        return result
    finally:
        conn.close()


def save_league_expected_points(
    league_id: int,
    gameweek: int,
    league_entry_id: int,
    entry_id: int,
    expected_points: float,
    generated_at: str | None,
    db_path: str | Path = DEFAULT_DB_PATH,
    bench_points: int | None = None,
) -> None:
    """Save the first successful result without overwriting an earlier snapshot."""
    conn = _get_connection(db_path)
    try:
        _ensure_expected_points_schema(conn)
        conn.execute(
            """INSERT INTO league_expected_points
               (league_id, gameweek, league_entry_id, entry_id, expected_points, bench_points, generated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(league_id, gameweek, league_entry_id) DO NOTHING""",
            (league_id, gameweek, league_entry_id, entry_id, expected_points, bench_points, generated_at),
        )
        conn.commit()
    finally:
        conn.close()


def _ensure_expected_points_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS league_expected_points (
            league_id INTEGER NOT NULL,
            gameweek INTEGER NOT NULL,
            league_entry_id INTEGER NOT NULL,
            entry_id INTEGER NOT NULL,
            expected_points REAL NOT NULL,
            bench_points INTEGER,
            generated_at TEXT,
            PRIMARY KEY (league_id, gameweek, league_entry_id)
        )"""
    )
    conn.commit()
