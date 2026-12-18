"""Search the synthetic catalogue while preserving explicit hard requirements."""

from collections import defaultdict
from collections.abc import Mapping

import numpy as np
import pandas as pd

from .location_service import ROOT, LocationService
from .prediction_service import BASES, BUILT, HOMES, ROADS, SQFT, USES, amenity_tokens, area_to_sqft, category_name, number

CATALOGUE = ROOT / "data/processed/engineered_property_prices.csv"
AGE_FIELDS = ("min_building_age_years", "max_building_age_years")
CATEGORY_FILTERS = ("bhk", "min_bathrooms", *AGE_FIELDS, "property_subtype",
                    "area_basis", "land_use", "irrigation", "water_source")


def budget_bounds(min_budget, max_budget):
    low = number(min_budget, "min_budget_inr")
    high = number(max_budget, "max_budget_inr")
    if high <= 0 or low > high:
        raise ValueError("Budget requires 0 <= minimum <= maximum, with a positive maximum")
    return low, high


def _road_options(value):
    if not isinstance(value, (list, tuple)) or any(not isinstance(road, str) or road not in ROADS for road in value):
        raise ValueError("Road access must be a list of paved, gravel or unpaved values")
    return set(value)


def _building_requirements(requirements, category, frame):
    applicable = pd.Series(True, index=frame.index)
    bathrooms = requirements.get("min_bathrooms")
    if bathrooms is not None:
        if category not in HOMES:
            raise ValueError("Bathrooms apply to houses, apartments and villas")
        applicable &= frame["bathrooms"].ge(number(bathrooms, "minimum bathrooms", integer=True))

    lower, upper = (requirements.get(key) for key in AGE_FIELDS)
    if lower is not None or upper is not None:
        if category not in BUILT:
            raise ValueError("Building age applies to built properties")
        minimum = number(lower, "minimum building age", integer=True) if lower is not None else 0
        maximum = number(upper, "maximum building age", integer=True) if upper is not None else float("inf")
        if minimum > maximum:
            raise ValueError("Minimum building age must not exceed maximum building age")
        applicable &= frame["building_age_years"].between(minimum, maximum)

    subtype = requirements.get("property_subtype")
    if subtype is not None:
        if category != "Commercial Properties" or subtype not in ("office", "shop", "warehouse"):
            raise ValueError("Unsupported commercial subtype")
        applicable &= frame["property_subtype"].eq(subtype)
    return applicable


def mandatory_rows(frame, category, requirements, high):
    """Shared non-location constraints before area or location alternatives."""
    basis = requirements.get("area_basis")
    if basis is not None and (not isinstance(basis, str) or basis not in BASES[category]):
        raise ValueError("Unsupported area basis for this category")
    bhk = requirements.get("bhk")
    if bhk is not None:
        if category not in HOMES:
            raise ValueError("BHK applies to houses, apartments and villas")
        bhk = number(bhk, "bhk", minimum=1, integer=True)

    required = set(amenity_tokens(requirements.get("required_amenities")))
    required_roads = _road_options(requirements.get("required_road_access", []))
    eligible = frame["price_inr"].le(high) & _building_requirements(requirements, category, frame)
    if basis is not None:
        eligible &= frame["area_basis"].eq(basis)
    if bhk is not None:
        eligible &= frame["bhk"].eq(bhk)
    if required_roads:
        eligible &= frame["road_access"].isin(required_roads)
    choices = {"land_use": {USES[category]} if category in USES else set(),
               "irrigation": {"irrigated", "rainfed"} if category == "Agricultural Land" else set(),
               "water_source": {"borewell", "canal", "farm_pond", "rainfed_only"}
               if category == "Agricultural Land" else set()}
    for field, allowed in choices.items():
        value = requirements.get(field)
        if value is not None:
            if not isinstance(value, str) or value not in allowed:
                raise ValueError(f"Invalid mandatory {field} for {category}")
            eligible &= frame[field].eq(value)
    frame = frame.loc[eligible]
    if required:
        frame = frame.loc[frame["amenities"].fillna("").map(lambda value: required <= set(amenity_tokens(value)))]
    return frame


