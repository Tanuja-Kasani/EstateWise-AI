# EstateWise AI

A bilingual property marketplace and decision-support application for Andhra Pradesh and Telangana. Explore six property categories, compare requirements and inspect the assumptions behind a simulated asking price.

![Desktop home with first-visit guide](docs/home1440.jpg)

[Mobile home](docs/home390.jpg) | [Desktop buyer search](docs/buy1440.jpg) | [Mobile buyer search](docs/buy390.jpg)

## What the results mean

| View | Source | Interpretation |
| --- | --- | --- |
| Find and compare | 10,000 synthetic records | Practice searches across apartments, houses, villas, plots, agricultural land and commercial property. Demo availability is simulated. |
| Buy and sell | User-submitted listings in SQLite | An empty installation has no sellers. Published listings are seller claims. Independently verify availability, title and prices. |
| Check price | Random forest trained on synthetic asking prices | An educational estimate with no validation against closed transactions. |
| History and forecasts | BIS quarterly residential price indices | National and selected urban aggregates. Local projections are experimental and cannot establish the future price of an individual property. |

The Decision Assistant separates exact matches from alternatives. Use What-if Analysis to change requirements such as budget and compare the resulting matches before relaxing a constraint. English and Telugu navigation, saved properties and side-by-side comparison support repeat searches.

## Run locally

Use 64-bit Python 3.12 (tested with 3.12.10). From the repository root in PowerShell, verify the artifact manifest against a trusted copy before loading the model. Joblib deserialization can execute code.

```powershell
Get-Content SHA256SUMS | ForEach-Object {
  $hash, $file = $_ -split '  ', 2
  if ((Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -ne $hash) { throw $file }
}
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-runtime.txt
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000/ and check /api/status. Local startup creates private state under instance/. Keep it outside version control. On Unix use python3.12 and .venv/bin/python. The supplied snapshots support offline inference after dependency installation.

## Architecture

Flask routes in app.py, api.py and market.py serve Jinja templates and JSON. Browser JavaScript and CSS provide the responsive UI, Chart.js graphs and optional Three.js view. The services package handles location lookup, feature preparation, ranking, prediction and time series. SQLite stores marketplace state separately from the read-only analytical files. Pillow handles uploaded images.

## Data and model

- data/processed/location_hierarchy.csv supplies LGD-derived geography. Village coverage does not guarantee complete urban coverage.
- data/processed/engineered_property_prices.csv supplies the demo catalogue. The cleaned table and model_features.json support regression tests.
- models/property_price_model.joblib (38.35 MiB) and model_metadata.json form a matched pair. Preserve the pinned scikit-learn version. The model uses 31 inputs including size, category, location, amenities, ratios and missing-value flags.
- The 8,000 training and 2,000 held-out examples come from the same simulation. Recorded test MAE was INR 1,222,286, RMSE INR 1,955,875 and R-squared 0.927. These scores measure fit to the generator. Seller listings and BIS indices do not validate the model.
- data/raw/WS_SPP_csv_flat.zip and WS_DPP_csv_flat.zip supply the historical series. Forecasts compare naive, seasonal naive and drift baselines for one, three and five years where history permits. Check series definitions and coverage before comparison.

See [provenance and terms](LICENSE.md). This release reproduces inference and evaluation from fixed artifacts. It does not contain a complete retraining pipeline. Restore missing artifacts from the same trusted release and check SHA256SUMS. Live BIS downloads can change.

## Tests

Use a separate shell and a fresh database.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:ESTATEWISE_DATABASE = Join-Path $env:TEMP ("estatewise-" + [guid]::NewGuid() + ".sqlite3")
.\.venv\Scripts\python.exe -m pytest -q
```

For browser checks open /, /buy, /property/SYN-PROP-04668, /estimate, /decision, /compare, /history and /forecast at desktop and phone widths. Switch to Telugu and confirm navigation remains usable.

## Deployment

Use a Python host with persistent writable storage. Static hosting alone cannot run Flask. Install runtime requirements and a production WSGI server such as Waitress. Set ESTATEWISE_ENV to production, inject a persistent random ESTATEWISE_SECRET_KEY of at least 32 characters from a secret manager and set ESTATEWISE_DATABASE to an absolute private SQLite path. Create its parent directory with restricted permissions. Run `waitress-serve --listen=127.0.0.1:8000 app:app` behind an HTTPS reverse proxy. Secure cookies require HTTPS.

Start with a single application instance. Back up the database and private storage, test restoration and verify /api/status, login and listing moderation before accepting submissions. Review upload handling, privacy obligations and data terms before public operation.

## Release scope

Seven earlier illustrations have no confirmed redistribution record. The current gallery uses the licensed photographs. Legacy CSS, an unused template and the service worker asset list still reference static/images/estate-hero.webp. For legacy rendering, obtain the rights-cleared original from the owner and place it at that path locally. It is excluded from this distribution. See [rights and attribution](LICENSE.md) before redistribution.
