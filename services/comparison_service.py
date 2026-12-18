"""Compare shortlisted synthetic properties and explicitly compatible area prices."""

from itertools import combinations

import pandas as pd

from .recommendation_service import budget_bounds


class ComparisonService:
    def __init__(self, recommendations, predictions):
        self.catalogue = recommendations
        self.predictions = predictions

    def compare(self, property_ids, min_budget_inr=0, max_budget_inr=None):
        if (not isinstance(property_ids, (list, tuple)) or not 2 <= len(property_ids) <= 10
                or any(not isinstance(key, str) for key in property_ids) or len(set(property_ids)) != len(property_ids)):
            raise ValueError("Choose 2 to 10 distinct property IDs")
        if max_budget_inr is None and min_budget_inr != 0:
            raise ValueError("A maximum budget is required when specifying a minimum")
        bounds = budget_bounds(min_budget_inr, max_budget_inr) if max_budget_inr is not None else None
        rows = [self.catalogue.property(key) for key in property_ids]
        features = pd.DataFrame(rows, columns=self.predictions.features)
        estimates = self.predictions.predict_features(features)
        properties = [
            {
                "property_id": row["property_id"], "data_type": "synthetic_demo",
                "location": self.catalogue.locations.path(row["location_code"]),
                "asking_price_inr": row["price_inr"], "asking_price_type": "simulated_asking_price",
                "estimate": estimate, "property_category": row["property_category"],
                "area_sqft": row["area_sqft"], "area_basis": row["area_basis"],
                "bhk": row["bhk"], "bathrooms": row["bathrooms"], "building_age_years": row["building_age_years"],
                "amenities": row["amenities"], "road_access": row["road_access"], "road_width_m": row["road_width_m"],
                "within_asking_price_budget": bounds[0] <= row["price_inr"] <= bounds[1] if bounds else None,
                "within_estimate_budget": bounds[0] <= estimate["estimated_price_inr"] <= bounds[1] if bounds else None,
            }
            for row, estimate in zip(rows, estimates)
        ]
        unit_price_comparisons = []
        for left, right in combinations(properties, 2):
            comparable = (left["property_category"] == right["property_category"]
                          and left["area_basis"] == right["area_basis"]
                          and bool(left["area_basis"]) and left["area_sqft"] > 0 and right["area_sqft"] > 0)
            unit_price_comparisons.append({
                "property_ids": [left["property_id"], right["property_id"]],
                "comparable": comparable,
                "simulated_asking_inr_per_sqft": [
                    round(item["asking_price_inr"] / item["area_sqft"], 2) for item in (left, right)
                ] if comparable else None,
                "simulated_estimate_inr_per_sqft": [
                    round(item["estimate"]["estimated_price_inr"] / item["area_sqft"], 2) for item in (left, right)
                ] if comparable else None,
                "reason": "Same property category and area basis" if comparable else "Different category or area basis",
            })
        return {"data_type": "synthetic_demo", "properties": properties, "unit_price_comparisons": unit_price_comparisons}
