"""True 2D Re-Optimized Optimal System Type (OST) Phase-Diagram Surface Engine."""

from __future__ import annotations

import copy
import math
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Literal, Tuple

import numpy as np

from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.schemas.config import ProjectConfig

PARAM_META: Dict[str, Tuple[str, str]] = {
    "fuel_price_per_l": ("燃油单价 Fuel Price", "/L"),
    "bess_capex_per_kwh": ("储能电芯单价 BESS CAPEX", "/kWh"),
    "pv_capex_per_kwp": ("光伏直流单价 PV CAPEX", "/kWp"),
    "grid_tariff_scale": ("电网电价倍率 Grid Tariff Scale", "×"),
    "wind_capex_per_kw": ("风电单价 Wind CAPEX", "/kW"),
}

ARCH_COLOR_PALETTE: Dict[str, str] = {
    "PV+BESS+Grid": "#1565A8",
    "PV+BESS+DG+Grid": "#0D9468",
    "PV+BESS+DG": "#047857",
    "PV+Wind+BESS+Grid": "#0284C7",
    "PV+Wind+BESS+DG+Grid": "#0F766E",
    "PV+Wind+BESS+DG": "#115E59",
    "PV+Wind+BESS": "#059669",
    "PV+BESS": "#10B981",
    "PV+Grid": "#D97706",
    "PV+DG+Grid": "#EA580C",
    "PV+DG": "#C2410C",
    "BESS+DG": "#7C3AED",
    "BESS+Grid": "#4F46E5",
    "DG+Grid": "#9333EA",
    "Grid Only": "#64748B",
    "Infeasible": "#DC2626",
}

FALLBACK_COLORS = ["#0891B2", "#2563EB", "#D97706", "#7C3AED", "#DB2777", "#65A30D"]


def _classify_architecture(
    pv_kwp: float,
    wind_kw: float,
    bess_kwh: float,
    dg_kw: float,
    grid_imp_kwh: float,
    success: bool,
) -> Tuple[str, str]:
    if not success:
        return "Infeasible", "无可行解"
    parts: List[str] = []
    if pv_kwp > 10.0:
        parts.append("PV")
    if wind_kw > 10.0:
        parts.append("Wind")
    if bess_kwh > 10.0:
        parts.append("BESS")
    if dg_kw > 10.0:
        parts.append("DG")
    if grid_imp_kwh > 100.0:
        parts.append("Grid")
    if not parts:
        return "Grid Only", "纯市电 (Grid Only)"
    if parts == ["Grid"]:
        return "Grid Only", "纯市电 (Grid Only)"
    code = "+".join(parts)
    return code, code


def _apply_param(cfg: ProjectConfig, param: str, val: float) -> None:
    if param == "fuel_price_per_l":
        cfg.assets_candidate.diesel_pool.fuel_price_per_l = float(val)
    elif param == "bess_capex_per_kwh":
        cfg.assets_candidate.bess.capex_energy_per_kwh = float(val)
    elif param == "pv_capex_per_kwp":
        cfg.assets_candidate.pv.capex_dc_per_kwp = float(val)
    elif param == "wind_capex_per_kw":
        cfg.assets_candidate.wind.capex_per_kw = float(val)
    elif param == "grid_tariff_scale":
        scale = float(val)
        for season_rates in cfg.tariff.tou_energy_rates.values():
            for dt_rates in (season_rates.weekday, season_rates.weekend):
                dt_rates.peak = round(dt_rates.peak * scale, 5)
                dt_rates.std = round(dt_rates.std * scale, 5)
                dt_rates.offpeak = round(dt_rates.offpeak * scale, 5)
        for dw in cfg.tariff.demand_charges:
            dw.rate_per_unit_month = round(dw.rate_per_unit_month * scale, 4)


