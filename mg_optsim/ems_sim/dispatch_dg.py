"""Multi-unit diesel/gas generator fleet controller (LF / CC / Eco-Cruise with hysteresis)."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np

from mg_optsim.schemas.config import DieselPoolConfig, EmsSettingsConfig


class DieselFleetController:
    """Manages unit commitment, min-up/min-down counters, hysteresis, and Willans fuel curve."""

    def __init__(
        self,
        units_kw: List[float],
        dg_cfg: DieselPoolConfig,
        ems_cfg: EmsSettingsConfig,
        timestep_h: float,
    ) -> None:
        self.units_kw = list(units_kw)
        self.n_units = len(self.units_kw)
        self.dg_cfg = dg_cfg
        self.ems_cfg = ems_cfg
        self.dt = timestep_h
        self.k_on = max(1, int(round(dg_cfg.min_up_hours / timestep_h)))
        self.k_off = max(1, int(round(dg_cfg.min_down_hours / timestep_h)))

        self.online = np.zeros(self.n_units, dtype=bool)
        self.on_steps = np.zeros(self.n_units, dtype=np.int32)
        self.off_steps = np.full(self.n_units, self.k_off, dtype=np.int32)
        self.fleet_active = False

    def step(
        self,
        net_deficit_kw: float,
        soc: float,
        bess_max_charge_kw: float,
        bess_max_discharge_kw: float,
        is_island: bool,
        force_grid_boost: bool = False,
    ) -> Tuple[np.ndarray, float, int]:
        """
        Dispatch diesel units for current step.
        Returns (p_units array, fuel_l_step, n_starts).
        """
        if self.n_units == 0 or (not is_island and not force_grid_boost):
            # Shut down if grid is available (unless grid-boost peak deficit requires DG)
            if (not is_island and not force_grid_boost) and np.any(self.online):
                self.online[:] = False
                self.on_steps[:] = 0
                self.off_steps[:] = self.k_off
                self.fleet_active = False
            return np.zeros(self.n_units, dtype=np.float64), 0.0, 0

        # Hysteresis engagement logic
        soc_on = self.ems_cfg.dg_soc_on
        soc_off = self.ems_cfg.dg_soc_off
        if force_grid_boost:
            self.fleet_active = True
        elif not self.fleet_active:
            if soc <= soc_on or net_deficit_kw > bess_max_discharge_kw + 1e-3:
                self.fleet_active = True
        else:
            if soc >= soc_off and net_deficit_kw <= bess_max_discharge_kw * 0.7:
                can_all_stop = all(
                    (not self.online[g]) or (self.on_steps[g] >= self.k_on)
                    for g in range(self.n_units)
                )
                if can_all_stop:
                    self.fleet_active = False

        # Target total diesel output according to dispatch mode
        r_min = self.dg_cfg.min_load_ratio
        mode = self.ems_cfg.dg_dispatch_mode
        total_fleet_cap = sum(self.units_kw)

        if not self.fleet_active:
            target_total = 0.0
        elif force_grid_boost or mode == "lf":
            # Load Following (and Grid-Boost): only cover the exact deficit without charging BESS with diesel
            target_total = max(0.0, min(total_fleet_cap, net_deficit_kw))
        elif mode == "cc":
            # Cycle Charging: run committed units near 85% rated to recharge BESS quickly
            max_useful = max(0.0, net_deficit_kw + bess_max_charge_kw)
            target_total = min(total_fleet_cap * 0.85, max_useful)
        else:
            # Eco-Cruise: run minimum number of units in 75~85% sweet spot, recharging BESS with surplus
            max_useful = max(0.0, net_deficit_kw + bess_max_charge_kw)
            target_total = min(total_fleet_cap, max(net_deficit_kw, min(max_useful, net_deficit_kw + 0.5 * bess_max_charge_kw)))

        # Decide how many units should be online (greedy largest-first or index order)
        prev_online = self.online.copy()
        desired_online = np.zeros(self.n_units, dtype=bool)
        if self.fleet_active and target_total > 1e-6:
            cum = 0.0
            for g in range(self.n_units):
                desired_online[g] = True
                cum += self.units_kw[g]
                if cum >= target_total - 1e-6 and cum * 0.85 >= net_deficit_kw - 1e-6:
                    break
            # Ensure at least units needed for net_deficit_kw
            if cum < net_deficit_kw - 1e-6:
                for g in range(self.n_units):
                    if not desired_online[g]:
                        desired_online[g] = True
                        cum += self.units_kw[g]
                        if cum >= net_deficit_kw - 1e-6:
                            break

        # Enforce min-up / min-down constraints
        new_online = prev_online.copy()
        for g in range(self.n_units):
            if desired_online[g] and not prev_online[g]:
                if self.off_steps[g] >= self.k_off:
                    new_online[g] = True
            elif not desired_online[g] and prev_online[g]:
                if self.on_steps[g] >= self.k_on:
                    new_online[g] = False

        # Emergency override: if net_deficit_kw > online capacity, force start eligible offline units
        online_cap = sum(self.units_kw[g] for g in range(self.n_units) if new_online[g])
        if self.fleet_active and online_cap < net_deficit_kw - 1e-6:
            for g in range(self.n_units):
                if not new_online[g]:
                    new_online[g] = True
                    online_cap += self.units_kw[g]
                    if online_cap >= net_deficit_kw - 1e-6:
                        break

        n_starts = int(np.sum(new_online & (~prev_online)))
        for g in range(self.n_units):
            if new_online[g]:
                self.on_steps[g] = (self.on_steps[g] + 1) if prev_online[g] else 1
                self.off_steps[g] = 0
            else:
                self.off_steps[g] = (self.off_steps[g] + 1) if (not prev_online[g]) else 1
                self.on_steps[g] = 0
        self.online = new_online

        # Allocate power across online units respecting [r_min * P_g, P_g]
        p_units = np.zeros(self.n_units, dtype=np.float64)
        online_indices = [g for g in range(self.n_units) if self.online[g]]
        if not online_indices:
            return p_units, 0.0, n_starts

        min_sum = sum(r_min * self.units_kw[g] for g in online_indices)
        max_sum = sum(self.units_kw[g] for g in online_indices)
        # Never exceed net_deficit_kw + bess_max_charge_kw unless min_sum forces it (excess will curtail PV or be absorbed)
        total_out = min(max_sum, max(min_sum, target_total))

        rem = total_out - min_sum
        for g in online_indices:
            p_base = r_min * self.units_kw[g]
            head = self.units_kw[g] - p_base
            add = min(rem, head)
            p_units[g] = p_base + add
            rem -= add

        # Compute Willans fuel consumption (L/step)
        fuel_l = 0.0
        for g in online_indices:
            rate_l_per_h = (
                self.dg_cfg.fuel_intercept_l_per_h_kw * self.units_kw[g]
                + self.dg_cfg.fuel_slope_l_per_kwh * p_units[g]
            )
            fuel_l += rate_l_per_h * self.dt

        return p_units, fuel_l, n_starts
