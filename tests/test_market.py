from io import BytesIO

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

from app import create_app
from market_store import database
from market_validation import listing, map_link
from services.location_service import LocationService


@pytest.fixture(scope="module")
def market_app(tmp_path_factory):
    instance = create_app({"TESTING": True, "DATABASE": str(tmp_path_factory.mktemp("market") / "private.sqlite3")})
    with instance.app_context():
        db = database()
        with db:
            db.execute("INSERT INTO market_accounts(email,password_hash,role) VALUES (?,?, 'admin')",
                       ("moderator@example.invalid", generate_password_hash("moderator-password")))
    return instance


def form(client, url, **data):
    with client.session_transaction() as session:
        data.setdefault("csrf", session.get("csrf", ""))
    return client.post(url, data=data)


def account(client, email="seller@example.invalid"):
    client.get("/register")
    assert form(client, "/register", email=email, password="seller-password").status_code == 303
    assert form(client, "/login", email=email, password="seller-password").status_code == 303
    return client


def fields(**changes):
    return dict(category="Agricultural Land", title="Test farm", description="Test parcel details.",
                location_id="village:579124", area="1.5", area_unit="acre", price="25.25", price_unit="lakh",
                phone="+919000000000", authorized="yes", publish_consent="yes", **changes)


def draft(client, data=None):
    response = form(client, "/sell", **(data or fields()))
    assert response.status_code == 303, response.get_data(as_text=True)
    return response.location.split("/")[-2]


def moderator(instance):
    client = instance.test_client()
    client.get("/login")
    assert form(client, "/login", email="moderator@example.invalid", password="moderator-password").status_code == 303
    return client


def test_migration_is_repeatable_and_preserves_bookmarks(market_app):
    for _ in range(2):
        with market_app.app_context():
            db = database()
            with db:
                db.execute("INSERT OR IGNORE INTO saved_properties(owner_id,property_id) VALUES ('existing','demo')")
            assert db.execute("SELECT count(*) FROM saved_properties WHERE owner_id='existing'").fetchone()[0] == 1
            assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


@pytest.mark.parametrize("category,unit", [
    ("Independent Houses", "sq ft"), ("Apartments", "sq ft"), ("Villas", "sq ft"),
    ("Residential Plots", "sq yd"), ("Agricultural Land", "acre"), ("Commercial Properties", "sq ft"),
])
def test_category_validation_defaults(category, unit):
    data = fields() | {"category": category, "area_unit": "", "bhk": "3"}
    item, price, area = listing(data, LocationService(), complete=True)
    assert (item["area_unit"], price) == (unit, 2525000)
    assert area == pytest.approx(1.5 * {"sq ft":1,"sq yd":9,"acre":43560}[unit])
    if category not in ("Independent Houses", "Apartments", "Villas"):
        assert not item["bhk"]


@pytest.mark.parametrize("url", ["javascript:alert(1)", "https://www.google.com.attacker.invalid/maps",
                                 "https://maps.google.com@attacker.invalid/", "http://maps.google.com/"])
def test_unsafe_map_links_are_rejected(url):
    with pytest.raises(ValueError):
        map_link(url)


def test_auth_csrf_and_admin_roles(market_app):
    visitor = market_app.test_client()
    assert visitor.post("/login", data={"csrf":"!", "email":"visitor@example.invalid",
                                       "password":"not-my-password"}).status_code == 403
    visitor = market_app.test_client()
    assert visitor.post("/register", data={"csrf":"!", "email":"visitor@example.invalid",
                                          "password":"not-my-password"}).status_code == 403
    visitor = market_app.test_client()
    assert visitor.get("/sell").status_code == 302
    assert visitor.post("/register", data={"email":"test@example.invalid"}).status_code == 403
    visitor.get("/login")
    assert form(visitor, "/login", email="nobody@example.invalid", password="not-my-password").status_code == 400
    seller = account(visitor, "limited@example.invalid")
    assert seller.get("/moderation").status_code == 403
    assert form(seller, "/logout").status_code == 303
    assert seller.get("/my-properties").status_code == 302


