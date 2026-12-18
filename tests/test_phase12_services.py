import json
from collections import Counter
from math import sqrt

import joblib
import pandas as pd
import pytest
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from services.comparison_service import ComparisonService
from services.forecasting_service import ForecastingService
from services.historical_service import HistoricalService
from services.location_service import ROOT, LocationService
from services.prediction_service import CATEGORIES, FEATURES, PredictionService, area_to_sqft, build_features
from services.recommendation_service import RecommendationService


@pytest.fixture(scope="module")
def locations():
    return LocationService()


@pytest.fixture(scope="module")
def predictions(locations):
    return PredictionService(locations)


@pytest.fixture(scope="module")
def recommendations(locations):
    return RecommendationService(locations)


@pytest.fixture(scope="module")
def cleaned():
    return pd.read_csv(ROOT / "data/processed/cleaned_property_prices.csv")


@pytest.fixture(scope="module")
def engineered():
    return pd.read_csv(ROOT / "data/processed/engineered_property_prices.csv")


def raw_request(row):
    keys = (
        "property_category", "property_subtype", "area", "area_unit", "area_basis",
        "plot_area", "plot_area_unit", "bhk", "bathrooms", "building_age_years", "amenities",
        "road_access", "road_width_m", "land_use", "irrigation", "water_source",
    )
    return {"location_id": row.location_code, **{key: row[key] for key in keys if pd.notna(row[key])}}


def test_location_hierarchy(locations):
    states = {node["name"]: node["location_id"] for node in locations.children()}
    assert set(states) == {"Andhra Pradesh", "Telangana"}
    paths = []
    for state_id in states.values():
        ids = locations.descendant_ids(state_id)
        for node_id in ids:
            node = locations.get(node_id)
            if node["kind"] == "village":
                paths.append(node)
                assert [part["kind"] for part in locations.path(node_id)] == ["state", "district", "mandal", "village"]
    assert len(paths) == 29239
    repeated = next(name for name, count in Counter(row["name"] for row in paths).items() if count > 1)
    results = [row for row in locations.search(repeated, limit=100) if row["name"] == repeated]
    assert len({row["location_id"] for row in results}) > 1
    found = results[0]
    assert found["location_id"] in {row["location_id"] for row in locations.search(repeated, found["parent_id"])}
    with pytest.raises(ValueError, match="Unknown location"):
        locations.children("not-a-location")


@pytest.mark.parametrize(("value", "unit", "expected"), [
    (1, "sq ft", 1), (10, "sq yd", 90), (1, "acre", 43560), (100, "cent", 43560),
])
def test_area_units(value, unit, expected):
    assert area_to_sqft(value, unit) == pytest.approx(expected)


@pytest.mark.parametrize(("value", "unit"), [(0, "acre"), (-1, "cent"), (float("nan"), "sq ft"),
                                                (True, "sq ft"), (123, "bhk"), (None, "acre")])
def test_invalid_area(value, unit):
    with pytest.raises(ValueError):
        area_to_sqft(value, unit)


def test_feature_parity_for_entire_cleaned_file(cleaned, engineered, predictions):
    pd.testing.assert_frame_equal(build_features(cleaned), engineered[FEATURES], check_dtype=False)
    assert list(predictions.features) == FEATURES
    original = json.loads((ROOT / "data/processed/model_features.json").read_text())
    assert set(original) - set(predictions.features) == {"village_or_locality"}
    assert predictions.metadata["RMSE"] == pytest.approx(sqrt(predictions.metadata["MSE"]))


@pytest.mark.parametrize("category", CATEGORIES)
@pytest.mark.parametrize("state", ["Andhra Pradesh", "Telangana"])
def test_raw_prediction_matches_engineered_input(cleaned, engineered, predictions, category, state):
    row = cleaned.loc[cleaned.property_category.eq(category) & cleaned.state.eq(state)].iloc[0]
    request = raw_request(row)
    expected_frame = engineered.loc[[row.name], FEATURES].reset_index(drop=True)
    pd.testing.assert_frame_equal(predictions.prepare(request), expected_frame, check_dtype=False)
    result = predictions.predict(request)
    expected = predictions.predict_features(expected_frame)[0]
    assert result["estimated_price_inr"] == pytest.approx(expected["estimated_price_inr"], abs=0.01)
    assert result["data_type"] == "synthetic_demo" and not result["unseen_fields"]
    assert result["price_type"] == "simulated_model_estimate"


