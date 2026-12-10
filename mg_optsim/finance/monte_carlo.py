"""Monte Carlo Probabilistic Risk Analysis (P10/P50/P90, VaR/CVaR, Tornado, Cashflow Fan)."""

from __future__ import annotations

import copy
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
from mg_optsim.finance.base_case import run_base_case
from mg_optsim.finance.cashflow import BankableFinancialEvaluator
from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.profiles.outage import generate_outage_masks
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries, InstalledCapacities


def _latin_hypercube_normal(rng: np.random.Generator, n: int, dims: int) -> np.ndarray:
    """Stratified Latin-Hypercube standard normal samples (N x dims) for low-variance MC."""
    from scipy.stats import norm

    u = np.zeros((n, dims), dtype=np.float64)
    for d in range(dims):
        perm = rng.permutation(n)
        strat = (perm + rng.uniform(0.05, 0.95, size=n)) / float(n)
        u[:, d] = norm.ppf(np.clip(strat, 1e-4, 1.0 - 1e-4))
    return u


def _pct_summary(arr: List[float]) -> Dict[str, Optional[float]]:
    if not arr:
        return {"p10": None, "p50": None, "p90": None, "mean": None, "std": None, "min": None, "max": None}
    a = np.asarray(arr, dtype=np.float64)
    return {
        "p10": round(float(np.percentile(a, 10)), 3),
        "p50": round(float(np.percentile(a, 50)), 3),
        "p90": round(float(np.percentile(a, 90)), 3),
        "mean": round(float(np.mean(a)), 3),
        "std": round(float(np.std(a)), 3),
        "min": round(float(np.min(a)), 3),
        "max": round(float(np.max(a)), 3),
    }


def _build_histogram(arr: List[float], bins: int = 12) -> Dict[str, Any]:
    if not arr:
        return {"centers": [], "counts": [], "cdf_pct": []}
    a = np.asarray(arr, dtype=np.float64)
    if np.ptp(a) < 1e-9:
        val = round(float(a[0]), 3)
        return {"centers": [val], "counts": [len(arr)], "cdf_pct": [100.0]}
    counts, edges = np.histogram(a, bins=bins)
    centers = [round(float(0.5 * (edges[i] + edges[i + 1])), 3) for i in range(len(counts))]
    cum = np.cumsum(counts) / float(len(arr)) * 100.0
    return {
        "centers": centers,
        "counts": [int(c) for c in counts],
        "cdf_pct": [round(float(v), 1) for v in cum],
    }


