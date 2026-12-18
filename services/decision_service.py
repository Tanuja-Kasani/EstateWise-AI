"""Read-only decision support. Alternatives never contribute to exact counts."""

from decimal import Decimal, ROUND_HALF_UP
import json

import pandas as pd
from flask import url_for

from .prediction_service import BUILT, CATEGORIES, ROADS, SQFT, area_to_sqft
from .recommendation_service import mandatory_rows

PAGE_SIZE = 6
AMENITIES = {"lift", "security", "garden", "pool", "covered_parking", "parking", "power_backup"}
FIELDS = {
    "source", "purpose", "categories", "max_budget_inr", "location_id", "suggest_other_locations",
    "min_area", "area_unit", "bhk", "min_bathrooms", "max_building_age_years", "property_subtype",
    "irrigation", "water_source", "required_amenities", "preferred_amenities",
    "required_road_access", "preferred_road_access",
}
ATTRIBUTES = (
    "property_id", "property_category", "area_sqft", "area_basis", "bhk", "bathrooms",
    "building_age_years", "property_subtype", "amenities", "road_access", "irrigation", "water_source",
)


def _validate(spec, locations):
    if not isinstance(spec, dict) or spec.keys() - FIELDS or None in spec.values():
        raise ValueError("Check your decision requirements.")
    if spec.get("purpose") not in ("home", "agriculture", "business", "investment"):
        raise ValueError("Choose your purpose.")
    categories = spec.get("categories")
    if (not isinstance(categories, list) or not 1 <= len(categories) <= len(CATEGORIES)
            or any(c not in CATEGORIES for c in categories) or len(categories) != len(set(categories))):
        raise ValueError("Choose one or more distinct property types.")
    allowed_purposes = {
        "home": {"Independent Houses", "Apartments", "Villas", "Residential Plots"},
        "agriculture": {"Agricultural Land"},
        "business": {"Commercial Properties"},
        "investment": set(CATEGORIES),
    }
    if not set(categories) <= allowed_purposes[spec["purpose"]]:
        raise ValueError("Choose a property type that matches your selected purpose.")
    budget = spec.get("max_budget_inr")
    if type(budget) is not int or not 1 <= budget <= 1_000_000_000_000:
        raise ValueError("Enter your maximum budget in whole rupees.")
    if "location_id" in spec:
        locations.get(spec["location_id"])
    if type(spec.get("suggest_other_locations", False)) is not bool:
        raise ValueError("Check whether to allow other locations.")
    if spec.get("suggest_other_locations") and "location_id" not in spec:
        raise ValueError("Choose a preferred location before requesting other areas.")
    unit = spec.get("area_unit", "sq ft")
    if not isinstance(unit, str) or unit not in SQFT:
        raise ValueError("Choose a supported area unit.")
    if "min_area" in spec:
        if type(spec["min_area"]) not in (int, float):
            raise ValueError("Enter a positive minimum area.")
        area_to_sqft(spec["min_area"], unit)
    for key, minimum in (("bhk", 1), ("min_bathrooms", 0), ("max_building_age_years", 0)):
        if key in spec and (type(spec[key]) is not int or not minimum <= spec[key] <= 999):
            raise ValueError("Check the bedrooms, bathrooms or building age.")
    for prefix in ("required", "preferred"):
        amenities = spec.get(prefix + "_amenities", [])
        roads = spec.get(prefix + "_road_access", [])
        if (not isinstance(amenities, list) or len(amenities) > len(AMENITIES)
                or any(not isinstance(a, str) or a not in AMENITIES for a in amenities)
                or (amenities and not set(categories) <= BUILT)):
            raise ValueError("Check amenities for the selected property types.")
        if not isinstance(roads, list) or len(roads) > 1 or any(not isinstance(r, str) or r not in ROADS for r in roads):
            raise ValueError("Choose one road type.")


def _token(value):
    return "_".join((value or "").lower().split())


