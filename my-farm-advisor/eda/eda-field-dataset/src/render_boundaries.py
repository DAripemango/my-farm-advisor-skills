"""B1-B3 static boundary figures."""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from config import STATES
from render_common import (
    apply_style,
    footer,
    panel_tag,
    save_figure,
    state_color,
    write_figure_data,
)


def _jitter(rng, n: int, width: float = 0.16) -> np.ndarray:
    return rng.uniform(-width, width, n)


def _box_strip(ax, metrics: pd.DataFrame, metric: str, ylabel: str, title: str) -> None:
    rng = np.random.default_rng(42)
    positions = np.arange(len(STATES))
    data = [metrics.loc[metrics["state"] == state, metric].to_numpy(dtype=float) for state in STATES]
    boxes = ax.boxplot(
        data,
        positions=positions,
        widths=0.48,
        patch_artist=True,
        showfliers=False,
        medianprops=dict(color="#111827", linewidth=2.0),
        whiskerprops=dict(color="#4B5563", linewidth=1.0),
        capprops=dict(color="#4B5563", linewidth=1.0),
    )
    for patch, state in zip(boxes["boxes"], STATES):
        patch.set_facecolor(state_color(state))
        patch.set_alpha(0.22)
        patch.set_edgecolor(state_color(state))
        patch.set_linewidth(1.2)
    for idx, state in enumerate(STATES):
        values = data[idx]
        ax.scatter(
            positions[idx] + _jitter(rng, len(values)),
            values,
            s=34,
            color=state_color(state),
            edgecolor="white",
            linewidth=0.6,
            zorder=4,
            alpha=0.95,
        )
    state_labels = {"IL": "Illinois", "IA": "Iowa", "NE": "Nebraska"}
    ax.set_xticks(
        positions,
        [
            f"{state}\n{state_labels[state]} (n={len(data[idx])})"
            for idx, state in enumerate(STATES)
        ],
    )
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left")


def render_b1(metrics: pd.DataFrame, paths) -> str:
    apply_style()
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.2), constrained_layout=True)
    _box_strip(axes[0], metrics, "area_ha", "Field area (ha)", "Field size")
    _box_strip(axes[1], metrics, "compactness_pp", "Polsby-Popper compactness", "Field shape")
    axes[1].set_ylim(0, max(0.75, metrics["compactness_pp"].max() + 0.06))
    panel_tag(axes[0], "A")
    panel_tag(axes[1], "B")
    fig.suptitle(
        "B1  Boundary size and shape by state (30 fields, 10 per state)",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    footer(
        fig,
        "Real Assignment 2 boundaries, projected to each field's UTM zone. "
        "Compactness = 4πA/P² (1 = circle). Boxes show quartiles; points are fields.",
        y=-0.08,
    )
    write_figure_data(
        metrics[["field_id", "state", "area_ha", "perimeter_km", "compactness_pp"]],
        paths,
        "b1_boundary_size_shape.csv",
    )
    return save_figure(fig, paths, "b1_boundary_size_shape_by_state.png")


def render_b2(metrics: pd.DataFrame, paths) -> str:
    apply_style()
    fig, ax = plt.subplots(figsize=(10.4, 6.4), constrained_layout=True)
    fit_rows = []
    for state in STATES:
        group = metrics[metrics["state"] == state]
        x = group["area_ha"].to_numpy(dtype=float)
        y = group["perimeter_km"].to_numpy(dtype=float)
        ax.scatter(
            x,
            y,
            s=58,
            color=state_color(state),
            edgecolor="white",
            linewidth=0.8,
            label=f"{state} (n={len(group)})",
            zorder=4,
        )
        if len(group) >= 3:
            coeff = np.polyfit(np.log10(x), np.log10(y), 1)
            grid = np.linspace(x.min() * 0.95, x.max() * 1.05, 100)
            fitted = 10 ** (coeff[1] + coeff[0] * np.log10(grid))
            resid = np.log10(y) - (coeff[1] + coeff[0] * np.log10(x))
            band = 1.96 * float(np.std(resid, ddof=2))
            ax.plot(grid, fitted, color=state_color(state), linewidth=1.8, zorder=3)
            ax.fill_between(
                grid,
                10 ** (np.log10(fitted) - band),
                10 ** (np.log10(fitted) + band),
                color=state_color(state),
                alpha=0.10,
                linewidth=0,
                zorder=1,
            )
            z = (np.log10(y) - (coeff[1] + coeff[0] * np.log10(x))) / (np.std(resid, ddof=2) or 1)
            fit_rows.append(
                {
                    "state": state,
                    "log10_slope": float(coeff[0]),
                    "log10_intercept": float(coeff[1]),
                    "r2": float(1 - np.sum(resid**2) / np.sum((np.log10(y) - np.mean(np.log10(y))) ** 2)),
                }
            )
            for idx, (field_id, zscore) in enumerate(zip(group["field_id"], z)):
                if abs(zscore) >= 1.5:
                    ax.annotate(
                        field_id,
                        (x[idx], y[idx]),
                        textcoords="offset points",
                        xytext=(8, 8 if zscore > 0 else -14),
                        fontsize=7.5,
                        color="#111827",
                        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="#9CA3AF", lw=0.5, alpha=0.9),
                    )
    grid = np.linspace(metrics["area_ha"].min() * 0.9, metrics["area_ha"].max() * 1.05, 100)
    square = 0.4 * np.sqrt(grid)  # 4*sqrt(A_m2) in km
    ax.plot(grid, square, linestyle="--", color="#6B7280", linewidth=1.3, label="square reference")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Field area (ha, log scale)")
    ax.set_ylabel("Field perimeter (km, log scale)")
    ax.set_title("B2  Area-perimeter allometry and elongation outliers", loc="left")
    ax.legend(loc="lower right", ncol=2)
    fig.text(
        0.5,
        -0.05,
        "30 real boundaries; shaded band = 95% residual band of a per-state log-log fit. "
        "Points off the square reference are elongated or have complex edges.",
        ha="center",
        va="top",
        fontsize=7.2,
        color="#4B5563",
    )
    write_figure_data(pd.DataFrame(fit_rows), paths, "b2_boundary_allometry_fits.csv")
    return save_figure(fig, paths, "b2_area_perimeter_allometry.png")


