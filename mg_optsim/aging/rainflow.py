"""ASTM E1049-85 4-point Rainflow cycle counting for battery SOC trajectories."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np


def extract_turning_points(series: np.ndarray, eps: float = 1e-9) -> List[float]:
    """Extract local extrema (peaks and valleys) preserving first and last points."""
    arr = np.asarray(series, dtype=np.float64)
    if arr.size <= 2:
        return arr.tolist()

    # Remove consecutive duplicates
    dedup = [float(arr[0])]
    for val in arr[1:]:
        if abs(float(val) - dedup[-1]) > eps:
            dedup.append(float(val))
    if len(dedup) <= 2:
        return dedup

    tp = [dedup[0]]
    for i in range(1, len(dedup) - 1):
        d1 = dedup[i] - dedup[i - 1]
        d2 = dedup[i + 1] - dedup[i]
        if d1 * d2 < 0.0:
            tp.append(dedup[i])
    tp.append(dedup[-1])
    return tp


def rainflow_count(soc_series: np.ndarray) -> List[Tuple[float, float, float]]:
    """
    Standard 4-point ASTM E1049-85 Rainflow Counting.
    Returns list of (dod, mean_soc, weight) where weight is 1.0 (full cycle) or 0.5 (half cycle).
    """
    points = extract_turning_points(soc_series)
    if len(points) < 2:
        return []

    stack: List[float] = []
    cycles: List[Tuple[float, float, float]] = []

    for pt in points:
        stack.append(pt)
        while len(stack) >= 4:
            x0, x1, x2, x3 = stack[-4], stack[-3], stack[-2], stack[-1]
            r_inner = abs(x2 - x1)
            r_left = abs(x1 - x0)
            r_right = abs(x3 - x2)
            if r_inner <= r_left + 1e-12 and r_inner <= r_right + 1e-12:
                # Extract full cycle [x1, x2]
                dod = r_inner
                mean_soc = 0.5 * (x1 + x2)
                if dod > 1e-9:
                    cycles.append((dod, mean_soc, 1.0))
                # Remove x1 and x2
                stack.pop(-2)
                stack.pop(-2)
            else:
                break

    # Remaining turning points on stack form half cycles
    for i in range(len(stack) - 1):
        dod = abs(stack[i + 1] - stack[i])
        mean_soc = 0.5 * (stack[i + 1] + stack[i])
        if dod > 1e-9:
            cycles.append((dod, mean_soc, 0.5))

    return cycles
