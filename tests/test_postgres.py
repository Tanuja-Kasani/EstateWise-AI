"""Use only a disposable test database. Each test gets a private schema."""
import os
from uuid import uuid4

import pytest

import test_market
from app import create_app
from market_store import database
from storage import save_property, saved_properties
from werkzeug.security import generate_password_hash

pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Set TEST_DATABASE_URL")


@pytest.fixture
def pg_url():
    import psycopg
    from psycopg.conninfo import make_conninfo

    schema = "test_" + uuid4().hex
    url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        try:
            yield make_conninfo(url, options=f"-csearch_path={schema}")
        finally:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.mark.parametrize("scenario", [
    test_market.test_auth_csrf_and_admin_roles,
    test_market.test_seller_to_buyer_lifecycle,
    test_market.test_same_mandal_alternative_and_consent,
])
def test_marketplace(pg_url, scenario):
    app = create_app({"TESTING": True, "DATABASE_URL": pg_url})
    with app.app_context():
        db = database()
        with db:
            db.execute("INSERT INTO market_accounts(email,password_hash,role) VALUES (?,?, 'admin')",
                       ("moderator@example.invalid", generate_password_hash("moderator-password")))
        assert save_property("owner", "demo")
        assert not save_property("owner", "demo")
        assert saved_properties("owner")[0]["property_id"] == "demo"
    scenario(app)


def test_migration(pg_url, tmp_path):
    from migrate_sqlite import migrate

    source = tmp_path / "sample.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": str(source)})
    with app.app_context():
        db = database()
        with db:
            db.execute("INSERT INTO market_accounts(id,email,password_hash) VALUES (42,'a','test')")
            db.execute("INSERT INTO market_listings(id,owner,price) VALUES ('x',42,99999999999)")
            db.execute("INSERT INTO market_images VALUES ('p','x',?)", (bytes(range(256)),))
    assert migrate(source, pg_url)["market_images"] == 1
    assert migrate(source, pg_url, apply=True)["market_accounts"] == 1
    with pytest.raises(ValueError, match="empty"):
        migrate(source, pg_url, apply=True)
    app.config["DATABASE_URL"] = pg_url
    with app.app_context():
        db = database()
        assert db.execute("SELECT image FROM market_images").fetchone()["image"] == bytes(range(256))
        assert db.execute("INSERT INTO market_accounts(email,password_hash) VALUES ('b','x') RETURNING id").fetchone()["id"] == 43


def test_decision_privacy(pg_url):
    import test_decision

    app = create_app({"TESTING": True, "DATABASE_URL": pg_url})
    client = app.test_client()
    client.get("/")
    test_decision.test_seller_privacy_and_missing_preferences(client)
