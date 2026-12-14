"""Weather derivation and W3 grid-aware comparison/variance analysis."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from stats import (
    bootstrap_ci,
    json_safe,
    kruskal,
    spearman_matrix,
    state_summary,
    variance_partition,
)

WEATHER_METRICS = ["precip_mm", "gdd", "tmean_c", "solar_mj", "rh_pct", "wind_ms"]


def build_cell_table(seasonal: pd.DataFrame, daily: pd.DataFrame, paths) -> pd.DataFrame:
    cells = (
        seasonal.groupby(["state", "grid_key", "grid_label"], as_index=False)
        .agg(
            n_fields=("field_id", "nunique"),
            fields=("field_id", lambda values: ",".join(sorted(values))),
        )
        .sort_values(["state", "grid_key"])
    )
    cells.to_csv(paths.derived / "power_grid_cells.csv", index=False)
    return cells


def analyze_weather(seasonal: pd.DataFrame, daily: pd.DataFrame, paths) -> dict:
    seasonal = seasonal.sort_values(["state", "field_id", "year"]).reset_index(drop=True)
    seasonal.to_csv(paths.derived / "weather_seasonal.csv", index=False)
    cells = build_cell_table(seasonal, daily, paths)

    # Cell-year is the effective weather sample: fields in one POWER cell share
    # an identical series, so they are not independent observations.
    cell_year = (
        seasonal.groupby(["state", "grid_key", "grid_label", "year"], as_index=False)
        .agg(
            precip_mm=("precip_mm", "mean"),
            gdd=("gdd", "mean"),
            tmean_c=("tmean_c", "mean"),
            solar_mj=("solar_mj", "mean"),
            rh_pct=("rh_pct", "mean"),
            wind_ms=("wind_ms", "mean"),
            last_spring_frost_doy=("last_spring_frost_doy", "mean"),
            first_fall_frost_doy=("first_fall_frost_doy", "mean"),
            n_fields=("field_id", "nunique"),
        )
        .sort_values(["state", "grid_key", "year"])
    )
    cell_year.to_csv(paths.derived / "weather_cell_year.csv", index=False)

    variance = pd.concat(
        [
            variance_partition(seasonal, "precip_mm"),
            variance_partition(seasonal, "gdd"),
        ],
        ignore_index=True,
    )
    variance.to_csv(paths.stats / "w3_weather_variance_partition.csv", index=False)

    # Exploratory year contrast per state, only where >=2 cells exist.
    test_rows = []
    for state, group in cell_year.groupby("state"):
        n_cells = int(group["grid_key"].nunique())
        for metric in ["precip_mm", "gdd"]:
            if n_cells < 2:
                test_rows.append(
                    {
                        "state": state,
                        "metric": metric,
                        "test": "not_run",
                        "n_cells": n_cells,
                        "statistic": np.nan,
                        "p_value": np.nan,
                        "note": "single POWER cell; year contrast is descriptive only",
                    }
                )
                continue
            groups = {
                str(int(year)): values[metric].to_numpy(dtype=float)
                for year, values in group.groupby("year")
            }
            statistic, p_value = kruskal(groups)
            test_rows.append(
                {
                    "state": state,
                    "metric": metric,
                    "test": "kruskal-wallis across years (cell means)",
                    "n_cells": n_cells,
                    "statistic": statistic,
                    "p_value": p_value,
                    "note": "exploratory; n=5 years per cell",
                }
            )
    tests = pd.DataFrame(test_rows)
    tests.to_csv(paths.stats / "w3_weather_tests.csv", index=False)

    rho, pval = spearman_matrix(cell_year, WEATHER_METRICS)
    rho.to_csv(paths.stats / "w3_weather_correlations_rho.csv")
    pval.to_csv(paths.stats / "w3_weather_correlations_p.csv")
    cell_summary = pd.concat(
        [state_summary(cell_year, metric) for metric in ["precip_mm", "gdd"]],
        ignore_index=True,
    )
    cell_summary.to_csv(paths.stats / "w3_weather_cell_summary.csv", index=False)

    # Verify the grid assignment reproduces identical within-cell series.
    variable_cols = [
        "T2M",
        "T2M_MAX",
        "T2M_MIN",
        "PRECTOTCORR",
        "ALLSKY_SFC_SW_DWN",
        "RH2M",
        "WS10M",
    ]
    within_cell_nunique = (
        daily.groupby(["grid_key", "date"])[variable_cols].nunique().max().max()
    )
    checks = {
        "n_fields": int(seasonal["field_id"].nunique()),
        "n_field_years": int(len(seasonal)),
        "n_power_cells": int(cells.shape[0]),
        "cells_by_state": cells.groupby("state").size().to_dict(),
        "fields_by_cell": cells.set_index("grid_key")["n_fields"].to_dict(),
        "within_cell_max_distinct_values": int(within_cell_nunique),
        "within_cell_identical": bool(within_cell_nunique <= 1),
        "ne_single_cell": bool(
            cells.loc[cells["state"] == "NE", "grid_key"].nunique() == 1
        ),
        "seasonal_ranges": {
            state: {
                "precip_mm": [
                    float(group["precip_mm"].min()),
                    float(group["precip_mm"].max()),
                ],
                "gdd": [float(group["gdd"].min()), float(group["gdd"].max())],
            }
            for state, group in seasonal.groupby("state")
        },
        "effective_weather_n": int(cell_year["grid_key"].nunique() * cell_year["year"].nunique()),
    }
    summary = {
        "analysis": "W3 weather grid-aware variance and correlation",
        "stance": (
            "POWER cell is the inference unit; Nebraska's 10 fields share one cell "
            "and are treated descriptively, not as 10 independent weather samples"
        ),
        "checks": checks,
        "cells": cells.to_dict(orient="records"),
        "variance_partition": variance.to_dict(orient="records"),
        "cell_year_correlations": {
            "rho": rho.round(4).to_dict(),
            "p_value": pval.round(6).to_dict(),
        },
    }
    (paths.stats / "w3_weather_summary.json").write_text(
        json.dumps(json_safe(summary), indent=2), encoding="utf-8"
    )
    return {
        "seasonal": seasonal,
        "cells": cells,
        "cell_year": cell_year,
        "variance": variance,
        "tests": tests,
        "rho": rho,
        "pval": pval,
        "summary": summary,
    }
