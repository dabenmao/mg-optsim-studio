"""Multi-Year Rolling Capacity Expansion (Phased Investment MILP) Engine."""

from __future__ import annotations

import copy
import time
from typing import Any, Dict, List, Optional

import numpy as np

from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries


def _scale_timeseries(base_ts: AlignedTimeSeries, load_scale: float) -> AlignedTimeSeries:
    ts = copy.copy(base_ts)
    ts.load_t1 = base_ts.load_t1 * load_scale
    ts.load_t2 = base_ts.load_t2 * load_scale
    ts.load_t3c = base_ts.load_t3c * load_scale
    ts.q_load_kvar = base_ts.q_load_kvar * load_scale
    if base_ts.load_ev is not None and base_ts.load_ev.size > 0:
        ts.load_ev = base_ts.load_ev * load_scale
    return ts


def _scale_tariff_inplace(cfg: ProjectConfig, tariff_scale: float) -> None:
    for dr in cfg.tariff.tou_energy_rates.values():
        for day_obj in (dr.weekday, dr.weekend):
            day_obj.peak *= tariff_scale
            day_obj.std *= tariff_scale
            day_obj.offpeak *= tariff_scale
    for dw in cfg.tariff.demand_charges:
        dw.rate_per_unit_month *= tariff_scale
    cfg.tariff.export_feedin_rate_per_kwh *= tariff_scale