def render_b3(rho: pd.DataFrame, pval: pd.DataFrame, tests: pd.DataFrame, metrics: pd.DataFrame, paths) -> str:
    apply_style()
    fig, axes = plt.subplots(
        1, 2, figsize=(13.6, 6.2), gridspec_kw={"width_ratios": [1.35, 1.0]}, constrained_layout=True
    )
    ax = axes[0]
    labels = [label.replace("_", " ") for label in rho.columns]
    image = ax.imshow(rho.to_numpy(dtype=float), cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(labels)), labels, rotation=35, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.grid(False)
    for i in range(len(labels)):
        for j in range(len(labels)):
            value = rho.iloc[i, j]
            ax.text(
                j,
                i,
                f"{value:.2f}",
                ha="center",
                va="center",
                fontsize=7.5,
                color="white" if abs(value) > 0.55 else "#111827",
            )
    cbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Spearman rho")
    ax.set_title("Shape metrics are correlated but not redundant", loc="left")
    panel_tag(ax, "A")

    ax = axes[1]
    ax.axis("off")
    lines = ["State comparison (Kruskal-Wallis, Holm-adjusted)", ""]
    kw = tests[tests["test"] == "kruskal-wallis"]
    for _, row in kw.iterrows():
        lines.append(
            f"{row['metric']:<18} H={row['statistic']:5.2f}  p={row['p_value']:.3g}  "
            f"p_holm={row['p_holm']:.3g}"
        )
    lines += ["", "Median area / compactness by state", ""]
    for state in STATES:
        sub = metrics[metrics["state"] == state]
        lines.append(
            f"{state}  median area {sub['area_ha'].median():5.1f} ha, "
            f"compactness {sub['compactness_pp'].median():.2f}"
        )
    lines += [
        "",
        "Pairwise Mann-Whitney (Holm) and Cliff's delta",
    ]
    pairwise = tests[(tests["test"].str.startswith("mann-whitney")) & (tests["metric"] == "compactness_pp")]
    for _, row in pairwise.iterrows():
        lines.append(
            f"{row['group_a']} vs {row['group_b']}: p_holm={row['p_holm']:.3g}, "
            f"Cliff d={row['cliffs_delta']:+.2f}"
        )
    lines += [
        "",
        "Reading: NE parcels are smaller and much more compact;",
        "area and perimeter are strongly correlated; compactness",
        "is a distinct shape axis. n=10 per state, so effects,",
        "not significance alone, carry the interpretation.",
    ]
    ax.text(
        0.0,
        0.5,
        "\n".join(lines),
        va="center",
        ha="left",
        fontsize=8.2,
        family="DejaVu Sans Mono",
    )
    ax.set_title("Statistical comparison", loc="left")
    panel_tag(ax, "B")

    fig.suptitle(
        "B3  Boundary comparison and correlation analysis",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    write_figure_data(rho.reset_index().rename(columns={"index": "metric"}), paths, "b3_boundary_correlations_rho.csv")
    write_figure_data(pval.reset_index().rename(columns={"index": "metric"}), paths, "b3_boundary_correlations_p.csv")
    write_figure_data(tests, paths, "b3_boundary_tests.csv")
    return save_figure(fig, paths, "b3_boundary_metric_correlations.png")