def test_seller_to_buyer_lifecycle(market_app):
    seller = account(market_app.test_client())
    buyer = market_app.test_client()
    admin = moderator(market_app)
    item = fields() | {"title":"<script>unsafe</script>", "maps":"https://www.google.com/maps?q=Karakagudem"}
    reference = draft(seller, item)
    root = f"/my-properties/{reference}"
    public = f"/listing/{reference}"
    estimate = form(seller, root + "/estimate")
    assert estimate.status_code == 200 and b"Model-estimated price" in estimate.data
    assert buyer.get(public).status_code == 404
    assert buyer.get("/listing/EW-invalid").status_code == 404
    intruder = account(market_app.test_client(), "other-seller@example.invalid")
    assert intruder.get(root + "/edit").status_code == 404
    assert form(intruder, root + "/transition", action="delete").status_code == 404
    assert form(seller, root + "/photos", photo=(BytesIO(b"<script>payload</script>"), "bad.jpg")).status_code == 400
    sample = BytesIO()
    exif = Image.Exif()
    exif[270] = "private metadata"
    Image.new("RGB", (128,128)).save(sample, "JPEG", exif=exif)
    sample.seek(0)
    assert form(seller, root + "/photos", photo=(sample, "../../photo.jpg")).status_code == 303
    with market_app.app_context():
        image = database().execute("SELECT id FROM market_images WHERE listing_id=?", (reference,)).fetchone()["id"]
    photo_path = "/listing-photo/" + image
    assert intruder.get(photo_path).status_code == 404
    response = seller.get(photo_path)
    assert response.headers["Cache-Control"] == "no-store"
    assert not Image.open(BytesIO(response.data)).getexif()
    assert form(seller, root + "/transition", action="submit").status_code == 303
    assert buyer.get(public).status_code == 404
    assert form(admin, "/moderation/" + reference, action="approve").status_code == 303
    result = buyer.get(public)
    assert result.status_code == 200 and b"&lt;script&gt;unsafe" in result.data
    assert b"+919000000000" not in result.data
    assert buyer.get(photo_path).status_code == 200
    assert reference.encode() in buyer.get("/buy?category=Agricultural+Land&budget=26").data
    assert reference.encode() not in buyer.get("/buy?category=Agricultural+Land&budget=25").data
    assert form(buyer, public + "/report", reason="Review requested.").status_code == 200
    assert b"Review requested." in admin.get("/moderation").data
    with buyer.session_transaction() as session:
        headers = {"X-CSRF-Token": session["csrf"]}
    assert buyer.post("/api/saved", headers=headers, json={"property_id":reference}).status_code == 201
    assert buyer.get("/api/saved").json["properties"][0]["data_type"] == "seller_listed"
    assert buyer.get("/api/properties/" + reference).json["estimate"] is None
    assert "+919000000000" not in buyer.get("/api/properties/" + reference).get_data(as_text=True)
    assert form(seller, root + "/edit", **(item | {"publish_phone":"yes","whatsapp":"yes"})).status_code == 303
    assert buyer.get(public).status_code == 404
    assert not buyer.get("/api/saved").json["properties"]
    assert form(seller, root + "/transition", action="submit").status_code == 303
    assert form(admin, "/moderation/" + reference, action="reject", reason="Recheck details").status_code == 303
    assert b"Recheck details" in seller.get("/my-properties").data
    assert form(seller, root + "/transition", action="submit").status_code == 303
    assert form(admin, "/moderation/" + reference, action="approve").status_code == 303
    assert b"https://wa.me/919000000000" in buyer.get(public).data
    assert form(seller, root + "/transition", action="sold").status_code == 303
    assert buyer.get(public).status_code == 404
    assert buyer.get(photo_path).status_code == 404


def test_discovery_rejects_nonfinite_budget(market_app):
    client = market_app.test_client()
    assert client.get("/buy?budget=NaN").status_code == 400
    assert b'lang="te"' in client.get("/buy?lang=te", follow_redirects=True).data
    assert b'lang="te"' in client.get("/register").data


