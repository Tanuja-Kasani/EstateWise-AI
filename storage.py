"""Storage for bookmarks owned by a signed browser session."""

import sqlite3
from pathlib import Path

from flask import current_app, g


BOOKMARKS = """
CREATE TABLE IF NOT EXISTS saved_properties (
    owner_id TEXT NOT NULL,
    property_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (owner_id, property_id)
)
"""


def connection():
    if "database" not in g:
        url = current_app.config.get("DATABASE_URL")
        if url:
            from postgres import Postgres
            g.database = Postgres(url)
            return g.database
        path = Path(current_app.config["DATABASE"])
        path.parent.mkdir(parents=True, exist_ok=True)
        g.database = sqlite3.connect(path, timeout=5)
        g.database.row_factory = sqlite3.Row
        g.database.execute("PRAGMA foreign_keys = ON")
        g.database.execute(BOOKMARKS)
    return g.database


def close(_error=None):
    database = g.pop("database", None)
    if database is not None:
        database.close()


def saved_properties(owner):
    return [dict(row) for row in connection().execute(
        "SELECT property_id, created_at FROM saved_properties WHERE owner_id = ? "
        "ORDER BY created_at DESC, property_id", (owner,)
    )]


def save_property(owner, property_id):
    database = connection()
    with database:
        cursor = database.execute(
            "INSERT INTO saved_properties (owner_id, property_id) VALUES (?, ?) ON CONFLICT(owner_id, property_id) DO NOTHING",
            (owner, property_id),
        )
    return cursor.rowcount == 1


def delete_property(owner, property_id):
    database = connection()
    with database:
        cursor = database.execute(
            "DELETE FROM saved_properties WHERE owner_id = ? AND property_id = ?", (owner, property_id)
        )
    return cursor.rowcount == 1
