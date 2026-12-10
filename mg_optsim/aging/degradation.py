"""Multi-year LFP battery degradation (Rainflow cycle aging + Arrhenius calendar aging)."""

from __future__ import annotations

import math
from typing import List

import numpy as np

from mg_optsim.aging.rainflow import rainflow_count
from mg_optsim.schemas.config import BessCandidateConfig
from mg_optsim.schemas.outputs import AgingYearRecord


def evaluate_multi_year_degradation(
    soc_series: np.ndarray,
    temp_amb_c: np.ndarray,
    p_ch_kw: np.ndarray,
    p_dis_kw: np.ndarray,
    e_nom_kwh: float,
    timestep_h: float,
    project_years: int,
    bess_cfg: BessCandidateConfig,
) -> List[AgingYearRecord]:
    """
    Evaluate 1..project_years SOH trajectory combining:
      - Rainflow cycle aging (power-law DoD + C-rate + mean SOC stress)
      - Arrhenius calendar aging (temperature + SOC stress)
      - Automatic cell augmentation when SOH drops below eol_soh_threshold
    """
    records: List[AgingYearRecord] = []
    if e_nom_kwh <= 1e-6:
        for y in range(1, project_years + 1):
            records.append(
                AgingYearRecord(
                    year=y, soh_start=1.0, soh_end=1.0, eq_full_cycles=0.0,
                    cycle_fade_pct=0.0, calendar_fade_pct=0.0, augmented_this_year=False, available_kwh=0.0,
                )
            )
        return records

    cycles = rainflow_count(soc_series)
    eq_full_cycles = float(sum(dod * w for dod, _, w in cycles))

    # Calibrated LFP cycle fade coefficient (configurable via bess_cfg.cycle_fade_alpha):
    # Default 5.8e-5 gives ~7,321 cycles at DoD=60%, 0.50C, EOL=80%
    alpha_cyc = float(getattr(bess_cfg, "cycle_fade_alpha", 5.8e-5) or 5.8e-5)
    beta_dod = 1.65
    gamma_soc = 0.25

    avg_c_rate = float(np.mean(np.maximum(p_ch_kw, p_dis_kw))) / max(e_nom_kwh, 1.0)
    c_stress = math.exp(0.18 * avg_c_rate)
    base_cyc_fade = float(
        sum(w * alpha_cyc * (dod ** beta_dod) * c_stress * math.exp(gamma_soc * abs(m_soc - 0.5)) for dod, m_soc, w in cycles)
    )

    # Arrhenius calendar fade: at 25C (298.15K) & avg SOC=0.5, ~1.2%/yr baseline calendar aging
    # Liquid cooling regulates cell temperature in [20C, 34C]
    t_cell_k = np.clip(temp_amb_c + 4.0, 18.0, 34.0) + 273.15
    t_ref_k = 298.15
    ea_over_r = 2800.0
    k_cal_hourly = 0.011 / 8760.0
    cal_weights = np.exp(-ea_over_r * (1.0 / t_cell_k - 1.0 / t_ref_k)) * (1.0 + 0.30 * soc_series)
    base_cal_fade = float(np.sum(cal_weights) * timestep_h * k_cal_hourly)

    soh = 1.0
    eol = bess_cfg.eol_soh_threshold
    for y in range(1, project_years + 1):
        soh_start = soh
        # As capacity shrinks, equivalent depth increases slightly (~1/soh^0.5)
        cyc_fade = min(0.15, base_cyc_fade * (1.0 / max(soh_start, 0.5)) ** 0.4)
        cal_fade = base_cal_fade
        soh_end = max(0.0, soh_start - cyc_fade - cal_fade)
        augmented = False
        if soh_end <= eol and y < project_years:
            augmented = True
            soh_next = 1.0
        else:
            soh_next = soh_end

        records.append(
            AgingYearRecord(
                year=y,
                soh_start=round(soh_start, 4),
                soh_end=round(soh_end, 4),
                eq_full_cycles=round(eq_full_cycles, 2),
                cycle_fade_pct=round(cyc_fade * 100.0, 3),
                calendar_fade_pct=round(cal_fade * 100.0, 3),
                augmented_this_year=augmented,
                available_kwh=round(e_nom_kwh * soh_start, 2),
            )
        )
        soh = soh_next

    return records
