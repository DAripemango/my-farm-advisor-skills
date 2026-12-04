# Dashboard Info

Metric definitions, coverage, and limitations for the grower intelligence dashboard.
The Streamlit interface is a later phase; this file describes the data bundle it will read.

## Grower

| Item | Value |
| --- | --- |
| Grower slug | `ia-assignment-grower` |
| Farm slug | `ia-assignment-grower-iowa` |
| State | Iowa, US |
| Fields | 10 |
| Area | 2,598.4 ha / 6,420.8 acres |

## Data sources

| Layer | Source | Role |
| --- | --- | --- |
| Field boundaries | USDA CSB / FIBOA polygons already in runtime | Geometry and area |
| Soil | USDA NRCS SSURGO via Soil Data Access | Survey-estimated 0-30 cm metrics |
| Soil comparison | ISRIC SoilGrids 250 m (modeled) | Comparison only, three fields |
| Weather | NASA POWER 0.5 degree daily data | Three distinct grid cells |
| Imagery | Sentinel-2 L2A NDVI, SCL-masked | Three of ten fields |
| Crop history | USDA NASS CDL 2021-2025 | Dominant crop and share |
| Rotation outlook | Rule-based heuristic in the runtime table | Labeled heuristic, not a forecast |

## Soil metric definitions

All soil metrics are **survey-estimated** from SSURGO horizon records, not laboratory
measurements, and not evidence of carbon sequestration.

```text
thickness_h = max(0, min(hzdepb_r, 30) - hzdept_r)
SOC%_h      = om_r / 1.724
SOC_h       = SOC%_h * dbthirdbar_r * thickness_h          # t C/ha per horizon
field SOC   = sum over map units and components of weighted SOC_h
```

- `om_r` is organic matter percent, `dbthirdbar_r` is bulk density in g/cm3, and
  `hzdepb_r`/`hzdept_r` are horizon depths in cm.
- The 1.724 divisor is the conventional van Bemmelen organic-matter-to-carbon factor.
  A sensitivity value at 2.0 is published alongside the central estimate.
- Component weights use `comppct_r` normalized within a map unit; map-unit weights use
  clipped polygon area share in EPSG:5070.
- Values missing in a required horizon are excluded and counted. Effective measurement
  coverage is reported per field and metric.
- Thin profiles are used to their actual bottom and flagged; they are never extrapolated
  to 30 cm.

## Coverage and limitations

- Sentinel NDVI exists for `ia-r1`, `ia-r2`, and `ia-r3` only. The other seven fields
  have no NDVI and must render as "not observed".
- Weather is reported for three NASA POWER cells; fields sharing a cell do not have
  independent weather.
- SSURGO is a soil survey, not a per-field sensor reading. Map units are polygons with
  component percentages, so field values are area-weighted estimates.
- The SoilGrids 250 m comparison is modeled, not surveyed. Its `soc` statistic is reported
  in hg/cdm3 (numerically about g C/kg) and is divided by 10 to get SOC percent; `bdod` is
  numerically g/cm3. Only `ia-r1`, `ia-r2`, and `ia-r3` have this comparison.
- SOC stock has no time series. It cannot support a sequestration rate, carbon credit,
  or year-over-year change claim.
- The 2026 crop column is a rotation heuristic, not a planted-crop record.

## AI usage

Filled in the interface phase. Will record which tools and models were used, what was
AI-generated versus verified against data, and which outputs were checked manually.