def run_ost_surface(
    config: ProjectConfig,
    x_param: str = "fuel_price_per_l",
    y_param: str = "bess_capex_per_kwh",
    grid_size: Literal[3, 4] = 3,
) -> Dict[str, Any]:
    """
    Re-run HiGHS MILP global sizing over a 2D (x_param × y_param) design space
    to plot the HOMER Optimal System Type (OST) topology boundary map.
    """
    t0 = time.perf_counter()
    factors = (0.70, 1.00, 1.35) if grid_size == 3 else (0.65, 0.90, 1.15, 1.45)

    base_cfg = config.model_copy(deep=True)
    # Use 1h resolution during 2D MILP surface sweep for fast, interactive convergence
    base_cfg.project_meta.timestep_h = 1.0
    ts = load_or_synthesize_timeseries(base_cfg)
    annual_load_kwh = max(float(np.sum(ts.load_total) * ts.timestep_h), 1.0)

    def _base_val(p: str) -> float:
        if p == "fuel_price_per_l":
            return max(0.05, base_cfg.assets_candidate.diesel_pool.fuel_price_per_l)
        if p == "bess_capex_per_kwh":
            return max(10.0, base_cfg.assets_candidate.bess.capex_energy_per_kwh)
        if p == "pv_capex_per_kwp":
            return max(10.0, base_cfg.assets_candidate.pv.capex_dc_per_kwp)
        if p == "wind_capex_per_kw":
            return max(10.0, base_cfg.assets_candidate.wind.capex_per_kw)
        return 1.0

    x0 = _base_val(x_param)
    y0 = _base_val(y_param)
    x_vals = [round(x0 * f, 3 if x_param in ("fuel_price_per_l", "grid_tariff_scale") else 1) for f in factors]
    y_vals = [round(y0 * f, 3 if y_param in ("fuel_price_per_l", "grid_tariff_scale") else 1) for f in factors]

    opt = HiGHSMicrogridOptimizer()

    def _solve_cell(pair: Tuple[int, int, float, float]):
        yi, xi, yv, xv = pair
        cfg_ij = copy.deepcopy(base_cfg)
        _apply_param(cfg_ij, x_param, xv)
        _apply_param(cfg_ij, y_param, yv)
        milp_res = opt.solve(
            cfg_ij,
            ts,
            mode="aggregated_fast",
            mip_rel_gap=0.06,
            time_limit_s=20.0,
        )
        return yi, xi, yv, xv, milp_res

    tasks = [(yi, xi, yv, xv) for yi, yv in enumerate(y_vals) for xi, xv in enumerate(x_vals)]
    with ThreadPoolExecutor(max_workers=min(2, len(tasks))) as pool:
        results = list(pool.map(_solve_cell, tasks))

    results.sort(key=lambda r: (r[0], r[1]))
    arch_registry: Dict[str, Dict[str, Any]] = {}
    cells: List[List[Dict[str, Any]]] = [[] for _ in range(len(y_vals))]

    for yi, xi, yv, xv, milp_res in results:
        caps = milp_res.capacities
        has_feasible = bool(
            milp_res.success
            or (
                math.isfinite(milp_res.objective_tac)
                and milp_res.max_power_balance_residual < 1e-3
            )
        )
        code, label = _classify_architecture(
            caps.pv_dc_kwp,
            caps.wind_kw,
            caps.bess_energy_kwh,
            caps.diesel_total_kw,
            milp_res.annual_grid_imp_kwh,
            has_feasible,
        )
        if code not in arch_registry:
            idx = len(arch_registry)
            color = ARCH_COLOR_PALETTE.get(code, FALLBACK_COLORS[idx % len(FALLBACK_COLORS)])
            arch_registry[code] = {
                "arch_id": idx,
                "arch_code": code,
                "arch_label": label,
                "color": color,
                "count": 0,
            }
        arch_registry[code]["count"] += 1
        arch_meta = arch_registry[code]
        lcoe = (
            round(milp_res.objective_tac / annual_load_kwh, 4)
            if has_feasible and np.isfinite(milp_res.objective_tac)
            else None
        )
        cells[yi].append(
            {
                "xi": xi,
                "yi": yi,
                "x_val": xv,
                "y_val": yv,
                "arch_id": arch_meta["arch_id"],
                "arch_code": code,
                "arch_label": label,
                "color": arch_meta["color"],
                "lcoe": lcoe,
                "tac": round(milp_res.objective_tac, 0) if np.isfinite(milp_res.objective_tac) else None,
                "pv_mw": round(caps.pv_dc_kwp / 1000.0, 2),
                "wind_mw": round(caps.wind_kw / 1000.0, 2),
                "bess_mwh": round(caps.bess_energy_kwh / 1000.0, 2),
                "dg_mw": round(caps.diesel_total_kw / 1000.0, 2),
                "success": has_feasible,
            }
        )

    curr = config.project_meta.currency
    x_name, x_unit = PARAM_META.get(x_param, (x_param, ""))
    y_name, y_unit = PARAM_META.get(y_param, (y_param, ""))
    x_unit_fmt = x_unit if x_unit == "×" else f"{curr}{x_unit}"
    y_unit_fmt = y_unit if y_unit == "×" else f"{curr}{y_unit}"

    return {
        "x_param": x_param,
        "y_param": y_param,
        "x_label": f"{x_name} ({x_unit_fmt})",
        "y_label": f"{y_name} ({y_unit_fmt})",
        "x_vals": x_vals,
        "y_vals": y_vals,
        "grid_size": grid_size,
        "ost_timestep_h": 1.0,
        "solve_total_s": round(time.perf_counter() - t0, 2),
        "architectures": list(arch_registry.values()),
        "cells": cells,
    }
