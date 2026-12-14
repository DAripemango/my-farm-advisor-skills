"""C1-C3 static CDL/cropland figures."""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from config import CROP_COLORS, STATES, field_sort_key
from render_common import apply_style, crop_color, footer, panel_tag, save_figure, state_color, write_figure_data

BUCKETS = ["Corn", "Soybeans", "Other crop", "Non-crop", "Unknown"]
STATE_LABELS = {"IL": "Illinois", "IA": "Iowa", "NE": "Nebraska"}


def render_c1(dominant: pd.DataFrame, paths) -> str:
    apply_style()
    order = sorted(dominant["field_id"].unique(), key=field_sort_key)
    share = dominant.pivot_table(
        index="field_id", columns="year", values="dominant_share_of_field", aggfunc="mean"
    ).reindex(order)
    residue = dominant.pivot_table(
        index="field_id",
        columns="year",
        values="residue_share_of_field",
        aggfunc="mean",
    ).reindex(order)
    names = dominant.pivot_table(
        index="field_id", columns="year", values="dominant_crop", aggfunc="first"
    ).reindex(order)

    fig, axes = plt.subplots(
        1, 2, figsize=(15.8, 9.6), gridspec_kw={"width_ratios": [3.4, 1.0]}, constrained_layout=True
    )
    ax = axes[0]
    image = ax.imshow(share.to_numpy(dtype=float), aspect="auto", cmap="YlGnBu", vmin=50, vmax=100)
    ax.set_xticks(range(share.shape[1]), [str(year) for year in share.columns])
    ax.set_yticks(range(share.shape[0]), share.index, fontsize=7.2)
    ax.grid(False)
    for i in range(share.shape[0]):
        for j in range(share.shape[1]):
            value = share.iloc[i, j]
            name = str(names.iloc[i, j])
            letter = "C" if name == "Corn" else "S" if name == "Soybeans" else name[:1]
            if np.isfinite(value):
                ax.text(
                    j,
                    i,
                    f"{letter} {value:.0f}",
                    ha="center",
                    va="center",
                    fontsize=6.1,
                    color="white" if value > 88 else "#111827",
                )
            res = residue.iloc[i, j]
            if np.isfinite(res) and res >= 3.0:
                ax.add_patch(
                    Rectangle(
                        (j - 0.5, i - 0.5),
                        1,
                        1,
                        fill=False,
                        edgecolor="#B91C1C",
                        linewidth=1.4,
                        zorder=5,
                    )
                )
    for state in STATES:
        rows = [idx for idx, fid in enumerate(order) if fid.startswith(state.lower())]
        if rows:
            ax.axhline(min(rows) - 0.5, color="#111827", linewidth=1.2)
    ax.axhline(len(order) - 0.5, color="#111827", linewidth=1.2)
    cbar = fig.colorbar(image, ax=ax, fraction=0.026, pad=0.02)
    cbar.set_label("Dominant crop share of field (%)")
    ax.set_title(
        "Dominant crop share by field and year "
        "(C = Corn, S = Soybeans; red box = non-crop + unknown \u2265 3%)",
        loc="left",
    )
    panel_tag(ax, "A")

    ax = axes[1]
    top = dominant.sort_values("residue_share_of_field", ascending=False).head(11)
    labels = [f"{row.field_id} {int(row.year)}" for row in top.itertuples()]
    colors = [state_color(row.state) for row in top.itertuples()]
    ax.barh(range(len(top))[::-1], top["residue_share_of_field"], color=colors, height=0.62)
    ax.set_yticks(range(len(top))[::-1], labels, fontsize=7.4)
    ax.set_xlabel("Non-crop + unknown share of field (%)")
    ax.set_title("Largest non-crop + unknown field-years", loc="left")
    for idx, value in enumerate(top["residue_share_of_field"]):
        ax.text(value + 0.15, len(top) - 1 - idx, f"{value:.1f}%", va="center", fontsize=7)
    ax.set_xlim(0, max(7.0, top["residue_share_of_field"].max() * 1.35))
    panel_tag(ax, "B")

    fig.suptitle(
        "C1  Dominance is stable; non-crop + unknown area is real but concentrated",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    footer(
        fig,
        "Official USDA CDL legend, 30 m state rasters, 2021-2025. Non-crop + unknown = named non-crop classes plus truly unmapped pixels;\n"
        "it is shown, never renormalised into the dominant crop. il-r7 2024 is 11.7% code 26 (Dbl Crop WinWht/Soybeans), a crop, plus 1.2% non-crop in total.",
        y=-0.05,
    )
    write_figure_data(
        dominant[
            [
                "field_id",
                "state",
                "year",
                "dominant_crop",
                "dominant_share_of_field",
                "noncrop_share_of_field",
                "unknown_share_of_field",
                "residue_share_of_field",
            ]
        ],
        paths,
        "c1_field_year_dominant.csv",
    )
    return save_figure(fig, paths, "c1_field_year_crop_share.png")


def render_c2(state_year: pd.DataFrame, paths) -> str:
    apply_style()
    data = state_year.copy()
    data["label"] = data["state"] + " " + data["year"].astype(str)
    x = np.arange(len(data))
    fig, axes = plt.subplots(1, 2, figsize=(15.4, 6.8), sharey=True, constrained_layout=False)
    fig.subplots_adjust(left=0.06, right=0.99, top=0.86, bottom=0.27, wspace=0.10)

    for ax, suffix, title, tag in [
        (axes[0], "share_of_field", "Share of all field pixels", "A"),
        (axes[1], "share_of_crop_area", "Share of mapped crop area", "B"),
    ]:
        bottom = np.zeros(len(data))
        for bucket in BUCKETS:
            values = data[f"{bucket}_{suffix}"].to_numpy(dtype=float)
            ax.bar(x, values, bottom=bottom, color=crop_color(bucket), width=0.82, label=bucket)
            bottom += values
        ax.set_xticks(x, data["label"], rotation=60, ha="right", fontsize=7)
        ax.set_ylim(0, 100)
        ax.set_ylabel("Percent")
        ax.set_title(title, loc="left")
        panel_tag(ax, tag)
        for state in STATES:
            positions = np.where(data["state"].to_numpy() == state)[0]
            if positions.size:
                ax.axvline(positions.min() - 0.5, color="#6B7280", linewidth=0.9, linestyle=":")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.955),
        ncol=5,
        fontsize=7.5,
    )
    fig.suptitle(
        "C2  CDL composition under two denominators: field area vs mapped crop area",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        y=0.985,
        ha="left",
    )
    footer(
        fig,
        "Left includes named non-crop and unknown pixels (sums to 100% of field). Right divides only by mapped crop pixels;\n"
        "non-crop and unknown are 0 there. The left panel is the honest denominator for non-crop-aware reporting.",
        y=0.055,
    )
    write_figure_data(data, paths, "c2_state_year_composition.csv")
    return save_figure(fig, paths, "c2_crop_composition_dual_denominator.png")


