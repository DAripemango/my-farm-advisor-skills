"""Unit tests for seasonal event detection."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from weather import add_gdd, season_events  # noqa: E402


def _season(tmin, tmax, precip) -> pd.DataFrame:
    tmin = np.asarray(tmin, dtype=float)
    tmax = np.asarray(tmax, dtype=float)
    precip = np.asarray(precip, dtype=float)
    dates = pd.date_range("2024-03-01", periods=len(tmin), freq="D")
    frame = pd.DataFrame(
        {"date": dates, "T2M_MIN": tmin, "T2M_MAX": tmax, "PRECTOTCORR": precip}
    )
    return add_gdd(frame)


class EventTests(unittest.TestCase):
    def test_dry_spell_and_wettest(self) -> None:
        n = 20
        precip = np.ones(n)
        precip[3] = 50.0
        precip[8:15] = 0.0
        frame = _season(np.full(n, 12.0), np.full(n, 24.0), precip)
        events = season_events(frame)
        self.assertAlmostEqual(events["wettest_mm"], 50.0)
        self.assertEqual(events["wettest_date"], frame["date"].iloc[3])
        self.assertEqual(events["dry_spell_days"], 7)
        self.assertEqual(events["dry_spell_start"], frame["date"].iloc[8])
        self.assertEqual(events["heavy_rain_days"], 1)

    def test_heat_and_frost(self) -> None:
        n = 10
        tmax = np.full(n, 25.0)
        tmin = np.full(n, 10.0)
        tmax[2] = 36.0
        tmax[5] = 31.0
        tmin[0] = -2.0
        tmin[-1] = -1.0
        frame = _season(tmin, tmax, np.zeros(n))
        events = season_events(frame)
        self.assertEqual(events["heat30_days"], 2)
        self.assertEqual(events["heat35_days"], 1)
        self.assertAlmostEqual(events["tmax_max_c"], 36.0)
        self.assertEqual(events["tmax_max_date"], frame["date"].iloc[2])
        self.assertAlmostEqual(events["tmin_min_c"], -2.0)

    def test_no_dry_spell_when_rain_is_regular(self) -> None:
        n = 10
        frame = _season(np.full(n, 10.0), np.full(n, 20.0), np.full(n, 5.0))
        events = season_events(frame)
        self.assertEqual(events["dry_spell_days"], 0)
        self.assertIsNone(events["dry_spell_start"])

    def test_gdd_milestones(self) -> None:
        n = 10
        frame = _season(np.full(n, 10.0), np.full(n, 30.0), np.zeros(n))
        events = season_events(frame)
        self.assertAlmostEqual(events["gdd_total"], 100.0)
        self.assertEqual(events["gdd_50pct_date"], frame["date"].iloc[4])
        self.assertEqual(events["gdd_90pct_date"], frame["date"].iloc[8])


if __name__ == "__main__":
    unittest.main()
