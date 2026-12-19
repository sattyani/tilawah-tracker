"""All database code for Tilawah Tracker (SQLite via sqlite3).

Holds the accounts for authentication, and each account's Khatmas and Position
updates.
"""

import sqlite3
from datetime import date
from pathlib import Path

DB_PATH = Path(__file__).parent / "tilawah.db"

MUSHAF_PAGES = 604

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- completed_on is empty while the Khatma is current.
CREATE TABLE IF NOT EXISTS khatmas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id   INTEGER NOT NULL REFERENCES accounts (id),
    number       INTEGER NOT NULL,
    started_on   TEXT NOT NULL,
    completed_on TEXT,
    UNIQUE (account_id, number)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_current_khatma_per_account
    ON khatmas (account_id) WHERE completed_on IS NULL;

-- Every update is kept; the latest one in a Khatma is its Position.
CREATE TABLE IF NOT EXISTS position_updates (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    khatma_id  INTEGER NOT NULL REFERENCES khatmas (id),
    page       INTEGER NOT NULL,
    ayah       INTEGER,
    updated_on TEXT NOT NULL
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


def _select_current_khatma(conn: sqlite3.Connection, account_id: int) -> sqlite3.Row | None:
    """Return the account's current Khatma with the Page and Ayah of its latest update."""
    return conn.execute(
        """
        SELECT khatmas.id, khatmas.number, khatmas.started_on,
               position_updates.page, position_updates.ayah
        FROM khatmas
        JOIN position_updates ON position_updates.khatma_id = khatmas.id
        WHERE khatmas.account_id = ? AND khatmas.completed_on IS NULL
        ORDER BY position_updates.id DESC
        LIMIT 1
        """,
        (account_id,),
    ).fetchone()


def get_current_khatma(account_id: int) -> sqlite3.Row | None:
    """Return the account's current Khatma and its Position, or None if not started."""
    conn = get_connection()
    try:
        return _select_current_khatma(conn, account_id)
    finally:
        conn.close()


def _next_khatma_number(conn: sqlite3.Connection, account_id: int) -> int:
    """Return the number of the Khatma the account starts next."""
    return conn.execute(
        "SELECT COALESCE(MAX(number), 0) + 1 FROM khatmas WHERE account_id = ?",
        (account_id,),
    ).fetchone()[0]


def save_position(
    account_id: int, number: int, page: int, ayah: int | None, day: date,
) -> bool:
    """Save a Position update in Khatma `number`, starting it if this is its first one.

    Return False, saving nothing, if that isn't the current Khatma (or the next one,
    when none is current), if the Page is lower than the current one, or if the
    Khatma has already reached the last Page.
    """
    conn = get_connection()
    try:
        with conn:
            # Lock before reading, so no other update can be saved in between.
            conn.execute("BEGIN IMMEDIATE")
            khatma = _select_current_khatma(conn, account_id)
            if khatma is None:
                if number != _next_khatma_number(conn, account_id):
                    return False
                khatma_id = conn.execute(
                    "INSERT INTO khatmas (account_id, number, started_on) VALUES (?, ?, ?)",
                    (account_id, number, day.isoformat()),
                ).lastrowid
            elif (
                number != khatma["number"]
                or page < khatma["page"]
                or khatma["page"] == MUSHAF_PAGES
            ):
                return False
            else:
                khatma_id = khatma["id"]
            conn.execute(
                "INSERT INTO position_updates (khatma_id, page, ayah, updated_on)"
                " VALUES (?, ?, ?, ?)",
                (khatma_id, page, ayah, day.isoformat()),
            )
            return True
    finally:
        conn.close()


def complete_khatma(account_id: int, number: int, day: date) -> bool:
    """Complete the account's current Khatma on `day`.

    Return False, changing nothing, unless Khatma `number` is the current one and
    has reached the last Page.
    """
    conn = get_connection()
    try:
        with conn:
            # Lock before reading, so the Khatma can't be completed twice.
            conn.execute("BEGIN IMMEDIATE")
            khatma = _select_current_khatma(conn, account_id)
            if (
                khatma is None
                or khatma["number"] != number
                or khatma["page"] != MUSHAF_PAGES
            ):
                return False
            conn.execute(
                "UPDATE khatmas SET completed_on = ? WHERE id = ?",
                (day.isoformat(), khatma["id"]),
            )
            return True
    finally:
        conn.close()


def get_completed_khatmas(account_id: int) -> list[sqlite3.Row]:
    """Return the account's completed Khatmas, newest first."""
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT number, started_on, completed_on FROM khatmas"
            " WHERE account_id = ? AND completed_on IS NOT NULL"
            " ORDER BY number DESC",
            (account_id,),
        ).fetchall()
    finally:
        conn.close()
