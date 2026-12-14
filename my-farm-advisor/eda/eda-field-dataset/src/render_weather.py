"""W1-W3 static weather figures."""

from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from config import SEASON_MONTHS, STATES, field_sort_key
from render_common import apply_style, footer, panel_tag, save_figure, state_color, write_figure_data

YEAR_COLORS = ["#0072B2", "#009E73", "#D55E00", "#CC79A7", "#E69F00"]
STATE_LABELS = {"IL": "Illinois", "IA": "Iowa", "NE": "Nebraska"}
MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _weather_matrix(seasonal: pd.DataFrame, value: str, order: list[str]) -> pd.DataFrame:
    pivot = seasonal.pivot_table(index="field_id", columns="year", values=value, aggfunc="mean")
    return pivot.reindex(order)


def render_w1(seasonal: pd.DataFrame, paths) -> str:
    apply_style()
    meta = seasonal[["field_id", "state", "grid_key"]].drop_duplicates("field_id")
    state_rank = {state: idx for idx, state in enumerate(STATES)}
    grid_lookup = dict(zip(meta["field_id"], meta["grid_key"]))
    state_lookup = dict(zip(meta["field_id"], meta["state"]))
    # Group identical POWER-cell rows together so the heatmap reads as cell
    # blocks rather than interleaved duplicates.
    order = sorted(
        meta["field_id"],
        key=lambda fid: (
            state_rank[state_lookup[fid]],
            grid_lookup[fid],
            field_sort_key(fid),
        ),
    )
    precip = _weather_matrix(seasonal, "precip_mm", order)
    gdd = _weather_matrix(seasonal, "gdd", order)
    fig, axes = plt.subplots(1, 2, figsize=(16.2, 9.4), sharey=True, constrained_layout=True)
    configs = [
        (axes[0], precip, "Seasonal precipitation (mm, Apr-Oct)", "YlGnBu", "A"),
        (axes[1], gdd, "Seasonal GDD (base 10 °C, Apr-Oct)", "OrRd", "B"),
    ]
    for ax, matrix, title, cmap, tag in configs:
        image = ax.imshow(matrix.to_numpy(dtype=float), aspect="auto", cmap=cmap)
        ax.set_xticks(range(matrix.shape[1]), [str(year) for year in matrix.columns])
        ax.set_yticks(range(matrix.shape[0]), matrix.index, fontsize=7.4)
        ax.set_title(title, loc="left")
        ax.grid(False)
        panel_tag(ax, tag)
        for i in range(matrix.shape[0]):
            for j in range(matrix.shape[1]):
                value = matrix.iloc[i, j]
                if np.isfinite(value):
                    ax.text(
                        j,
                        i,
                        f"{value:,.0f}",
                        ha="center",
                        va="center",
                        fontsize=6.2,
                        color="white" if value > np.nanpercentile(matrix.to_numpy(), 65) else "#111827",
                    )
        cbar = fig.colorbar(image, ax=ax, orientation="horizontal", fraction=0.045, pad=0.075)
        cbar.ax.tick_params(labelsize=7)
        cbar.set_label(title, fontsize=8)
        ax.set_xlim(-0.5, 7.6)
        # State and POWER-cell group labels on the right.
        for state in STATES:
            state_rows = [idx for idx, fid in enumerate(order) if fid.startswith(state.lower())]
            if not state_rows:
                continue
            ax.axhline(min(state_rows) - 0.5, color="#111827", linewidth=1.3)
            ax.text(
                6.85,
                np.mean(state_rows),
                STATE_LABELS[state],
                fontsize=9,
                fontweight="bold",
                color=state_color(state),
                va="center",
                ha="center",
            )
            state_data = seasonal[seasonal["state"] == state]
            for grid_key, group in state_data.groupby("grid_key", sort=True):
                rows = [order.index(fid) for fid in group["field_id"].unique() if fid in order]
                if not rows:
                    continue
                label = group["grid_label"].iloc[0]
                ax.text(
                    5.05,
                    np.mean(rows),
                    f"cell {label} · n={len(rows)}",
                    fontsize=6.4,
                    color="#4B5563",
                    va="center",
                )
        ax.axhline(len(order) - 0.5, color="#111827", linewidth=1.3)
    axes[0].set_ylabel("Field (grouped by state and POWER cell)")
    fig.suptitle(
        "W1  Seasonal weather by field and year — identical rows inside a POWER cell",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    footer(
        fig,
        "NASA POWER daily data, Apr-Oct 2021-2025. Rows within a cell are the same series:\n"
        "IL has 4 cells, IA 3, NE 1 (all 10 NE fields). Treat cell, not field, as the weather sample.",
        y=-0.10,
    )
    write_figure_data(
        seasonal[["field_id", "state", "grid_label", "year", "precip_mm", "gdd"]],
        paths,
        "w1_seasonal_weather.csv",
    )
    return save_figure(fig, paths, "w1_seasonal_weather_by_field_year.png")


def render_w2(daily: pd.DataFrame, seasonal: pd.DataFrame, paths) -> str:
    apply_style()
    fig = plt.figure(figsize=(14.4, 7.4), constrained_layout=True)
    grid = fig.add_gridspec(1, 4, width_ratios=[1.0, 1.0, 1.0, 1.25])
    cell_daily = daily.drop_duplicates(["grid_key", "date"])
    monthly = (
        cell_daily[cell_daily["month"].isin(SEASON_MONTHS)]
        .groupby(["state", "grid_key", "year", "month"], as_index=False)["PRECTOTCORR"]
        .sum()
        .groupby(["state", "year", "month"], as_index=False)["PRECTOTCORR"]
        .mean()
    )
    for idx, state in enumerate(STATES):
        ax = fig.add_subplot(grid[0, idx])
        for year, color in zip(sorted(monthly["year"].unique()), YEAR_COLORS, strict=True):
            sub = monthly[(monthly["state"] == state) & (monthly["year"] == year)]
            ax.plot(
                sub["month"],
                sub["PRECTOTCORR"],
                marker="o",
                markersize=3.2,
                linewidth=1.5,
                color=color,
                label=str(year),
            )
        ax.set_title(STATE_LABELS[state], loc="left", fontsize=10)
        ax.set_xticks(SEASON_MONTHS, [MONTH_LABELS[m - 1] for m in SEASON_MONTHS])
        ax.set_ylim(bottom=0)
        if idx == 0:
            ax.set_ylabel("Monthly precipitation total (mm)")
            ax.legend(title="Year", loc="upper right", ncol=1, fontsize=7)
        panel_tag(ax, "A" if idx == 0 else "")

    ax = fig.add_subplot(grid[0, 3])
    for state in STATES:
        sub = seasonal[seasonal["state"] == state]
        ax.scatter(
            sub["year"] + {"IL": -0.12, "IA": 0.0, "NE": 0.12}[state],
            sub["last_spring_frost_doy"],
            s=18,
            color=state_color(state),
            alpha=0.35,
            marker="o",
            linewidth=0,
        )
        ax.scatter(
            sub["year"] + {"IL": -0.12, "IA": 0.0, "NE": 0.12}[state],
            sub["first_fall_frost_doy"],
            s=18,
            color=state_color(state),
            alpha=0.35,
            marker="s",
            linewidth=0,
        )
        med = sub.groupby("year")[["last_spring_frost_doy", "first_fall_frost_doy"]].median()
        ax.plot(
            med.index + {"IL": -0.12, "IA": 0.0, "NE": 0.12}[state],
            med["last_spring_frost_doy"],
            color=state_color(state),
            linewidth=2.0,
            marker="o",
            markersize=4,
        )
        ax.plot(
            med.index + {"IL": -0.12, "IA": 0.0, "NE": 0.12}[state],
            med["first_fall_frost_doy"],
            color=state_color(state),
            linewidth=2.0,
            linestyle="--",
            marker="s",
            markersize=4,
        )
    ax.set_xticks(range(2021, 2026))
    ax.set_ylabel("Day of year")
    ax.set_yticks(
        [15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349],
        MONTH_LABELS,
    )
    ax.set_ylim(0, 365)
    ax.set_title("Frost dates (Tmin < 0 °C)", loc="left", fontsize=10)
    handles = [
        Line2D([0], [0], color=state_color(state), lw=2, label=STATE_LABELS[state]) for state in STATES
    ] + [
        Line2D([0], [0], color="#4B5563", marker="o", lw=0, label="last spring frost"),
        Line2D([0], [0], color="#4B5563", marker="s", lw=0, linestyle="--", label="first fall frost"),
    ]
    ax.legend(handles=handles, loc="lower left", fontsize=6.6, ncol=2)
    panel_tag(ax, "B")

    fig.suptitle(
        "W2  Seasonal timing: monthly precipitation and field frost windows",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    footer(
        fig,
        "Monthly totals from NASA POWER daily data (cell total, then state mean). Frost points are per field-year;\n"
        "bold lines are state medians. Within-cell fields overlap by construction.",
        y=-0.10,
    )
    write_figure_data(
        seasonal[
            [
                "field_id",
                "state",
                "year",
                "last_spring_frost_doy",
                "first_fall_frost_doy",
                "frost_free_days",
            ]
        ],
        paths,
        "w2_frost_dates.csv",
    )
    write_figure_data(monthly, paths, "w2_monthly_precipitation.csv")
    return save_figure(fig, paths, "w2_seasonal_timing_frost_precip.png")


def render_w3(variance: pd.DataFrame, cell_year: pd.DataFrame, rho: pd.DataFrame, paths) -> str:
    apply_style()
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(14.4, 6.4),
        gridspec_kw={"width_ratios": [1.1, 1.0]},
        constrained_layout=False,
    )
    fig.subplots_adjust(left=0.075, right=0.985, top=0.86, bottom=0.30, wspace=0.22)
    ax = axes[0]
    components = [
        "state",
        "power_cell_within_state",
        "year",
        "residual_cell_x_year",
    ]
    colors = ["#0072B2", "#56B4E9", "#E69F00", "#9CA3AF"]
    labels = ["State", "POWER cell (within state)", "Year", "Cell × year residual"]
    metrics = ["precip_mm", "gdd"]
    left = np.zeros(len(metrics))
    for component, color, label in zip(components, colors, labels, strict=True):
        values = np.array(
            [
                float(
                    variance[(variance["metric"] == metric) & (variance["component"] == component)][
                        "pct_of_total"
                    ].sum()
                )
                for metric in metrics
            ]
        )
        bars = ax.barh(
            ["Precipitation", "GDD"], values, left=left, color=color, label=label, height=0.52
        )
        for bar, value in zip(bars, values, strict=True):
            if value >= 5:
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_y() + bar.get_height() / 2,
                    f"{value:.0f}%",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if component != "year" else "#111827",
                )
        left += values
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of total sum of squares (%)")
    ax.set_title("Variance partition: cell and year dominate", loc="left")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.20), ncol=4, fontsize=6.8)
    panel_tag(ax, "A")

    ax = axes[1]
    for state in STATES:
        sub = cell_year[cell_year["state"] == state]
        ax.scatter(
            sub["precip_mm"],
            sub["gdd"],
            s=54,
            color=state_color(state),
            edgecolor="white",
            linewidth=0.6,
            label=f"{state} (n={len(sub)} cell-years)",
            zorder=4,
        )
    value = float(rho.loc["precip_mm", "gdd"]) if "precip_mm" in rho.index else float("nan")
    ax.set_xlabel("Seasonal precipitation (mm, Apr-Oct)")
    ax.set_ylabel("Seasonal GDD (base 10 °C)")
    ax.set_title("Wetter cell-years are not systematically cooler", loc="left")
    ax.legend(loc="upper right", fontsize=7)
    panel_tag(ax, "B")

    fig.suptitle(
        "W3  Weather comparison with the POWER cell as the effective sample",
        fontsize=13,
        fontweight="bold",
        x=0.01,
        ha="left",
    )
    footer(
        fig,
        f"Spearman rho(precip, GDD) = {value:+.2f} over {len(cell_year)} cell-years. "
        "Field-within-cell variance is zero by construction, so residual is cell × year. "
        "NE has one cell: its year contrast is descriptive only, not a 10-field replication.",
        y=0.075,
    )
    write_figure_data(variance, paths, "w3_weather_variance_partition.csv")
    write_figure_data(cell_year, paths, "w3_weather_cell_year.csv")
    return save_figure(fig, paths, "w3_weather_variance_partition.png")
