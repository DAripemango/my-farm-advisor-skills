# Field-Season Storyline (Assignment 3)

Four-panel dashboards for one field-year: Sentinel-2 NDVI, daily precipitation,
daily temperature and extremes, and cumulative growing degree days, all on one
shared March–November axis.

![2024 Corn prototype](report/dashboards/ia-r3_2024_corn.png)

## Selected field-year

Assignment 3 uses **`ia-r3`** in **Kossuth County, Iowa** (267.9 ha, CSB
`191623004195702`), chosen for the best Sentinel-2 coverage of the five-year
window. The prototype is **2024 Corn**, identified from the USDA CDL table
(97.6 % of field pixels). One dashboard is generated for each year; the crop
label is the CDL dominant class for that year, not an assumption:

| Year | CDL crop | CDL share | Usable Sentinel scenes |
| --- | --- | ---:| ---:|
| 2021 | Soybeans | 98.6 % | 9 |
| 2022 | Corn | 98.4 % | 9 |
| 2023 | Soybeans | 98.4 % | 9 |
| 2024 | **Corn** (prototype) | 97.6 % | 9 |
| 2025 | Soybeans | 90.4 % | 8 (one scene cloud/snow-masked) |

## Dashboard files

Each image is standalone and downloadable:

- [`report/dashboards/ia-r3_2021_soybeans.png`](report/dashboards/ia-r3_2021_soybeans.png)
- [`report/dashboards/ia-r3_2022_corn.png`](report/dashboards/ia-r3_2022_corn.png)
- [`report/dashboards/ia-r3_2023_soybeans.png`](report/dashboards/ia-r3_2023_soybeans.png)
- [`report/dashboards/ia-r3_2024_corn.png`](report/dashboards/ia-r3_2024_corn.png)
- [`report/dashboards/ia-r3_2025_soybeans.png`](report/dashboards/ia-r3_2025_soybeans.png)

Generated captions and the input-hash manifest are in
[`report/captions.json`](report/captions.json) and
[`report/manifest.json`](report/manifest.json).

## Inputs

Only approved data-pipeline products are read:

- Sentinel-2 L2A NDVI scenes plus SCL QA rasters (zonal stats inside the field
  boundary). The mixed Sentinel/Landsat composite is not used.
- `daily_weather.csv` from NASA POWER at the field centroid (modelled weather,
  not on-farm measurements).
- USDA CDL year tables for the crop identity and share.

## Panels and rules

1. **Sentinel NDVI** — observations on acquisition dates only. The straight
   guide between dots is not interpolation; no value is invented.
2. **Daily precipitation** — mm day⁻¹, with ≥ 25 mm days emphasised.
3. **Temperature** — Tmin/Tmax band, 0 °C and 30 °C references, frost and heat
   annotations.
4. **Cumulative GDD** — base 10 °C, cap 30 °C, from 1 March, with the 2021–2025
   mean and min–max band for context.

The 2024 NDVI panel adds a muted, labelled 2022 Corn reference. Every dashboard
carries a generated caption and a footer covering the data source, unusable
scenes, the no-interpolation rule, the modelled-weather caveat, the CDL share,
and the GDD formula.

## Rerun

```bash
cd my-farm-advisor/eda/eda-field-season/src
PY=~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python
$PY run_storyline.py --all-years --check      # validate inputs, no rendering
$PY run_storyline.py --all-years --publish    # regenerate the five PNGs
```

Outputs are written to
`${DATA_PIPELINE_DATA_ROOT}/assignment-3/eda-field-season/`; `--publish` copies
the five PNGs into `report/dashboards/` and the metadata into `report/`. Raw
runtime data stays outside Git.

Unit tests:

```bash
cd my-farm-advisor/eda/eda-field-season
~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python -m unittest discover -s tests -v
```

See [`GUIDE.md`](GUIDE.md) for the full contract and [`AGENTS.md`](AGENTS.md)
for local edit scope.
