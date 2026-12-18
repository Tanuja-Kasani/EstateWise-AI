"""Integrate the trusted, already fitted synthetic valuation pipeline."""

import json
from collections.abc import Mapping
from math import isfinite
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .location_service import ROOT, LocationService

HOMES = {"Independent Houses", "Apartments", "Villas"}
DETACHED = {"Independent Houses", "Villas"}
BUILT = HOMES | {"Commercial Properties"}
USES = {"Residential Plots": "residential", "Agricultural Land": "agricultural",
        "Commercial Properties": "commercial"}
CATEGORIES = tuple(sorted(HOMES | USES.keys()))
SQFT = {"sq ft": 1, "sq yd": 9, "acre": 43560, "cent": 435.6}
BASES = {
    "Independent Houses": {"built_up"}, "Villas": {"built_up"}, "Apartments": {"carpet"},
    "Residential Plots": {"plot"}, "Agricultural Land": {"plot"},
    "Commercial Properties": {"usable"},
}
ROADS = {"paved", "gravel", "unpaved"}
NUMERIC = ["area_sqft", "plot_area_sqft", "bhk", "bathrooms", "building_age_years", "road_width_m"]
CATEGORICAL = [
    "property_category", "property_subtype", "state", "district", "mandal_or_city",
    "area_basis", "amenities", "road_access", "land_use", "irrigation", "water_source",
]
DERIVED = ["property_age_category", "road_width_category", "log_area_sqft", "log_plot_area_sqft",
           "amenity_count", "built_to_plot_area_ratio"]
INDICATORS = ("bhk", "plot_area", "building_age", "irrigation")
FEATURES = NUMERIC + CATEGORICAL + DERIVED + [
    f"{name}_{flag}" for name in INDICATORS for flag in ("available", "missing")
]


def number(value, field, *, minimum=0, integer=False):
    if isinstance(value, bool):
        raise ValueError(f"{field} must be numeric")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field} must be numeric") from None
    if not isfinite(result) or result < minimum or (integer and not result.is_integer()):
        raise ValueError(f"Invalid {field}")
    return int(result) if integer else result


def area_to_sqft(value, unit):
    if not isinstance(unit, str) or unit not in SQFT:
        raise ValueError("Area unit must be sq ft, sq yd, acre, or cent")
    result = number(value, "area") * SQFT[unit]
    if not isfinite(result) or result <= 0:
        raise ValueError("Area must be positive and finite")
    return result


def category_name(value):
    if not isinstance(value, str) or value not in CATEGORIES:
        raise ValueError("Unsupported property category")
    return value


def amenity_tokens(value):
    if value is None:
        return ()
    items = value.split(";") if isinstance(value, str) else value
    if not isinstance(items, (list, tuple)) or any(not isinstance(item, str) for item in items):
        raise ValueError("Amenities must be text or a list of text values")
    tokens = tuple(dict.fromkeys(item.strip().lower() for item in items if item.strip()))
    if "none" in tokens and len(tokens) > 1:
        raise ValueError("Use 'none' only when no amenities are supplied")
    return () if tokens == ("none",) else tokens


