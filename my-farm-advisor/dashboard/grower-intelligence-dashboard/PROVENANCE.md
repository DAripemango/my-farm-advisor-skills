# Provenance

Source and license record for the grower intelligence dashboard.

## Repository content

| Item | Origin |
| --- | --- |
| Dashboard code, docs, tests | Original work for the Assignment 4 final project, built on the My Farm Advisor skill conventions |
| Demo bundle under `examples/iowa-grower/output/` | Generated from the runtime data listed below and committed after Phase 1 audit approval; paths sanitized |
| Application screenshots under `examples/iowa-grower/output/screenshots/` | Captured 2026-12-05 from the running app on the bundled backend; documentation only, no source data |

## Data sources

| Dataset | Provider | Access | License / terms |
| --- | --- | --- | --- |
| Field boundaries | USDA Common Land Unit / FIBOA polygons via the existing My Farm Advisor runtime | Runtime, pre-existing | USDA public data; see the runtime provenance record |
| SSURGO soil survey | USDA NRCS Soil Data Access, `https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest` | Live query, cached at build time | USDA public data, no key required |
| SoilGrids 250 m | ISRIC World Soil Information, `https://files.isric.org/soilgrids/latest/data/` | Runtime, pre-existing | CC-BY-4.0 |
| NASA POWER daily weather | NASA Langley POWER, `https://power.larc.nasa.gov/` | Runtime, pre-existing | NASA open data |
| Sentinel-2 L2A | Copernicus / ESA via the existing runtime ingest | Runtime, pre-existing | Copernicus open data |
| USDA CDL | USDA NASS Cropland Data Layer | Runtime, pre-existing | USDA public data |

## Method provenance

- SSURGO queries: map units from `SDA_Get_Mukey_from_intersection_with_WktWgs84`, horizon
  rows filtered to `hzdept_r < 30`, map-unit polygons from the SDA mupolygon service.
- Area weighting: polygons clipped to the field boundary and projected to EPSG:5070
  (CONUS Albers equal-area) for area measurement.
- Organic matter to organic carbon: `SOC = OM / 1.724` (van Bemmelen), with a 2.0
  sensitivity bound.
- Carbon stock: horizon-level `SOC% * bulk density * thickness`, summed over 0-30 cm.
- SoilGrids comparison: modeled `soc` mean is in hg/cdm3 (numerically about g C/kg),
  divided by 10 for SOC percent; `bdod` in Mg/m3 is numerically g/cm3. The comparison is
  computed on the same 0-30 cm layers and labeled modeled, never surveyed.

## Access record

| Date | Action |
| --- | --- |
| 2026-12-04 | Read-only SSURGO audit of all ten Iowa fields; 10/10 fields fully covered |
| 2026-12-04 | Phase 0 scaffold created on `final-project` from `assignment-3` |
| 2026-12-04 | Phase 1 audit approved; demo bundle frozen under `examples/iowa-grower/output/` with sanitized provenance paths |
| 2026-12-04 | Phase 2 five-tab Streamlit app built and smoke-tested on the bundled and runtime backends |
| 2026-12-05 | Phase 3 documentation completed; eight screenshots captured from the bundled app and committed under the permitted example output directory |
| 2026-12-05 | Deployment readiness: root `requirements.txt` and `.streamlit/config.toml` added; Python 3.12 root-entrypoint smoke test passed; no public deployment created |

Per-build access timestamps, query hashes, response hashes, and package versions are
written to `provenance.json` next to the generated bundle.

## Attribution

SSURGO: USDA Natural Resources Conservation Service. SoilGrids: ISRIC World Soil
Information. NASA POWER: NASA Langley Research Center. Sentinel-2: Copernicus/ESA.
CDL: USDA National Agricultural Statistics Service.