def _seller_snapshot(db, specs):
    """Query both scenarios in one read. Exclude contact data, accounts and unpublished rows."""
    categories = sorted({c for spec in specs for c in spec["categories"]})
    maximum = max(spec["max_budget_inr"] for spec in specs)
    rows = db.execute("""
        SELECT id AS property_id, category AS property_category, location_id AS location_code,
               price AS price_inr, area_sqft, NULL AS area_basis,
               json_extract(form,'$.area') AS area, json_extract(form,'$.area_unit') AS area_unit,
               json_extract(form,'$.subtype') AS property_subtype, json_extract(form,'$.bhk') AS bhk,
               json_extract(form,'$.bathrooms') AS bathrooms, json_extract(form,'$.building_age') AS building_age_years,
               json_extract(form,'$.road_access') AS road_access, json_extract(form,'$.amenities') AS amenities,
               json_extract(form,'$.irrigation') AS irrigation, json_extract(form,'$.water_source') AS water_source,
               (SELECT id FROM market_images WHERE listing_id=market_listings.id ORDER BY rowid LIMIT 1) AS photo
        FROM market_listings WHERE status='published' AND price<=?
        AND category IN (SELECT value FROM json_each(?))
    """, (maximum, json.dumps(categories)))
    records = []
    for row in rows:
        item = dict(row)
        for key in ("bhk", "bathrooms", "building_age_years"):
            item[key] = int(item[key]) if item[key] else float("nan")
        for key in ("property_subtype", "water_source"):
            item[key] = _token(item[key])
        # Match complete seller-entered tokens only. Avoid interpreting free prose as a feature.
        amenities = (item["amenities"] or "").replace(",", ";").split(";")
        item["amenities"] = ";".join(_token(a) for a in amenities if _token(a) in AMENITIES)
        records.append(item)
    return pd.DataFrame.from_records(records, columns=[field[0] for field in rows.description])


def _preferences(row, requested):
    matched, unmatched, unknown = [], [], []
    for feature in requested:
        value = row.road_access if feature in ROADS else row.amenities
        if pd.isna(value) or not value:
            unknown.append(feature)
        elif feature in value.split(";"):
            matched.append(feature)
        else:
            unmatched.append(feature)
    return {"matched": matched, "unmatched": unmatched, "unknown": unknown}


def _names(ids, locations):
    return [" › ".join(n["name"] for n in locations.path(key)) for key in sorted(ids)[:PAGE_SIZE]]


def _evaluate(spec, catalogue, sellers, locations):
    budget = spec["max_budget_inr"]
    area = area_to_sqft(spec["min_area"], spec.get("area_unit", "sq ft")) if "min_area" in spec else 0
    preferred = set(spec.get("preferred_amenities", [])) | set(spec.get("preferred_road_access", []))
    preferred.difference_update(spec.get("required_amenities", []), spec.get("required_road_access", []))
    requested = sorted(preferred)
    path = locations.path(spec["location_id"]) if "location_id" in spec else []
    scope = locations.descendant_ids(path[-1]["location_id"]) if path else None
    rows = []
    for category in spec["categories"]:
        if catalogue is not None:
            eligible = catalogue.candidates(category, spec, budget)
        else:
            frame = sellers.loc[sellers["property_category"].eq(category)]
            eligible = mandatory_rows(frame, category, spec, budget)
        for row in eligible.loc[eligible["area_sqft"].ge(area)].itertuples(index=False):
            rows.append((row, _preferences(row, requested)))
    # All asks meet mandatory criteria. Prefer more confirmed preferences, then lower prices.
    rows.sort(key=lambda pair: (-len(pair[1]["matched"]), pair[0].price_inr, pair[0].property_id))
    exact = [pair for pair in rows if scope is None or pair[0].location_code in scope]
    alternatives = []
    if not exact and path and spec.get("suggest_other_locations"):
        explanations = {"mandal": "Within budget, another village in this mandal.",
                        "district": "Within budget, another mandal in this district.",
                        "state": "Within budget, another district in this state."}
        excluded = scope
        for node in reversed(path[:-1]):
            group = locations.descendant_ids(node["location_id"])
            for row, fit in rows:
                if row.location_code in group and row.location_code not in excluded:
                    explanation = ("Within budget, listed at mandal level." if row.location_code == node["location_id"]
                                   else explanations[node["kind"]])
                    alternatives.append((row, {**fit, "location_explanation": explanation}))
                    if len(alternatives) == 4:
                        break
            if len(alternatives) == 4:
                break
            excluded = group
    prices = [int(row.price_inr) for row, _ in exact]
    places = {row.location_code for row, _ in exact}
    summary = {
        "count": len(exact), "min_price": min(prices, default=None), "max_price": max(prices, default=None),
        "location_count": len(places), "locations": _names(places, locations),
        "preference_matches": sum(len(fit["matched"]) == len(requested) for _, fit in exact) if requested else None,
    }
    return summary, exact, alternatives, places


