# Iowa Grower Bundle Audit

Generated: 2026-12-04T17:56:46Z

## Soil-method validation gate

| # | Check | Result | Summary |
| --- | --- | --- | --- |
| 1 | horizon_overlap_0_30_cm | **PASS** | Every used horizon was clipped to 0-30 cm; no negative thickness; thin profiles reported. |
| 2 | organic_matter_to_carbon | **PASS** | SOC = OM / 1.724 central estimate with a 2.0 sensitivity bound; labeled survey-estimated. |
| 3 | bulk_density_units | **PASS** | dbthirdbar_r treated as g/cm3; values 0.2-2.0 accepted; sub-0.8 organic horizons flagged. |
| 4 | missing_value_exclusions | **PASS** | Missing horizon values are excluded and counted; effective SOC coverage must stay >= 95%. |
| 5 | component_weighting | **PASS** | comppct_r normalized within map unit; field weights sum to 1; dominant-only differs <= 5%. |
| 6 | polygon_area_coverage | **PASS** | Clipped SSURGO polygons cover >= 99% of each field area with <= 1% overlap. |
| 7 | reproducibility | **PASS** | Payload rebuilt from cached SDA responses and compared; timestamps excluded. |

## Field audit

| Field | ha | Crop 2025 | SOC t C/ha | Low band | OM % | AWC in | MUs | Area cov. | SOC cov. | AWC cov. | NDVI |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| ia-r1 | 353.3 | Soybeans | 122.1 | 105.2 | 6.59 | 2.38 | 19 | 100.00% | 100.0% | 100.0% | yes |
| ia-r2 | 296.0 | Corn | 125.1 | 107.8 | 6.92 | 2.24 | 13 | 100.00% | 100.0% | 100.0% | yes |
| ia-r3 | 267.9 | Soybeans | 121.6 | 104.9 | 6.8 | 2.43 | 31 | 100.00% | 100.0% | 100.0% | yes |
| ia-r4 | 262.3 | Corn | 139.3 | 120.1 | 7.01 | 2.43 | 13 | 100.00% | 100.0% | 100.0% | no |
| ia-r5 | 244.5 | Soybeans | 119.3 | 102.8 | 6.67 | 2.39 | 17 | 100.00% | 100.0% | 100.0% | no |
| ia-r6 | 241.1 | Soybeans | 121.3 | 104.6 | 6.2 | 2.3 | 22 | 100.00% | 100.0% | 100.0% | no |
| ia-r7 | 240.9 | Soybeans | 117.1 | 101.0 | 6.07 | 2.21 | 9 | 100.00% | 100.0% | 100.0% | no |
| ia-r8 | 234.5 | Corn | 133.6 | 115.1 | 7.61 | 2.42 | 21 | 100.00% | 100.0% | 100.0% | no |
| ia-r9 | 229.0 | Soybeans | 134.4 | 115.8 | 6.42 | 2.5 | 13 | 100.00% | 100.0% | 100.0% | no |
| ia-r10 | 228.9 | Corn | 112.8 | 97.3 | 5.64 | 2.29 | 11 | 100.00% | 100.0% | 100.0% | no |

## Grower totals

- Fields: 10
- Area: 2,598.4 ha / 6,420.8 acres
- Area-weighted SOC: 124.6 t C/ha (sensitivity 107.4)
- Total SOC stock 0-30 cm: 323,849 t C
- NDVI observed fields: 3 / 10
- Weather cells: 3

Soil metrics are survey-estimated from SSURGO map units. They are not measured
sequestration and cannot support a carbon-credit or year-over-year change claim.
