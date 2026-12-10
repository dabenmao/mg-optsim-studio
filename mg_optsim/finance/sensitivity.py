"""Two-factor sensitivity matrix and Monte Carlo outage stress testing."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List

import numpy as np

from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
from mg_optsim.finance.base_case import run_base_case
from mg_optsim.finance.cashflow import BankableFinancialEvaluator
from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries, InstalledCapacities


def _apply_param(cfg: ProjectConfig, param_name: str, val: float) -> None:
    if param_name == "bess_capex_per_kwh":
        cfg.assets_candidate.bess.capex_energy_per_kwh = val
    elif param_name == "fuel_price_per_l":
        cfg.assets_candidate.diesel_pool.fuel_price_per_l = val
    elif param_name == "wacc_real":
        cfg.finance.wacc_real = val
    elif param_name == "pv_capex_per_kwp":
        cfg.assets_candidate.pv.capex_dc_per_kwp = val
    elif param_name == "grid_escalation_pct":
        cfg.tariff.grid_escalation_pct = val
    else:
        raise ValueError(f"Unsupported sensitivity parameter: {param_name}")


def run_two_factor_matrix(
    config: ProjectConfig,
    ts: AlignedTimeSeries,
    capacities: InstalledCapacities,
    x_param: str,
    x_vals: List[float],
    y_param: str,
    y_vals: List[float],
) -> Dict[str, Any]:
    """Evaluate N x M sensitivity grid on Post-Tax Project IRR (%) and NPV."""
    sim = FiveStateEmsSimulator()
    fin = BankableFinancialEvaluator()
    base_ems = sim.simulate(config, ts, capacities, multi_year_aging=True)
    base_ref = run_base_case(config, ts, capacities)

    irr_matrix: List[List[float | None]] = []
    npv_matrix: List[List[float]] = []

    for yv in y_vals:
        irr_row: List[float | None] = []
        npv_row: List[float] = []
        for xv in x_vals:
            c_mod = deepcopy(config)
            _apply_param(c_mod, x_param, xv)
            _apply_param(c_mod, y_param, yv)
            # Re-evaluate finance directly when physical prices don't alter dispatch, or re-sim if needed
            if x_param == "fuel_price_per_l" or y_param == "fuel_price_per_l":
                ems_res = sim.simulate(c_mod, ts, capacities, multi_year_aging=False)
                base_mod = run_base_case(c_mod, ts, capacities)
                rep = fin.evaluate(c_mod, ems_res, base_mod)
            else:
                rep = fin.evaluate(c_mod, base_ems, base_ref)
            irr_row.append(rep.project_irr_posttax_pct)
            npv_row.append(rep.npv_wacc)
        irr_matrix.append(irr_row)
        npv_matrix.append(npv_row)

    return {
        "x_param": x_param,
        "x_vals": x_vals,
        "y_param": y_param,
        "y_vals": y_vals,
        "irr_posttax_matrix": irr_matrix,
        "npv_matrix": npv_matrix,
    }


def run_monte_carlo_outages(
    config: ProjectConfig,
    capacities: InstalledCapacities,
    n_trials: int = 10,
) -> Dict[str, Any]:
    """Run multi-seed stochastic outage stress tests under fixed capacities."""
    sim = FiveStateEmsSimulator()
    fin = BankableFinancialEvaluator()
    shed_t1_list: List[float] = []
    shed_t12_list: List[float] = []
    irr_list: List[float] = []
    pass_rate_list: List[float] = []

    base_seed = config.grid_reliability.random_seed
    for i in range(n_trials):
        c_i = deepcopy(config)
        c_i.grid_reliability.random_seed = base_seed + 1000 + i
        if c_i.grid_reliability.outage_mode == "none":
            c_i.grid_reliability.outage_mode = "stochastic"
            c_i.grid_reliability.saifi_events_per_year = max(2.0, c_i.grid_reliability.saifi_events_per_year)
        ts_i = load_or_synthesize_timeseries(c_i)
        ems_i = sim.simulate(c_i, ts_i, capacities, multi_year_aging=False)
        base_i = run_base_case(c_i, ts_i, capacities)
        rep_i = fin.evaluate(c_i, ems_i, base_i)

        shed_t1_list.append(ems_i.shed_t1_kwh)
        shed_t12_list.append(ems_i.shed_t1_kwh + ems_i.shed_t2_kwh)
        pass_rate_list.append(ems_i.transient_audit.pass_rate_pct)
        if rep_i.project_irr_posttax_pct is not None:
            irr_list.append(rep_i.project_irr_posttax_pct)

    return {
        "n_trials": n_trials,
        "shed_t1_kwh_p50": round(float(np.percentile(shed_t1_list, 50)), 2),
        "shed_t1_kwh_p90": round(float(np.percentile(shed_t1_list, 90)), 2),
        "shed_t12_kwh_p90": round(float(np.percentile(shed_t12_list, 90)), 2),
        "seamless_pass_rate_min_pct": round(float(min(pass_rate_list)), 2),
        "irr_posttax_p10_pct": round(float(np.percentile(irr_list, 10)), 2) if irr_list else None,
        "irr_posttax_p50_pct": round(float(np.percentile(irr_list, 50)), 2) if irr_list else None,
    }
