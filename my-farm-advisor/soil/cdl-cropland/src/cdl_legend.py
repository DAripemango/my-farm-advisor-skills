"""Canonical USDA NASS CDL class legend.

The single source of truth is ``cdl_class_codes.csv``, extracted from the
official NASS CDL FAQ ("Raster Attribute Domain Values and Definitions") on
2026-12-03.  Every reporting path that needs a CDL class name goes through this
module so a stale local dict cannot silently relabel classes again.

Official source:
    https://www.nass.usda.gov/Research_and_Science/Cropland/sarsfaqs2.php

Notes
-----
* ``is_crop`` follows the official section grouping: crops are codes 1-60,
  66-80, and 204-250.  Fallow/Idle (61), Pasture/Grass (62), Forest (63),
  Shrubland (64), Barren (65), and the NLCD-derived 110-195 block are
  non-crop for the purpose of ``share_of_crop_area``.
* Unknown codes are never invented.  ``crop_name`` returns ``Unknown_<code>``
  unless ``strict=True`` is passed, in which case it raises ``KeyError``.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

LEGEND_PATH = Path(__file__).with_name("cdl_class_codes.csv")
LEGEND_VERSION = "NASS-CDL-2026-12-03"


@dataclass(frozen=True)
class CdlClass:
    code: int
    name: str
    category: str
    is_crop: bool
    official_group: str


@lru_cache(maxsize=1)
def load_legend() -> dict[int, CdlClass]:
    """Return the official CDL legend keyed by integer class code."""
    legend: dict[int, CdlClass] = {}
    with LEGEND_PATH.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            code = int(row["code"])
            if code in legend:
                raise ValueError(f"duplicate CDL class code in legend: {code}")
            legend[code] = CdlClass(
                code=code,
                name=row["name"].strip(),
                category=row["category"].strip(),
                is_crop=row["is_crop"].strip() in {"1", "true", "True"},
                official_group=row["official_group"].strip(),
            )
    if not legend:
        raise ValueError(f"empty CDL legend: {LEGEND_PATH}")
    return legend


CROP_CODES: dict[int, str] = {
    code: item.name for code, item in load_legend().items()
}
NONCROP_CODES: dict[int, str] = {
    code: item.name for code, item in load_legend().items() if not item.is_crop
}
CROP_CODE_SET: frozenset[int] = frozenset(
    code for code, item in load_legend().items() if item.is_crop
)


def lookup(code: int | str) -> CdlClass | None:
    """Return the legend record for ``code``, or ``None`` when unknown."""
    try:
        return load_legend().get(int(code))
    except (TypeError, ValueError):
        return None


def crop_name(code: int | str, *, strict: bool = False) -> str:
    """Official class name for ``code``.

    Unknown codes are surfaced as ``Unknown_<code>`` so they remain visible in
    residue accounting instead of being mistaken for a named class.  Set
    ``strict=True`` to fail loudly instead.
    """
    record = lookup(code)
    if record is not None:
        return record.name
    if strict:
        raise KeyError(f"CDL class code not in official legend: {code!r}")
    return f"Unknown_{int(code)}"


def is_crop(code: int | str) -> bool | None:
    """Whether ``code`` is an official crop class, or ``None`` when unknown."""
    record = lookup(code)
    return None if record is None else record.is_crop


def legend_rows() -> list[CdlClass]:
    """Legend rows sorted by class code."""
    return [load_legend()[code] for code in sorted(load_legend())]
