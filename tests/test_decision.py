"""Decision queries use the protected catalogue and an isolated test marketplace."""

import json

import pytest

from app import create_app
from market_store import database


BASE = dict(source="demo", purpose="home", categories=["Apartments"], max_budget_inr=5_000_000,
            area_unit="sq ft")


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path_factory.mktemp("decisions") / "test.db")})
    browser = app.test_client()
    browser.get("/")
    return browser


def post(client, **payload):
    with client.session_transaction() as session:
        headers = {"X-CSRF-Token": session["csrf"]}
    return client.post("/api/decisions", json=payload, headers=headers)


def ask(client, original, **options):
    response = post(client, original=original, **options)
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.headers["Cache-Control"] == "no-store"
    return response.json


@pytest.mark.parametrize(("category", "unit", "criteria"), [
    ("Apartments", "sq ft", {"min_bathrooms": 1, "bhk": 2}),
    ("Independent Houses", "sq ft", {"max_building_age_years": 5}),
    ("Villas", "sq ft", {"required_amenities": ["pool"]}),
    ("Residential Plots", "sq yd", {"min_area": 100}),
    ("Agricultural Land", "acre", {"min_area": 1, "irrigation": "irrigated", "water_source": "canal"}),
    ("Commercial Properties", "sq ft", {"property_subtype": "shop"}),
])
def test_eligible_set_agrees_with_search(client, category, unit, criteria):
    filters = dict(max_budget_inr=100_000_000, area_unit=unit, required_road_access=["paved"], **criteria)
    result = ask(client, {**BASE, **filters, "purpose": "investment", "categories": [category], "location_id": "state:36"})
    catalogue = client.application.extensions["estate_services"].recommendations()
    expected = catalogue.recommend(dict(mode="fixed", property_category=category, location_id="state:36", **filters))
    assert result["original"]["count"] == expected["total_exact_matches"] > 0
    for row in result["matches"]:
        assert row["data_type"] == "synthetic_demo"
        assert row["property_category"] == category
        assert row["location"][0]["location_id"] == "state:36"
        assert row["road_access"] == "paved"


def test_full_catalogue_diff_and_pagination(client):
    # Independently counted in the retained CSV at 50 and 55 lakh.
    scenario = {**BASE, "max_budget_inr": 5_500_000}
    result = ask(client, BASE, scenario=scenario)
    assert result["original"]["count"] == 1084
    assert result["scenario"]["count"] == 1191
    assert result["difference"]["added"] == 107
    assert result["difference"]["removed"] == 0
    assert result["difference"]["locations_added"] > 0
    assert result["difference"]["added_ids"]
    reverse = ask(client, scenario, scenario=BASE)
    assert reverse["difference"]["removed"] == 107
    assert reverse["difference"]["removed_ids"] == result["difference"]["added_ids"]
    next_page = ask(client, BASE, scenario=scenario, offset=result["next_offset"])
    assert not {x["property_id"] for x in next_page["matches"]} & {x["property_id"] for x in result["matches"]}
    assert next_page["original"] == result["original"]


def test_exact_rupees_and_optional_preferences(client):
    criteria = {**BASE, "location_id": "village:590604", "max_budget_inr": 1_467_600,
                "preferred_amenities": ["lift"], "preferred_road_access": ["unpaved"]}
    scenario = {**criteria, "preferred_amenities": ["lift", "security"], "max_budget_inr": 2_000_000}
    result = ask(client, criteria, scenario=scenario)
    assert result["original"]["preference_matches"] == 1
    assert result["scenario"]["preference_matches"] == 0
    assert result["difference"]["added"] == result["difference"]["removed"] == 0
    item, = result["matches"]
    assert set(item["matched"]) == {"lift", "unpaved"}
    assert item["unmatched"] == ["security"]
    assert item["remaining_inr"] == 532_400
    assert item["budget_used_pct"] == 73.38
    exact, = ask(client, criteria)["matches"]
    assert exact["remaining_inr"] == 0
    assert exact["budget_used_pct"] == 100
    empty = ask(client, {**criteria, "max_budget_inr": 1_467_599})
    assert not empty["matches"] and empty["original"]["min_price"] is None


