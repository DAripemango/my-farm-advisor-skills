# Grower Intelligence Dashboard

A five-tab Streamlit application for a 2,598.4 ha Iowa grower. It joins field
boundaries, survey-estimated SSURGO soil properties, NASA POWER weather, Sentinel-2
NDVI, and USDA CDL crop history into one reproducible bundle — and states where the
evidence stops.

**Status:** Phase 3 complete. The dashboard runs on the committed demo bundle with no
runtime-data dependency; the Coder runtime bundle is an optional backend. All seven soil
gates pass, the 65-test suite passes, and the repository validator passes. Deployment to
Streamlit Community Cloud, branch merges, and the final pull request are intentionally
out of scope for this phase.

- **Run it:** [Install and run](#install-and-run)
- **Understand the numbers:** [`DASHBOARD_INFO.md`](DASHBOARD_INFO.md)
- **Rebuild the data:** [`GUIDE.md`](GUIDE.md)
- **Sources and licenses:** [`PROVENANCE.md`](PROVENANCE.md)

> **Final-project requirement map:** the two exploratory charts, geospatial map, weather
> chart, soil/sustainability metric, reproducibility, documentation, and every other grading
> requirement are mapped to their tab, file, or evidence in
> [`DASHBOARD_INFO.md` → Final-project requirement matrix](DASHBOARD_INFO.md#final-project-requirement-matrix).

## What the dashboard shows

| Tab | Purpose | Key evidence |
| --- | --- | --- |
| **Grower Overview** | Farm-level KPIs, 2025 crop mix, soil-carbon vs water scatter, boundary map | 2,598.4 ha; 124.6 t C/ha; 323,849 t C; 3/10 fields with NDVI |
| **Season & Weather** | 2021–2025 NASA POWER series by grid cell | Monthly precipitation, cumulative GDD, dry spells, frost and heavy-rain days |
| **Crop History** | CDL crop mix and field × year rotation matrix | 2025 soybeans 60.7% / corn 39.3%; 2026 rotation heuristic |
| **Soil & Sustainability** | Survey SOC stock, sensitivity bound, OM/AWC, method gates | 124.6 t C/ha central, 107.4 t C/ha OM ÷ 2.0 bound, coverage by field |
| **Field Explorer** | One field at a time: boundary, data status, NDVI, crop composition | `ia-r1` NDVI close-up; `ia-r10` missing-NDVI state |

The interface is deliberately evidence-first: every chart names its source, every
caveat is visible in the app, and missing values render as **Not observed** rather
than zero.

## Screenshots

Captured 2026-12-05 from the actual app running on the bundled demo backend at a
1600 × 1160 desktop viewport. Click any image to open the full-resolution file.

### Grower Overview

Area-weighted KPIs, the 2025 crop mix, and soil carbon against available water.

[![Grower Overview](examples/iowa-grower/output/screenshots/01-grower-overview.png)](examples/iowa-grower/output/screenshots/01-grower-overview.png)

### Field boundaries

All ten WGS84 boundaries auto-fitted to the view, with crop coloring, centroid labels,
hover details, and an optional CARTO basemap. Turn the basemap off for a fully offline map.

[![Field boundaries](examples/iowa-grower/output/screenshots/02-field-boundaries.png)](examples/iowa-grower/output/screenshots/02-field-boundaries.png)

### Season & Weather

Three NASA POWER grid-cell series, not ten field measurements.

[![Season and weather](examples/iowa-grower/output/screenshots/03-season-weather.png)](examples/iowa-grower/output/screenshots/03-season-weather.png)

### Crop History

CDL area by year, the field × year crop matrix, and a clearly labeled rotation heuristic.

[![Crop history](examples/iowa-grower/output/screenshots/04-crop-history.png)](examples/iowa-grower/output/screenshots/04-crop-history.png)

### Soil & Sustainability

Survey-estimated SOC stock with the one-sided OM ÷ 2.0 sensitivity bound, OM/AWC
relationships, coverage, map-unit detail, and the seven-gate audit.

[![Soil and sustainability](examples/iowa-grower/output/screenshots/05-soil-sustainability.png)](examples/iowa-grower/output/screenshots/05-soil-sustainability.png)

### Field Explorer

`ia-r1` selected: 33 usable Sentinel-2 scenes, complete soil coverage, and a close-up
NDVI series. The map is auto-fitted to the selected boundary.

[![Field explorer](examples/iowa-grower/output/screenshots/06-field-explorer.png)](examples/iowa-grower/output/screenshots/06-field-explorer.png)

**NDVI close-up — `ia-r1`, 33 usable scenes, 2021–2025.** Red crosses mark excluded
scenes when present; this field has none.

[![NDVI close-up for ia-r1](examples/iowa-grower/output/screenshots/07-ndvi-closeup.png)](examples/iowa-grower/output/screenshots/07-ndvi-closeup.png)

**Missing NDVI is evidence too — `ia-r10`.** No scenes exist, so the app says so and
shows no values rather than zero-filling or interpolating.

[![Missing NDVI for ia-r10](examples/iowa-grower/output/screenshots/08-missing-ndvi-ia-r10.png)](examples/iowa-grower/output/screenshots/08-missing-ndvi-ia-r10.png)

## Features

- **Five purpose-built tabs** with a persistent sidebar for backend selection, basemap
  control, snapshot metadata, and evidence rules.
- **Two exploratory charts** on the overview: a 2025 crop-mix donut and a soil-carbon vs
  available-water scatter with sensitivity bars and labeled fields.
- **Geospatial field map** built with pydeck: WGS84 boundaries, crop or SOC coloring,
  centroid labels, hover cards, blue selected-field outline, legend, and a basemap toggle
  that falls back to a fully offline canvas.
- **Weather analysis** by NASA POWER grid cell: grouped monthly precipitation, cumulative
  GDD (base 10 °C, cap 30 °C), daily maximum temperature, and a season table with heavy-rain
  days, longest dry spell, and frost days.
- **Crop history analysis**: stacked CDL area by year, a field × year heatmap, per-field
  composition, and a rule-based 2026 rotation outlook labeled as a heuristic.
- **Soil and sustainability**: area-weighted SOC stock, OM ÷ 1.724 central estimate,
  OM ÷ 2.0 sensitivity bound, OM and AWC, per-field coverage, map-unit tables, and a
  modeled SoilGrids comparison for three fields.
- **Field Explorer**: per-field KPIs, data-status table, NDVI time series with excluded
  scenes flagged, crop composition, and explicit missing-horizon warnings.
- **Reproducible backends**: the committed demo bundle by default; the generated Coder
  bundle as an option. A missing or inconsistent bundle produces a readable error, never a
  partial render.
- **Tested**: 65 unit, contract, and Streamlit smoke tests; seven soil-method gates recorded
  in `bundle_audit.md`.

## Data at a glance

| Metric | Value |
| --- | --- |
| Grower area | 2,598.4 ha / 6,420.8 acres across 10 fields |
| Area-weighted survey SOC, 0–30 cm | 124.6 t C/ha (OM ÷ 2.0 sensitivity: 107.4 t C/ha) |
| Total survey SOC stock | 323,849 t C |
| Mean organic matter / AWC | 6.61% / 2.36 in |
| 2025 crop mix | Soybeans 60.7% (6 fields), corn 39.3% (4 fields) |
| Weather | Three NASA POWER cells, daily 2021–2025 |
| NDVI | Observed on `ia-r1`, `ia-r2`, `ia-r3` only (3/10) |
| Soil coverage | 100% polygon coverage; `ia-r10` SOC measurement coverage 99.98% |

Sources: USDA NRCS SSURGO via Soil Data Access; NASA POWER; Sentinel-2 L2A (SCL-masked);
USDA NASS CDL; ISRIC SoilGrids 250 m for comparison. Licenses and access records are in
[`PROVENANCE.md`](PROVENANCE.md).

## Install and run

Requires Python 3.11 or newer (validated here on Python 3.14). From the repository root:

```bash
cd my-farm-advisor/dashboard/grower-intelligence-dashboard
python3 -m venv .venv
.venv/bin/pip install -r requirements-app.txt
.venv/bin/python -m streamlit run app/app.py
```

Open <http://localhost:8501>. The default **Bundled demo data** backend is self-contained:
no USDA requests, no Coder runtime tree, and no network access required when the basemap is
off.

For the Coder environment used during development, the application venv lives outside the
repository:

```bash
APP_ENV=~/my-farm-advisor-runtime/assignment-4/grower-dashboard/.venv-app
python3 -m venv "$APP_ENV"
"$APP_ENV/bin/pip" install -r requirements-app.txt
"$APP_ENV/bin/python" -m streamlit run app/app.py --server.port 8501 --server.address 0.0.0.0
```

To use the generated bundle instead, choose **Coder runtime data** in the sidebar and set
**Runtime root** to the directory containing `assignment-4/` (default
`~/my-farm-advisor-runtime` or `DATA_PIPELINE_DATA_ROOT`).

## Regenerate the data bundle

The bundled demo already ships with the repository and needs no build step. To rebuild the
runtime bundle from canonical data, use the separate geospatial build environment:

```bash
BUILD_PY=~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python
$BUILD_PY -m pip install -r src/requirements-build.txt   # once
$BUILD_PY src/build_bundle.py
```

Outputs land in `${DATA_PIPELINE_DATA_ROOT}/assignment-4/grower-dashboard/bundle/`:
`dashboard_bundle.json`, `weather_cells_daily.parquet`, `ndvi_scenes.parquet`,
`provenance.json`, and both audit files. The build aborts if any of the seven soil gates
fails.

Useful variants:

```bash
$BUILD_PY src/build_bundle.py --check      # rebuild, compare with the existing bundle
$BUILD_PY src/build_bundle.py --no-cache   # ignore the SDA cache (network required)
```

Inputs are read-only under
`${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/ia-assignment-grower/farms/ia-assignment-grower-iowa/`.
The committed demo bundle is the audited snapshot of a successful build, with absolute
runtime paths sanitized to `${DATA_PIPELINE_DATA_ROOT}`. Full input list and paths:
[`GUIDE.md`](GUIDE.md).

## Tests and validation

```bash
# 65 dashboard tests
.venv/bin/python -m unittest discover -s tests -v

# Repository structure, links, provenance, and asset policy
cd ../../.. && ./scripts/validate.sh
```

The suite covers soil formulas, bundle schema and coverage, modeled-soil units, both data
backends, pydeck map contracts, and Streamlit smoke tests across all five tabs, selectors,
and missing-data states. The seven soil gates are recorded in
[`examples/iowa-grower/output/bundle_audit.md`](examples/iowa-grower/output/bundle_audit.md)
and re-checked by the build.

## Scientific boundaries

- **Soil carbon is a survey-estimated stock, not measured sequestration.** SSURGO map-unit
  components and horizon records are area-weighted into a 0–30 cm estimate. There is no
  time series, so the dashboard cannot support a sequestration rate, carbon-credit claim, or
  year-over-year change statement.
- **Weather is three NASA POWER grid-cell series, not field measurements.** Fields sharing a
  cell share weather; the app labels cells by their grid coordinates.
- **NDVI is observed or missing, never imputed.** Only `ia-r1`, `ia-r2`, and `ia-r3` have
  usable scenes. The other seven fields say **Not observed**.
- **The 2026 rotation outlook is a heuristic**, not a planted-crop record or forecast.
- **SoilGrids is modeled comparison data**, shown for three fields only and never described
  as surveyed.

See [`DASHBOARD_INFO.md`](DASHBOARD_INFO.md) for formulas, coverage limits, analytical
insights, farmer/agronomist decisions, the AI usage disclosure, and the grading-requirement
matrix.

## Documentation map

| Document | Contents |
| --- | --- |
| [`DASHBOARD_INFO.md`](DASHBOARD_INFO.md) | Scenario, sources, formulas, method, coverage, insights, decisions, caveats, AI usage, grading matrix |
| [`GUIDE.md`](GUIDE.md) | Exact environments, build commands, input paths, run and test steps |
| [`PROVENANCE.md`](PROVENANCE.md) | Source and license record, phase history |
| [`SKILL.md`](SKILL.md) | Agent routing and hard scientific-language rules |
| [`AGENTS.md`](AGENTS.md) | Local edit scope and runtime contract |
| [`examples/iowa-grower/README.md`](examples/iowa-grower/README.md) | Demo bundle contents and screenshot index |

## License and attribution

Application code and documentation are original work under the repository license. Data
sources retain their own terms: USDA NRCS SSURGO and USDA NASS CDL (US public data), NASA
POWER (NASA open data), Sentinel-2 (ESA/Copernicus), ISRIC SoilGrids (CC-BY-4.0), and CARTO
Positron basemap tiles (attribution shown on the map).
