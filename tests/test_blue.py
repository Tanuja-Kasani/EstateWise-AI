"""Public seller searches must apply both price bounds even to alternatives."""
import json
import pytest

from app import create_app
from market_store import database


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    app = create_app({"TESTING": True, "DATABASE": tmp_path_factory.mktemp("blue") / "listings.sqlite3"})
    with app.app_context():
        db = database()
        with db:
            owner = db.execute("INSERT INTO market_accounts(email,password_hash) VALUES ('sample@example.invalid','unused')").lastrowid
            for price in (19, 20, 21):
                db.execute("""INSERT INTO market_listings(id,owner,status,category,location_id,price,area_sqft,form)
                              VALUES (?,?,'published','Agricultural Land','village:579124',?,43560,?)""",
                           (f"farm-{price}", owner, price * 100000, json.dumps({
                               "area": "43560", "area_unit": "sq ft", "title": f"Field {price}"})))
    return app.test_client()


@pytest.mark.parametrize("options", [
    {}, {"area_min": 2, "area_unit": "acre", "smaller_area": "yes"},
    {"category": "Villas", "other_categories": "yes"},
])
def test_price_bounds_apply_to_seller_suggestions(client, options):
    response = client.get("/buy", query_string={"min_budget": 20, "budget": 20, **options})
    assert response.status_code == 200
    assert b"Field 20" in response.data
    assert b"Field 19" not in response.data and b"Field 21" not in response.data


def test_invalid_price_range_retains_search(client):
    response = client.get("/buy?min_budget=21&budget=19")
    assert response.status_code == 400
    assert b'value="21"' in response.data and b'value="19"' in response.data


def test_agricultural_units_and_translation(client):
    response = client.get("/buy?category=Agricultural+Land")
    assert b'1 Acre' in response.data and b'100 Cents' in response.data
    assert b'value="acre" selected' in response.data
    translated = client.get("/buy?lang=te", follow_redirects=True).get_data(as_text=True)
    assert "కనీస బడ్జెట్ (లక్షల్లో)" in translated and "Field 20" in translated
