"""Additive marketplace schema for accounts, listings, media and moderation."""
from flask import current_app
from storage import connection

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_accounts (
    id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'seller' CHECK(role IN ('seller','admin')),
    revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS market_sessions (
    token TEXT PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES market_accounts(id),
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS market_limits (
    scope TEXT NOT NULL, bucket INTEGER NOT NULL, attempts INTEGER NOT NULL,
    PRIMARY KEY(scope, bucket)
);
CREATE TABLE IF NOT EXISTS market_listings (
    id TEXT PRIMARY KEY, owner INTEGER NOT NULL REFERENCES market_accounts(id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','pending','published','rejected','sold','withdrawn')),
    category TEXT NOT NULL DEFAULT '', location_id TEXT NOT NULL DEFAULT '',
    price INTEGER NOT NULL DEFAULT 0, area_sqft REAL NOT NULL DEFAULT 0,
    form TEXT NOT NULL DEFAULT '{}', reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TEXT
);
CREATE INDEX IF NOT EXISTS market_owner ON market_listings(owner, updated_at);
CREATE INDEX IF NOT EXISTS market_search ON market_listings(status, category, price, id);
CREATE TABLE IF NOT EXISTS market_images (
    id TEXT PRIMARY KEY, listing_id TEXT NOT NULL REFERENCES market_listings(id) ON DELETE CASCADE,
    image BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS market_listing_images ON market_images(listing_id);
CREATE TABLE IF NOT EXISTS market_reports (
    id INTEGER PRIMARY KEY, listing_id TEXT NOT NULL REFERENCES market_listings(id) ON DELETE CASCADE,
    reason TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS market_audit (
    id INTEGER PRIMARY KEY, property_reference TEXT NOT NULL, actor INTEGER NOT NULL REFERENCES market_accounts(id),
    action TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def database():
    db = connection()
    if not current_app.config.get("DATABASE_URL") and not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'market_audit'").fetchone():
        db.executescript("BEGIN IMMEDIATE;" + SCHEMA + "COMMIT;")
    return db