def build_features(frame):
    """Port of notebook 06, using only the saved model's 31 input columns."""
    result = frame[NUMERIC + CATEGORICAL].copy()
    # Match the CSV representation used by the fitted sklearn pipeline.
    result[NUMERIC] = result[NUMERIC].astype(float)
    category = result["property_category"]
    built = category.isin(BUILT)
    detached = category.isin(DETACHED)
    age = result["building_age_years"].where(built)
    result["property_age_category"] = pd.cut(
        age, [-1, 5, 15, np.inf], labels=["0_to_5", "6_to_15", "16_plus"]
    ).astype("string")
    result["road_width_category"] = pd.cut(
        result["road_width_m"], [0, 5, 10, np.inf], right=False,
        labels=["under_5_m", "5_to_under_10_m", "10_m_plus"]
    ).astype("string")

    primary, plot = result["area_sqft"], result["plot_area_sqft"].where(detached)
    valid_primary = np.isfinite(primary) & primary.gt(0)
    valid_plot = np.isfinite(plot) & plot.gt(0)
    result["log_area_sqft"] = np.log(primary.where(valid_primary))
    result["log_plot_area_sqft"] = np.log(plot.where(valid_plot))
    amenities = result["amenities"].astype("string").str.strip().where(built)
    supplied = amenities.where(amenities.ne(""))
    counts = supplied.str.split(";").map(
        lambda items: sum(bool(item.strip()) for item in items) if isinstance(items, list) else np.nan
    )
    result["amenity_count"] = counts.mask(supplied.str.lower().eq("none").fillna(False), 0)
    result["built_to_plot_area_ratio"] = primary.where(valid_primary) / plot.where(valid_plot)

    for name, column, applies in (
        ("bhk", "bhk", category.isin(HOMES)),
        ("plot_area", "plot_area_sqft", detached),
        ("building_age", "building_age_years", built),
        ("irrigation", "irrigation", category.eq("Agricultural Land")),
    ):
        known = result[column].notna()
        if name == "irrigation":
            known &= result[column].astype("string").str.strip().ne("").fillna(False)
        result[f"{name}_available"] = (applies & known).astype("uint8")
        result[f"{name}_missing"] = (applies & ~known).astype("uint8")
    for name in CATEGORICAL + DERIVED[:2]:
        values = result[name].astype(object)
        result[name] = values.where(pd.notna(values), np.nan)
    return result[FEATURES]


def _choice(value, field, choices=None):
    if value is None:
        return np.nan
    if not isinstance(value, str) or not value.strip() or (choices and value not in choices):
        raise ValueError(f"Unsupported {field}")
    return value.strip()