def render_c3(analysis: dict, paths) -> str:
    apply_style()
    confusion = analysis["confusion"]
    labels = ["Corn", "Soybeans", "Other crop"]
    matrix = np.zeros((len(labels), len(labels)), dtype=int)
    for _, row in confusion.iterrows():
        matrix[labels.index(row["csb_class"]), labels.index(row["cdl_class"])] = int(row["count"])

    transition = analysis["transition_counts"]
    from_labels = sorted(set(transition["from_crop"]) | set(transition["to_crop"]))
    to_labels = sorted(set(transition["to_crop"]) | set(transition["from_crop"]))
    tmatrix = np.zeros((len(from_labels), len(to_labels)), dtype=int)
    for _, row in transition.iterrows():
        tmatrix[from_labels.index(row["from_crop"]), to_labels.index(row["to_crop"])] = int(row["count"])

    diversity = analysis["diversity"]
    kappa = analysis["summary"]["checks"]["csb_agreement"]["cohen_kappa"]
    kappa_ci = analysis["summary"]["checks"]["csb_agreement"]["cohen_kappa_ci95"]
    rho = float(diversity["spearman_rho"].iloc[0])
    p_value = float(diversity["spearman_p"].iloc[0])

    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.6), constrained_layout=True)

    ax = axes[0]
    image = ax.imshow(matrix, cmap="Blues", vmin=0, vmax=max(matrix.max(), 1))
    ax.set_xticks(range(len(labels)), labels, rotation=25, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("CDL 2025 dominant class")
    ax.set_ylabel("FIBOA CSB crop label")
    ax.grid(False)
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(
                j,
                i,
                str(matrix[i, j]),
                ha="center",
                va="center",
                fontsize=11,
                fontweight="bold",
                color="white" if matrix[i, j] > matrix.max() * 0.55 else "#111827",
            )
    ax.set_title("CDL vs CSB (2025)", loc="left")
    ax.text(
        0.98,
        1.02,
        f"kappa={kappa:.2f} [{kappa_ci[0]:.2f}, {kappa_ci[1]:.2f}]",
        transform=ax.transAxes,
        fontsize=8,
        ha="right",
        va="bottom",
    )
    panel_tag(ax, "A")

    ax = axes[1]
    image = ax.imshow(tmatrix, cmap="Greens", vmin=0, vmax=max(tmatrix.max(), 1))
    ax.set_xticks(range(len(to_labels)), to_labels, rotation=25, ha="right")
    ax.set_yticks(range(len(from_labels)), from_labels)
    ax.set_xlabel("Next-year dominant crop")
    ax.set_ylabel("Current-year dominant crop")
    ax.grid(False)
    for i in range(len(from_labels)):
        for j in range(len(to_labels)):
            ax.text(
                j,
                i,
                str(tmatrix[i, j]),
                ha="center",
                va="center",
                fontsize=11,
                fontweight="bold",
                color="white" if tmatrix[i, j] > tmatrix.max() * 0.55 else "#111827",
            )
    ax.set_title("Year-to-year transitions", loc="left")
    panel_tag(ax, "B")

    ax = axes[2]
    for state in STATES:
        sub = diversity[diversity["state"] == state]
        ax.scatter(
            sub["area_ha"],
            sub["shannon_diversity"],
            s=60,
            color=state_color(state),
            edgecolor="white",
            linewidth=0.7,
            label=f"{state} (n={len(sub)})",
            zorder=4,
        )
    for _, row in diversity.iterrows():
        if row["n_distinct_crops"] > 2:
            ax.annotate(
                row["field_id"],
                (row["area_ha"], row["shannon_diversity"]),
                textcoords="offset points",
                xytext=(5, 5),
                fontsize=7,
                color="#111827",
            )
    ax.set_xlabel("Field area (ha)")
    ax.set_ylabel("Shannon diversity of dominant crops")
    ax.set_title("Rotation diversity vs field size", loc="left")
    ax.legend(loc="lower right", fontsize=7)
    panel_tag(ax, "C")

    fig.suptitle(
        "C3  Crop-history comparison: CDL vs CSB, transitions, and rotation diversity",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    footer(
        fig,
        "CSB is an independent FIBOA field label; CDL is the annual 30 m classification. Kappa CI bootstraps fields (2,000 draws).\n"
        f"Diversity vs area: Spearman rho={rho:+.2f}, p={p_value:.3f}, n=30. No causal claim is made.\n"
        "Diversity is over the five year-to-year dominant crops.",
        y=-0.14,
    )
    write_figure_data(confusion, paths, "c3_cdl_csb_confusion.csv")
    write_figure_data(transition, paths, "c3_crop_transitions.csv")
    write_figure_data(diversity, paths, "c3_diversity_area.csv")
    return save_figure(fig, paths, "c3_cdl_csb_agreement_rotation.png")