def test_same_mandal_alternative_and_consent(market_app):
    seller = account(market_app.test_client(), "locations@example.invalid")
    admin = moderator(market_app)
    buyer = market_app.test_client()
    locations = LocationService()
    path = locations.path("village:579124")
    other = next(item["location_id"] for item in locations.children(path[-2]["location_id"])
                 if item["location_id"] != "village:579124")
    reference = draft(seller, fields() | {"title":"Alternative farm"})
    assert form(seller, f"/my-properties/{reference}/transition", action="submit").status_code == 303
    assert form(admin, "/moderation/" + reference, action="approve").status_code == 303
    result = buyer.get("/buy", query_string={"location_id":other,"category":"Agricultural Land","budget":26})
    assert b"another village in this mandal" in result.data and reference.encode() in result.data
    result = buyer.get("/buy", query_string={"location_id":other,"category":"Agricultural Land","budget":25})
    assert reference.encode() not in result.data
    criteria = {"location_id":"village:579124","category":"Agricultural Land","budget":26,"area_min":2,"area_unit":"acre"}
    assert reference.encode() not in buyer.get("/buy", query_string=criteria).data
    result = buyer.get("/buy", query_string={**criteria, "smaller_area":"yes"})
    assert b"below your minimum area" in result.data and reference.encode() in result.data
    result = buyer.get("/buy", query_string={**criteria, "category":"Villas","area_min":0,"other_categories":"yes"})
    assert b"a different property type" in result.data and reference.encode() in result.data
    demo_id = market_app.extensions["estate_services"].recommendations()._categories["Apartments"].iloc[0]["property_id"]
    result = buyer.post("/api/compare", json={"property_ids":[reference, demo_id]})
    assert result.status_code == 200 and result.json["data_type"] == "mixed_catalogue"
    assert [item["data_type"] for item in result.json["properties"]] == ["seller_listed","synthetic_demo"]


def test_demo_alternatives_require_consent_to_relax_area(market_app):
    client = market_app.test_client()
    payload = {"property_category":"Apartments", "max_budget_inr":9000000,
               "min_area":1000000, "area_unit":"sq ft", "suggest_other_locations":True}
    url = "/api/recommendations/flexible"
    unchanged = client.post(url, json=payload).json
    assert not unchanged["matches"] and not unchanged["location_alternatives"]
    consented = client.post(url, json={**payload, "suggest_smaller_area":True}).json
    options = consented["location_alternatives"]
    assert 1 <= len(options) <= 4 and not consented["matches"]
    assert all(item["asking_price_inr"] <= 9000000 and item["property_category"] == "Apartments"
               and item["location_explanation"] == "Within budget, below your minimum area." for item in options)


def test_nearby_published_pins(market_app):
    seller = account(market_app.test_client(), "pins@example.invalid")
    admin = moderator(market_app)
    buyer = market_app.test_client()
    buyer.get("/buy")
    for name, lat in [("Far pin", "16.07"), ("Middle pin", "16.03"),
                      ("Near pin", "16.01"), ("Hidden pin", "16.02")]:
        ref = draft(seller, fields(latitude=lat, longitude="81") | {"title": name})
        if name != "Hidden pin":
            assert form(seller, f"/my-properties/{ref}/transition", action="submit").status_code == 303
            assert form(admin, "/moderation/" + ref, action="approve").status_code == 303
    args = dict(lat="16", lon="81", radius="5", category="Agricultural Land")
    data = form(buyer, "/buy", **args).data
    assert data.index(b"Near pin") < data.index(b"Middle pin")
    assert b"Far pin" not in data and b"Hidden pin" not in data
    assert b"Far pin" in form(buyer, "/buy", range="10", **args).data
    assert b"Near pin" not in form(buyer, "/buy", budget="20", **args).data
    assert b"Near pin" not in form(buyer, "/buy", bedrooms="2", **args).data
    assert b"Near pin" not in form(buyer, "/buy", **(args | {"category": "Apartments"})).data
    assert form(buyer, "/buy", **(args | {"lat":"nan"})).status_code == 400


def test_public_comparison(market_app):
    seller = account(market_app.test_client(), "price@example.invalid")
    admin = moderator(market_app)
    buyer = market_app.test_client()
    ref = draft(seller, fields(latitude="16.5", longitude="81.5"))
    url = f"/listing/{ref}/comparison"
    assert buyer.get(url).status_code == 404
    assert form(seller, f"/my-properties/{ref}/transition", action="submit").status_code == 303
    assert form(admin, "/moderation/" + ref, action="approve").status_code == 303
    result = buyer.get(url).get_json()
    assert result["synthetic"] and result["estimate"].startswith("₹")
    assert result["direction"] in ("higher", "lower", "equal")
    assert ref.encode() not in buyer.get("/buy?bedrooms=2").data
    assert buyer.get("/buy?bedrooms=bad").status_code == 400
