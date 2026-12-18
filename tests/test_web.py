import re

import pytest

from app import app, create_app


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    return create_app({"TESTING": True, "DATABASE": tmp_path_factory.mktemp("estate") / "saved.sqlite3"})


def test_home_and_status(web):
    client = web.test_client()
    page = client.get("/")
    assert page.status_code == 200
    for path in ("/", "/find", "/estimate", "/compare", "/history", "/forecast", "/saved", "/about", "/data"):
        assert f'href="{path}"'.encode() in page.data
        assert client.get(path).status_code == 200
    assert client.get("/api/status").json["status"] == "success"
    assert not app.debug


@pytest.mark.parametrize("state", ["state:28", "state:36"])
def test_location_cascade(web, state):
    client = web.test_client()
    assert {node["location_id"] for node in client.get("/api/locations").json["locations"]} == {"state:28", "state:36"}
    parent = state
    for kind in ("district", "mandal", "village"):
        child = client.get("/api/locations", query_string={"parent_id": parent}).json["locations"][0]
        assert child["kind"] == kind and child["parent_id"] == parent
        parent = child["location_id"]
    assert client.get("/api/locations", query_string={"parent_id": parent}).json["locations"] == []
    assert client.get("/api/locations/search", query_string={"q": child["name"]}).json["locations"]
    assert client.get("/api/locations?parent_id=invalid").status_code == 400


@pytest.mark.parametrize(("category", "basis"), [
    ("Apartments", "carpet"), ("Independent Houses", "built_up"), ("Villas", "built_up"),
    ("Residential Plots", "plot"), ("Agricultural Land", "plot"), ("Commercial Properties", "usable"),
])
def test_prediction(web, category, basis):
    client = web.test_client()
    data = {"property_category": category, "area_basis": basis, "location_id": "village:579124",
            "area": 900, "area_unit": "sq ft"}
    first = client.post("/api/predict", json=data)
    assert first.status_code == 200 and first.json["estimated_price_inr"] > 0
    assert first.json["data_type"] == "synthetic_demo"
    converted = client.post("/api/predict", json={**data, "area": 100, "area_unit": "sq yd"})
    assert first.json == converted.json
    assert client.post("/api/predict", json={**data, "area": -1}).status_code == 400
    assert client.post("/api/predict", json={**data, "area_unit": "hectare"}).status_code == 400


def test_recommendation_pages_and_budget(web):
    client = web.test_client()
    criteria = {"property_category": "Apartments", "max_budget_inr": 9_000_000, "sort": "price_asc"}
    fixed = client.post("/api/recommendations/fixed", json={**criteria, "location_id": "state:28"}).json
    flex = client.post("/api/recommendations/flexible", json=criteria).json
    second = client.post("/api/recommendations/flexible", json={**criteria, "offset": 8}).json
    assert fixed["total_exact_matches"] == 745 and flex["total_exact_matches"] == 1612
    assert fixed["matches"][0]["location"][0]["location_id"] == "state:28"
    assert len(flex["matches"]) == flex["next_offset"] == 8
    assert not ({r["property_id"] for r in flex["matches"]} & {r["property_id"] for r in second["matches"]})
    for row in fixed["matches"] + flex["matches"] + second["matches"]:
        assert row["asking_price_inr"] <= 9_000_000 and row["estimate"]["estimated_price_inr"] > 0
    assert flex["matches"][-1]["asking_price_inr"] <= second["matches"][0]["asking_price_inr"]


def test_empty_and_explicit_relaxation(web):
    client = web.test_client()
    criteria = {"property_category": "Apartments", "min_budget_inr": 100_000_000, "max_budget_inr": 100_000_000}
    url = "/api/recommendations/flexible"
    exact = client.post(url, json=criteria).json
    assert exact["matches"] == exact["relaxed_matches"] == []
    relaxed = client.post(url, json={**criteria, "allow_alternatives": True}).json
    assert relaxed["relaxed_matches"]
    assert all(row["asking_price_inr"] <= criteria["max_budget_inr"]
               and row["relaxed_requirements"] == ["min_budget_inr"] for row in relaxed["relaxed_matches"])


def test_comparison(web):
    response = web.test_client().post("/api/compare", json={
        "property_ids": ["SYN-PROP-04668", "SYN-PROP-08111"], "max_budget_inr": 1_480_000
    })
    assert response.status_code == 200
    data = response.json
    assert data["properties"][0]["within_asking_price_budget"]
    assert not data["properties"][1]["within_asking_price_budget"]
    assert data["unit_price_comparisons"][0]["comparable"]


def test_saved_session_and_csrf(web):
    first, second = web.test_client(), web.test_client()
    token = re.search(rb'name="csrf-token" content="([^"]+)"', first.get("/").data)[1].decode()
    headers = {"X-CSRF-Token": token}
    url = "/api/saved"
    data = {"property_id": "SYN-PROP-04668"}
    assert first.post(url, json=data).status_code == 403
    assert second.post(url, json=data, headers=headers).status_code == 403
    assert first.post(url, json=data, headers=headers).status_code == 201
    assert first.post(url, json=data, headers=headers).status_code == 200
    assert len(first.get(url).json["properties"]) == 1
    assert second.get(url).json["properties"] == []
    assert first.delete(url + "/SYN-PROP-04668", headers=headers).status_code == 204
    assert first.get(url).json["properties"] == []


def test_history_and_forecast(web):
    client = web.test_client()
    assert client.get("/api/series").json["series"]
    history = client.get("/api/history").json
    assert len(history["observations"]) == 70 and history["data_type"] == "genuine_bis_index"
    forecasts = client.get("/api/forecasts").json
    assert [len(item["forecast"]) for item in forecasts["horizons"]] == [4, 12, 20]
    assert client.get("/api/history?series_id=missing").status_code == 400


def test_invalid_payloads_are_safe(web):
    client = web.test_client()
    assert client.post("/api/predict", json=[]).status_code == 400
    assert client.post("/api/predict", data="{", content_type="application/json").status_code == 400
    assert client.post("/api/predict", data="X" * 70000, content_type="application/json").status_code == 413
    assert client.get("/api/does-not-exist").json["error"]
    assert client.get("/api/status").headers["X-Content-Type-Options"] == "nosniff"
