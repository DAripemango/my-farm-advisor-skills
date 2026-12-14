"""CDL composition, rotation, CSB agreement, and reconciliation analyses."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from config import PERMUTATION_N, RANDOM_SEED
from load import dominant_crop
from stats import (
    cliffs_delta,
    cohen_kappa,
    holm,
    json_safe,
    kruskal,
    pairwise_mannwhitney,
    shannon,
)

STALE_LEGEND_CODES = {0, 1, 5, 24, 28, 36, 38, 43, 61, 63, 176}
CROP_BUCKETS = ["Corn", "Soybeans", "Other crop", "Non-crop", "Unknown"]


def bucket_crop(name: str) -> str:
    if name == "Corn":
        return "Corn"
    if name == "Soybeans":
        return "Soybeans"
    return "Other crop"


def reconcile_with_a1(composition: pd.DataFrame, totals: pd.DataFrame, a1: pd.DataFrame, residue: pd.DataFrame, paths) -> tuple[pd.DataFrame, dict]:
    """Compare official-legend recomputation to Assignment 1 pixel accounting."""
    if a1.empty or residue.empty:
        return pd.DataFrame(), {"available": False}
    a1_counts = (
        a1.groupby(["field_id", "year", "crop_code"], as_index=False)["pixel_count"]
        .sum()
        .rename(columns={"pixel_count": "a1_pixels"})
    )
    ours = composition[["field_id", "year", "crop_code", "pixel_count"]].rename(
        columns={"pixel_count": "official_pixels"}
    )
    merged = a1_counts.merge(ours, on=["field_id", "year", "crop_code"], how="outer")
    merged[["a1_pixels", "official_pixels"]] = merged[
        ["a1_pixels", "official_pixels"]
    ].fillna(0).astype(int)
    merged["match"] = merged["a1_pixels"] == merged["official_pixels"]
    merged["code_in_stale_legend"] = merged["crop_code"].isin(STALE_LEGEND_CODES)

    rows = []
    for (field_id, year), group in merged.groupby(["field_id", "year"]):
        check = residue[(residue["field_id"] == field_id) & (residue["year"] == year)]
        if check.empty:
            continue
        check_row = check.iloc[0]
        total_official = int(
            totals.loc[
                (totals["field_id"] == field_id) & (totals["year"] == year),
                "total_field_pixels",
            ].sum()
        )
        unmapped_codes = {
            int(code)
            for code in str(check_row.get("unmapped_codes", "")).split(";")
            if str(code).strip().isdigit()
        }
        official_unmapped = int(
            group.loc[group["crop_code"].isin(unmapped_codes), "official_pixels"].sum()
        )
        legend_pixels = int(
            group.loc[group["code_in_stale_legend"], "official_pixels"].sum()
        )
        common = group[group["code_in_stale_legend"]]
        mismatch_count = int((~common["match"]).sum())
        rows.append(
            {
                "field_id": field_id,
                "year": int(year),
                "raster_pixels": int(check_row["raster_pixels"]),
                "official_total_pixels": total_official,
                "pixel_total_match": total_official == int(check_row["raster_pixels"]),
                "a1_legend_pixels": int(check_row["legend_pixels"]),
                "official_legend_pixels": legend_pixels,
                "legend_pixels_match": legend_pixels == int(check_row["legend_pixels"]),
                "a1_unmapped_pixels": int(check_row["unmapped_pixels"]),
                "official_unmapped_pixels": official_unmapped,
                "unmapped_pixels_match": official_unmapped == int(check_row["unmapped_pixels"]),
                "a1_row_code_mismatches": mismatch_count,
                "stale_legend_rows_repaired": int(
                    group[
                        group["crop_code"].isin({28, 36, 38, 43, 63})
                    ].shape[0]
                ),
            }
        )
    reconciliation = pd.DataFrame(rows).sort_values(["field_id", "year"])
    reconciliation.to_csv(paths.derived / "cdl_reconciliation.csv", index=False)
    summary = {
        "available": True,
        "field_years": int(len(reconciliation)),
        "pixel_totals_match": bool(reconciliation["pixel_total_match"].all()),
        "legend_pixel_totals_match": bool(reconciliation["legend_pixels_match"].all()),
        "unmapped_pixel_totals_match": bool(reconciliation["unmapped_pixels_match"].all()),
        "a1_row_code_mismatches": int(reconciliation["a1_row_code_mismatches"].sum()),
        "max_abs_pixel_delta": int(
            (reconciliation["official_total_pixels"] - reconciliation["raster_pixels"]).abs().max()
        ),
    }
    return reconciliation, summary


def build_state_year_composition(composition: pd.DataFrame, paths) -> pd.DataFrame:
    buckets = composition.copy()
    buckets["bucket"] = np.where(
        buckets["category"] == "unknown",
        "Unknown",
        np.where(
            buckets["is_crop"] == 1,
            buckets["crop_name"].map(bucket_crop),
            "Non-crop",
        ),
    )
    agg = (
        buckets.groupby(["state", "year", "bucket"], as_index=False)["pixel_count"]
        .sum()
        .pivot(index=["state", "year"], columns="bucket", values="pixel_count")
        .fillna(0)
        .reset_index()
    )
    for bucket in CROP_BUCKETS:
        if bucket not in agg.columns:
            agg[bucket] = 0
    agg = agg[["state", "year", *CROP_BUCKETS]]
    agg["total_field_pixels"] = agg[CROP_BUCKETS].sum(axis=1)
    agg["total_crop_pixels"] = agg[["Corn", "Soybeans", "Other crop"]].sum(axis=1)
    for bucket in CROP_BUCKETS:
        agg[f"{bucket}_share_of_field"] = np.where(
            agg["total_field_pixels"] > 0,
            100.0 * agg[bucket] / agg["total_field_pixels"],
            0.0,
        )
        # The crop-area denominator is defined on mapped crop only.  Non-crop
        # and unknown pixels are outside it, so their crop-area share is zero
        # by construction, not renormalised into the crops.
        agg[f"{bucket}_share_of_crop_area"] = np.where(
            agg["total_crop_pixels"] > 0,
            100.0 * agg[bucket] / agg["total_crop_pixels"],
            0.0,
        )
        if bucket in {"Non-crop", "Unknown"}:
            agg[f"{bucket}_share_of_crop_area"] = 0.0
    agg.to_csv(paths.derived / "cdl_state_year_composition.csv", index=False)
    return agg


def analyze_cropland(
    composition: pd.DataFrame,
    totals: pd.DataFrame,
    fields,
    a1: pd.DataFrame,
    residue: pd.DataFrame,
    paths,
) -> dict:
    composition.to_csv(paths.derived / "cdl_composition_official.csv", index=False)
    dominant = dominant_crop(composition)
    dominant.to_csv(paths.derived / "cdl_dominant_by_field_year.csv", index=False)
    state_year = build_state_year_composition(composition, paths)

    # Rotation transitions and sequences.
    transitions = []
    sequences = []
    for field_id, group in dominant.groupby("field_id"):
        ordered = group.sort_values("year")
        state = str(ordered["state"].iloc[0])
        names = ordered["dominant_crop"].tolist()
        years = ordered["year"].tolist()
        for idx in range(len(names) - 1):
            transitions.append(
                {
                    "field_id": field_id,
                    "state": state,
                    "from_year": int(years[idx]),
                    "to_year": int(years[idx + 1]),
                    "from_crop": names[idx],
                    "to_crop": names[idx + 1],
                }
            )
        sequences.append(
            {
                "field_id": field_id,
                "state": state,
                "sequence": " -> ".join(names),
                "n_years": len(names),
                "n_distinct_crops": len(set(names)),
                "rotation": " / ".join(dict.fromkeys(names)),
            }
        )
    transition_df = pd.DataFrame(transitions)
    transition_df.to_csv(paths.derived / "cdl_transitions.csv", index=False)
    transition_counts = (
        transition_df.groupby(["from_crop", "to_crop"], as_index=False)
        .size()
        .rename(columns={"size": "count"})
    )
    transition_counts.to_csv(paths.stats / "c3_crop_transitions.csv", index=False)
    sequences_df = pd.DataFrame(sequences).sort_values(["state", "field_id"])
    sequences_df.to_csv(paths.derived / "cdl_rotation_sequences.csv", index=False)

    # CSB vs CDL 2025 agreement.
    cdl_2025 = dominant[dominant["year"] == 2025][["field_id", "dominant_crop"]].copy()
    csb = fields[["field_id", "state", "csb_crop"]].copy()
    agreement = csb.merge(cdl_2025, on="field_id", how="inner")
    agreement["csb_class"] = agreement["csb_crop"].map(bucket_crop)
    agreement["cdl_class"] = agreement["dominant_crop"].map(bucket_crop)
    agreement["agree"] = agreement["csb_class"] == agreement["cdl_class"]
    labels = ["Corn", "Soybeans", "Other crop"]
    confusion = pd.DataFrame(
        [
            {
                "csb_class": left,
                "cdl_class": right,
                "count": int(
                    ((agreement["csb_class"] == left) & (agreement["cdl_class"] == right)).sum()
                ),
            }
            for left in labels
            for right in labels
        ]
    )
    confusion.to_csv(paths.stats / "c3_cdl_csb_confusion.csv", index=False)
    kappa = cohen_kappa(agreement["csb_class"], agreement["cdl_class"])
    rng = np.random.default_rng(RANDOM_SEED)
    kappa_draws = []
    for _ in range(2000):
        idx = rng.integers(0, len(agreement), len(agreement))
        sample = agreement.iloc[idx]
        value = cohen_kappa(sample["csb_class"], sample["cdl_class"])
        if np.isfinite(value):
            kappa_draws.append(value)
    kappa_ci = (
        [float(np.percentile(kappa_draws, 2.5)), float(np.percentile(kappa_draws, 97.5))]
        if kappa_draws
        else [None, None]
    )
    disagreements = agreement.loc[~agreement["agree"], ["field_id", "csb_crop", "dominant_crop"]]
    disagreements.to_csv(paths.stats / "c3_cdl_csb_disagreements.csv", index=False)

    # Corn share by state (field-level mean across years; cluster-aware).
    corn = composition[composition["crop_code"] == 1][
        ["field_id", "state", "year", "share_of_field"]
    ].copy()
    corn_field = (
        corn.groupby(["field_id", "state"], as_index=False)["share_of_field"]
        .mean()
        .rename(columns={"share_of_field": "mean_corn_share_of_field"})
    )
    corn_field.to_csv(paths.stats / "c3_corn_share_by_field.csv", index=False)
    groups = {
        state: group["mean_corn_share_of_field"].to_numpy(dtype=float)
        for state, group in corn_field.groupby("state")
    }
    kw_stat, kw_p = kruskal(groups)
    pairwise = pairwise_mannwhitney(groups, metric="mean_corn_share_of_field")
    corn_tests = pd.concat(
        [
            pd.DataFrame(
                [
                    {
                        "metric": "mean_corn_share_of_field",
                        "test": "kruskal-wallis",
                        "statistic": kw_stat,
                        "p_value": kw_p,
                    }
                ]
            ),
            pairwise,
        ],
        ignore_index=True,
        sort=False,
    )
    corn_tests["p_holm"] = holm(corn_tests["p_value"].tolist())
    corn_tests.to_csv(paths.stats / "c3_corn_share_tests.csv", index=False)

    # Rotation diversity vs field size.
    diversity_rows = []
    for field_id, group in dominant.groupby("field_id"):
        counts = group["dominant_crop"].value_counts().to_dict()
        diversity_rows.append(
            {
                "field_id": field_id,
                "state": str(group["state"].iloc[0]),
                "shannon_diversity": shannon(counts.values()),
                "n_distinct_crops": len(counts),
                "dominant_sequence": " -> ".join(group.sort_values("year")["dominant_crop"]),
            }
        )
    diversity = pd.DataFrame(diversity_rows).merge(
        fields[["field_id", "area_ha"]], on="field_id", how="left"
    )
    from scipy import stats as scipy_stats

    rho, p_value = scipy_stats.spearmanr(
        diversity["area_ha"], diversity["shannon_diversity"]
    )
    diversity["spearman_rho"] = float(rho)
    diversity["spearman_p"] = float(p_value)
    diversity.to_csv(paths.stats / "c3_diversity_area.csv", index=False)

    # Sensitivity: dominant crop must not depend on the denominator.
    by_crop_area = (
        composition[composition["is_crop"] == 1]
        .sort_values(
            ["field_id", "year", "share_of_crop_area"], ascending=[True, True, False]
        )
        .groupby(["field_id", "year"], as_index=False)
        .first()
    )
    sensitivity = dominant[
        ["field_id", "year", "dominant_code", "dominant_crop", "dominant_share_of_field"]
    ].merge(
        by_crop_area[["field_id", "year", "crop_code", "crop_name", "share_of_crop_area"]],
        on=["field_id", "year"],
        how="left",
    )
    sensitivity["same_dominant"] = sensitivity["dominant_code"] == sensitivity["crop_code"]
    sensitivity.to_csv(paths.derived / "cdl_denominator_sensitivity.csv", index=False)

    reconciliation, reconciliation_summary = reconcile_with_a1(
        composition, totals, a1, residue, paths
    )

    total_pixels = int(composition["pixel_count"].sum())
    unknown_pixels = int(
        composition.loc[composition["category"] == "unknown", "pixel_count"].sum()
    )
    min_dominant = float(dominant["dominant_share_of_field"].min())
    max_residue = dominant.loc[
        dominant["residue_share_of_field"].idxmax()
    ]
    ilr7 = dominant[(dominant["field_id"] == "il-r7") & (dominant["year"] == 2024)]
    ilr7_detail = (
        {
            "noncrop_share_of_field": float(ilr7["noncrop_share_of_field"].iloc[0]),
            "unknown_share_of_field": float(ilr7["unknown_share_of_field"].iloc[0]),
            "dominant_crop": str(ilr7["dominant_crop"].iloc[0]),
            "dominant_share_of_field": float(ilr7["dominant_share_of_field"].iloc[0]),
        }
        if not ilr7.empty
        else {}
    )
    checks = {
        "field_years": int(len(dominant)),
        "dominant_crop_counts": dominant["dominant_crop"].value_counts().to_dict(),
        "min_dominant_share_of_field": min_dominant,
        "unknown_pixels": unknown_pixels,
        "unknown_share_of_field_pct": 100.0 * unknown_pixels / total_pixels if total_pixels else None,
        "max_noncrop_plus_unknown_field_year": {
            "field_id": str(max_residue["field_id"]),
            "year": int(max_residue["year"]),
            "noncrop_plus_unknown_share_of_field": float(max_residue["residue_share_of_field"]),
            "noncrop_share_of_field": float(max_residue["noncrop_share_of_field"]),
            "unknown_share_of_field": float(max_residue["unknown_share_of_field"]),
            "dominant_crop": str(max_residue["dominant_crop"]),
        },
        "former_worst_field_year_il_r7_2024": ilr7_detail,
        "denominator_sensitivity_mismatches": int((~sensitivity["same_dominant"]).sum()),
        "dual_denominator_field_year_sums": {
            "share_of_field_max_abs_error": float(
                composition.groupby(["field_id", "year"])["share_of_field"].sum().sub(100).abs().max()
            ),
            "share_of_crop_area_max_abs_error": float(
                composition.groupby(["field_id", "year"])["share_of_crop_area"].sum().sub(100).abs().max()
            ),
        },
        "reconciliation": reconciliation_summary,
        "csb_agreement": {
            "n": int(len(agreement)),
            "agree": int(agreement["agree"].sum()),
            "agreement_pct": float(100.0 * agreement["agree"].mean()),
            "cohen_kappa": kappa,
            "cohen_kappa_ci95": kappa_ci,
            "disagreements": disagreements.to_dict(orient="records"),
        },
        "corn_share_kruskal": {"statistic": kw_stat, "p_value": kw_p},
        "diversity_vs_area_spearman": {"rho": float(rho), "p_value": float(p_value)},
        "rotation_patterns": sequences_df["rotation"].value_counts().to_dict(),
    }
    summary = {
        "analysis": "C3 CDL composition, rotation, and CSB agreement",
        "stance": "descriptive; field-level cluster permutation for state contrasts",
        "checks": checks,
        "state_year_composition": state_year.to_dict(orient="records"),
        "transitions": transition_counts.to_dict(orient="records"),
        "confusion": confusion.to_dict(orient="records"),
    }
    (paths.stats / "c3_cropland_summary.json").write_text(
        json.dumps(json_safe(summary), indent=2), encoding="utf-8"
    )
    return {
        "composition": composition,
        "totals": totals,
        "dominant": dominant,
        "state_year": state_year,
        "transitions": transition_df,
        "transition_counts": transition_counts,
        "sequences": sequences_df,
        "confusion": confusion,
        "agreement": agreement,
        "diversity": diversity,
        "reconciliation": reconciliation,
        "sensitivity": sensitivity,
        "summary": summary,
    }
