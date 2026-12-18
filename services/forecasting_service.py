"""Experimental index forecasts from genuine BIS observations only."""

from math import ceil

import numpy as np
import pandas as pd

from .historical_service import HistoricalService

HORIZONS = {1: 4, 3: 12, 5: 20}
METHODS = ("naive", "drift", "seasonal_naive")
MIN_TRAIN = 24
MIN_VALIDATION_ORIGINS = 5
INTERVAL_LEVEL = 0.8
MIN_INTERVAL_ERRORS = 8


def _project(method, history, steps):
    if method == "drift":
        slope = (history[-1] - history[0]) / (len(history) - 1)
        projection = history[-1] + slope * np.arange(1, steps + 1)
    elif method == "seasonal_naive":
        projection = np.resize(history[-4:], steps)
    else:
        projection = np.repeat(history[-1], steps)
    return np.maximum(projection, 0.01)


def _errors(method, values, origins, steps):
    return np.array([_project(method, values[:origin + 1], steps)[-1] - values[origin + steps]
                     for origin in origins])


def _metrics(errors):
    return {"origins": len(errors), "mae_index_points": float(np.abs(errors).mean()),
            "rmse_index_points": float(np.sqrt(np.mean(errors ** 2)))}


class ForecastingService:
    def __init__(self, historical=None):
        self.historical = historical if historical is not None else HistoricalService()

    def forecast(self, series_id="india_nominal"):
        history = self.historical.history(series_id)
        if history["data_type"] != "genuine_bis_index" or history["frequency"] != "quarterly":
            raise ValueError("Forecasts require genuine quarterly BIS housing indices")
        context = {key: value for key, value in history.items() if key != "observations"}
        observations = history["observations"]
        unavailable = None
        if series_id == "india_10_cities":
            unavailable = "The source discontinued this series. Use it for historical context."
        elif history["missing_quarters"] or history["documented_break"]:
            unavailable = "Index has missing quarters or a documented comparability break. Review before forecasting."
        values = np.array([row["index"] for row in observations], dtype=float)
        periods = pd.PeriodIndex([row["quarter"] for row in observations], freq="Q")
        results = [
            {"years": years, "available": False, "reason": unavailable}
            if unavailable else self._evaluate(values, periods, years, steps)
            for years, steps in HORIZONS.items()
        ]
        return {**context, "forecast_type": "experimental_index_only", "horizons": results,
                "last_observed_quarter": observations[-1]["quarter"],
                "limitations": ["No property-level or locality-specific inference.",
                                "Historical methodology or economic shifts may change forecast error.",
                                "Overlapping rolling forecasts are statistically dependent."]}

    @staticmethod
    def _evaluate(values, periods, years, steps):
        holdout = max(steps, ceil(len(values) * 0.20))
        development_end = len(values) - holdout  # first index in the final test block
        validation_origins = range(MIN_TRAIN - 1, development_end - steps)
        if len(validation_origins) < MIN_VALIDATION_ORIGINS:
            return {
                "years": years, "available": False,
                "reason": f"Need {MIN_TRAIN} initial quarters, {MIN_VALIDATION_ORIGINS} development origins "
                          f"and a separate {holdout}-quarter test block for this horizon.",
            }

        test_origins = range(development_end - 1, len(values) - steps)
        validation_errors = {method: _errors(method, values, validation_origins, steps) for method in METHODS}
        validation = {method: _metrics(errors) for method, errors in validation_errors.items()}
        test_errors = {method: _errors(method, values, test_origins, steps) for method in METHODS}
        test = {method: _metrics(errors) for method, errors in test_errors.items()}
        best = min(METHODS, key=lambda method: validation[method]["mae_index_points"])
        # Thin out overlapping horizons. This is an empirical error band, and
        # selection and calibration share development origins.
        absolute_errors = np.sort(np.abs(validation_errors[best][::steps]))
        rank = ceil((len(absolute_errors) + 1) * INTERVAL_LEVEL)
        radius = float(absolute_errors[rank - 1]) if (
            len(absolute_errors) >= MIN_INTERVAL_ERRORS and rank <= len(absolute_errors)
        ) else None
        path = _project(best, values, steps)
        rows = []
        for offset, estimate in enumerate(path, start=1):
            period = periods[-1] + offset
            # Error calibration is for the endpoint horizon only.
            band = radius if offset == steps else None
            rows.append({"quarter": f"{period.year}-Q{period.quarter}",
                         "date": period.end_time.date().isoformat(), "index": float(estimate),
                         "lower": max(0, float(estimate) - band) if band is not None else None,
                         "upper": float(estimate) + band if band is not None else None})
        return {
            "years": years, "steps": steps, "available": True, "method": best,
            "development_last_quarter": str(periods[development_end - 1]),
            "test_first_quarter": str(periods[development_end]),
            "first_test_training_end": str(periods[test_origins[0]]),
            "first_test_scored_quarter": str(periods[test_origins[0] + steps]),
            "development_backtest": validation, "test_backtest": test,
            "interval": {"nominal_level": INTERVAL_LEVEL if radius is not None else None,
                         "nonoverlapping_error_count": len(absolute_errors),
                         "test_endpoint_coverage": float((np.abs(test_errors[best]) <= radius).mean())
                         if radius is not None else None,
                         "method": "approximate development residual endpoint band" if radius is not None else None,
                         "reason": None if radius is not None else "Too few non-overlapping development errors"},
            "forecast": rows,
        }
