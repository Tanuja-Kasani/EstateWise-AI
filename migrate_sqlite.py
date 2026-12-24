"""Offline copy to an empty PostgreSQL database. Rehearse by default."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3

import psycopg
from psycopg.rows import dict_row

from postgres import initialize

TABLES = ("saved_properties", "market_accounts", "market_sessions", "market_limits",
          "market_listings", "market_images", "market_reports", "market_audit")
IDENTITIES = ("market_accounts", "market_reports", "market_audit")


def migrate(path, url, apply=False):
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    counts = {}
    with closing(sqlite3.connect(uri, uri=True)) as src, psycopg.connect(
            url, autocommit=True, row_factory=dict_row) as dst:
        src.execute("BEGIN")
        if src.execute("PRAGMA integrity_check").fetchone() != ("ok",) or src.execute(
                "PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite integrity or relationship check failed")
        with dst.transaction(force_rollback=not apply):
            initialize(dst)
            dst.execute("LOCK TABLE " + ", ".join(TABLES) + " IN ACCESS EXCLUSIVE MODE NOWAIT")
            for table in TABLES:
                if dst.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise ValueError("Destination must be empty")
            for table in TABLES:
                # Use trusted destination column names. SQLite image row order is upload order.
                columns = [c.name for c in dst.execute(f"SELECT * FROM {table} LIMIT 0").description
                           if c.name != "rowid"]
                rows = src.execute(f"SELECT * FROM {table} ORDER BY rowid")
                if [c[0] for c in rows.description] != columns:
                    raise ValueError(f"Unexpected schema for {table}")
                names = ", ".join(columns)
                params = ", ".join(["%s"] * len(columns))
                insert = f"INSERT INTO {table} ({names}) VALUES ({params}) RETURNING {names}"
                count = 0
                for row in rows:
                    if tuple(dst.execute(insert, row).fetchone().values()) != row:
                        raise ValueError(f"Value mismatch in {table}")
                    count += 1
                if dst.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] != count:
                    raise ValueError(f"Count mismatch in {table}")
                counts[table] = count
                if table in IDENTITIES:
                    start = dst.execute(f"SELECT COALESCE(MAX(id),0)+1 AS n FROM {table}").fetchone()["n"]
                    dst.execute(f"ALTER TABLE {table} ALTER COLUMN id RESTART WITH {start}")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        counts = migrate(args.source, os.environ["DATABASE_URL"], args.apply)
    except Exception as error:
        parser.exit(1, f"Migration failed ({type(error).__name__}). Check schema, data and connection.\n")
    print("Committed" if args.apply else "Rehearsal rolled back", counts)