def test_saved_model_repeatable(cleaned, predictions):
    frame = build_features(cleaned.iloc[:6])
    direct = joblib.load(ROOT / "models/property_price_model.joblib").predict(frame)
    first = predictions.predict_features(frame)
    second = predictions.predict_features(frame)
    assert [row["estimated_price_inr"] for row in first] == pytest.approx(direct, abs=0.00501)
    assert first == second


def test_saved_synthetic_evaluation_reproduces_metadata(engineered, predictions):
    train, test = train_test_split(
        engineered, test_size=0.2, random_state=42, stratify=engineered["property_category"],
    )
    assert (len(train), len(test)) == (predictions.metadata["training_records"],
                                        predictions.metadata["testing_records"])
    model = joblib.load(ROOT / "models/property_price_model.joblib")
    actual = test["price_inr"]
    estimated = model.predict(test[list(predictions.features)])
    squared_error = mean_squared_error(actual, estimated)
    for name, value in (
        ("MAE", mean_absolute_error(actual, estimated)), ("MSE", squared_error),
        ("RMSE", sqrt(squared_error)), ("R2", r2_score(actual, estimated)),
    ):
        assert value == pytest.approx(predictions.metadata[name], rel=1e-10)


def test_missing_and_unseen_prediction(cleaned, predictions):
    row = cleaned.loc[cleaned.property_category.eq("Independent Houses")].iloc[0]
    request = raw_request(row)
    for name in ("bhk", "building_age_years", "plot_area", "plot_area_unit"):
        request.pop(name)
    request["amenities"] = ["display_only_amenity"]
    frame = predictions.prepare(request)
    assert all(frame.at[0, name] == 1 for name in ("bhk_missing", "building_age_missing", "plot_area_missing"))
    assert frame.at[0, "irrigation_missing"] == frame.at[0, "irrigation_available"] == 0
    assert predictions.predict(request)["unseen_fields"] == ["amenities"]
    for changes in ({"area": None}, {"bhk": 1.5}, {"irrigation": "irrigated"},
                    {"location_id": "state:28"}, {"area_basis": "plot"}, {"plot_area": 10}):
        with pytest.raises(ValueError):
            predictions.predict({**request, **changes})


def test_exact_budget_and_location(recommendations, engineered):
    row = engineered.iloc[0]
    result = recommendations.recommend({
        "mode": "fixed", "location_id": row.location_code, "property_category": row.property_category,
        "min_budget_inr": row.price_inr, "max_budget_inr": row.price_inr,
        "min_area": row.area_sqft / 9, "max_area": row.area_sqft / 9, "area_unit": "sq yd",
    })
    assert any(item["property_id"] == row.property_id for item in result["matches"])
    assert all(item["asking_price_inr"] == row.price_inr for item in result["matches"])


def test_flexible_search(recommendations, engineered):
    filters = {
        "mode": "flexible", "property_category": "Apartments", "min_budget_inr": 1_000_000,
        "max_budget_inr": 9_000_000, "bhk": 2, "required_amenities": ["lift"],
        "preferred_amenities": ["security"], "required_road_access": ["paved"],
        "preferred_road_access": ["paved"], "limit": 100,
    }
    result = recommendations.recommend(filters)
    expected = engineered.loc[
        engineered.property_category.eq("Apartments") & engineered.price_inr.between(1_000_000, 9_000_000)
        & engineered.bhk.eq(2) & engineered.road_access.eq("paved")
        & engineered.amenities.fillna("").str.split(";").map(lambda items: "lift" in items)
    ]
    assert set(expected.state) == {"Andhra Pradesh", "Telangana"}
    assert result["total_exact_matches"] == len(expected) and result["locations"]
    assert {item["property_id"] for item in result["matches"]} <= set(expected.property_id)
    assert all(0 <= item["score"] <= 100 for item in result["matches"])
    json.dumps(result, allow_nan=False)


def test_empty_and_relaxed_budget(recommendations, engineered):
    filters = {"mode": "flexible", "property_category": "Villas", "max_budget_inr": 1}
    result = recommendations.recommend(filters)
    assert not result["matches"] and not result["locations"] and not result["relaxed_matches"]
    ceiling = int(engineered.loc[engineered.property_category.eq("Villas"), "price_inr"].max()) + 100
    result = recommendations.recommend({**filters, "min_budget_inr": ceiling, "max_budget_inr": ceiling,
                                        "allow_alternatives": True})
    assert not result["matches"] and result["relaxed_matches"]
    assert all(row["asking_price_inr"] <= ceiling and row["relaxed_requirements"] == ["min_budget_inr"]
               for row in result["relaxed_matches"])
    for changes in ({"max_budget_inr": None}, {"mode": "fixed"}, {"bhk": -1},
                    {"min_area": 100, "max_area": 10}, {"allow_alternatives": "true"}):
        with pytest.raises(ValueError):
            recommendations.recommend({**filters, **changes})


