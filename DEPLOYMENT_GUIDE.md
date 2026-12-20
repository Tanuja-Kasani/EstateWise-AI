# Deploy EstateWise AI on Render with Neon

## Run locally

Use Python 3.12 in a virtual environment. Run these commands from the repo root.

    python -m pip install -r requirements-runtime.txt
    python -m flask --app app run

Leave DATABASE_URL unset for SQLite. The default file is instance/estatewise.sqlite3.
ESTATEWISE_DATABASE overrides that path. A nonempty DATABASE_URL selects PostgreSQL
and takes precedence. A failed PostgreSQL connection will raise an error.
Use a separate development database and keep connection strings out of Git and logs.

For PostgreSQL, set DATABASE_URL in the environment to the full TLS connection
string from [Neon Connect](https://neon.com/docs/connect/connect-from-any-app).
Use the direct connection for initialization and migration. Use a new empty
database with permission to create tables, indexes and sequences. Run once before traffic.

    python postgres.py

First database access can also initialize the schema. This creates missing tables
on a fresh database. It does not upgrade an existing incompatible schema.
The eight tables store bookmarks, accounts, sessions, rate limits, listings,
images, reports and moderation history. PostgreSQL generates account, report
and audit IDs. An extra image sequence preserves upload order. BYTEA stores
the original photo bytes. UTC text timestamps retain the SQLite display format.
Writes in one transaction succeed or roll back together.

## Optional offline transfer

Skip this section for a fresh deployment. The app never imports SQLite automatically.
Only transfer authorized data. The copy includes password hashes, sessions,
contact details and photos. Back up both databases, stop writers and use a
complete eight-table SQLite snapshot. Keep the destination offline and empty.

    python migrate_sqlite.py path/to/snapshot.sqlite3

This reads SQLite in read-only mode, checks integrity and relationships, locks
the target tables and checks each returned row and table count. The default
rehearsal rolls back. PostgreSQL sequence numbers can still advance on an
existing empty schema. Review the counts. Only after approval, run once with
the same source and destination.

    python migrate_sqlite.py path/to/snapshot.sqlite3 --apply

The copy preserves IDs and resets generated account, report and audit IDs
above the imported maximum. A nonempty target is refused. If validation fails,
keep the original service offline until the cause is understood. To abandon
the transfer before new writes, restore the previous connection settings.

## Verify

    python -m pip install -r requirements-test.txt
    python -m pytest -q

Unset DATABASE_URL and ESTATEWISE_ENV for regression tests. Set TEST_DATABASE_URL
only to a disposable direct PostgreSQL database with CREATE SCHEMA permission.
The PostgreSQL tests create and remove private schemas and skip without this variable.

## Manual release after approval

1. Publish the reviewed branch and connect it to a [Render Python web service](https://render.com/docs/deploy-flask).
   Disable automatic deployments until ready. Set PYTHON_VERSION to a supported
   Python 3.12 patch release matching local testing.
2. Set DATABASE_URL as a secret. Preserve Neon TLS parameters. Set ESTATEWISE_ENV
   to production and ESTATEWISE_SECRET_KEY to a stable random secret of at least
   32 characters. Generate it privately with python -c "import secrets; print(secrets.token_urlsafe(48))".
   Production cookies require HTTPS. Changing the key invalidates signed cookies.
3. Use the following build and start commands. Render supplies PORT. One worker
   limits memory used by the ML models. Verify memory and startup time before scaling.

       pip install -r requirements-runtime.txt
       gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120

4. Run initialization and any approved import before accepting traffic.
   From a trusted terminal configured for the target, create a moderator if needed
   with python -m flask --app app market create-admin EMAIL and enter the password
   interactively.
5. Verify HTTPS, sign-in, bookmarks, photo upload, moderation, public search
   and Decision Assistant. Restart the service and confirm records persist.
   Keep backups until the release is verified.
