"""Unit tests for the canonical GDD accounting."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from weather import add_gdd, season_bounds  # noqa: E402


def _frame(tmin: list[float], tmax: list[float]) -> pd.DataFrame:
    dates = pd.date_range("2024-03-01", periods=len(tmin), freq="D")
    return pd.DataFrame(
        {
            "date": dates,
            "T2M_MIN": tmin,
            "T2M_MAX": tmax,
            "PRECTOTCORR": np.zeros(len(tmin)),
        }
    )


class GddTests(unittest.TestCase):
    def test_base_and_cap(self) -> None:
        frame = add_gdd(_frame([10.0, 20.0, 10.0], [30.0, 45.0, 5.0]))
        # day 1: 20-10=10, day 2: min(32.5,30)-10=20, day 3: 7.5-10 -> 0
        self.assertAlmostEqual(frame["gdd"].iloc[0], 10.0)
        self.assertAlmostEqual(frame["gdd"].iloc[1], 20.0)
        self.assertAlmostEqual(frame["gdd"].iloc[2], 0.0)
        self.assertAlmostEqual(frame["gdd_cum"].iloc[-1], 30.0)

    def test_cumulative_is_monotonic(self) -> None:
        frame = add_gdd(_frame([5, 12, -3, 20], [15, 35, 8, 25]))
        self.assertTrue((frame["gdd"] >= 0).all())
        self.assertTrue(frame["gdd_cum"].is_monotonic_increasing)

    def test_season_bounds(self) -> None:
        start, end = season_bounds(2024)
        self.assertEqual(start.strftime("%m-%d"), "03-01")
        self.assertEqual(end.strftime("%m-%d"), "11-30")
        self.assertEqual((end - start).days + 1, 275)


if __name__ == "__main__":
    unittest.main()
