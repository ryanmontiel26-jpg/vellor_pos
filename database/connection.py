"""Database connection manager for SQLite with foreign key and transaction safety."""

import sqlite3
from contextlib import contextmanager
from typing import Generator, Optional, Union
from pathlib import Path
from config import DATABASE_PATH


def get_connection(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    """Creates and returns an SQLite connection with foreign keys enabled."""
    target_path = str(db_path or DATABASE_PATH)
    is_uri = target_path.startswith("file:")
    conn = sqlite3.connect(target_path, uri=is_uri)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db_cursor(db_path: Optional[Union[str, Path]] = None) -> Generator[sqlite3.Cursor, None, None]:
    """Context manager for non-transactional database reads/queries."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    try:
        yield cursor
    finally:
        cursor.close()
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Generator[sqlite3.Cursor, None, None]:
    """Context manager for atomic transaction block with explicit commit/rollback.
    
    Usage:
        conn = get_connection()
        try:
            with transaction(conn) as cursor:
                cursor.execute(...)
                cursor.execute(...)
        finally:
            conn.close()
    """
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN IMMEDIATE TRANSACTION;")
        yield cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
