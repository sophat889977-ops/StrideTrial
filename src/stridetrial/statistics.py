"""Small-sample paired statistics with deterministic uncertainty estimates."""

from __future__ import annotations

from math import ceil, comb

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


def percentile_interval(values: FloatArray, *, seed: int = 20260812) -> tuple[float, float]:
    if values.size == 1:
        value = float(values[0])
        return value, value
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, values.size, size=(10_000, values.size))
    medians = np.median(values[indices], axis=1)
    low, high = np.percentile(medians, [2.5, 97.5])
    return float(low), float(high)


def sign_test_one_sided(values: FloatArray, *, positive: bool) -> float:
    nonzero = values[values != 0]
    n = int(nonzero.size)
    if n == 0:
        return 1.0
    successes = int(np.count_nonzero(nonzero > 0 if positive else nonzero < 0))
    tail = sum(comb(n, count) for count in range(successes, n + 1))
    return float(tail / (2**n))


def recommended_pair_count(values: FloatArray, minimum_effect: float) -> int:
    if values.size < 2:
        return 8
    mad = float(np.median(np.abs(values - np.median(values))))
    robust_sd = 1.4826 * mad
    if robust_sd <= 1e-12:
        return 5
    estimate = ceil((2.8 * robust_sd / minimum_effect) ** 2)
    return int(np.clip(estimate, 5, 50))

