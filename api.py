"""Thin JSON routes around the Phase 12 services."""

import secrets
from functools import lru_cache

import pandas as pd
from flask import Blueprint, abort, current_app, jsonify, request, session

import storage
from services.comparison_service import ComparisonService
from services.forecasting_service import ForecastingService
from services.historical_service import HistoricalService
from services.location_service import LocationService
from services.prediction_service import PredictionService
from services.recommendation_service import RecommendationService

api = Blueprint("api", __name__, url_prefix="/api")


class Services:
    @lru_cache(maxsize=1)
    def locations(self):
        return LocationService()

    @lru_cache(maxsize=1)
    def predictions(self):
        return PredictionService(self.locations())

    @lru_cache(maxsize=1)
    def recommendations(self):
        return RecommendationService(self.locations())

    @lru_cache(maxsize=1)
    def history(self):
        return HistoricalService()


def service(name):
    try:
        return getattr(current_app.extensions["estate_services"], name)()
    except Exception:
        current_app.logger.exception("Failed to initialize %s service", name)
        abort(503, description="A required local service artifact is unavailable.")


def body():
    if not request.is_json:
        abort(415, description="Send an application/json request body.")
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        abort(400, description="Send a valid JSON object.")
    return value


def check_csrf():
    token = session.get("csrf")
    supplied = request.headers.get("X-CSRF-Token", "")
    if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
        abort(403, description="Session verification failed. Refresh the page and try again.")


@api.errorhandler(ValueError)
def invalid_input(error):
    return jsonify(error=str(error)), 400


@api.get("/locations")
def children():
    return jsonify(locations=service("locations").children(request.args.get("parent_id")))


@api.get("/locations/search")
def search():
    query = request.args.get("q", "")
    if len(query) > 100:
        raise ValueError("Search text must be at most 100 characters.")
    limit = int(request.args.get("limit", "20"))
    return jsonify(locations=service("locations").search(query, request.args.get("parent_id"), limit))


@api.post("/predict")
def predict():
    payload = body()
    return jsonify(service("predictions").predict(payload))


@api.post("/decisions")
def decisions():
    """Evaluate one catalogue per request. No scenario or report is persisted."""
    from market_store import database
    from services.decision_service import decide

    check_csrf()
    payload = body()
    original = payload.get("original")
    if not isinstance(original, dict) or original.get("source") not in ("demo", "seller"):
        raise ValueError("Choose a catalogue and enter your original requirements.")
    seller = original["source"] == "seller"
    return jsonify(decide(payload, None if seller else service("recommendations"),
                          database() if seller else None))


DETAIL_FIELDS = (
    "property_category", "property_subtype", "area_sqft", "area_basis", "bhk", "bathrooms",
    "building_age_years", "amenities", "road_access", "road_width_m", "irrigation", "water_source", "land_use",
)


def details(property_ids):
    if not property_ids:
        return []
    catalogue = service("recommendations")
    prediction = service("predictions")
    rows = [catalogue.property(property_id) for property_id in property_ids]
    estimates = prediction.predict_features(pd.DataFrame(rows, columns=prediction.features))
    return [
        {**{field: row[field] for field in DETAIL_FIELDS},
         "property_id": row["property_id"], "location": catalogue.locations.path(row["location_code"]),
         "asking_price_inr": row["price_inr"], "estimate": estimate,
         "data_type": "synthetic_demo", "price_type": "simulated_asking_price"}
        for row, estimate in zip(rows, estimates)
    ]


@api.get("/properties/<property_id>")
def property_detail(property_id):
    if is_seller_id(property_id):
        from market import public_row, public_summary

        row = public_row(property_id)
        if not row:
            abort(404, description="This seller listing is no longer available.")
        return jsonify(public_summary(row))
    try:
        service("recommendations").property(property_id)
    except ValueError:
        abort(404, description="This demonstration property was not found.")
    return jsonify(details([property_id])[0])


@api.post("/recommendations/<mode>")
def discover(mode):
    if mode not in ("fixed", "flexible"):
        abort(404)
    payload = body()
    limit = payload.get("limit", 8)
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError("Page size must be from 1 to 24.")
    result = service("recommendations").recommend({**payload, "limit": limit, "mode": mode})
    for group in ("matches", "relaxed_matches", "location_alternatives"):
        if group not in result:
            continue
        records = result[group]
        result[group] = [{**record, **extra} for record, extra in zip(
            records, details([record["property_id"] for record in records])
        )]
    return jsonify(result)


@api.post("/compare")
def compare():
    payload = body()
    ids = payload.get("property_ids")
    if isinstance(ids, list) and any(is_seller_id(key) for key in ids):
        from services.recommendation_service import budget_bounds

        if not 2 <= len(ids) <= 10 or any(not isinstance(key, str) for key in ids) or len(set(ids)) != len(ids):
            raise ValueError("Choose 2 to 10 distinct property IDs")
        maximum = payload.get("max_budget_inr")
        minimum = payload.get("min_budget_inr", 0)
        if maximum is None and minimum != 0:
            raise ValueError("A maximum budget is required when specifying a minimum")
        bounds = budget_bounds(minimum, maximum) if maximum is not None else None
        properties = catalogue_details(ids)
        if len(properties) != len(ids):
            abort(404, description="A selected property is no longer available.")
        for item in properties:
            item["within_asking_price_budget"] = bounds[0] <= item["asking_price_inr"] <= bounds[1] if bounds else None
        return jsonify(data_type="mixed_catalogue", properties=properties, unit_price_comparisons=[])
    return jsonify(ComparisonService(service("recommendations"), service("predictions")).compare(
        payload.get("property_ids"), payload.get("min_budget_inr", 0), payload.get("max_budget_inr")
    ))


def is_seller_id(key):
    return isinstance(key, str) and key.startswith("EW-")


def catalogue_details(ids):
    from market import public_row, public_summary

    lookup = {item["property_id"]: item for item in details([key for key in ids if not is_seller_id(key)])}
    for key in ids:
        if is_seller_id(key) and (row := public_row(key)):
            lookup[key] = public_summary(row)
    return [lookup[key] for key in ids if key in lookup]


@api.get("/series")
def series():
    return jsonify(series=service("history").series_options())


@api.get("/history")
def history():
    return jsonify(service("history").history(request.args.get("series_id", "india_nominal")))


@api.get("/forecasts")
def forecast():
    return jsonify(ForecastingService(service("history")).forecast(request.args.get("series_id", "india_nominal")))


@api.get("/saved")
def saved():
    owner = session.get("owner")
    rows = storage.saved_properties(owner) if owner else []
    dates = {row["property_id"]: row["created_at"] for row in rows}
    return jsonify(properties=[{**item, "created_at": dates[item["property_id"]]}
                               for item in catalogue_details(list(dates))])


@api.post("/saved")
def save():
    check_csrf()
    property_id = body().get("property_id")
    if is_seller_id(property_id):
        from market import public_row

        if not public_row(property_id):
            abort(404, description="This seller listing is no longer available.")
    else:
        service("recommendations").property(property_id)
    created = storage.save_property(session["owner"], property_id)
    return jsonify(property_id=property_id, created=created), 201 if created else 200


@api.delete("/saved/<property_id>")
def remove(property_id):
    check_csrf()
    if not storage.delete_property(session["owner"], property_id):
        abort(404, description="This property is not in your saved list.")
    return "", 204
