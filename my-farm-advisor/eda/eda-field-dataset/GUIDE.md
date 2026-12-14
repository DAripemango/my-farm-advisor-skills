---
name: eda-field-dataset
description: Run the Assignment 2 field-level EDA across 30 verified IL/IA/NE fields, producing boundary, weather, and CDL analyses plus ten static figures from runtime data.
version: 1.0.0
author: Boreal Bytes
tags: [eda, fields, boundaries, weather, cdl, assignment-2, static-figures]
---

# Workflow: eda-field-dataset

## Description

Field-level exploratory analysis for the Assignment 2 portfolio: 30 verified fields
(10 each in Illinois, Iowa, and Nebraska), 150 field-years from 2021–2025. The workflow
recomputes the CDL composition from the 30 m state rasters with the official USDA NASS
legend, derives boundary and NASA POWER weather tables, runs descriptive comparisons, and
renders ten static PNGs.

This is a reproducible analysis package, not a report builder. It writes only to the
runtime root and never overwrites Assignment 1 tables or source rasters.

## When to Use This Workflow

- Reproduce or audit the Assignment 2 EDA numbers and figures.
- Compare boundary size/shape, seasonal weather, or CDL crop history across the 30 fields.
- Check CDL class labels against the official NASS legend.
- Extend the analysis with a new field-level metric without rebuilding the farm pipeline.

## Prerequisites

- An existing runtime with the three Assignment 2 growers, field boundaries, per-field daily
  weather, shared CDL rasters, counties GeoJSON, and Assignment 1 derived tables.
- The runtime venv, normally `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv`.
- `DATA_PIPELINE_DATA_ROOT` exported. The default is `~/my-farm-advisor-runtime`.
- The active repository checkout, because the workflow imports the canonical CDL legend from
  `my-farm-advisor/soil/cdl-cropland/src` by explicit path.

Do not rely on an ambient skill mirror for CDL code. Assignment 1's installed mirror may be
stale; `config.py` pins `CDL_SRC` to the active checkout on purpose.

## Quick Start

```bash
export DATA_PIPELINE_DATA_ROOT=/home/coder/my-farm-advisor-runtime
export MY_FARM_ADVISOR_SKILL_ROOT=/home/coder/workspace/my-farm-advisor-skills
cd my-farm-advisor/eda/eda-field-dataset/src

# Derive and analyse without rendering (fast sanity pass).
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" run_eda.py --skip-render

# Full run: analysis plus ten figures.
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" run_eda.py

# Verify the stored figures and figure-data hashes against the manifest.
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" run_eda.py --check
```

Outputs go to `${DATA_PIPELINE_DATA_ROOT}/assignment-2/eda` by default. Override with
`--runtime` or `--out`; both must stay outside the repository checkout.

## Outputs

| Path | Contents |
| --- | --- |
| `derived/boundary_metrics.csv` | One row per field: area, perimeter, compactness, aspect, county assignment |
| `derived/weather_seasonal.csv`, `weather_cell_year.csv`, `power_grid_cells.csv` | Apr–Oct aggregates and POWER cell membership |
| `derived/cdl_composition_official.csv` | Official-legend CDL composition with dual denominators |
| `derived/cdl_dominant_by_field_year.csv` | Dominant crop, dominant share, non-crop + unknown accounting |
| `derived/cdl_reconciliation.csv` | Pixel-level comparison against Assignment 1 tables |
| `derived/cdl_rotation_sequences.csv`, `cdl_transitions.csv` | Crop sequences and year-to-year transitions |
| `stats/b3_*`, `stats/w3_*`, `stats/c3_*` | Test tables, correlations, variance partitions, JSON summaries |
| `figures/*.png` | Ten static figures, listed below |
| `figure_data/*.csv` | Exact data behind each figure |
| `manifest.json`, `checks.json`, `captions.json` | Provenance, pass/fail checks, report-ready captions |

### Figures

| ID | File | Question |
| --- | --- | --- |
| B1 | `b1_boundary_size_shape_by_state.png` | How do field size and shape differ by state? |
| B2 | `b2_area_perimeter_allometry.png` | Which fields deviate from the area–perimeter expectation? |
| B3 | `b3_boundary_metric_correlations.png` | Which shape metrics are redundant, and do states differ? |
| W1 | `w1_seasonal_weather_by_field_year.png` | How do seasonal precipitation and GDD vary by field-year? |
| W2 | `w2_seasonal_timing_frost_precip.png` | When does the season start, end, and deliver rain? |
| W3 | `w3_weather_variance_partition.png` | How much weather variation is state, POWER cell, or year? |
| C1 | `c1_field_year_crop_share.png` | How dominant is the top crop, and where is non-crop area? |
| C2 | `c2_crop_composition_dual_denominator.png` | How does composition change under two denominators? |
| C3 | `c3_cdl_csb_agreement_rotation.png` | Do CDL and CSB agree, and how diverse are rotations? |
| M1 | `m1_field_portfolio_map.png` | Where are the fields, crops, counties, and POWER cells? |

