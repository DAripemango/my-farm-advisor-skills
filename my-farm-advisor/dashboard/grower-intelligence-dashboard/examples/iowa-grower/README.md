# Iowa Grower Demo Bundle

Frozen, small, deterministic copy of the validated Iowa grower bundle so the dashboard and
its review do not require the runtime data tree.

Status: **not yet committed**. The bundle is copied here only after the Phase 1 soil and
coverage audit is approved.

When present, this folder contains:

| File | Purpose |
| --- | --- |
| `output/dashboard_bundle.json` | Fields, boundaries, crop history, soil metrics, NDVI scene summaries |
| `output/weather_cells_daily.parquet` | Daily 2021-2025 weather for the three NASA POWER cells |
| `output/ndvi_scenes.parquet` | Sentinel NDVI scene statistics for the three observed fields |
| `output/provenance.json` | Input hashes, query hashes, package versions, access timestamps |

Regenerate with `../../GUIDE.md`. No raster or raw multi-megabyte report belongs here.
