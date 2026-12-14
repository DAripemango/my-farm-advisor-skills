"""Four-panel field-season dashboard renderer."""

from __future__ import annotations

import textwrap
from datetime import date
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from annotations import (
    build_caption,
    build_caveat,
    dashboard_title,
    gdd_events,
    ndvi_events,
    precip_events,
    temp_events,
)
from config import (
    COLORS,
    DPI,
    FIELD_SLUG,
    FIGSIZE,
    HEAVY_RAIN_MM,
    SEASON_END,
    SEASON_START,
)

FONT_STACK = ["DejaVu Sans", "Liberation Sans", "sans-serif"]


def apply_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": FONT_STACK,
            "font.size": 9.0,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.0,
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "legend.fontsize": 8.0,
            "legend.frameon": False,
            "figure.facecolor": COLORS["paper"],
            "axes.facecolor": COLORS["paper"],
            "axes.edgecolor": "#374151",
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "grid.color": COLORS["grid"],
            "grid.linewidth": 0.6,
            "grid.alpha": 0.7,
            "savefig.facecolor": COLORS["paper"],
        }
    )


def _box() -> dict[str, Any]:
    return {
        "boxstyle": "round,pad=0.35",
        "facecolor": "white",
        "edgecolor": "#E5E7EB",
        "alpha": 0.92,
    }


def _month_axis(ax, year: int) -> None:
    ax.set_xlim(
        pd.Timestamp(date(year, *SEASON_START)),
        pd.Timestamp(date(year, *SEASON_END)),
    )
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=range(3, 12)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))


