"""All database code for Tilawah Tracker (SQLite via sqlite3).

Holds the accounts table for authentication. Reading data is still hardcoded in
app.py until its feature is built.
"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "tilawah.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def get_connection() -> sqlite3.Connection:
    """Open a connection with dict-like rows and foreign keys enforced."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Create the tables if they don't exist yet."""
    with get_connection() as conn:
        conn.executescript(SCHEMA)
    conn.close()


def create_account(name: str, email: str, password_hash: str) -> int | None:
    """Insert an account and return its id, or None if the email is already taken."""
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO accounts (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, password_hash),
            )
        return cur.lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def get_account_by_email(email: str) -> sqlite3.Row | None:
    """Return the account with this (already normalized) email, or None."""
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM accounts WHERE email = ?", (email,)
        ).fetchone()
    finally:
        conn.close()


def get_account_by_id(account_id: int) -> sqlite3.Row | None:
    """Return the account with this id, or None."""
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM accounts WHERE id = ?", (account_id,)
        ).fetchone()
    finally:
        conn.close()