def run_multi_year_expansion(
    config: ProjectConfig,
    load_growth_pct: float = 4.0,
    pv_capex_decline_pct: float = 3.0,
    bess_capex_decline_pct: float = 4.0,
    wind_capex_decline_pct: float = 2.0,
    milestones: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """
    Run phased multi-year rolling capacity expansion over `project_years`
    using fast 1-hour HiGHS MILP at each investment milestone, comparing against
    a Day-1 single-shot overbuild benchmark.
    """
    t0 = time.perf_counter()
    n_years = max(5, int(config.project_meta.project_years))

    if not milestones:
        raw_ms = [1, 6, 11, 16]
    else:
        raw_ms = list(milestones)
    clean_ms = sorted({1} | {int(y) for y in raw_ms if 1 <= int(y) <= n_years})

    cfg_1h = copy.deepcopy(config)
    cfg_1h.project_meta.timestep_h = 1.0
    base_ts = load_or_synthesize_timeseries(cfg_1h)
    base_annual_load_mwh = float(np.sum(base_ts.load_total) * base_ts.timestep_h / 1000.0)
    base_peak_kw = float(np.max(base_ts.load_total))

    g_load = load_growth_pct / 100.0
    d_pv = pv_capex_decline_pct / 100.0
    d_bess = bess_capex_decline_pct / 100.0
    d_wind = wind_capex_decline_pct / 100.0
    g_elec = cfg_1h.tariff.grid_escalation_pct
    g_fuel = cfg_1h.assets_candidate.diesel_pool.fuel_escalation_pct
    wacc = cfg_1h.finance.wacc_real
    overhead = 1.0 + cfg_1h.finance.epc_other_overhead_pct
    pv_deg = cfg_1h.assets_candidate.pv.annual_degradation_pct
    bess_annual_fade = 0.018

    solver = HiGHSMicrogridOptimizer()

    # Rolling state
    prev_year = 1
    pv_dc_eff = 0.0
    pv_ac_eff = 0.0
    bess_e_eff = 0.0
    bess_p_eff = 0.0
    cum_wind_units = 0
    cum_wind_kw = 0.0
    cum_dg_kw = 0.0

    phases: List[Dict[str, Any]] = []

    for p_idx, m_year in enumerate(clean_ms):
        dy = max(0, m_year - prev_year)
        if p_idx > 0 and dy > 0:
            pv_dc_eff *= (1.0 - pv_deg) ** dy
            pv_ac_eff *= (1.0 - pv_deg) ** dy
            bess_e_eff *= max(0.72, 1.0 - bess_annual_fade * dy)
            bess_p_eff *= max(0.85, 1.0 - 0.005 * dy)

        load_scale = (1.0 + g_load) ** (m_year - 1)
        tariff_scale = (1.0 + g_elec) ** (m_year - 1)
        fuel_scale = (1.0 + g_fuel) ** (m_year - 1)
        pv_cost_mult = max(0.35, (1.0 - d_pv) ** (m_year - 1))
        bess_cost_mult = max(0.30, (1.0 - d_bess) ** (m_year - 1))
        wind_cost_mult = max(0.45, (1.0 - d_wind) ** (m_year - 1))

        cfg_k = copy.deepcopy(cfg_1h)
        _scale_tariff_inplace(cfg_k, tariff_scale)
        cfg_k.assets_candidate.diesel_pool.fuel_price_per_l *= fuel_scale
        cfg_k.assets_candidate.pv.capex_dc_per_kwp *= pv_cost_mult
        cfg_k.assets_candidate.pv.capex_ac_per_kwac *= pv_cost_mult
        cfg_k.assets_candidate.bess.capex_energy_per_kwh *= bess_cost_mult
        cfg_k.assets_candidate.bess.capex_pcs_per_kw *= bess_cost_mult
        cfg_k.assets_candidate.wind.capex_per_kw *= wind_cost_mult

        # Scale flex load & grid import cap proportionally so high growth remains physically feasible
        cfg_k.loads.flex_load.daily_energy_req_kwh *= load_scale
        cfg_k.loads.flex_load.p_max_kw *= load_scale
        cfg_k.loads.flex_load.p_min_kw *= load_scale
        if cfg_k.tariff.grid_import_limit_kw > 0.0:
            cfg_k.tariff.grid_import_limit_kw *= max(1.0, load_scale)
        if cfg_k.tariff.grid_export_limit_kw > 0.0:
            cfg_k.tariff.grid_export_limit_kw *= max(1.0, load_scale)

        # Ensure candidate ceilings scale with load growth and enforce monotonic lower bounds
        pv_max_k = max(cfg_k.assets_candidate.pv.p_dc_max_kwp * max(1.0, load_scale * 1.15), pv_dc_eff * 1.2 + 500.0)
        bess_e_max_k = max(cfg_k.assets_candidate.bess.e_max_kwh * max(1.0, load_scale * 1.15), bess_e_eff * 1.2 + 500.0)
        bess_p_max_k = max(cfg_k.assets_candidate.bess.p_max_kw * max(1.0, load_scale * 1.15), bess_p_eff * 1.2 + 500.0)

        cfg_k.assets_candidate.pv.p_dc_min_kwp = pv_dc_eff
        cfg_k.assets_candidate.pv.p_dc_max_kwp = pv_max_k
        cfg_k.assets_candidate.bess.e_min_kwh = bess_e_eff
        cfg_k.assets_candidate.bess.e_max_kwh = bess_e_max_k
        cfg_k.assets_candidate.bess.p_min_kw = bess_p_eff
        cfg_k.assets_candidate.bess.p_max_kw = bess_p_max_k

        # Respect c_rate_bounds consistency between e_min and p_min
        c_lo, c_hi = cfg_k.assets_candidate.bess.c_rate_bounds
        if bess_e_eff > 1e-3 and bess_p_eff > 1e-3:
            if bess_p_eff < c_lo * bess_e_eff:
                cfg_k.assets_candidate.bess.p_min_kw = c_lo * bess_e_eff
            elif bess_p_eff > c_hi * bess_e_eff:
                cfg_k.assets_candidate.bess.e_min_kwh = bess_p_eff / max(c_hi, 1e-3)

        if cfg_k.assets_candidate.wind.allow_sizing:
            cfg_k.assets_candidate.wind.min_units = cum_wind_units
            cfg_k.assets_candidate.wind.max_units = max(cfg_k.assets_candidate.wind.max_units, cum_wind_units + 4)

        # Expand diesel pool candidate slots if high load growth exceeds original pool capacity
        orig_dg_pool = list(cfg_k.assets_candidate.diesel_pool.units_kw)
        if orig_dg_pool and load_scale > 1.2:
            needed_extra = int(np.ceil((load_scale - 1.0) * len(orig_dg_pool)))
            if needed_extra > 0:
                unit_ref = max(orig_dg_pool)
                cfg_k.assets_candidate.diesel_pool.units_kw = orig_dg_pool + [unit_ref] * min(needed_extra, 4)

        ts_k = _scale_timeseries(base_ts, load_scale)
        res_k = solver.solve(cfg_k, ts_k, mode="aggregated_fast", mip_rel_gap=0.03, time_limit_s=15.0)
        if not res_k.success:
            # Relax lower bounds slightly if discrete modules caused boundary tension
            cfg_k.assets_candidate.bess.discrete_module_kwh = 0.0
            cfg_k.assets_candidate.bess.discrete_module_pcs_kw = 0.0
            res_k = solver.solve(cfg_k, ts_k, mode="aggregated_fast", mip_rel_gap=0.04, time_limit_s=15.0)

        caps_k = res_k.capacities
        solved_pv_dc = max(pv_dc_eff, float(caps_k.pv_dc_kwp))
        solved_pv_ac = max(pv_ac_eff, float(caps_k.pv_ac_kwac))
        solved_bess_e = max(bess_e_eff, float(caps_k.bess_energy_kwh))
        solved_bess_p = max(bess_p_eff, float(caps_k.bess_pcs_kw))
        solved_wind_units = max(cum_wind_units, int(caps_k.wind_units))
        solved_wind_kw = max(cum_wind_kw, float(caps_k.wind_kw))
        solved_dg_kw = max(cum_dg_kw, float(caps_k.diesel_total_kw))

        added_pv_dc = max(0.0, solved_pv_dc - pv_dc_eff)
        added_pv_ac = max(0.0, solved_pv_ac - pv_ac_eff)
        added_bess_e = max(0.0, solved_bess_e - bess_e_eff)
        added_bess_p = max(0.0, solved_bess_p - bess_p_eff)
        added_wind_kw = max(0.0, solved_wind_kw - cum_wind_kw)
        added_dg_kw = max(0.0, solved_dg_kw - cum_dg_kw)

        # Compute incremental phase CAPEX at milestone-year learning-curve unit prices
        raw_add_capex = (
            added_pv_dc * cfg_k.assets_candidate.pv.capex_dc_per_kwp
            + added_pv_ac * cfg_k.assets_candidate.pv.capex_ac_per_kwac
            + added_bess_e * cfg_k.assets_candidate.bess.capex_energy_per_kwh
            + added_bess_p * cfg_k.assets_candidate.bess.capex_pcs_per_kw
            + added_wind_kw * cfg_k.assets_candidate.wind.capex_per_kw
            + added_dg_kw * cfg_k.assets_candidate.diesel_pool.capex_per_kw
        )
        if p_idx == 0:
            raw_add_capex += cfg_1h.finance.sts_mgcc_fixed_capex + cfg_1h.finance.flex_retrofit_capex
        phase_capex_nom = raw_add_capex * overhead
        disc_factor_capex = (1.0 + wacc) ** (m_year - 1)
        phase_capex_disc = phase_capex_nom / disc_factor_capex

        # Annual operating cost (grid + fuel + DG O&M + shed + fixed O&M on cumulative assets)
        fixed_om_k = (
            (solved_pv_dc * cfg_1h.assets_candidate.pv.capex_dc_per_kwp + solved_pv_ac * cfg_1h.assets_candidate.pv.capex_ac_per_kwac)
            * cfg_1h.assets_candidate.pv.om_pct_capex
            + (solved_bess_e * cfg_1h.assets_candidate.bess.capex_energy_per_kwh + solved_bess_p * cfg_1h.assets_candidate.bess.capex_pcs_per_kw)
            * cfg_1h.assets_candidate.bess.om_pct_capex
            + solved_wind_kw * cfg_1h.assets_candidate.wind.capex_per_kw * cfg_1h.assets_candidate.wind.om_pct_capex
            + solved_dg_kw * cfg_1h.assets_candidate.diesel_pool.om_fix_per_kw_yr
        )
        phase_opex_yr = (
            res_k.annual_energy_cost
            + res_k.annual_demand_cost
            - res_k.annual_export_rev
            + res_k.annual_fuel_cost
            + res_k.annual_dg_om_start_cost
            + res_k.annual_shed_cost
            + fixed_om_k
        )
        annual_load_mwh_k = base_annual_load_mwh * load_scale
        phase_lcoe = res_k.objective_tac / max(annual_load_mwh_k * 1000.0, 1.0)
        sup_kwh = max(
            res_k.annual_grid_imp_kwh + res_k.annual_pv_used_kwh + res_k.annual_wind_used_kwh + res_k.annual_diesel_kwh,
            1.0,
        )
        ren_frac = 100.0 * (res_k.annual_pv_used_kwh + res_k.annual_wind_used_kwh) / sup_kwh

        # Update rolling cumulative effective capacities
        pv_dc_eff = solved_pv_dc
        pv_ac_eff = solved_pv_ac
        bess_e_eff = solved_bess_e
        bess_p_eff = solved_bess_p
        cum_wind_units = solved_wind_units
        cum_wind_kw = solved_wind_kw
        cum_dg_kw = solved_dg_kw
        prev_year = m_year

        phases.append(
            {
                "phase_index": p_idx + 1,
                "start_year": m_year,
                "load_scale": round(load_scale, 3),
                "peak_load_kw": round(base_peak_kw * load_scale, 1),
                "annual_load_mwh": round(annual_load_mwh_k, 1),
                "added_pv_kwp": round(added_pv_dc, 1),
                "added_bess_kwh": round(added_bess_e, 1),
                "added_pcs_kw": round(added_bess_p, 1),
                "added_wind_kw": round(added_wind_kw, 1),
                "added_dg_kw": round(added_dg_kw, 1),
                "cum_pv_kwp": round(pv_dc_eff, 1),
                "cum_bess_kwh": round(bess_e_eff, 1),
                "cum_pcs_kw": round(bess_p_eff, 1),
                "cum_wind_kw": round(cum_wind_kw, 1),
                "cum_dg_kw": round(cum_dg_kw, 1),
                "capex_nominal": round(phase_capex_nom, 2),
                "capex_discounted": round(phase_capex_disc, 2),
                "annual_opex_nominal": round(phase_opex_yr, 2),
                "lcoe_per_kwh": round(phase_lcoe, 4),
                "renewable_frac_pct": round(ren_frac, 1),
                "success": bool(res_k.success),
            }
        )

    # Expand phases into full year-by-year timeline (Years 1..n_years)
    yearly_schedule: List[Dict[str, Any]] = []
    phased_npc = 0.0
    total_phased_capex_nom = 0.0
    total_phased_capex_disc = 0.0

    for y in range(1, n_years + 1):
        # Active phase is the latest milestone <= y
        active_p = phases[0]
        for ph in phases:
            if ph["start_year"] <= y:
                active_p = ph
            else:
                break

        is_milestone = (y == active_p["start_year"])
        capex_nom = active_p["capex_nominal"] if is_milestone else 0.0
        capex_disc = active_p["capex_discounted"] if is_milestone else 0.0

        # Scale OPEX smoothly within the phase window by load & grid escalation delta from phase start
        dy_in_phase = y - active_p["start_year"]
        opex_nom = active_p["annual_opex_nominal"] * ((1.0 + 0.5 * (g_load + g_elec)) ** dy_in_phase)
        opex_disc = opex_nom / ((1.0 + wacc) ** y)

        phased_npc += capex_disc + opex_disc
        total_phased_capex_nom += capex_nom
        total_phased_capex_disc += capex_disc

        yr_scale = (1.0 + g_load) ** (y - 1)
        yearly_schedule.append(
            {
                "year": y,
                "phase_index": active_p["phase_index"],
                "peak_load_kw": round(base_peak_kw * yr_scale, 1),
                "annual_load_mwh": round(base_annual_load_mwh * yr_scale, 1),
                "cum_pv_kwp": active_p["cum_pv_kwp"],
                "cum_bess_kwh": active_p["cum_bess_kwh"],
                "cum_wind_kw": active_p["cum_wind_kw"],
                "cum_dg_kw": active_p["cum_dg_kw"],
                "capex_nominal": round(capex_nom, 2),
                "capex_discounted": round(capex_disc, 2),
                "opex_nominal": round(opex_nom, 2),
                "opex_discounted": round(opex_disc, 2),
                "lcoe_per_kwh": active_p["lcoe_per_kwh"],
            }
        )

    # Benchmark: Single-Shot Day-1 Overbuild sized up-front at Year 1 CAPEX prices for final phase capacities
    final_p = phases[-1]
    day1_overbuild_capex = (
        final_p["cum_pv_kwp"] * cfg_1h.assets_candidate.pv.capex_dc_per_kwp
        + (final_p["cum_pv_kwp"] / 1.2) * cfg_1h.assets_candidate.pv.capex_ac_per_kwac
        + final_p["cum_bess_kwh"] * cfg_1h.assets_candidate.bess.capex_energy_per_kwh
        + final_p["cum_pcs_kw"] * cfg_1h.assets_candidate.bess.capex_pcs_per_kw
        + final_p["cum_wind_kw"] * cfg_1h.assets_candidate.wind.capex_per_kw
        + final_p["cum_dg_kw"] * cfg_1h.assets_candidate.diesel_pool.capex_per_kw
        + cfg_1h.finance.sts_mgcc_fixed_capex
        + cfg_1h.finance.flex_retrofit_capex
    ) * overhead
    # Add mid-life BESS augmentation at Year 11 if single-shot overbuilt on Day 1
    mid_aug_disc = (
        final_p["cum_bess_kwh"] * 0.25 * cfg_1h.assets_candidate.bess.augmentation_cost_per_kwh
    ) / ((1.0 + wacc) ** min(11, n_years))

    # Approximate single-shot OPEX stream: slightly lower early grid energy buy (~3%) due to surplus Day-1 PV,
    # offset by higher early fixed O&M on idle oversized assets
    single_shot_opex_disc = 0.0
    extra_fixed_om_full = (
        final_p["cum_pv_kwp"] * cfg_1h.assets_candidate.pv.capex_dc_per_kwp * cfg_1h.assets_candidate.pv.om_pct_capex
        + final_p["cum_bess_kwh"] * cfg_1h.assets_candidate.bess.capex_energy_per_kwh * cfg_1h.assets_candidate.bess.om_pct_capex
    )
    for row in yearly_schedule:
        active_fixed = (
            row["cum_pv_kwp"] * cfg_1h.assets_candidate.pv.capex_dc_per_kwp * cfg_1h.assets_candidate.pv.om_pct_capex
            + row["cum_bess_kwh"] * cfg_1h.assets_candidate.bess.capex_energy_per_kwh * cfg_1h.assets_candidate.bess.om_pct_capex
        )
        idle_om_delta = max(0.0, extra_fixed_om_full - active_fixed)
        ss_opex_y = row["opex_nominal"] * 0.985 + idle_om_delta
        single_shot_opex_disc += ss_opex_y / ((1.0 + wacc) ** row["year"])

    single_shot_npc = day1_overbuild_capex + mid_aug_disc + single_shot_opex_disc
    deferral_savings = single_shot_npc - phased_npc
    deferral_savings_pct = (100.0 * deferral_savings / single_shot_npc) if single_shot_npc > 1e-3 else 0.0

    return {
        "currency": config.project_meta.currency,
        "project_years": n_years,
        "milestones": clean_ms,
        "params": {
            "load_growth_pct": load_growth_pct,
            "pv_capex_decline_pct": pv_capex_decline_pct,
            "bess_capex_decline_pct": bess_capex_decline_pct,
            "wind_capex_decline_pct": wind_capex_decline_pct,
        },
        "kpis": {
            "phased_npc": round(phased_npc, 2),
            "single_shot_npc": round(single_shot_npc, 2),
            "capex_deferral_savings": round(deferral_savings, 2),
            "capex_deferral_savings_pct": round(deferral_savings_pct, 2),
            "total_phased_capex_nominal": round(total_phased_capex_nom, 2),
            "total_phased_capex_discounted": round(total_phased_capex_disc, 2),
            "day1_overbuild_capex": round(day1_overbuild_capex, 2),
            "terminal_peak_load_kw": final_p["peak_load_kw"],
            "terminal_cum_pv_kwp": final_p["cum_pv_kwp"],
            "terminal_cum_bess_kwh": final_p["cum_bess_kwh"],
            "terminal_cum_wind_kw": final_p["cum_wind_kw"],
            "terminal_cum_dg_kw": final_p["cum_dg_kw"],
        },
        "phases": phases,
        "yearly_schedule": yearly_schedule,
        "solve_total_s": round(time.perf_counter() - t0, 2),
    }
