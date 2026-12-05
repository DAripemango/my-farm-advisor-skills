# Iowa Grower Demo Bundle

Frozen, small, deterministic copy of the validated Iowa grower bundle so the dashboard and
its review do not require the runtime data tree.

Status: **committed after Phase 1 audit approval**. The demo bundle is the default backend
for the Streamlit app and works offline.

When present, this folder contains:

| File | Purpose |
| --- | --- |
| `output/dashboard_bundle.json` | Fields, boundaries, crop history, soil metrics, NDVI scene summaries |
| `output/weather_cells_daily.parquet` | Daily 2021-2025 weather for the three NASA POWER cells |
| `output/ndvi_scenes.parquet` | Sentinel NDVI scene statistics for the three observed fields |
| `output/provenance.json` | Input hashes, query hashes, package versions, access timestamps |
| `output/bundle_audit.md` | Seven-gate soil audit and ten-field coverage table |
| `output/screenshots/` | Phase 3 application captures used by the dashboard README |

The demo provenance replaces the absolute runtime path prefix with
`${DATA_PIPELINE_DATA_ROOT}`. No raster, SDA cache, or raw multi-megabyte report belongs
here.

## Screenshot index

Captured 2026-12-05 from the bundled demo backend at 1600 x 1160. All files are PNG,
under 1 MB each, and live under the repository's permitted `examples/**/output/` location.

| File | View |
| --- | --- |
| `01-grower-overview.png` | Grower Overview: KPIs, 2025 crop mix, SOC vs AWC scatter |
| `02-field-boundaries.png` | Overview map with crop coloring, legend, basemap |
| `03-season-weather.png` | Season & Weather: precipitation, GDD, season table |
| `04-crop-history.png` | Crop History: area by year and field x year heatmap |
| `05-soil-sustainability.png` | Soil & Sustainability: SOC, sensitivity, OM/AWC |
| `06-field-explorer.png` | Field Explorer with `ia-r1` selected |
| `07-ndvi-closeup.png` | `ia-r1` NDVI series, 33 usable scenes |
| `08-missing-ndvi-ia-r10.png` | `ia-r10` explicit **Not observed** state |

The screenshots are documentation, not data. Regenerate the bundle with
`python src/build_bundle.py`; see [`../../GUIDE.md`](../../GUIDE.md).