def test_alternatives_require_consent_and_respect_requirements(client):
    locations = client.application.extensions["estate_services"].locations()
    path = locations.path("village:590604")
    village = next(n["location_id"] for n in locations.children(path[-2]["location_id"])
                   if n["location_id"] != "village:590604")
    criteria = {**BASE, "location_id": village, "max_budget_inr": 1_467_600, "bhk": 2,
                "required_amenities": ["lift"], "required_road_access": ["unpaved"]}
    assert not ask(client, criteria)["alternatives"]
    result = ask(client, {**criteria, "suggest_other_locations": True})
    assert result["original"]["count"] == 0
    assert result["alternatives"][0]["location"] == path
    assert "mandal" in result["alternatives"][0]["location_explanation"]
    for item in result["alternatives"]:
        assert item["asking_price_inr"] <= criteria["max_budget_inr"]
        assert item["location"][0] == path[0]
        assert item["bhk"] == 2 and item["road_access"] == "unpaved" and "lift" in item["amenities"]


def test_two_categories_only_when_explicitly_selected(client):
    scenario = {**BASE, "categories": ["Apartments", "Villas"], "max_budget_inr": 200_000_000}
    result = ask(client, BASE, scenario=scenario)
    assert result["scenario"]["count"] > result["original"]["count"]
    assert all(x["property_category"] in scenario["categories"] for x in result["matches"])


@pytest.mark.parametrize("bad", [
    {"max_budget_inr": 0}, {"max_budget_inr": True}, {"max_budget_inr": 1.1},
    {"max_budget_inr": "500"}, {"max_budget_inr": None}, {"source": "private"},
    {"purpose": ""}, {"categories": []}, {"categories": [["x"]]}, {"categories": ["Farm"]},
    {"location_id": "village:unknown"}, {"min_area": -1}, {"area_unit": "hectare"},
    {"categories": ["Villas", "Residential Plots"], "bhk": 1},
    {"categories": ["Agricultural Land", "Residential Plots"], "irrigation": "irrigated"},
    {"preferred_amenities": [["lift"]]}, {"required_amenities": ["none"]},
    {"suggest_other_locations": 1}, {"suggest_other_locations": True},
    {"purpose": "agriculture", "categories": ["Apartments"]},
    {"purpose": "home", "categories": ["Commercial Properties"]},
    {"required_road_access": ["road"]}, {"allow_over_budget": True},
])
def test_malformed_criteria_fail_closed(client, bad):
    response = post(client, original={**BASE, **bad})
    assert response.status_code == 400 and response.json["error"]


def test_csrf_and_envelope_validation(client):
    assert client.post("/api/decisions", json={"original": BASE}).status_code == 403
    for payload in ({}, {"original": []}, {"original": BASE, "scenario": {"source": "seller"}},
                    {"original": BASE, "offset": -1}, {"original": BASE, "scenario": {**BASE, "source": "seller"}}):
        assert post(client, **payload).status_code == 400


def test_seller_privacy_and_missing_preferences(client):
    with client.application.app_context():
        db = database()
        with db:
            owner = db.execute("INSERT INTO market_accounts(email,password_hash) VALUES (?,?) RETURNING id",
                               ("fixture@example.invalid", "disabled")).fetchone()["id"]
            for state in ("draft", "rejected", "pending", "withdrawn", "sold", "published"):
                fields = dict(phone="private-contact", publish_phone=False, title="Fixture apartment",
                              area="100", area_unit="sq yd", amenities="", road_access="", bhk="2")
                db.execute("""INSERT INTO market_listings(id, owner, status, category, location_id, price, area_sqft, form)
                    VALUES (?,?,?,?,?,?,?,?)""", ("EW-" + state, owner, state, "Apartments", "village:590604",
                                                 5_000_000, 900, json.dumps(fields)))
    criteria = {**BASE, "source": "seller", "preferred_amenities": ["lift"], "min_area": 100, "area_unit": "sq yd",
                "preferred_road_access": ["gravel"], "bhk": 2}
    result = ask(client, criteria)
    assert "private-contact" not in str(result) and "fixture@example.invalid" not in str(result)
    item, = result["matches"]
    assert item["property_id"] == "EW-published" and item["data_type"] == "seller_listed"
    assert set(item["unknown"]) == {"lift", "gravel"}
    assert not item["matched"] and not item["unmatched"]
    for changes in ({"min_area": 100.01}, {"required_amenities": ["lift"]}, {"max_budget_inr": 4_999_999}):
        assert not ask(client, {**criteria, **changes})["matches"]