def run_monte_carlo_risk(
    config: ProjectConfig,
    capacities: InstalledCapacities,
    n_trials: int = 30,
    pv_sigma_pct: float = 6.0,
    load_sigma_pct: float = 8.0,
    tariff_sigma_pct: float = 10.0,
    fuel_sigma_pct: float = 15.0,
    capex_sigma_pct: float = 8.0,
    outage_sigma_pct: float = 25.0,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Run stratified Latin-Hypercube Monte Carlo physical EMS + 20-year Bankable
    Financial risk analysis across 6 correlated operational & market risk drivers.
    """
    t0 = time.perf_counter()
    n = int(np.clip(n_trials, 10, 120))

    cfg_1h = copy.deepcopy(config)
    cfg_1h.project_meta.timestep_h = 1.0
    base_ts = load_or_synthesize_timeseries(cfg_1h)
    n_years = cfg_1h.project_meta.project_years
    wacc = cfg_1h.finance.wacc_real

    rng = np.random.default_rng(seed)
    z = _latin_hypercube_normal(rng, n, 6)

    sigmas = np.array(
        [
            pv_sigma_pct / 100.0,
            load_sigma_pct / 100.0,
            tariff_sigma_pct / 100.0,
            fuel_sigma_pct / 100.0,
            capex_sigma_pct / 100.0,
            outage_sigma_pct / 100.0,
        ],
        dtype=np.float64,
    )
    mults = np.clip(1.0 + z * sigmas[None, :], 0.45, 1.85)

    def _run_one(i: int) -> Dict[str, Any]:
        pv_m, load_m, tariff_m, fuel_m, capex_m, out_m = [float(x) for x in mults[i]]
        c_i = copy.deepcopy(cfg_1h)

        # Scale tariff buy/demand/export
        for dr in c_i.tariff.tou_energy_rates.values():
            for day_obj in (dr.weekday, dr.weekend):
                day_obj.peak *= tariff_m
                day_obj.std *= tariff_m
                day_obj.offpeak *= tariff_m
        for dw in c_i.tariff.demand_charges:
            dw.rate_per_unit_month *= tariff_m
        c_i.tariff.export_feedin_rate_per_kwh *= tariff_m

        # Scale fuel & CAPEX
        c_i.assets_candidate.diesel_pool.fuel_price_per_l *= fuel_m
        c_i.assets_candidate.pv.capex_dc_per_kwp *= capex_m
        c_i.assets_candidate.pv.capex_ac_per_kwac *= capex_m
        c_i.assets_candidate.bess.capex_energy_per_kwh *= capex_m
        c_i.assets_candidate.bess.capex_pcs_per_kw *= capex_m
        c_i.assets_candidate.wind.capex_per_kw *= capex_m
        c_i.assets_candidate.diesel_pool.capex_per_kw *= capex_m
        c_i.finance.sts_mgcc_fixed_capex *= capex_m

        # Scale flexible load bounds proportionally
        c_i.loads.flex_load.daily_energy_req_kwh *= load_m
        c_i.loads.flex_load.p_max_kw *= load_m
        c_i.loads.flex_load.p_min_kw *= load_m

        # Shallow-copy base_ts and perturb PV, Load, Wind, Outages
        ts_i = copy.copy(base_ts)
        ts_i.pv_pu = np.clip(base_ts.pv_pu * pv_m, 0.0, 1.0)
        if base_ts.wind_pu is not None and base_ts.wind_pu.size > 0:
            ts_i.wind_pu = np.clip(base_ts.wind_pu * (0.5 + 0.5 * pv_m), 0.0, 1.0)
        ts_i.load_t1 = base_ts.load_t1 * load_m
        ts_i.load_t2 = base_ts.load_t2 * load_m
        ts_i.load_t3c = base_ts.load_t3c * load_m
        ts_i.q_load_kvar = base_ts.q_load_kvar * load_m
        if base_ts.load_ev is not None and base_ts.load_ev.size > 0:
            ts_i.load_ev = base_ts.load_ev * load_m

        if outage_sigma_pct > 0.0 and c_i.grid_reliability.outage_mode != "none":
            c_i.grid_reliability.random_seed = int(c_i.grid_reliability.random_seed + 1000 + i)
            c_i.grid_reliability.saifi_events_per_year = max(
                0.0, c_i.grid_reliability.saifi_events_per_year * out_m
            )
            xi, psi, evs = generate_outage_masks(ts_i.n_steps, ts_i.timestep_h, c_i.grid_reliability)
            ts_i.grid_available = xi
            ts_i.outage_alert = psi
            ts_i.outage_events = evs

        ems_i = FiveStateEmsSimulator().simulate(c_i, ts_i, capacities, multi_year_aging=False)
        base_i = run_base_case(c_i, ts_i, capacities)
        fin_i = BankableFinancialEvaluator().evaluate(c_i, ems_i, base_i)

        # Cumulative discounted FCFF trajectory (Year 0..n_years)
        cum_disc_cf = [-fin_i.total_capex]
        acc = -fin_i.total_capex
        for row in fin_i.yearly_cashflows:
            acc += row.fcff / ((1.0 + wacc) ** row.year)
            cum_disc_cf.append(acc)

        return {
            "npv": float(fin_i.npv_wacc),
            "irr": fin_i.project_irr_posttax_pct,
            "equity_irr": fin_i.equity_irr_pct,
            "lcoe": float(fin_i.lcoe_per_kwh),
            "min_dscr": fin_i.min_dscr,
            "shed_kwh": float(ems_i.shed_t1_kwh + ems_i.shed_t2_kwh + ems_i.shed_t3_kwh),
            "cum_disc_cf": cum_disc_cf,
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_run_one, range(n)))

    npvs = [r["npv"] for r in results]
    irrs = [float(r["irr"]) for r in results if r["irr"] is not None]
    lcoes = [r["lcoe"] for r in results]
    dscrs = [float(r["min_dscr"]) for r in results if r["min_dscr"] is not None]
    sheds = [r["shed_kwh"] for r in results]

    npv_arr = np.asarray(npvs, dtype=np.float64)
    var_95 = float(np.percentile(npv_arr, 5))
    tail = npv_arr[npv_arr <= var_95]
    cvar_95 = float(np.mean(tail)) if tail.size > 0 else var_95

    prob_npv_pos = 100.0 * float(np.mean(npv_arr > 0.0))
    prob_irr_wacc = (
        100.0 * float(np.mean(np.asarray(irrs) > (wacc * 100.0))) if irrs else 0.0
    )
    prob_dscr_bank = (
        100.0 * float(np.mean(np.asarray(dscrs) >= 1.25)) if dscrs else 100.0
    )

    # Tornado risk attribution via standardized multiple linear regression / correlation against NPV
    driver_meta: List[Tuple[str, str]] = [
        ("pv", "光照资源 (PV)"),
        ("load", "用电负荷 (Load)"),
        ("tariff", "电网电价 (Tariff)"),
        ("fuel", "燃油价格 (Fuel)"),
        ("capex", "初始造价 (CAPEX)"),
        ("outage", "停电频次 (Outage)"),
    ]
    X_std = np.column_stack([z, np.ones(n)])
    try:
        beta, _, _, _ = np.linalg.lstsq(X_std, npv_arr, rcond=None)
    except Exception:
        beta = np.zeros(7)

    tornado: List[Dict[str, Any]] = []
    npv_std = float(np.std(npv_arr))
    for d_idx, (key, label) in enumerate(driver_meta):
        if sigmas[d_idx] <= 1e-6 or npv_std <= 1e-6:
            corr = 0.0
            swing = 0.0
        else:
            corr = float(np.corrcoef(z[:, d_idx], npv_arr)[0, 1])
            if not np.isfinite(corr):
                corr = 0.0
            swing = float(beta[d_idx])
        tornado.append(
            {
                "key": key,
                "label": label,
                "sigma_pct": round(sigmas[d_idx] * 100.0, 1),
                "correlation": round(corr, 3),
                "plus_1sigma_npv_delta": round(swing, 2),
                "minus_1sigma_npv_delta": round(-swing, 2),
                "abs_impact": round(abs(swing), 2),
            }
        )
    tornado.sort(key=lambda r: r["abs_impact"], reverse=True)

    # 20-year cumulative discounted cashflow fan chart (Year 0..n_years)
    cf_mat = np.asarray([r["cum_disc_cf"] for r in results], dtype=np.float64)
    years = list(range(cf_mat.shape[1]))
    fan = {
        "years": years,
        "p10": [round(float(v), 2) for v in np.percentile(cf_mat, 10, axis=0)],
        "p50": [round(float(v), 2) for v in np.percentile(cf_mat, 50, axis=0)],
        "p90": [round(float(v), 2) for v in np.percentile(cf_mat, 90, axis=0)],
    }

    return {
        "currency": config.project_meta.currency,
        "wacc_pct": round(wacc * 100.0, 2),
        "n_trials": n,
        "params": {
            "pv_sigma_pct": pv_sigma_pct,
            "load_sigma_pct": load_sigma_pct,
            "tariff_sigma_pct": tariff_sigma_pct,
            "fuel_sigma_pct": fuel_sigma_pct,
            "capex_sigma_pct": capex_sigma_pct,
            "outage_sigma_pct": outage_sigma_pct,
            "seed": seed,
        },
        "summary": {
            "npv_wacc": _pct_summary(npvs),
            "project_irr_posttax_pct": _pct_summary(irrs),
            "lcoe_per_kwh": _pct_summary(lcoes),
            "min_dscr": _pct_summary(dscrs),
            "annual_shed_kwh": _pct_summary(sheds),
        },
        "bankability": {
            "prob_npv_positive_pct": round(prob_npv_pos, 1),
            "prob_irr_above_wacc_pct": round(prob_irr_wacc, 1),
            "prob_dscr_bankable_pct": round(prob_dscr_bank, 1),
            "npv_var_95": round(var_95, 2),
            "npv_cvar_95": round(cvar_95, 2),
        },
        "histograms": {
            "npv": _build_histogram(npvs, bins=12),
            "irr": _build_histogram(irrs, bins=12),
            "lcoe": _build_histogram(lcoes, bins=12),
        },
        "tornado": tornado,
        "cashflow_fan": fan,
        "solve_total_s": round(time.perf_counter() - t0, 2),
    }
