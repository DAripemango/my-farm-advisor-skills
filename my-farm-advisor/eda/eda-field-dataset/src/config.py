"""Configuration for the Assignment 2 field-level EDA subskill.

All generated outputs live under the runtime root.  The repository checkout is
read-only for this workflow, with one deliberate exception: the canonical CDL
legend modules in ``my-farm-advisor/soil/cdl-cropland/src`` are imported by
explicit path so the EDA always uses the active repo, never an ambient mirror.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
SKILL_ROOT = Path(__file__).resolve().parents[1]
CDL_SRC = REPO_ROOT / "my-farm-advisor" / "soil" / "cdl-cropland" / "src"
FIELD_FRAME_PATH = (
    REPO_ROOT / "my-farm-advisor" / "data-pipeline" / "src" / "scripts" / "lib" / "field_frame.py"
)

YEARS: tuple[int, ...] = (2021, 2022, 2023, 2024, 2025)
STATES: tuple[str, ...] = ("IL", "IA", "NE")
GROWERS: dict[str, tuple[str, str]] = {
    "IL": ("il-assignment-grower", "17"),
    "IA": ("ia-assignment-grower", "19"),
    "NE": ("ne-assignment-grower", "31"),
}
STATE_NAMES: dict[str, str] = {"IL": "Illinois", "IA": "Iowa", "NE": "Nebraska"}

POWER_LAT_STEP = 0.5
POWER_LON_STEP = 0.625
SEASON_MONTHS = (4, 5, 6, 7, 8, 9, 10)
GDD_BASE_C = 10.0
BOOTSTRAP_N = 5000
PERMUTATION_N = 10000
RANDOM_SEED = 20261203

# Okabe-Ito colorblind-safe palette.
STATE_COLORS = {"IL": "#0072B2", "IA": "#009E73", "NE": "#D55E00"}
CROP_COLORS = {
    "Corn": "#E69F00",
    "Soybeans": "#009E73",
    "Other crop": "#56B4E9",
    "Non-crop": "#8C8C8C",
    "Unknown": "#D55E00",
}
METRIC_COLORS = {"precip_mm": "#0072B2", "gdd": "#D55E00"}


def _default_runtime() -> Path:
    raw = os.environ.get("DATA_PIPELINE_DATA_ROOT")
    if raw:
        return Path(raw).expanduser().resolve()
    return Path("~/my-farm-advisor-runtime").expanduser().resolve()


@dataclass(frozen=True)
class Paths:
    runtime: Path
    out: Path

    @property
    def growers(self) -> Path:
        return self.runtime / "data-pipeline" / "growers"

    @property
    def shared(self) -> Path:
        return self.runtime / "data-pipeline" / "shared"

    @property
    def cdl_rasters(self) -> Path:
        return self.shared / "cdl" / "rasters"

    @property
    def counties_geojson(self) -> Path:
        return self.shared / "geoadmin" / "l2_counties" / "counties_usa.geojson"

    @property
    def checks(self) -> Path:
        return self.runtime / "assignment-2" / "checks"

    @property
    def derived(self) -> Path:
        return self.out / "derived"

    @property
    def stats(self) -> Path:
        return self.out / "stats"

    @property
    def figures(self) -> Path:
        return self.out / "figures"

    @property
    def figure_data(self) -> Path:
        return self.out / "figure_data"

    def ensure(self) -> None:
        for directory in (
            self.derived,
            self.stats,
            self.figures,
            self.figure_data,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def resolve_paths(runtime: str | Path | None = None, out: str | Path | None = None) -> Paths:
    runtime_path = Path(runtime).expanduser().resolve() if runtime else _default_runtime()
    out_path = Path(out).expanduser().resolve() if out else runtime_path / "assignment-2" / "eda"
    return Paths(runtime=runtime_path, out=out_path)


def farm_dir(paths: Paths, state: str) -> Path:
    slug, _ = GROWERS[state]
    matches = sorted((paths.growers / slug / "farms").glob("*"))
    if len(matches) != 1:
        raise FileNotFoundError(
            f"expected exactly one farm for {state} ({slug}), found {len(matches)}: {matches}"
        )
    return matches[0]


def field_sort_key(field_id: str) -> tuple[str, int]:
    state, _, number = field_id.partition("-r")
    try:
        return state.upper(), int(number)
    except ValueError:
        return state.upper(), 999
