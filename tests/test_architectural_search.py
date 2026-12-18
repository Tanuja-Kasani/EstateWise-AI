"""Exercise the compact form's request contract against the real catalogue."""

import pytest

from app import create_app


COMBINATIONS = [
    ("Agricultural Land", "acre", {"irrigation": "irrigated", "water_source": "borewell"}),
    ("Residential Plots", "sq yd", {"land_use": "residential"}),
    ("Apartments", "sq ft", {"bhk": 2, "min_bathrooms": 2, "max_building_age_years": 8}),
    ("Independent Houses", "sq ft", {"bhk": 3, "min_bathrooms": 2, "min_building_age_years": 5}),
    ("Villas", "sq ft", {"min_bathrooms": 3, "max_building_age_years": 10}),
    ("Commercial Properties", "sq ft", {"property_subtype": "warehouse", "max_building_age_years": 12}),
]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    database = tmp_path_factory.mktemp("architectural-search") / "test.sqlite3"
    return create_app({"TESTING": True, "DATABASE": str(database)}).test_client()


@pytest.mark.parametrize(("category", "unit", "filters"), COMBINATIONS)
@pytest.mark.parametrize("mode", ["fixed", "flexible"])
def test_combined_search_filters(client, category, unit, filters, mode):
    scope = {"location_id" if mode == "fixed" else "state_id": "state:28"}
    budget = 100_000_000
    response = client.post(f"/api/recommendations/{mode}", json={
        "property_category": category, "area_unit": unit, "min_area": 0.25,
        "max_budget_inr": budget, "required_road_access": ["paved"], **scope, **filters,
    })
    assert response.status_code == 200, response.json
    assert response.json["matches"], (category, mode, response.json)
    for item in response.json["matches"]:
        assert item["property_category"] == category
        assert item["asking_price_inr"] <= budget
        assert item["location"][0]["location_id"] == "state:28"
        assert item["road_access"] == "paved"
        for key, value in filters.items():
            if key.startswith("min_"):
                assert item[key.removeprefix("min_")] >= value
            elif key.startswith("max_"):
                assert item[key.removeprefix("max_")] <= value
            else:
                assert item[key] == value


@pytest.mark.parametrize(("category", "filters", "message"), [
    ("Agricultural Land", {"min_bathrooms": 1}, "Bathrooms apply"),
    ("Residential Plots", {"max_building_age_years": 10}, "Building age applies"),
    ("Apartments", {"min_building_age_years": 11, "max_building_age_years": 3}, "Minimum building age"),
    ("Commercial Properties", {"property_subtype": ["warehouse"]}, "Unsupported commercial subtype"),
    ("Villas", {"required_amenities": ["none", "covered_parking"]}, "Use 'none' only"),
])
def test_incompatible_filter_values_return_readable_error(client, category, filters, message):
    response = client.post("/api/recommendations/flexible", json={
        "property_category": category, "max_budget_inr": 100_000_000, **filters,
    })
    assert response.status_code == 400
    assert message in response.json["error"]


def test_no_exact_match_preserves_constraints_in_same_mandal(client):
    catalogue = client.application.extensions["estate_services"].recommendations()
    row = catalogue.property("SYN-PROP-04668")
    hierarchy = catalogue.locations.path(row["location_code"])
    other_village = next(node for node in catalogue.locations.children(hierarchy[-2]["location_id"])
                         if node["location_id"] != row["location_code"])
    budget = row["price_inr"]
    response = client.post("/api/recommendations/fixed", json={
        "property_category": row["property_category"], "location_id": other_village["location_id"],
        "min_budget_inr": budget, "max_budget_inr": budget,
        "required_road_access": [row["road_access"]], "min_bathrooms": int(row["bathrooms"]),
        "max_building_age_years": int(row["building_age_years"]), "suggest_other_locations": True,
    })
    assert response.status_code == 200, response.json
    assert response.json["matches"] == []
    alternative = response.json["location_alternatives"][0]
    assert alternative["property_id"] == row["property_id"]
    assert alternative["location"][-2] == hierarchy[-2]
    assert alternative["location_explanation"] == "Within budget, another village in this mandal."
    assert alternative["asking_price_inr"] == budget
    assert alternative["relaxed_requirements"] == []
