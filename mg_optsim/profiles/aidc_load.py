"""AIDC dynamic PUE and GPU step-pulse load profile synthesis."""

from __future__ import annotations

from typing import Tuple

import numpy as np

from mg_optsim.schemas.config import AidcParamsConfig


def compute_dynamic_pue(temp_amb_c: np.ndarray, aidc_cfg: AidcParamsConfig) -> np.ndarray:
    """
    Compute ambient-temperature-coupled PUE(T):
      PUE(T) = PUE_0 + a1 * max(0, T - T_free) + a2 * max(0, T - T_chiller)^2
    """
    d_free = np.maximum(0.0, temp_amb_c - aidc_cfg.t_free_c)
    d_chill = np.maximum(0.0, temp_amb_c - aidc_cfg.t_chiller_c)
    return aidc_cfg.pue_base + aidc_cfg.a1_free_slope * d_free + aidc_cfg.a2_chiller_quad * (d_chill ** 2)


def synthesize_aidc_profiles(
    n_steps: int,
    timestep_h: float,
    temp_amb_c: np.ndarray,
    aidc_cfg: AidcParamsConfig,
    seed: int = 2026,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Synthesize GPU training/inference step-load bursts + cooling chiller load:
      - load_t1: Core GPU racks + liquid cooling CDUs (uninterruptible)
      - load_t2: Redundant chillers / CRAHs (important cooling)
      - load_t3c: Auxiliary office/lighting/non-critical facility load
      - pue: Dynamic PUE time series
    """
    rng = np.random.default_rng(seed)
    pue = compute_dynamic_pue(temp_amb_c, aidc_cfg)

    it_base = aidc_cfg.it_base_kw
    it_peak = max(it_base, aidc_cfg.it_peak_kw)
    span = it_peak - it_base

    # Simulate realistic multi-hour training epochs + sharp checkpoint / inference step bursts
    steps_per_hour = int(round(1.0 / timestep_h))
    it_load = np.full(n_steps, it_base, dtype=np.float64)

    t = 0
    while t < n_steps:
        regime = rng.random()
        if regime < 0.25:
            # High training burst / inference wave
            dur = int(rng.integers(max(2, 1 * steps_per_hour), max(4, 6 * steps_per_hour)))
            level = it_base + span * rng.uniform(0.75, 1.0)
        elif regime < 0.38:
            # Checkpoint / synchronization dip-and-spike
            dur = int(rng.integers(1, max(2, 2 * steps_per_hour)))
            level = it_base + span * rng.uniform(0.10, 0.35)
        else:
            # Steady cluster utilization
            dur = int(rng.integers(max(2, 2 * steps_per_hour), max(6, 10 * steps_per_hour)))
            level = it_base + span * rng.uniform(0.45, 0.72)

        ed = min(n_steps, t + dur)
        jitter = rng.normal(0.0, 0.015 * it_peak, size=ed - t)
        it_load[t:ed] = np.clip(level + jitter, 0.85 * it_base, it_peak)
        t = ed

    total_facility = it_load * pue
    cooling_and_overhead = np.maximum(0.0, total_facility - it_load)

    # T1: Core IT + 40% direct liquid cooling CDU pumps; T2: 50% chiller plant; T3c: 10% aux/lighting
    load_t1 = it_load + 0.40 * cooling_and_overhead
    load_t2 = 0.50 * cooling_and_overhead
    load_t3c = 0.10 * cooling_and_overhead + 0.015 * it_base
    return load_t1, load_t2, load_t3c, pue