def test_fixed_location_alternative(recommendations, locations, engineered):
    for row in engineered.itertuples(index=False):
        parent = locations.get(row.location_code)["parent_id"]
        candidates = engineered.loc[engineered.property_category.eq(row.property_category)
                                    & engineered.location_code.isin(locations.descendant_ids(parent))]
        if set(candidates.location_code) == {row.location_code}:
            continue
        empty_siblings = {node["location_id"] for node in locations.children(parent)} - set(candidates.location_code)
        if empty_siblings:
            break
    else:
        pytest.fail("Expected a mandal with catalogue matches and uncovered villages")
    result = recommendations.recommend({
        "mode": "fixed", "location_id": min(empty_siblings), "property_category": row.property_category,
        "max_budget_inr": int(candidates.price_inr.max()), "allow_alternatives": True,
    })
    assert not result["matches"] and result["relaxed_matches"]
    assert all(item["relaxed_requirements"] == ["location_id"] and item["location_id"] in set(candidates.location_code)
               for item in result["relaxed_matches"])


def test_comparison_compatibility_and_missing_columns(recommendations, predictions, engineered):
    service = ComparisonService(recommendations, predictions)
    apartments = engineered.loc[engineered.property_category.eq("Apartments"), "property_id"].head(2).tolist()
    farm = engineered.loc[engineered.property_category.eq("Agricultural Land"), "property_id"].iloc[0]
    result = service.compare(apartments, max_budget_inr=9_000_000)
    assert result["unit_price_comparisons"][0]["comparable"]
    assert result["unit_price_comparisons"][0]["simulated_estimate_inr_per_sqft"][0] > 0
    assert result["properties"][0]["estimate"]["price_type"] == "simulated_model_estimate"
    mixed = service.compare([apartments[0], farm])
    assert not mixed["unit_price_comparisons"][0]["comparable"]
    assert mixed["unit_price_comparisons"][0]["simulated_asking_inr_per_sqft"] is None
    json.dumps(mixed, allow_nan=False)
    with pytest.raises(ValueError):
        service.compare([farm, farm])


def test_bis_series_extraction():
    service = HistoricalService()
    assert len(service.series_options()) == 6
    history = service.history()
    rows = history["observations"]
    assert history["data_type"] == "genuine_bis_index"
    assert history["observation_count"] == 70 and history["missing_quarters"] == 0
    assert history["unit"] == "Index, 2010 = 100"
    assert rows[0]["quarter"] == "2009-Q1" and rows[-1]["quarter"] == "2026-Q2"
    assert rows[4]["annual_growth_pct"] == pytest.approx((rows[4]["index"] / rows[0]["index"] - 1) * 100)
    composite = service.history("india_18_cities")
    assert composite["observation_count"] == 17 and "Hyderabad" in composite["coverage"]
    assert service.history("delhi")["missing_quarters"] > 0
    with pytest.raises(ValueError):
        service.history("hyderabad")


def test_forecasting_time_order_and_horizon_metrics():
    result = ForecastingService().forecast()
    for row, horizon in zip(result["horizons"], (4, 12, 20)):
        assert row["available"] and len(row["forecast"]) == horizon
        assert row["development_last_quarter"] == row["first_test_training_end"]
        assert row["first_test_training_end"] < row["test_first_quarter"] <= row["first_test_scored_quarter"]
        assert row["test_backtest"]["naive"]["origins"] > 0
        assert row["method"] == min(row["development_backtest"],
                                    key=lambda name: row["development_backtest"][name]["mae_index_points"])
        assert row["forecast"][0]["quarter"] == "2026-Q3"
    one, three, five = result["horizons"]
    assert one["forecast"][-1]["lower"] < one["forecast"][-1]["index"] < one["forecast"][-1]["upper"]
    assert three["forecast"][-1]["lower"] is five["forecast"][-1]["lower"] is None
    json.dumps(result, allow_nan=False)


def test_forecasting_insufficient_and_synthetic_rejection():
    service = ForecastingService()
    assert all(not row["available"] for row in service.forecast("india_18_cities")["horizons"])
    assert all(not row["available"] for row in service.forecast("delhi")["horizons"])

    class Synthetic:
        def history(self, series_id):
            return {"data_type": "synthetic_demo", "frequency": "quarterly"}

    with pytest.raises(ValueError, match="genuine"):
        ForecastingService(Synthetic()).forecast()
