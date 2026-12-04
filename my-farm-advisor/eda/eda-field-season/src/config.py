"""Configuration for the Assignment 3 field-season storyline workflow.

All generated outputs live under the runtime root.  The repository checkout is
read-only for this workflow; the five published dashboards are copied into
``report/dashboards`` explicitly by the publish step.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
SKILL_ROOT = Path(__file__).resolve().parents[1]

GROWER_SLUG = "ia-assignment-grower"
FARM_SLUG = "ia-assignment-grower-iowa"
STATE_NAME = "iowa"
FIELD_SLUG = "ia-r3"
FIELD_ID = "IA_R3"
COUNTY = "Kossuth County, Iowa"

YEARS: tuple[int, ...] = (2021, 2022, 2023, 2024, 2025)
PROTOTYPE_YEAR = 2024
REFERENCE_YEAR = 2022  # optional same-crop overlay for the prototype dashboard

# Shared season axis.  March-November contains every Sentinel observation and
# both shoulder seasons; 2024 is a leap year but the window starts after 29 Feb.
SEASON_START = (3, 1)
SEASON_END = (11, 30)
SEASON_LENGTH = 275

GDD_BASE_C = 10.0
GDD_CAP_C = 30.0
HEAVY_RAIN_MM = 25.0
DRY_DAY_MM = 1.0
MIN_VALID_FRACTION = 0.5
CLOUD_CLASSES = (3, 8, 9, 10, 11)  # SCL: shadow, cloud, cirrus, snow

DPI = 150
FIGSIZE = (11.0, 13.4)

# Okabe-Ito colorblind-safe palette.
COLORS = {
    "ndvi": "#009E73",
    "reference": "#9CA3AF",
    "precip": "#0072B2",
    "precip_heavy": "#003B5C",
    "tmin": "#56B4E9",
    "tmax": "#D55E00",
    "gdd": "#CC79A7",
    "context": "#9CA3AF",
    "text": "#111827",
    "muted": "#4B5563",
    "grid": "#D1D5DB",
    "paper": "#FFFFFF",
}

CROP_COLORS = {"Corn": "#E69F00", "Soybeans": "#009E73"}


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
    def farm_dir(self) -> Path:
        return self.growers / GROWER_SLUG / "farms" / FARM_SLUG

    @property
    def growers(self) -> Path:
        return self.runtime / "data-pipeline" / "growers"

    @property
    def field_dir(self) -> Path:
        return self.farm_dir / "fields" / FIELD_SLUG

    @property
    def boundary(self) -> Path:
        return self.field_dir / "boundary" / "field_boundary.geojson"

    @property
    def sentinel_manifest(self) -> Path:
        return self.field_dir / "satellite" / "sentinel" / "manifest.json"

    @property
    def weather(self) -> Path:
        return self.field_dir / "weather" / "daily_weather.csv"

    def cdl_table(self, year: int) -> Path:
        stem = f"{GROWER_SLUG.replace('-', '_')}_{STATE_NAME}_{year}_cdl.csv"
        return self.farm_dir / "derived" / "tables" / stem

    @property
    def cdl_full(self) -> Path:
        stem = f"{GROWER_SLUG.replace('-', '_')}_{STATE_NAME}_cdl_2021_2025_full_composition.csv"
        return self.farm_dir / "derived" / "tables" / stem

    @property
    def captions(self) -> Path:
        return self.out / "captions.json"

    @property
    def manifest(self) -> Path:
        return self.out / "manifest.json"

    @property
    def figures(self) -> Path:
        return self.out / "dashboards"

    @property
    def figure_data(self) -> Path:
        return self.out / "figure_data"

    @property
    def repo_report(self) -> Path:
        return SKILL_ROOT / "report"

    @property
    def repo_dashboards(self) -> Path:
        return self.repo_report / "dashboards"

    def ensure(self) -> None:
        for directory in (self.figures, self.figure_data):
            directory.mkdir(parents=True, exist_ok=True)


def resolve_paths(
    runtime: str | Path | None = None, out: str | Path | None = None
) -> Paths:
    runtime_path = Path(runtime).expanduser().resolve() if runtime else _default_runtime()
    out_path = (
        Path(out).expanduser().resolve()
        if out
        else runtime_path / "assignment-3" / "eda-field-season"
    )
    return Paths(runtime=runtime_path, out=out_path)


def dashboard_name(year: int, crop: str) -> str:
    slug = crop.lower().replace("/", "-").replace(" ", "-")
    return f"{FIELD_SLUG}_{year}_{slug}.png"
