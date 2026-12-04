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

The demo provenance replaces the absolute runtime path prefix with
`${DATA_PIPELINE_DATA_ROOT}`. No raster, SDA cache, or raw multi-megabyte report belongs
here.
