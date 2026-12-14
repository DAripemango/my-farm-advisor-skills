"""Small, explicit statistical helpers for descriptive field-level EDA.

The stance is descriptive: effect sizes and uncertainty first, exact p-values
where the data support them, no causal language.  Cluster-aware permutation is
used where field-years are not independent.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

import numpy as np
import pandas as pd
from scipy import stats

from config import BOOTSTRAP_N, PERMUTATION_N, RANDOM_SEED


def _clean(values: Iterable[float]) -> np.ndarray:
    arr = np.asarray(list(values), dtype=float)
    return arr[np.isfinite(arr)]


def bootstrap_ci(
    values: Iterable[float],
    statistic=np.median,
    n: int = BOOTSTRAP_N,
    seed: int = RANDOM_SEED,
) -> tuple[float, float]:
    arr = _clean(values)
    if arr.size == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    draws = rng.choice(arr, size=(n, arr.size), replace=True)
    stats_ = np.apply_along_axis(statistic, 1, draws)
    lo, hi = np.percentile(stats_, [2.5, 97.5])
    return float(lo), float(hi)


def cliffs_delta(a: Iterable[float], b: Iterable[float]) -> float:
    """Cliff's delta, in [-1, 1]; positive means ``a`` tends to be larger."""
    x = _clean(a)
    y = _clean(b)
    if x.size == 0 or y.size == 0:
        return float("nan")
    diff = x[:, None] - y[None, :]
    return float((np.sum(diff > 0) - np.sum(diff < 0)) / diff.size)


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, preserving input order."""
    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p)
    adjusted = np.empty_like(p)
    running = 0.0
    m = len(p)
    for rank, idx in enumerate(order):
        candidate = min(1.0, (m - rank) * p[idx])
        running = max(running, candidate)
        adjusted[idx] = running
    return [float(v) for v in adjusted]


def permutation_mean_diff(
    a: Iterable[float],
    b: Iterable[float],
    n: int = PERMUTATION_N,
    seed: int = RANDOM_SEED,
) -> tuple[float, float]:
    """Two-sided permutation test for a difference in means."""
    x = _clean(a)
    y = _clean(b)
    if x.size == 0 or y.size == 0:
        return float("nan"), float("nan")
    observed = float(np.mean(x) - np.mean(y))
    pooled = np.concatenate([x, y])
    rng = np.random.default_rng(seed)
    count = 0
    for _ in range(n):
        rng.shuffle(pooled)
        diff = float(np.mean(pooled[: x.size]) - np.mean(pooled[x.size :]))
        if abs(diff) >= abs(observed) - 1e-12:
            count += 1
    return observed, (count + 1) / (n + 1)


def kruskal(groups: dict[str, Iterable[float]]) -> tuple[float, float]:
    arrays = [_clean(values) for values in groups.values() if _clean(values).size]
    if len(arrays) < 2:
        return float("nan"), float("nan")
    result = stats.kruskal(*arrays)
    return float(result.statistic), float(result.pvalue)


def pairwise_mannwhitney(
    groups: dict[str, Iterable[float]],
    *,
    metric: str,
    bootstrap: bool = True,
) -> pd.DataFrame:
    labels = [label for label, values in groups.items() if _clean(values).size]
    rows: list[dict[str, object]] = []
    for i, left in enumerate(labels):
        for right in labels[i + 1 :]:
            a = _clean(groups[left])
            b = _clean(groups[right])
            result = stats.mannwhitneyu(a, b, alternative="two-sided", method="auto")
            med_a = float(np.median(a))
            med_b = float(np.median(b))
            row: dict[str, object] = {
                "metric": metric,
                "group_a": left,
                "group_b": right,
                "n_a": int(a.size),
                "n_b": int(b.size),
                "median_a": med_a,
                "median_b": med_b,
                "median_diff": med_a - med_b,
                "cliffs_delta": cliffs_delta(a, b),
                "u_statistic": float(result.statistic),
                "p_value": float(result.pvalue),
                "test": "mann-whitney",
            }
            if bootstrap:
                lo_a, hi_a = bootstrap_ci(a)
                lo_b, hi_b = bootstrap_ci(b)
                row["median_a_ci_lo"] = lo_a
                row["median_a_ci_hi"] = hi_a
                row["median_b_ci_lo"] = lo_b
                row["median_b_ci_hi"] = hi_b
            rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["p_holm"] = holm(df["p_value"].tolist())
    return df


def cohen_kappa(y_true: Sequence[object], y_pred: Sequence[object]) -> float:
    true = list(y_true)
    pred = list(y_pred)
    if len(true) != len(pred) or not true:
        return float("nan")
    labels = sorted(set(true) | set(pred))
    index = {label: i for i, label in enumerate(labels)}
    matrix = np.zeros((len(labels), len(labels)), dtype=float)
    for t, p in zip(true, pred):
        matrix[index[t], index[p]] += 1
    total = matrix.sum()
    po = np.trace(matrix) / total
    pe = float(
        sum(matrix[i, :].sum() * matrix[:, i].sum() for i in range(len(labels)))
        / (total * total)
    )
    return float((po - pe) / (1 - pe)) if pe < 1 else float("nan")


def shannon(counts: Iterable[float]) -> float:
    values = np.asarray([c for c in counts if c > 0], dtype=float)
    if values.size == 0:
        return 0.0
    p = values / values.sum()
    return float(-(p * np.log(p)).sum())


def spearman_matrix(df: pd.DataFrame, columns: Sequence[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    usable = [col for col in columns if col in df.columns]
    rho = pd.DataFrame(np.eye(len(usable)), index=usable, columns=usable, dtype=float)
    pval = pd.DataFrame(np.zeros((len(usable), len(usable))), index=usable, columns=usable)
    for i, left in enumerate(usable):
        for right in usable[i + 1 :]:
            pair = df[[left, right]].dropna()
            if len(pair) < 3:
                value, p = float("nan"), float("nan")
            else:
                value, p = stats.spearmanr(pair[left], pair[right])
            rho.loc[left, right] = rho.loc[right, left] = float(value)
            pval.loc[left, right] = pval.loc[right, left] = float(p)
    return rho, pval


def variance_partition(df: pd.DataFrame, value_col: str, cell_col: str = "grid_key") -> pd.DataFrame:
    """Sequential descriptive variance partition for state / cell / year.

    Cells are nested in states and crossed with year.  The components are a
    sequential (Type-I-like) decomposition, not an orthogonal mixed model; they
    are reported as shares of total sum of squares to show how much of the
    apparent field-level variation is actually cell and year structure.
    """
    data = df[["state", cell_col, "year", value_col]].dropna().copy()
    y = data[value_col].to_numpy(dtype=float)
    total = float(((y - y.mean()) ** 2).sum())
    if total <= 0:
        return pd.DataFrame()
    grand = y.mean()

    ss_state = 0.0
    for _, group in data.groupby("state"):
        ss_state += len(group) * (group[value_col].mean() - grand) ** 2

    ss_cell = 0.0
    for state, group in data.groupby("state"):
        state_mean = group[value_col].mean()
        for _, cell_group in group.groupby(cell_col):
            ss_cell += len(cell_group) * (cell_group[value_col].mean() - state_mean) ** 2

    ss_year = 0.0
    for _, group in data.groupby("year"):
        ss_year += len(group) * (group[value_col].mean() - grand) ** 2

    ss_resid = max(total - ss_state - ss_cell - ss_year, 0.0)
    components = {
        "state": ss_state,
        "power_cell_within_state": ss_cell,
        "year": ss_year,
        "residual_cell_x_year": ss_resid,
    }
    rows = [
        {
            "metric": value_col,
            "component": name,
            "sum_of_squares": value,
            "pct_of_total": 100.0 * value / total,
            "n_observations": len(data),
            "n_cells": int(data[cell_col].nunique()),
            "note": (
                "field-within-cell variance is zero by construction; "
                "residual is cell x year, not within-cell field noise"
            ),
        }
        for name, value in components.items()
    ]
    return pd.DataFrame(rows)


def state_summary(df: pd.DataFrame, value_col: str) -> pd.DataFrame:
    rows = []
    for state, group in df.groupby("state"):
        values = _clean(group[value_col])
        lo, hi = bootstrap_ci(values)
        rows.append(
            {
                "metric": value_col,
                "state": state,
                "n": int(values.size),
                "mean": float(np.mean(values)),
                "median": float(np.median(values)),
                "std": float(np.std(values, ddof=1)) if values.size > 1 else 0.0,
                "min": float(np.min(values)),
                "max": float(np.max(values)),
                "median_ci_lo": lo,
                "median_ci_hi": hi,
            }
        )
    return pd.DataFrame(rows)


def json_safe(value):
    """Recursively convert numpy/pandas scalars for JSON output."""
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value
