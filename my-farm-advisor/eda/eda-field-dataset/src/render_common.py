"""Shared static-figure style and helpers (Okabe-Ito, print-safe)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from config import CROP_COLORS, STATE_COLORS

FONT_STACK = ["DejaVu Sans", "Liberation Sans", "sans-serif"]


def apply_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": FONT_STACK,
            "font.size": 9.0,
            "axes.titlesize": 11.0,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.0,
            "xtick.labelsize": 8.0,
            "ytick.labelsize": 8.0,
            "legend.fontsize": 8.0,
            "legend.frameon": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#374151",
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "grid.color": "#D1D5DB",
            "grid.linewidth": 0.6,
            "grid.alpha": 0.7,
            "savefig.dpi": 170,
            "savefig.bbox": "tight",
            "savefig.facecolor": "white",
        }
    )


def state_color(state: str) -> str:
    return STATE_COLORS.get(state, "#374151")


def crop_color(name: str) -> str:
    return CROP_COLORS.get(name, "#6B7280")


def add_north_arrow(ax, xy: tuple[float, float] = (0.93, 0.88)) -> None:
    """Boxed true-north arrow in axes-fraction coordinates."""
    x, y = xy
    box = FancyBboxPatch(
        (x - 0.052, y - 0.105),
        0.104,
        0.235,
        boxstyle="round,pad=0.008",
        transform=ax.transAxes,
        facecolor="white",
        edgecolor="#111827",
        linewidth=0.9,
        zorder=19,
        clip_on=False,
    )
    ax.add_patch(box)
    arrow = FancyArrowPatch(
        (x, y - 0.075),
        (x, y + 0.055),
        transform=ax.transAxes,
        arrowstyle="-|>",
        mutation_scale=18,
        linewidth=2.6,
        color="#111827",
        zorder=20,
        clip_on=False,
    )
    ax.add_patch(arrow)
    ax.text(
        x,
        y + 0.098,
        "N",
        transform=ax.transAxes,
        ha="center",
        va="center",
        fontsize=11,
        fontweight="bold",
        color="#111827",
        zorder=21,
    )


def footer(fig, text: str, y: float = -0.035) -> None:
    fig.text(0.5, y, text, ha="center", va="top", fontsize=7.2, color="#4B5563")


def save_figure(fig, paths, name: str) -> str:
    path = paths.figures / name
    fig.savefig(path)
    plt.close(fig)
    return str(path)


def write_figure_data(frame, paths, name: str) -> None:
    frame.to_csv(paths.figure_data / name, index=False)


def panel_tag(ax, tag: str) -> None:
    ax.text(
        -0.08,
        1.04,
        tag,
        transform=ax.transAxes,
        ha="left",
        va="bottom",
        fontsize=12,
        fontweight="bold",
        color="#111827",
    )
