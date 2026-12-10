"""Strictly causal short-horizon forecaster and monthly demand target initializer."""

from __future__ import annotations

from typing import Tuple

import numpy as np

from mg_optsim.schemas.config import EmsSettingsConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries


class CausalForecaster:
    """
    Provides strictly causal (past/present + noisy short-horizon) forecasts
    to eliminate MILP perfect-foresight bias in Layer 2 EMS simulation.
    """

    def __init__(
        self,
        ts: AlignedTimeSeries,
        ems_cfg: EmsSettingsConfig,
        seed: int = 2026,
    ) -> None:
        self.ts = ts
        self.horizon_steps = max(1, int(round(ems_cfg.forecast_horizon_h / ts.timestep_h)))
        rng = np.random.default_rng(seed + 101)
        sigma = ems_cfg.forecast_rmse_pct

        load_tot = ts.load_total
        noise_l = 1.0 + rng.normal(0.0, sigma, size=ts.n_steps)
        noise_p = 1.0 + rng.normal(0.0, sigma, size=ts.n_steps)
        self.noisy_load = np.maximum(0.0, load_tot * noise_l)
        self.noisy_pv_pu = np.clip(ts.pv_pu * noise_p, 0.0, 1.0)

        # Causal running-history monthly peak estimate (uses prior month peak or first 48h initial estimate)
        self.steps_per_day = int(round(24.0 / ts.timestep_h))
        self.prev_day_peak_load = np.zeros(365, dtype=np.float64)
        for d in range(365):
            s = d * self.steps_per_day
            e = min(ts.n_steps, s + self.steps_per_day)
            self.prev_day_peak_load[d] = float(np.max(load_tot[s:e]))

    def initial_month_demand_target(
        self,
        month: int,
        prev_month_actual_peak: float,
        pcs_kw: float,
        bess_kwh: float,
        pv_ac_kw: float,
        contract_min: float,
        ratchet_floor: float,
    ) -> float:
        """
        Estimate causal initial monthly demand target at start of month m
        without peeking at future month's exact peak.
        """
        m_indices = np.where(self.ts.months == month)[0]
        if prev_month_actual_peak > 1e-3:
            baseline_peak = prev_month_actual_peak
        else:
            # Month 1: only inspect first 2 days of noisy forecast to seed initial target
            ed = min(len(m_indices), 2 * self.steps_per_day)
            baseline_peak = float(np.max(self.noisy_load[m_indices[:ed]])) if ed > 0 else 0.0

        # Estimate achievable peak shaving depth from PCS power and usable work-band energy
        shave_cap = min(pcs_kw * 0.80, bess_kwh * 0.35) + pv_ac_kw * 0.25
        est = max(0.0, baseline_peak - shave_cap)
        return max(contract_min, ratchet_floor, est)

    def window_mean_net_load(self, t: int, pv_ac_kw: float, pv_dc_kw: float) -> Tuple[float, float]:
        """Return noisy short-horizon average load and PV over [t, t + horizon_steps)."""
        ed = min(self.ts.n_steps, t + self.horizon_steps)
        avg_load = float(np.mean(self.noisy_load[t:ed]))
        avg_pv = float(np.mean(self.noisy_pv_pu[t:ed])) * min(pv_dc_kw, pv_ac_kw)
        return avg_load, avg_pv
