"""Boundary metric derivation and B3 comparison/correlation analysis."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from stats import (
    bootstrap_ci,
    cliffs_delta,
    holm,
    json_safe,
    kruskal,
    pairwise_mannwhitney,
    spearman_matrix,
    state_summary,
)

METRICS = [
    "area_ha",
    "perimeter_km",
    "compactness_pp",
    "aspect_ratio",
    "convex_hull_ratio",
    "bbox_fill_ratio",
]


def derive_boundary_metrics(fields, paths) -> pd.DataFrame:
    columns = [
        "field_id",
        "state",
        "state_name",
        "grower",
        "county",
        "county_primary",
        "county_secondary",
        "county_primary_share",
        "county_secondary_share",
        "county_majority_state",
        "county_spillover",
        "county_straddles",
        "csb_crop",
        *METRICS,
        "vertex_count",
        "mean_edge_m",
        "utm_epsg",
        "area_ha_est",
    ]
    table = fields[columns].copy()
    table["area_vs_est_pct_diff"] = (
        100.0 * (table["area_ha"] - table["area_ha_est"]) / table["area_ha_est"]
    )
    table.to_csv(paths.derived / "boundary_metrics.csv", index=False)
    return table


def analyze_boundaries(fields, paths) -> dict:
    metrics = derive_boundary_metrics(fields, paths)

    kruskal_rows = []
    pairwise_frames = []
    for metric in ["area_ha", "perimeter_km", "compactness_pp", "aspect_ratio"]:
        groups = {
            state: group[metric].to_numpy(dtype=float)
            for state, group in metrics.groupby("state")
        }
        statistic, p_value = kruskal(groups)
        kruskal_rows.append(
            {
                "metric": metric,
                "test": "kruskal-wallis",
                "statistic": statistic,
                "p_value": p_value,
                "n_IL": int(len(groups.get("IL", []))),
                "n_IA": int(len(groups.get("IA", []))),
                "n_NE": int(len(groups.get("NE", []))),
            }
        )
        pairwise = pairwise_mannwhitney(groups, metric=metric)
        if not pairwise.empty:
            pairwise_frames.append(pairwise)

    kruskal_df = pd.DataFrame(kruskal_rows)
    # Holm across the four state-level metric tests.
    kruskal_df["p_holm"] = holm(kruskal_df["p_value"].tolist())
    pairwise_df = pd.concat(pairwise_frames, ignore_index=True) if pairwise_frames else pd.DataFrame()
    tests = pd.concat([kruskal_df, pairwise_df], ignore_index=True, sort=False)
    tests.to_csv(paths.stats / "b3_boundary_tests.csv", index=False)

    summaries = pd.concat(
        [state_summary(metrics, metric) for metric in ["area_ha", "compactness_pp", "aspect_ratio"]],
        ignore_index=True,
    )
    summaries.to_csv(paths.stats / "b3_boundary_state_summary.csv", index=False)

    rho, pval = spearman_matrix(metrics, METRICS)
    rho.to_csv(paths.stats / "b3_boundary_correlations_rho.csv")
    pval.to_csv(paths.stats / "b3_boundary_correlations_p.csv")

    by_state = {}
    for state, group in metrics.groupby("state"):
        by_state[state] = {
            "n": int(len(group)),
            "area_ha_median": float(group["area_ha"].median()),
            "area_ha_ci": bootstrap_ci(group["area_ha"]),
            "compactness_median": float(group["compactness_pp"].median()),
            "compactness_ci": bootstrap_ci(group["compactness_pp"]),
            "perimeter_km_median": float(group["perimeter_km"].median()),
        }

    checks = {
        "n_fields": int(len(metrics)),
        "n_by_state": metrics.groupby("state").size().to_dict(),
        "compactness_range": [
            float(metrics["compactness_pp"].min()),
            float(metrics["compactness_pp"].max()),
        ],
        "aspect_ratio_range": [
            float(metrics["aspect_ratio"].min()),
            float(metrics["aspect_ratio"].max()),
        ],
        "area_vs_est_max_abs_pct_diff": float(metrics["area_vs_est_pct_diff"].abs().max()),
        "all_pp_in_unit_interval": bool(
            ((metrics["compactness_pp"] > 0) & (metrics["compactness_pp"] <= 1)).all()
        ),
        "county_spillover_fields": metrics.loc[
            metrics["county_spillover"],
            ["field_id", "state", "county_primary", "county_majority_state"],
        ].to_dict(orient="records"),
        "county_straddling_fields": metrics.loc[
            metrics["county_straddles"],
            ["field_id", "county_primary", "county_secondary", "county_secondary_share"],
        ].to_dict(orient="records"),
    }
    summary = {
        "analysis": "B3 boundary comparison and correlation",
        "stance": "descriptive; Kruskal-Wallis plus pairwise Mann-Whitney with Holm correction",
        "by_state": by_state,
        "checks": checks,
        "kruskal": kruskal_rows,
    }
    (paths.stats / "b3_boundary_summary.json").write_text(
        json.dumps(json_safe(summary), indent=2), encoding="utf-8"
    )
    return {
        "metrics": metrics,
        "tests": tests,
        "summaries": summaries,
        "rho": rho,
        "pval": pval,
        "summary": summary,
    }
