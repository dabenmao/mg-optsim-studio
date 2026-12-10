"""Multi-dimensional seasonal/weekday/weekend TOU and demand-window tariff expander."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import numpy as np

from mg_optsim.schemas.config import DemandWindowDef, TariffConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries


@dataclass
class ExpandedTariff:
    tou_buy_rate: np.ndarray              # shape (N_T,)
    export_rate: np.ndarray               # shape (N_T,)
    needs_grid_binary_mask: np.ndarray    # bool shape (N_T,)
    demand_windows: List[DemandWindowDef]
    demand_window_masks: np.ndarray       # bool shape (W, N_T)
    period_labels: np.ndarray             # int: 0=offpeak, 1=std, 2=peak

    def slice_by_indices(self, indices: np.ndarray) -> "ExpandedTariff":
        return ExpandedTariff(
            tou_buy_rate=self.tou_buy_rate[indices],
            export_rate=self.export_rate[indices],
            needs_grid_binary_mask=self.needs_grid_binary_mask[indices],
            demand_windows=self.demand_windows,
            demand_window_masks=self.demand_window_masks[:, indices],
            period_labels=self.period_labels[indices],
        )


def expand_tariff_series(ts: AlignedTimeSeries, tariff: TariffConfig) -> ExpandedTariff:
    """Expand seasonal/day-type/hour tariff configuration to full N_T vector arrays."""
    n = ts.n_steps
    tou_buy = np.zeros(n, dtype=np.float64)
    period_labels = np.zeros(n, dtype=np.int32)

    month_to_season: Dict[int, str] = {}
    for s in tariff.seasons:
        for m in s.months:
            month_to_season[m] = s.name

    for m in range(1, 13):
        s_name = month_to_season.get(m, tariff.seasons[0].name)
        day_rates = tariff.tou_energy_rates[s_name]
        m_mask = ts.months == m

        for wknd_flag, hr_cfg in ((False, day_rates.weekday), (True, day_rates.weekend)):
            sub_mask = m_mask & (ts.is_weekend == wknd_flag)
            if not np.any(sub_mask):
                continue

            peak_set = set(hr_cfg.peak_hours)
            std_set = set(hr_cfg.std_hours) if hr_cfg.std_hours is not None else set(range(24)) - peak_set

            is_peak = np.isin(ts.hours_of_day, list(peak_set))
            is_std = np.isin(ts.hours_of_day, list(std_set)) & (~is_peak)

            rates_arr = np.where(is_peak, hr_cfg.peak, np.where(is_std, hr_cfg.std, hr_cfg.offpeak))
            lbl_arr = np.where(is_peak, 2, np.where(is_std, 1, 0))

            tou_buy[sub_mask] = rates_arr[sub_mask]
            period_labels[sub_mask] = lbl_arr[sub_mask]

    export_rate = np.full(n, tariff.export_feedin_rate_per_kwh, dtype=np.float64)
    # Complementary relaxation holds strictly when tou_buy > export_rate and tou_buy > 0
    needs_bin = (tou_buy <= export_rate + 1e-9) | (tou_buy <= 0.0)

    windows = list(tariff.demand_charges)
    if not windows:
        windows = [DemandWindowDef(window_id="w0_all_hours", rate_per_unit_month=0.0, active_hours="all")]

    w_masks = np.zeros((len(windows), n), dtype=bool)
    for w_idx, w_def in enumerate(windows):
        if w_def.active_hours == "all":
            w_masks[w_idx, :] = True
        else:
            w_masks[w_idx, :] = np.isin(ts.hours_of_day, w_def.active_hours)

    return ExpandedTariff(
        tou_buy_rate=tou_buy,
        export_rate=export_rate,
        needs_grid_binary_mask=needs_bin,
        demand_windows=windows,
        demand_window_masks=w_masks,
        period_labels=period_labels,
    )