class RecommendationService:
    def __init__(self, locations=None, catalogue=CATALOGUE):
        self.locations = locations if locations is not None else LocationService()
        self._catalogue = pd.read_csv(catalogue)
        if (not self._catalogue["source_type"].eq("synthetic_demo").all()
                or not self._catalogue["price_type"].eq("simulated_asking_price").all()
                or not self._catalogue["price_basis"].eq("total").all()
                or not self._catalogue["property_id"].is_unique):
            raise ValueError("Expected unique synthetic catalogue properties with total asking prices")
        self._by_id = self._catalogue.set_index("property_id", drop=False)
        self._categories = {name: frame for name, frame in self._catalogue.groupby("property_category")}

    def property(self, property_id):
        if not isinstance(property_id, str) or property_id not in self._by_id.index:
            raise ValueError(f"Unknown property ID: {property_id}")
        row = self._by_id.loc[property_id]
        return {key: (value.item() if isinstance(value, np.generic) else value)
                if pd.notna(value) else None for key, value in row.items()}

    def candidates(self, category, requirements, high):
        return mandatory_rows(self._categories[category], category, requirements, high)

    def recommend(self, requirements):
        if not isinstance(requirements, Mapping):
            raise ValueError("Recommendation requirements must be an object")
        category = category_name(requirements.get("property_category"))
        mode = requirements.get("mode")
        location_id = requirements.get("location_id")
        if mode not in ("fixed", "flexible") or (mode == "fixed") != (location_id is not None):
            raise ValueError("Fixed mode requires a location ID and flexible mode omits it")
        state_id = requirements.get("state_id")
        if state_id is not None and (mode != "flexible" or self.locations.get(state_id)["kind"] != "state"):
            raise ValueError("Choose a state only for flexible search")
        low, high = budget_bounds(requirements.get("min_budget_inr", 0), requirements.get("max_budget_inr"))
        limit = requirements.get("limit", 10)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100")
        offset = requirements.get("offset", 0)
        if type(offset) is not int or not 0 <= offset <= 10000:
            raise ValueError("offset must be an integer from 0 to 10000")
        sort = requirements.get("sort", "best_match")
        if sort not in ("best_match", "price_asc", "price_desc", "area_desc"):
            raise ValueError("Unsupported sort order")
        unit = requirements.get("area_unit", "sq ft")
        if not isinstance(unit, str) or unit not in SQFT:
            raise ValueError("Unsupported area unit")
        area_min = requirements.get("min_area")
        area_max = requirements.get("max_area")
        area_min = area_to_sqft(area_min, unit) if area_min is not None else 0
        area_max = area_to_sqft(area_max, unit) if area_max is not None else float("inf")
        if area_min > area_max:
            raise ValueError("Minimum area exceeds maximum area")
        required = set(amenity_tokens(requirements.get("required_amenities")))
        preferred = set(amenity_tokens(requirements.get("preferred_amenities"))) - required
        preferred_roads = _road_options(requirements.get("preferred_road_access", []))
        allow_alternatives = requirements.get("allow_alternatives", False)
        if type(allow_alternatives) is not bool:
            raise ValueError("allow_alternatives must be boolean")

        mandatory = self.candidates(category, requirements, high)
        if state_id is not None:
            mandatory = mandatory.loc[mandatory["location_code"].isin(self.locations.descendant_ids(state_id))]
        frame = mandatory.loc[mandatory["area_sqft"].between(area_min, area_max)]

        selected = self.locations.descendant_ids(location_id) if mode == "fixed" else None
        in_location = frame["location_code"].isin(selected) if selected is not None else pd.Series(True, index=frame.index)
        exact = frame.loc[in_location & frame["price_inr"].ge(low)]
        matches = self._rank(exact, high, preferred, preferred_roads, limit, offset=offset, sort=sort)
        alternatives = []
        location_alternatives = []
        if requirements.get("suggest_other_locations") is True and exact.empty and selected and offset == 0:
            remaining = frame.loc[frame["price_inr"].ge(low) & ~in_location]
            labels = {"mandal": "Within budget, another village in this mandal.",
                      "district": "Within budget, another mandal in this district.",
                      "state": "Within budget, another district in this state."}
            for node in reversed(self.locations.path(location_id)[:-1]):
                within = remaining["location_code"].isin(self.locations.descendant_ids(node["location_id"]))
                ranked = self._rank(remaining.loc[within], high, preferred, preferred_roads,
                                    4 - len(location_alternatives), sort=sort)
                location_alternatives.extend({**item, "location_explanation": labels[node["kind"]]} for item in ranked)
                remaining = remaining.loc[~within]
                if len(location_alternatives) >= 4:
                    break
        if requirements.get("suggest_other_locations") is True and exact.empty and offset == 0 and len(location_alternatives) < 4:
            original = {**requirements, "suggest_other_locations": False, "allow_alternatives": False}
            original.pop("suggest_other_states", None)
            original.pop("suggest_smaller_area", None)
            original.pop("suggest_other_categories", None)

            def append_matches(criteria, explanation):
                limit = 4 - len(location_alternatives)
                if limit:
                    result = self.recommend({**original, **criteria, "limit": limit})
                    existing = {item["property_id"] for item in location_alternatives}
                    location_alternatives.extend({**item, "location_explanation": explanation}
                                                 for item in result["matches"] if item["property_id"] not in existing)

            if requirements.get("suggest_other_states") is True:
                chosen_state = self.locations.path(location_id)[0]["location_id"] if location_id else state_id
                if chosen_state:
                    for state in self.locations.children():
                        if state["location_id"] != chosen_state:
                            append_matches({"mode": "flexible", "location_id": None, "state_id": state["location_id"]},
                                           "Within budget, in another supported state.")
            if requirements.get("suggest_smaller_area") is True and area_min > 0:
                room = mandatory.loc[mandatory["price_inr"].ge(low) & mandatory["area_sqft"].lt(area_min)]
                if selected is not None:
                    room = room.loc[room["location_code"].isin(selected)]
                ranked = self._rank(room, high, preferred, preferred_roads, 4 - len(location_alternatives), sort="area_desc")
                location_alternatives.extend({**item, "location_explanation": "Within budget, below your minimum area."}
                                             for item in ranked)
            if requirements.get("suggest_other_categories") is True and not any(
                    requirements.get(key) is not None for key in CATEGORY_FILTERS):
                for alternative_category in self._categories:
                    if alternative_category != category:
                        append_matches({"property_category": alternative_category},
                                       "Within budget, a different property type.")
        if allow_alternatives and exact.empty:
            cheaper = frame.loc[in_location & frame["price_inr"].lt(low)]
            alternatives = self._rank(cheaper, high, preferred, preferred_roads, limit, ("min_budget_inr",))
            if not alternatives and selected is not None:
                path = self.locations.path(location_id)
                if len(path) > 1:
                    nearby = self.locations.descendant_ids(path[-2]["location_id"])
                    outside = frame.loc[~in_location & frame["location_code"].isin(nearby) & frame["price_inr"].ge(low)]
                    alternatives = self._rank(outside, high, preferred, preferred_roads, limit, ("location_id",))
        return {
            "mode": mode, "data_type": "synthetic_demo", "total_exact_matches": len(exact),
            "matches": matches, "relaxed_matches": alternatives,
            **({"location_alternatives": location_alternatives} if requirements.get("suggest_other_locations") is True else {}),
            "next_offset": offset + limit if offset + limit < len(exact) else None,
            "locations": self._rank_locations(exact, high, preferred, preferred_roads, limit)
            if mode == "flexible" and offset == 0 else [],
        }

    @staticmethod
    def _score(row, budget, preferred, roads):
        matched = sorted(preferred & set(amenity_tokens(row.amenities if pd.notna(row.amenities) else None)))
        components = {"budget_headroom": 1 - row.price_inr / budget}
        if preferred:
            components["amenity_fit"] = len(matched) / len(preferred)
        if roads:
            components["road_fit"] = float(row.road_access in roads)
        weights = {"budget_headroom": 40, "amenity_fit": 40, "road_fit": 20}
        score = 100 * sum(weights[k] * v for k, v in components.items()) / sum(weights[k] for k in components)
        return score, components, matched

    def _rank(self, rows, budget, preferred, roads, limit, relaxed=(), *, offset=0, sort="best_match"):
        ranked = []
        for row in rows.itertuples(index=False):
            score, components, matched = self._score(row, budget, preferred, roads)
            ranked.append((score, row.price_inr, row.property_id, components, matched))
        order = {
            "best_match": lambda row: (-row[0], row[1], row[2]),
            "price_asc": lambda row: (row[1], -row[0], row[2]),
            "price_desc": lambda row: (-row[1], -row[0], row[2]),
            "area_desc": lambda row: (-self._by_id.at[row[2], "area_sqft"], -row[0], row[2]),
        }
        ranked.sort(key=order[sort])
        return [
            {"property_id": pid, "location_id": self._by_id.at[pid, "location_code"],
             "property_category": self._by_id.at[pid, "property_category"],
             "asking_price_inr": int(price), "price_type": "simulated_asking_price",
             "data_type": "synthetic_demo", "score": round(score, 2), "score_components": components,
             "matched_preferred_amenities": matched, "relaxed_requirements": list(relaxed)}
            for score, price, pid, components, matched in ranked[offset:offset + limit]
        ]

    def _rank_locations(self, rows, budget, preferred, roads, limit):
        groups = defaultdict(list)
        for row in rows.itertuples(index=False):
            groups[row.location_code].append(self._score(row, budget, preferred, roads)[0])
        ranked = sorted(groups, key=lambda key: (-len(groups[key]), -max(groups[key]), key))
        return [{"location_id": key, "path": self.locations.path(key), "match_count": len(groups[key]),
                 "best_score": round(max(groups[key]), 2)} for key in ranked[:limit]]