def _item(row, fit, spec, locations):
    price = int(row.price_inr)
    maximum = spec["max_budget_inr"]
    item = {key: (value if pd.notna(value) else None) for key in ATTRIBUTES if (value := getattr(row, key)) is not None}
    if spec["source"] == "seller":
        item.update(data_type="seller_listed", price_type="seller_asking_price", area=row.area,
                    area_unit=row.area_unit, photo_url=url_for("market.photo", image_id=row.photo) if row.photo else None)
    else:
        item.update(data_type="synthetic_demo", price_type="simulated_asking_price")
    used = (Decimal(price * 100) / maximum).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {**item, **fit, "asking_price_inr": price, "remaining_inr": maximum - price,
            "budget_used_pct": float(used), "location": locations.path(row.location_code)}


def decide(payload, catalogue, db):
    """Compute complete ID-set differences before paging. Return only public fields."""
    from api import service

    if payload.keys() - {"original", "scenario", "offset"}:
        raise ValueError("Unexpected decision input.")
    offset = payload.get("offset", 0)
    if type(offset) is not int or not 0 <= offset <= 10000:
        raise ValueError("Check the result page.")
    specs = [payload["original"]]
    if "scenario" in payload:
        specs.append(payload["scenario"])
    locations = catalogue.locations if catalogue is not None else service("locations")
    for spec in specs:
        _validate(spec, locations)
        if spec.get("source") != ("demo" if catalogue is not None else "seller"):
            raise ValueError("Compare requirements in the same catalogue.")
    sellers = _seller_snapshot(db, specs) if catalogue is None else None
    summary, exact, alternatives, places = _evaluate(specs[0], catalogue, sellers, locations)
    result = {"original": summary}
    if len(specs) == 2:
        original_ids = {row.property_id for row, _ in exact}
        original_places = places
        result["scenario"], exact, alternatives, places = _evaluate(specs[1], catalogue, sellers, locations)
        scenario_ids = {row.property_id for row, _ in exact}
        added, removed = scenario_ids - original_ids, original_ids - scenario_ids
        result["difference"] = {
            "added": len(added), "removed": len(removed),
            "added_ids": sorted(added)[:PAGE_SIZE], "removed_ids": sorted(removed)[:PAGE_SIZE],
            "locations_added": len(places - original_places), "locations_removed": len(original_places - places),
            "new_locations": _names(places - original_places, locations),
            "lost_locations": _names(original_places - places, locations),
        }
    end = offset + PAGE_SIZE
    result["matches"] = [_item(row, fit, specs[-1], locations) for row, fit in exact[offset:end]]
    result["alternatives"] = [_item(row, fit, specs[-1], locations) for row, fit in alternatives] if not offset else []
    result["next_offset"] = end if end < len(exact) else None
    return result