def render_dashboard(
    *,
    year: int,
    crop: str,
    crop_pct: float,
    ndvi_frame: pd.DataFrame,
    weather_frame: pd.DataFrame,
    context: pd.DataFrame,
    events: dict[str, Any],
    out_path: Path,
    reference: pd.DataFrame | None = None,
    reference_year: int | None = None,
    reference_label: str | None = None,
) -> dict[str, Any]:
    apply_style()
    ndvi = ndvi_events(ndvi_frame)
    caption = build_caption(year, crop, crop_pct, ndvi, events)
    caveat = build_caveat(ndvi, crop_pct, year)

    fig = plt.figure(figsize=FIGSIZE, facecolor=COLORS["paper"])
    grid = fig.add_gridspec(
        4,
        1,
        height_ratios=[1.3, 1.05, 1.05, 1.05],
        hspace=0.16,
        top=0.86,
        bottom=0.155,
        left=0.085,
        right=0.975,
    )
    ax1 = fig.add_subplot(grid[0])
    ax2 = fig.add_subplot(grid[1], sharex=ax1)
    ax3 = fig.add_subplot(grid[2], sharex=ax1)
    ax4 = fig.add_subplot(grid[3], sharex=ax1)

    fig.text(
        0.085,
        0.972,
        f"{dashboard_title(year, crop)}",
        fontsize=15.5,
        fontweight="bold",
        color=COLORS["text"],
        ha="left",
        va="top",
    )
    fig.text(
        0.085,
        0.947,
        textwrap.fill(caption, 150),
        fontsize=9.1,
        color=COLORS["muted"],
        ha="left",
        va="top",
        linespacing=1.25,
    )

    # Panel 1: Sentinel NDVI -------------------------------------------------
    usable = ndvi_frame[ndvi_frame["valid_fraction"] >= 0.5].copy()
    ax1.plot(
        usable["date"],
        usable["ndvi_mean"],
        color=COLORS["ndvi"],
        linewidth=1.6,
        marker="o",
        markersize=5.4,
        markerfacecolor="white",
        markeredgewidth=1.6,
        zorder=6,
        label=f"{year} {crop}",
    )
    if reference is not None and reference_year is not None:
        ref_usable = reference[reference["valid_fraction"] >= 0.5].copy()
        ax1.plot(
            ref_usable["date"],
            ref_usable["ndvi_mean"],
            color=COLORS["reference"],
            linewidth=1.2,
            linestyle="--",
            marker="o",
            markersize=3.6,
            markerfacecolor="white",
            markeredgewidth=1.0,
            zorder=4,
            label=reference_label or f"{reference_year} reference",
        )
    peak = usable.loc[usable["ndvi_mean"].idxmax()]
    ax1.annotate(
        f"Peak {peak['ndvi_mean']:.2f}\n{peak['date']:%d %b}",
        xy=(peak["date"], peak["ndvi_mean"]),
        xytext=(12, 20),
        textcoords="offset points",
        fontsize=8.0,
        color=COLORS["text"],
        bbox=_box(),
        arrowprops={"arrowstyle": "-", "color": "#6B7280", "linewidth": 0.7},
        zorder=10,
    )
    note = f"{ndvi['n_usable']} observations\nno interpolation"
    if ndvi["n_unusable"]:
        note = f"{ndvi['n_usable']} observations\n({ndvi['n_unusable']} scene excluded)"
    ax1.text(
        0.015,
        0.66,
        note,
        transform=ax1.transAxes,
        ha="left",
        va="top",
        fontsize=7.6,
        color=COLORS["muted"],
        bbox=_box(),
        zorder=10,
    )
    ax1.set_ylim(0.0, 1.0)
    ax1.set_ylabel("NDVI (unitless)")
    ax1.set_title("1 · Sentinel-2 NDVI", loc="left")
    ax1.legend(loc="upper left", handlelength=2.0, borderaxespad=0.2)

    # Panel 2: daily precipitation ------------------------------------------
    precip = weather_frame["PRECTOTCORR"].to_numpy(dtype="float64")
    heavy = precip >= HEAVY_RAIN_MM
    ax2.bar(
        weather_frame["date"],
        precip,
        width=0.82,
        color=np.where(heavy, COLORS["precip_heavy"], COLORS["precip"]),
        linewidth=0,
        zorder=3,
    )
    p_events = precip_events(events)
    ax2.text(
        0.985,
        0.94,
        "\n".join(
            [
                f"Season {events['precip_total_mm']:.0f} mm",
                p_events["wettest"].replace("\n", "  "),
                p_events["heavy"],
            ]
        ),
        transform=ax2.transAxes,
        ha="right",
        va="top",
        fontsize=7.8,
        color=COLORS["text"],
        bbox=_box(),
        zorder=10,
    )
    if events["dry_spell_days"] >= 7:
        ax2.text(
            0.015,
            0.06,
            p_events["dry"],
            transform=ax2.transAxes,
            ha="left",
            va="bottom",
            fontsize=7.6,
            color=COLORS["muted"],
            bbox=_box(),
            zorder=10,
        )
    ax2.set_ylabel("Precipitation (mm day⁻¹)")
    ax2.set_title("2 · Daily precipitation", loc="left")

    # Panel 3: temperature and extremes --------------------------------------
    tmin = weather_frame["T2M_MIN"].to_numpy(dtype="float64")
    tmax = weather_frame["T2M_MAX"].to_numpy(dtype="float64")
    dates = weather_frame["date"]
    ax3.fill_between(dates, tmin, tmax, color=COLORS["tmin"], alpha=0.16, linewidth=0, zorder=2)
    ax3.plot(dates, tmax, color=COLORS["tmax"], linewidth=1.0, zorder=4, label="Tmax")
    ax3.plot(dates, tmin, color=COLORS["tmin"], linewidth=1.0, zorder=4, label="Tmin")
    ax3.axhline(0.0, color="#6B7280", linewidth=0.8, linestyle=":", zorder=3)
    ax3.axhline(30.0, color="#6B7280", linewidth=0.8, linestyle=":", zorder=3)
    t_events = temp_events(events)
    ax3.text(
        0.015,
        0.95,
        "\n".join([t_events["hottest"].replace("\n", "  "), t_events["heat"]]),
        transform=ax3.transAxes,
        ha="left",
        va="top",
        fontsize=7.8,
        color=COLORS["text"],
        bbox=_box(),
        zorder=10,
    )
    ax3.text(
        0.015,
        0.06,
        t_events["frost"],
        transform=ax3.transAxes,
        ha="left",
        va="bottom",
        fontsize=7.6,
        color=COLORS["muted"],
        bbox=_box(),
        zorder=10,
    )
    lo = min(float(np.min(tmin)), 0.0) - 4.0
    hi = max(float(np.max(tmax)), 30.0) + 4.0
    ax3.set_ylim(np.floor(lo / 5.0) * 5.0, np.ceil(hi / 5.0) * 5.0)
    ax3.set_ylabel("Temperature (°C)")
    ax3.set_title("3 · Temperature and extremes", loc="left")
    ax3.legend(loc="upper right", ncol=2, handlelength=1.6, borderaxespad=0.2)

    # Panel 4: cumulative GDD ------------------------------------------------
    start = pd.Timestamp(date(year, *SEASON_START))
    ctx_dates = start + pd.to_timedelta(context["offset"], unit="D")
    ax4.fill_between(
        ctx_dates,
        context["gdd_min"],
        context["gdd_max"],
        color=COLORS["context"],
        alpha=0.25,
        linewidth=0,
        label="2021–2025 range",
        zorder=2,
    )
    ax4.plot(
        ctx_dates,
        context["gdd_mean"],
        color=COLORS["context"],
        linewidth=1.1,
        linestyle="--",
        label="2021–2025 mean",
        zorder=3,
    )
    ax4.plot(
        weather_frame["date"],
        weather_frame["gdd_cum"],
        color=COLORS["gdd"],
        linewidth=2.0,
        zorder=4,
        label=f"{year}",
    )
    g_events = gdd_events(events, float(context["gdd_mean"].iloc[-1]))
    ax4.text(
        0.015,
        0.95,
        g_events["total"],
        transform=ax4.transAxes,
        ha="left",
        va="top",
        fontsize=7.9,
        color=COLORS["text"],
        bbox=_box(),
        zorder=10,
    )
    for fraction, label in ((0.5, "50%"), (0.9, "90%")):
        target = events["gdd_total"] * fraction
        row = weather_frame[weather_frame["gdd_cum"] >= target]
        if row.empty:
            continue
        point = row.iloc[0]
        ax4.plot(
            point["date"],
            point["gdd_cum"],
            marker="o",
            markersize=5.0,
            color=COLORS["gdd"],
            markerfacecolor="white",
            markeredgewidth=1.4,
            zorder=6,
        )
        ax4.annotate(
            f"{label} {point['date']:%d %b}",
            xy=(point["date"], point["gdd_cum"]),
            xytext=(0, -20),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            color=COLORS["text"],
            bbox=_box(),
            arrowprops={"arrowstyle": "-", "color": "#6B7280", "linewidth": 0.6},
            zorder=10,
        )
    ax4.set_ylabel("Cumulative GDD (°C·day)")
    ax4.set_xlabel(f"Date ({year})")
    ax4.set_title("4 · Cumulative growing degree days", loc="left")
    ax4.legend(loc="lower right", handlelength=2.0, borderaxespad=0.2)

    for ax in (ax1, ax2, ax3, ax4):
        _month_axis(ax, year)
    for ax in (ax1, ax2, ax3):
        plt.setp(ax.get_xticklabels(), visible=False)

    fig.text(
        0.085,
        0.012,
        textwrap.fill(caveat, 175),
        fontsize=7.0,
        color=COLORS["muted"],
        ha="left",
        va="bottom",
        linespacing=1.3,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return {
        "path": str(out_path),
        "caption": caption,
        "caveat": caveat,
        "ndvi_events": ndvi,
        "weather_events": events,
    }


def save_figure_data(
    *,
    ndvi_frame: pd.DataFrame,
    weather_frame: pd.DataFrame,
    out_dir: Path,
    year: int,
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ndvi_path = out_dir / f"{FIELD_SLUG}_{year}_ndvi.csv"
    weather_path = out_dir / f"{FIELD_SLUG}_{year}_weather.csv"
    keep_ndvi = [
        "date",
        "ndvi_mean",
        "ndvi_median",
        "ndvi_p10",
        "ndvi_p90",
        "ndvi_std",
        "valid_fraction",
        "scl_cloud_fraction",
        "scene_cloud_cover_pct",
        "scene_id",
    ]
    ndvi_frame[keep_ndvi].to_csv(ndvi_path, index=False, date_format="%Y-%m-%d")
    weather_frame[
        ["date", "T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "gdd", "gdd_cum"]
    ].to_csv(weather_path, index=False, date_format="%Y-%m-%d")
    return ndvi_path, weather_path
