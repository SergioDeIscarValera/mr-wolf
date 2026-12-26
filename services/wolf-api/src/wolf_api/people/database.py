"""The database of the people of a deployment: one file beside its sessions."""

import sqlite3
from pathlib import Path

# Each entry takes the database one version further. One that was released never changes.
MIGRATIONS = (
    """
    CREATE TABLE people (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL DEFAULT '',
        email TEXT UNIQUE COLLATE NOCASE,
        password TEXT,
        gone INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE invitations (
        token TEXT PRIMARY KEY,
        person TEXT NOT NULL UNIQUE REFERENCES people (id),
        expires_at REAL NOT NULL
    );
    CREATE TABLE logins (
        token TEXT PRIMARY KEY,
        person TEXT NOT NULL REFERENCES people (id),
        agent TEXT NOT NULL,
        created_at REAL NOT NULL,
        seen_at REAL NOT NULL
    );
    CREATE INDEX logins_by_person ON logins (person);
    CREATE TABLE owners (
        project TEXT PRIMARY KEY,
        person TEXT NOT NULL REFERENCES people (id)
    );
    CREATE TABLE members (
        project TEXT NOT NULL,
        person TEXT NOT NULL REFERENCES people (id),
        PRIMARY KEY (project, person)
    ) WITHOUT ROWID;
    """,
)


def connect(path: Path | None = None) -> sqlite3.Connection:
    """In memory when given no path."""
    if path is not None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600)
    # One connection, used by the event loop alone, which need not run where it was made.
    database = sqlite3.connect(path or ":memory:", check_same_thread=False)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA foreign_keys = ON")
    database.execute("PRAGMA journal_mode = WAL")
    database.execute("PRAGMA synchronous = NORMAL")
    [version] = database.execute("PRAGMA user_version").fetchone()
    for number, migration in enumerate(MIGRATIONS[version:], version + 1):
        database.executescript(f"BEGIN; {migration} PRAGMA user_version = {number}; COMMIT;")
    return database