## Analytical Contract

- **30 fields, 150 field-years.** The run fails if either count changes.
- **Official CDL legend.** Class names come from
  `my-farm-advisor/soil/cdl-cropland/src/cdl_class_codes.csv`; unknown codes stay visible as
  `Unknown_<code>` and are never invented or silently dropped.
- **Dual denominators.** `share_of_field` includes all pixels; `share_of_crop_area` divides
  only by mapped crop pixels and is zero for non-crop and unknown classes. Never renormalise
  non-crop or unknown area into crops.
- **POWER cell is the weather unit.** Fields inside one NASA POWER cell share an identical
  daily series. Nebraska's 10 fields share one cell, so Nebraska weather is descriptive only,
  not ten independent samples. The effective weather sample is 40 cell-years (8 cells × 5 years).
- **Descriptive statistics.** Report effect sizes, bootstrap intervals, and rank tests; make no
  causal claims. State contrasts use Kruskal–Wallis plus pairwise Mann–Whitney with Holm
  correction. Diversity vs area uses Spearman rho.
- **Runtime preservation.** The run snapshots `growers/`, `checks/`, `preserved-a1/`, shared
  CDL rasters, and county data before and after; `runtime_unchanged` must pass.
- **Read-only Assignment 1.** The workflow recomputes CDL into `assignment-2/eda/derived/` and
  never writes to Assignment 1 tables or maps.

## Checks

`run_eda.py` writes `checks.json`. A full run must pass all of:

- `30_fields`, `150_field_years`
- `unknown_pixels_zero`
- `dominant_crop_invariant` (same dominant crop under both denominators)
- `cdl_pixel_totals_match_a1`, `cdl_unmapped_pixels_match_a1`
- `weather_within_cell_identical`, `ne_single_cell`
- `boundary_pp_unit_interval`
- `runtime_unchanged`
- `ten_figures`

`run_eda.py --check` verifies stored figure and figure-data hashes. It does not rerun the
analysis.

## Interpretation Notes

- The official legend resolves every formerly unmapped class. The old 0.884% "unmapped"
  splits into 0.684% named non-crop and 0.200% named crop.
- `il-r7` 2024 is the key legend test: 11.66% is code 26 Dbl Crop WinWht/Soybeans (a crop),
  and total named non-crop is 1.22%. It is not residue.
- CDL overall accuracy is about 75–82% for these years (2021 81.6%, 2022 80.9%, 2023 81.6%,
  2024 77.5%, 2025 75.4%), so crop labels carry classification uncertainty.
- CDL and CSB disagree for `ia-r4` (CSB Corn / CDL Soy 96.0%), `ne-r8` (CSB Soy / CDL Corn
  98.4%), and `ne-r9` (CSB Soy / CDL Corn 99.6%). Report both sources; do not pick a winner.
- County spillover is farm-level: `il-r8` primary Ford vs nine Iroquois fields, and `ia-r10`
  primary Humboldt vs nine Kossuth fields. No field straddles a county line by more than 1%.
- All state rasters are 30 m, including 2024 and 2025. Do not describe later years as 10 m.

## File Map

| Path | Purpose |
| --- | --- |
| `src/config.py` | Runtime paths, growers, years, palette, statistical knobs |
| `src/load.py` | Boundaries, counties, weather, official-legend CDL recomputation |
| `src/stats.py` | Bootstrap, permutation, rank tests, kappa, variance partition |
| `src/boundaries.py` | Boundary metrics and B3 analysis |
| `src/weather.py` | Seasonal weather, POWER cell table, W3 analysis |
| `src/cropland.py` | CDL composition, rotation, CSB agreement, reconciliation |
| `src/render_*.py` | Static figure renderers (B, W, C, M) |
| `src/run_eda.py` | Orchestrator, manifest, checks, `--check` |

## Validation

Run the repository validator after structural changes:

```bash
./scripts/validate.sh
```

The CDL legend regression tests are separate:

```bash
python -m unittest discover -s my-farm-advisor/soil/cdl-cropland/tests -v
```