class PredictionService:
    def __init__(self, locations=None, model_path=ROOT / "models/property_price_model.joblib",
                 metadata_path=ROOT / "models/model_metadata.json"):
        self.locations = locations if locations is not None else LocationService()
        self.metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8-sig"))
        self.features = tuple(self.metadata["features"])
        if (list(self.features) != FEATURES or self.metadata["feature_count"] != len(FEATURES)
                or self.metadata["target"] != "price_inr"
                or self.metadata["data_type"] != "synthetic_demo"
                or self.metadata["price_type"] != "simulated_asking_price"
                or self.metadata["real_market_validated"] is not False):
            raise ValueError("Saved model metadata does not match the synthetic feature contract")
        self._pipeline = joblib.load(model_path)
        if list(self._pipeline.feature_names_in_) != list(self.features):
            raise ValueError("Metadata and pipeline feature orders differ")
        preprocessor = self._pipeline.named_steps["preprocessor"]
        encoder = preprocessor.named_transformers_["cat"].named_steps["encoder"]
        categorical_fields = next(cols for name, _, cols in preprocessor.transformers_ if name == "cat")
        self._known = {name: frozenset(values) for name, values in zip(categorical_fields, encoder.categories_)}

    def prepare(self, requirements):
        if not isinstance(requirements, Mapping):
            raise ValueError("Property requirements must be an object")
        category = category_name(requirements.get("property_category"))
        path = self.locations.path(requirements.get("location_id"))
        if len(path) < 3:
            raise ValueError("Select a mandal, city, village or locality for estimation")
        basis = requirements.get("area_basis")
        if not isinstance(basis, str) or basis not in BASES[category]:
            raise ValueError(f"Supported area basis for {category}: {', '.join(sorted(BASES[category]))}")
        area = area_to_sqft(requirements.get("area"), requirements.get("area_unit"))
        plot = requirements.get("plot_area")
        plot_unit = requirements.get("plot_area_unit")
        if (plot is None) != (plot_unit is None) or (plot is not None and category not in DETACHED):
            raise ValueError("Secondary plot area and unit are supported together for houses and villas")
        values = {"area_sqft": area, "plot_area_sqft": area_to_sqft(plot, plot_unit) if plot is not None else np.nan}
        for field, applies, minimum, integer in (
            ("bhk", category in HOMES, 1, True), ("bathrooms", category in HOMES, 0, True),
            ("building_age_years", category in BUILT, 0, True), ("road_width_m", True, 0, False),
        ):
            value = requirements.get(field)
            if value is not None and not applies:
                raise ValueError(f"{field} does not apply to {category}")
            values[field] = np.nan if value is None else number(value, field, minimum=minimum, integer=integer)

        subtype = requirements.get("property_subtype")
        irrigation = requirements.get("irrigation")
        water = requirements.get("water_source")
        land_use = requirements.get("land_use")
        if subtype is not None and category != "Commercial Properties":
            raise ValueError("This model supports subtypes only for commercial properties")
        if (irrigation is not None or water is not None) and category != "Agricultural Land":
            raise ValueError("Irrigation and water source apply to agricultural land")
        if land_use is not None and land_use != USES.get(category):
            raise ValueError("Land use is inconsistent with the property category")
        if irrigation is not None and water is not None and ((irrigation == "rainfed") != (water == "rainfed_only")):
            raise ValueError("Water source and irrigation are inconsistent")
        amenities = requirements.get("amenities")
        tokens = amenity_tokens(amenities)
        if category not in BUILT:
            tokens = ()  # Land amenities are useful for search but outside this model's scope.
        elif tokens:
            # The generator emits amenity combinations in category-specific order.
            order = {
                "Independent Houses": ("covered_parking", "garden"),
                "Apartments": ("lift", "covered_parking", "security"),
                "Villas": ("garden", "covered_parking", "pool"),
                "Commercial Properties": ("parking", "security", "power_backup"),
            }[category]
            tokens = tuple(item for item in order if item in tokens) + tuple(sorted(set(tokens) - set(order)))
        amenity_text = ";".join(tokens) if tokens else np.nan
        if category in BUILT and isinstance(amenities, str) and amenities.strip().lower() == "none":
            amenity_text = "none"
        values.update(
            property_category=category, state=path[0]["name"], district=path[1]["name"],
            mandal_or_city=path[2]["name"], area_basis=basis, amenities=amenity_text,
            property_subtype=_choice(subtype, "property_subtype", {"office", "shop", "warehouse"}),
            road_access=_choice(requirements.get("road_access"), "road_access", ROADS),
            land_use=_choice(land_use, "land_use"),
            irrigation=_choice(irrigation, "irrigation", {"irrigated", "rainfed"}),
            water_source=_choice(water, "water_source", {"borewell", "canal", "farm_pond", "rainfed_only"}),
        )
        return build_features(pd.DataFrame([values]))

    def predict(self, requirements):
        return self.predict_features(self.prepare(requirements))[0]

    def predict_features(self, frame):
        if list(frame.columns) != list(self.features):
            raise ValueError("Unexpected model input columns or order")
        if frame.empty:
            return []
        frame = frame.copy()
        numeric_fields = [name for name in FEATURES if name not in CATEGORICAL + DERIVED[:2]]
        for name in numeric_fields:
            frame[name] = pd.to_numeric(frame[name], errors="raise").astype(float)
            if np.isinf(frame[name]).any():
                raise ValueError(f"{name} must be finite when supplied")
        for name in CATEGORICAL + DERIVED[:2]:
            values = frame[name].astype(object)
            frame[name] = values.where(pd.notna(values), np.nan)
        if not (np.isfinite(frame["area_sqft"]) & frame["area_sqft"].gt(0)).all():
            raise ValueError("Model input area must be positive and finite")
        results = self._pipeline.predict(frame)
        if not (np.isfinite(results) & (results > 0)).all():
            raise ValueError("Model produced an invalid synthetic price")
        return [
            {"estimated_price_inr": round(float(estimate), 2),
             "data_type": "synthetic_demo", "price_type": "simulated_model_estimate",
             "unseen_fields": [name for name, allowed in self._known.items()
                               if pd.notna(row[name]) and row[name] not in allowed]}
            for (_, row), estimate in zip(frame.iterrows(), results)
        ]
