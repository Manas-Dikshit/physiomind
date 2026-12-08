"""Resampling helpers. Intervals are percentile intervals; callers add stated resolution floors."""
from __future__ import annotations

import numpy as np


def percentile_interval(samples, level: float = 0.95) -> tuple[float, float]:
    a = (1 - level) / 2 * 100
    lo, hi = np.percentile(np.asarray(samples, float), [a, 100 - a])
    return float(lo), float(hi)


def block_bootstrap(x, stat, rng: np.random.Generator, n_boot: int = 400, block: int | None = None) -> np.ndarray:
    """Moving-block bootstrap of a statistic over a serially dependent sequence."""
    x = np.asarray(x, float)
    n = len(x)
    b = block or max(1, int(round(n ** (1 / 3))))
    b = min(b, n)
    n_blocks = -(-n // b)
    out = np.empty(n_boot)
    for i in range(n_boot):
        starts = rng.integers(0, n - b + 1, n_blocks)
        s = np.concatenate([x[j:j + b] for j in starts])[:n]
        out[i] = stat(s)
    return out


def wrap_deg(a):
    return (np.asarray(a, float) + 180.0) % 360.0 - 180.0


def circular_mean_deg(angles) -> float:
    r = np.deg2rad(np.asarray(angles, float))
    return float(np.rad2deg(np.arctan2(np.mean(np.sin(r)), np.mean(np.cos(r)))))


def circular_interval(angles, center: float, level: float = 0.95) -> tuple[float, float]:
    """Percentile interval of angular deviations around `center` (degrees, may exceed +-180 after wrap)."""
    d = wrap_deg(np.asarray(angles, float) - center)
    lo, hi = percentile_interval(d, level)
    return center + lo, center + hi


def block_indices(n: int, rng: np.random.Generator, block: int | None = None) -> np.ndarray:
    """Moving-block bootstrap resample of range(n), keeping serial dependence of neighbouring windows."""
    b = min(block or max(1, int(round(n ** (1 / 3)))), n)
    starts = rng.integers(0, n - b + 1, -(-n // b))
    return np.concatenate([np.arange(s, s + b) for s in starts])[:n]
