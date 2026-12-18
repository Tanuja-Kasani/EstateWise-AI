"""Read genuine BIS quarterly housing indices and preserve their series definitions."""

from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .location_service import ROOT

RAW = ROOT / "data/raw"
TERMS = "https://data.bis.org/help/legal"
SOURCE = "National sources and BIS Residential Property Price database"
SERIES = {
    "india_nominal": ("SPP", "N", "India selected residential property prices (nominal)"),
    "india_real": ("SPP", "R", "India selected residential property prices (real)"),
    "india_18_cities": ("DPP", "6", "India 18-city residential property price composite"),
    "india_10_cities": ("DPP", "4", "India discontinued 10-city residential property price composite"),
    "delhi": ("DPP", "3", "Delhi residential property price index"),
    "mumbai": ("DPP", "5", "Mumbai residential property price index"),
}


def _code(series, key):
    return series.astype("string").str.split(":").str[0].str.strip().eq(key).fillna(False)


class HistoricalService:
    def __init__(self, raw_dir=RAW):
        self.raw_dir = Path(raw_dir)
        self._files = {}

    def series_options(self):
        return [{"series_id": key, "label": value[2]} for key, value in SERIES.items()]

    def _load(self, archive):
        if archive not in self._files:
            name = f"WS_{archive}_csv_flat"
            with ZipFile(self.raw_dir / f"{name}.zip") as source, source.open(f"{name}.csv") as member:
                frame = pd.read_csv(member, low_memory=False)
            frame.columns = [name.split(":", 1)[0] for name in frame.columns]
            self._files[archive] = frame.loc[_code(frame["REF_AREA"], "IN")]
        return self._files[archive]

    def history(self, series_id="india_nominal"):
        if not isinstance(series_id, str) or series_id not in SERIES:
            raise ValueError(f"Unsupported historical series: {series_id}")
        archive, key, label = SERIES[series_id]
        frame = self._load(archive)
        if archive == "SPP":
            rows = frame.loc[_code(frame["VALUE"], key) & _code(frame["UNIT_MEASURE"], "628")]
            metadata = rows.iloc[0]
            coverage = "India selected aggregate, RBI urban series linked by BIS"
            method = "BIS selected residential index. Real series is CPI-adjusted."
        else:
            segment = frame.loc[_code(frame["COVERED_AREA"], key) & _code(frame["RE_TYPE"], "1")
                                & _code(frame["RE_VINTAGE"], "0")]
            definitions = segment.loc[segment["TIME_PERIOD"].isna()]
            if len(definitions) != 1:
                raise ValueError("Expected one BIS series definition")
            metadata = definitions.iloc[0]
            rows = segment.loc[segment["TIME_PERIOD"].notna()]
            coverage = str(metadata["COVERAGE"])
            method = str(metadata["DATA_COMP"])
        unit = str(metadata["UNIT_MEASURE"])
        if (not unit.split(":")[-1].strip().startswith("Index") or not _code(
            pd.Series([metadata["UNIT_MULT"]]), "0"
        ).all()):
            raise ValueError("Expected an unscaled index unit")
        if rows.empty or not _code(rows["FREQ"], "Q").all():
            raise ValueError("Expected quarterly BIS data")
        if not rows["TIME_PERIOD"].astype("string").str.fullmatch(r"\d{4}-Q[1-4]").fillna(False).all():
            raise ValueError("Invalid BIS quarter label")
        values = pd.to_numeric(rows["OBS_VALUE"], errors="raise")
        valid = values.dropna()
        if not (np.isfinite(valid) & valid.gt(0)).all():
            raise ValueError("Expected positive finite BIS index values")
        series = pd.Series(values.to_numpy(dtype=float), index=pd.PeriodIndex(rows["TIME_PERIOD"], freq="Q"))
        if not series.index.is_unique:
            raise ValueError("Repeated BIS observation quarter")
        series = series.sort_index()
        series = series.reindex(pd.period_range(series.index[0], series.index[-1], freq="Q"))
        quarter_change = (series / series.shift(1) - 1) * 100
        annual_growth = (series / series.shift(4) - 1) * 100

        def optional(value):
            return float(value) if pd.notna(value) else None

        return {
            "series_id": series_id, "label": label, "data_type": "genuine_bis_index",
            "frequency": "quarterly", "unit": unit.split(":", 1)[1].strip(),
            "coverage": coverage, "methodology": method, "source": SOURCE, "source_terms": TERMS,
            "source_url": f"https://data.bis.org/static/bulk/WS_{archive}_csv_flat.zip",
            "documented_break": str(metadata["BREAKS"]) if pd.notna(metadata["BREAKS"]) else None,
            "notes": "India selected coverage is urban and its source coverage can change over time."
                     if archive == "SPP" else "Use this series only at its published geography.",
            "observation_count": int(series.count()), "missing_quarters": int(series.isna().sum()),
            "observations": [
                {"quarter": f"{period.year}-Q{period.quarter}", "date": period.end_time.date().isoformat(),
                 "index": optional(value), "quarterly_change_pct": optional(qoq),
                 "annual_growth_pct": optional(yoy)}
                for period, value, qoq, yoy in zip(series.index, series, quarter_change, annual_growth)
            ],
        }
