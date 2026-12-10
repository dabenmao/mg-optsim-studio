"""Layer 1 HiGHS MILP optimizer assembly and solution unpacking."""

from __future__ import annotations

import math
import time
from typing import Literal

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from mg_optsim.milp_highs.constraints_assets import add_asset_constraints
from mg_optsim.milp_highs.constraints_grid import add_grid_constraints
from mg_optsim.milp_highs.constraints_multi_energy import add_multi_energy_constraints
from mg_optsim.milp_highs.constraints_stability import add_stability_and_aidc_constraints
from mg_optsim.milp_highs.model_builder import SparseLPBuilder, VarIndexMap
from mg_optsim.profiles.aggregator import AggregatedProblemData, build_aggregated_blocks
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries, InstalledCapacities, MilpSizingResult
from mg_optsim.tariff.builder import ExpandedTariff, expand_tariff_series


def _crf(r: float, years: int) -> float:
    if r <= 1e-9:
        return 1.0 / max(years, 1)
    factor = (1.0 + r) ** years
    return r * factor / (factor - 1.0)


class HiGHSMicrogridOptimizer:
    """Layer 1 global sizing + theoretical optimal dispatch MILP powered by HiGHS."""

    def solve(
        self,
        config: ProjectConfig,
        timeseries: AlignedTimeSeries,
        mode: Literal["aggregated_fast", "full_year_exact"] = "aggregated_fast",
        mip_rel_gap: float = 0.005,
        time_limit_s: float = 120.0,
    ) -> MilpSizingResult:
        t0 = time.perf_counter()

        agg: AggregatedProblemData = build_aggregated_blocks(timeseries, mode=mode)
        full_exp: ExpandedTariff = expand_tariff_series(timeseries, config.tariff)
        exp = full_exp.slice_by_indices(agg.orig_indices)

        n = agg.n_steps
        dt = agg.timestep_h
        w = agg.step_weights
        n_win = len(exp.demand_windows)
        n_dg = len(config.assets_candidate.diesel_pool.units_kw)
        n_blk = len(agg.blocks)

        fin = config.finance
        crf_val = _crf(fin.wacc_real, config.project_meta.project_years)
        epc_mult = 1.0 + fin.epc_other_overhead_pct

        pv_cfg = config.assets_candidate.pv
        bess_cfg = config.assets_candidate.bess
        dg_cfg = config.assets_candidate.diesel_pool
        wind_cfg = config.assets_candidate.wind
        tariff = config.tariff
        voll = config.loads.voll_per_kwh
        flex = config.loads.flex_load

        builder = SparseLPBuilder()

        # --- Sizing scalar variables ---
        pv_dc_lb = pv_cfg.p_dc_min_kwp
        pv_dc_ub = pv_cfg.p_dc_min_kwp if not pv_cfg.allow_sizing else pv_cfg.p_dc_max_kwp
        pv_ac_ub = pv_dc_ub / max(pv_cfg.dc_ac_ratio_bounds[0], 0.5)

        bess_e_lb = bess_cfg.e_min_kwh
        bess_e_ub = bess_cfg.e_min_kwh if not bess_cfg.allow_sizing else bess_cfg.e_max_kwh
        pcs_lb = bess_cfg.p_min_kw
        pcs_ub = bess_cfg.p_min_kw if not bess_cfg.allow_sizing else bess_cfg.p_max_kw

        bess_n_mod_idx = None
        bess_n_mods_idx = None
        if bess_cfg.allow_sizing and len(bess_cfg.discrete_modules) > 0:
            mods = bess_cfg.discrete_modules
            ub_list = []
            for m in mods:
                u_e = int(math.floor(bess_e_ub / max(m.module_kwh, 1e-6) + 1e-9))
                u_p = int(math.floor(pcs_ub / max(m.module_pcs_kw, 1e-6) + 1e-9)) if pcs_ub > 0.0 else u_e
                ub_list.append(float(max(0, min(u_e, u_p))))
            bess_n_mods_idx = builder.add_vars(
                "bess_n_mods",
                len(mods),
                lb=0.0,
                ub=np.array(ub_list, dtype=np.float64),
                obj=0.0,
                integrality=1,
            )
        elif bess_cfg.allow_sizing and bess_cfg.discrete_module_kwh > 0.0:
            mod_lb = int(math.ceil(bess_e_lb / bess_cfg.discrete_module_kwh - 1e-9))
            mod_ub = max(mod_lb, int(math.floor(bess_e_ub / bess_cfg.discrete_module_kwh + 1e-9)))
            bess_e_ub = max(bess_e_ub, mod_ub * bess_cfg.discrete_module_kwh)
            if bess_cfg.discrete_module_pcs_kw > 0.0:
                pcs_ub = max(pcs_ub, mod_ub * bess_cfg.discrete_module_pcs_kw)
            bess_n_mod_idx = builder.add_scalar(
                "bess_n_mod", lb=float(mod_lb), ub=float(mod_ub), obj=0.0, integrality=1
            )

        obj_pv_dc = (crf_val * epc_mult + pv_cfg.om_pct_capex) * pv_cfg.capex_dc_per_kwp
        obj_pv_ac = (crf_val * epc_mult + pv_cfg.om_pct_capex) * pv_cfg.capex_ac_per_kwac
        obj_bess_e = (crf_val * epc_mult + bess_cfg.om_pct_capex) * bess_cfg.capex_energy_per_kwh
        obj_pcs_p = (crf_val * epc_mult + bess_cfg.om_pct_capex) * bess_cfg.capex_pcs_per_kw

        pv_dc_idx = builder.add_scalar("pv_dc", lb=pv_dc_lb, ub=pv_dc_ub, obj=obj_pv_dc)
        pv_ac_idx = builder.add_scalar("pv_ac", lb=0.0, ub=pv_ac_ub, obj=obj_pv_ac)
        bess_e_idx = builder.add_scalar("bess_e", lb=bess_e_lb, ub=bess_e_ub, obj=obj_bess_e)
        pcs_p_idx = builder.add_scalar("pcs_p", lb=pcs_lb, ub=pcs_ub, obj=obj_pcs_p)

        dg_y_obj = np.array(
            [(crf_val * epc_mult * dg_cfg.capex_per_kw + dg_cfg.om_fix_per_kw_yr) * p_r for p_r in dg_cfg.units_kw],
            dtype=np.float64,
        )
        dg_y_idx = builder.add_vars("dg_y", n_dg, lb=0.0, ub=1.0, obj=dg_y_obj, integrality=1)
        dg_max_unit_idx = builder.add_scalar("dg_max_unit", lb=0.0, ub=max(dg_cfg.units_kw, default=0.0), obj=0.0)

        if wind_cfg.allow_sizing and wind_cfg.max_units > 0:
            w_lb, w_ub, w_int = wind_cfg.min_units, wind_cfg.max_units, 1
        elif wind_cfg.fixed_units is not None and wind_cfg.fixed_units > 0:
            w_lb, w_ub, w_int = wind_cfg.fixed_units, wind_cfg.fixed_units, 0
        else:
            w_lb, w_ub, w_int = 0, 0, 0
        obj_wind_unit = (crf_val * epc_mult + wind_cfg.om_pct_capex) * wind_cfg.capex_per_kw * wind_cfg.unit_rated_kw
        wind_n_idx = builder.add_scalar("wind_n", lb=float(w_lb), ub=float(w_ub), obj=obj_wind_unit, integrality=w_int)
        wind_max_kw = float(w_ub) * wind_cfg.unit_rated_kw

        # --- Operational vector variables ---
        imp_ub = np.where(agg.grid_available > 0.5, tariff.grid_import_limit_kw, 0.0)
        exp_ub = np.where(agg.grid_available > 0.5, tariff.grid_export_limit_kw, 0.0)
        p_imp_idx = builder.add_vars("p_imp", n, lb=0.0, ub=imp_ub, obj=w * exp.tou_buy_rate * dt)
        p_exp_idx = builder.add_vars("p_exp", n, lb=0.0, ub=exp_ub, obj=-w * exp.export_rate * dt)

        q_lim = max(tariff.grid_import_limit_kw, float(np.max(agg.q_load_kvar)) * 1.5, 1.0)
        q_imp_idx = builder.add_vars("q_imp", n, lb=-q_lim, ub=q_lim, obj=0.0)
        q_pcs_idx = builder.add_vars("q_pcs", n, lb=-pcs_ub, ub=pcs_ub, obj=0.0)

        p_pv_idx = builder.add_vars("p_pv", n, lb=0.0, ub=pv_ac_ub, obj=0.0)
        p_pv_curt_idx = builder.add_vars("p_pv_curt", n, lb=0.0, ub=pv_dc_ub, obj=0.0)
        p_pv_to_bess_idx = builder.add_vars("p_pv_to_bess", n, lb=0.0, ub=pv_dc_ub, obj=0.0)
        p_wind_idx = builder.add_vars("p_wind", n, lb=0.0, ub=wind_max_kw, obj=0.0)
        p_wind_curt_idx = builder.add_vars("p_wind_curt", n, lb=0.0, ub=wind_max_kw, obj=0.0)

        # Wear cost regularizer ensures strict no-simultaneous ch/dis without binary vars
        wear_eff = max(bess_cfg.wear_cost_per_kwh, 1e-4)
        p_ch_idx = builder.add_vars("p_ch", n, lb=0.0, ub=pcs_ub, obj=w * wear_eff * bess_cfg.eta_ch * dt)
        p_dis_idx = builder.add_vars("p_dis", n, lb=0.0, ub=pcs_ub, obj=w * wear_eff / bess_cfg.eta_dis * dt)

        e_soc_idx = builder.add_vars("e_soc", n, lb=0.0, ub=bess_e_ub, obj=0.0)
        e_blk_init_idx = builder.add_vars("e_block_init", n_blk, lb=0.0, ub=bess_e_ub, obj=0.0)

        p_dg_idx = np.zeros((n_dg, n), dtype=np.int32)
        u_dg_idx = np.zeros((n_dg, n), dtype=np.int32)
        v_start_idx = np.zeros((n_dg, n), dtype=np.int32)
        m_fuel_idx = np.zeros((n_dg, n), dtype=np.int32)
        is_aidc = config.scenario_flags.enable_aidc_physics
        steps_per_h = max(1, int(round(1.0 / dt)))

        for g, p_r in enumerate(dg_cfg.units_kw):
            p_dg_idx[g] = builder.add_vars(f"p_dg_{g}", n, lb=0.0, ub=p_r, obj=0.0)
            if not is_aidc:
                # Non-grid-boost: diesel only runs during outages (xi == 0); fix grid steps to 0 continuous
                is_out = agg.grid_available < 0.5
                u_ub = np.where(is_out, 1.0, 0.0)
                u_int = np.where(is_out, 1, 0)
                u_dg_idx[g] = builder.add_vars(
                    f"u_dg_{g}", n, lb=0.0, ub=u_ub, obj=w * dg_cfg.om_var_per_h_kw * p_r * dt, integrality=u_int
                )
            elif dt < 0.99:
                # 15-min AIDC: share 1 binary variable per 1-hour slot of identical xi inside each block
                slot_cols = []
                u_map = np.empty(n, dtype=np.int32)
                for st, ed in zip(agg.block_starts, agg.block_ends):
                    t_cur = st
                    while t_cur <= ed:
                        t_end = min(ed, t_cur + steps_per_h - 1)
                        # Split if grid state changes mid-hour
                        while t_end > t_cur and abs(agg.grid_available[t_end] - agg.grid_available[t_cur]) > 0.1:
                            t_end -= 1
                        slot_w_obj = float(np.sum(w[t_cur : t_end + 1]) * dg_cfg.om_var_per_h_kw * p_r * dt)
                        col_id = builder.add_scalar(f"u_dg_{g}_s{t_cur}", lb=0.0, ub=1.0, obj=slot_w_obj, integrality=1)
                        u_map[t_cur : t_end + 1] = col_id
                        slot_cols.append(col_id)
                        t_cur = t_end + 1
                u_dg_idx[g] = u_map
            else:
                u_dg_idx[g] = builder.add_vars(
                    f"u_dg_{g}", n, lb=0.0, ub=1.0, obj=w * dg_cfg.om_var_per_h_kw * p_r * dt, integrality=1
                )

            v_start_idx[g] = builder.add_vars(
                f"v_start_{g}", n, lb=0.0, ub=1.0, obj=w * dg_cfg.start_cost_per_event
            )
            m_fuel_idx[g] = builder.add_vars(
                f"m_fuel_{g}", n, lb=0.0, ub=np.inf, obj=w * dg_cfg.fuel_price_per_l * dt
            )

        if config.scenario_flags.enable_flex_load and flex.p_max_kw > 0.0:
            p_flex_idx = builder.add_vars("p_flex", n, lb=flex.p_min_kw, ub=flex.p_max_kw, obj=0.0)
        else:
            p_flex_idx = builder.add_vars("p_flex", n, lb=0.0, ub=0.0, obj=0.0)

        p_shed1_idx = builder.add_vars("p_shed1", n, lb=0.0, ub=agg.load_t1, obj=w * voll.tier1 * dt)
        p_shed2_idx = builder.add_vars("p_shed2", n, lb=0.0, ub=agg.load_t2, obj=w * voll.tier2 * dt)
        p_shed3_idx = builder.add_vars("p_shed3", n, lb=0.0, ub=agg.load_t3c, obj=w * voll.tier3 * dt)

        # Demand variables: d_peak[12, W] and d_bill[12]
        d_peak_idx = np.zeros((12, n_win), dtype=np.int32)
        d_peak_ub = max(tariff.grid_import_limit_kw * 2.0, float(np.max(agg.load_t1 + agg.load_t2 + agg.load_t3c)) * 2.0)
        for m_idx in range(12):
            for w_idx, w_def in enumerate(exp.demand_windows):
                obj_w = w_def.rate_per_unit_month if w_idx > 0 else 0.0
                d_peak_idx[m_idx, w_idx] = builder.add_scalar(
                    f"d_peak_{m_idx}_{w_idx}", lb=0.0, ub=d_peak_ub, obj=obj_w
                )

        base_dem_rate = exp.demand_windows[0].rate_per_unit_month if exp.demand_windows else 0.0
        d_bill_idx = builder.add_vars(
            "d_bill",
            12,
            lb=tariff.contract_min_demand_kva,
            ub=d_peak_ub,
            obj=base_dem_rate,
        )

        # --- Stage 3 optional Multi-Energy (Thermal/CHP & Hydrogen) variables ---
        th_cfg = config.assets_candidate.thermal
        h2_cfg = config.assets_candidate.hydrogen
        chp_p_idx = tes_e_idx = None
        p_chp_idx = q_boiler_idx = q_tes_ch_idx = q_tes_dis_idx = e_tes_idx = e_tes_init_idx = q_heat_dump_idx = None
        if th_cfg.enabled:
            chp_lb = th_cfg.chp_p_min_kw
            chp_ub = th_cfg.chp_p_min_kw if not th_cfg.chp_allow_sizing else th_cfg.chp_p_max_kw
            obj_chp_cap = crf_val * epc_mult * th_cfg.chp_capex_per_kw + th_cfg.chp_om_fix_per_kw_yr
            chp_p_idx = builder.add_scalar("chp_p", lb=chp_lb, ub=chp_ub, obj=obj_chp_cap)

            tes_ub = th_cfg.tes_e_max_kwhth if th_cfg.tes_allow_sizing else 0.0
            obj_tes_cap = (crf_val * epc_mult + 0.01) * th_cfg.tes_capex_per_kwhth
            tes_e_idx = builder.add_scalar("tes_e", lb=0.0, ub=tes_ub, obj=obj_tes_cap)

            chp_var_cost = th_cfg.chp_fuel_price_per_kwh_th / th_cfg.chp_elec_eff + th_cfg.chp_om_per_kwh
            boiler_var_cost = th_cfg.boiler_fuel_price_per_kwh_th / th_cfg.boiler_efficiency
            p_chp_idx = builder.add_vars("p_chp", n, lb=0.0, ub=chp_ub, obj=w * chp_var_cost * dt)
            q_boiler_idx = builder.add_vars("q_boiler", n, lb=0.0, ub=np.inf, obj=w * boiler_var_cost * dt)
            q_tes_ch_idx = builder.add_vars("q_tes_ch", n, lb=0.0, ub=tes_ub * 0.5, obj=w * 1e-4 * dt)
            q_tes_dis_idx = builder.add_vars("q_tes_dis", n, lb=0.0, ub=tes_ub * 0.5, obj=w * 1e-4 * dt)
            e_tes_idx = builder.add_vars("e_tes", n, lb=0.0, ub=tes_ub, obj=0.0)
            e_tes_init_idx = builder.add_vars("e_tes_init", n_blk, lb=0.0, ub=tes_ub, obj=0.0)
            q_heat_dump_idx = builder.add_vars("q_heat_dump", n, lb=0.0, ub=np.inf, obj=w * 1e-5 * dt)

        elz_p_idx = h2_tank_idx = fc_p_idx = None
        p_elz_idx = p_fc_idx = m_h2_level_idx = m_h2_init_idx = m_h2_sold_idx = None
        if h2_cfg.enabled:
            elz_ub = h2_cfg.electrolyzer_p_max_kw if h2_cfg.electrolyzer_allow_sizing else 0.0
            tank_ub = h2_cfg.h2_tank_max_kg
            fc_ub = h2_cfg.fuel_cell_p_max_kw if h2_cfg.fuel_cell_allow_sizing else 0.0

            obj_elz_cap = (crf_val * epc_mult + h2_cfg.om_pct_capex) * h2_cfg.electrolyzer_capex_per_kw
            obj_tank_cap = (crf_val * epc_mult + 0.01) * h2_cfg.h2_tank_capex_per_kg
            obj_fc_cap = (crf_val * epc_mult + h2_cfg.om_pct_capex) * h2_cfg.fuel_cell_capex_per_kw

            elz_p_idx = builder.add_scalar("elz_p", lb=0.0, ub=elz_ub, obj=obj_elz_cap)
            h2_tank_idx = builder.add_scalar("h2_tank_cap", lb=0.0, ub=tank_ub, obj=obj_tank_cap)
            fc_p_idx = builder.add_scalar("fc_p", lb=0.0, ub=fc_ub, obj=obj_fc_cap)

            p_elz_idx = builder.add_vars("p_elz", n, lb=0.0, ub=elz_ub, obj=w * 1e-4 * dt)
            p_fc_idx = builder.add_vars("p_fc", n, lb=0.0, ub=fc_ub, obj=w * 0.005 * dt)
            m_h2_level_idx = builder.add_vars("m_h2_level", n, lb=0.0, ub=tank_ub, obj=0.0)
            m_h2_init_idx = builder.add_vars("m_h2_init", n_blk, lb=0.0, ub=tank_ub, obj=0.0)
            h2_step_cap = (h2_cfg.h2_demand_kg_per_day / 24.0) * dt if h2_cfg.h2_demand_kg_per_day > 0.0 else 0.0
            m_h2_sold_idx = builder.add_vars(
                "m_h2_sold", n, lb=0.0, ub=h2_step_cap, obj=-w * h2_cfg.h2_sale_price_per_kg
            )

        v = VarIndexMap(
            pv_dc=pv_dc_idx,
            pv_ac=pv_ac_idx,
            bess_e=bess_e_idx,
            pcs_p=pcs_p_idx,
            dg_y=dg_y_idx,
            dg_max_unit=dg_max_unit_idx,
            p_imp=p_imp_idx,
            p_exp=p_exp_idx,
            q_imp=q_imp_idx,
            q_pcs=q_pcs_idx,
            p_pv=p_pv_idx,
            p_pv_curt=p_pv_curt_idx,
            p_pv_to_bess=p_pv_to_bess_idx,
            p_ch=p_ch_idx,
            p_dis=p_dis_idx,
            e_soc=e_soc_idx,
            e_block_init=e_blk_init_idx,
            p_dg=p_dg_idx,
            u_dg=u_dg_idx,
            v_start=v_start_idx,
            m_fuel=m_fuel_idx,
            p_flex=p_flex_idx,
            p_shed1=p_shed1_idx,
            p_shed2=p_shed2_idx,
            p_shed3=p_shed3_idx,
            d_peak=d_peak_idx,
            d_bill=d_bill_idx,
            bess_n_mod=bess_n_mod_idx,
            wind_n=wind_n_idx,
            p_wind=p_wind_idx,
            p_wind_curt=p_wind_curt_idx,
            bess_n_mods=bess_n_mods_idx,
            chp_p=chp_p_idx,
            tes_e=tes_e_idx,
            p_chp=p_chp_idx,
            q_boiler=q_boiler_idx,
            q_tes_ch=q_tes_ch_idx,
            q_tes_dis=q_tes_dis_idx,
            e_tes=e_tes_idx,
            e_tes_init=e_tes_init_idx,
            q_heat_dump=q_heat_dump_idx,
            elz_p=elz_p_idx,
            h2_tank_cap=h2_tank_idx,
            fc_p=fc_p_idx,
            p_elz=p_elz_idx,
            p_fc=p_fc_idx,
            m_h2_level=m_h2_level_idx,
            m_h2_init=m_h2_init_idx,
            m_h2_sold=m_h2_sold_idx,
        )

        # Assemble constraint families
        add_grid_constraints(builder, v, config, agg, exp)
        add_asset_constraints(builder, v, config, agg)
        add_stability_and_aidc_constraints(builder, v, config, agg)
        add_multi_energy_constraints(builder, v, config, agg)

        prob = builder.build()

        # Solve with SciPy native HiGHS C++ MILP engine
        res = milp(
            c=prob["c"],
            integrality=prob["integrality"],
            bounds=Bounds(prob["lb"], prob["ub"]),
            constraints=LinearConstraint(prob["A"], prob["row_lb"], prob["row_ub"]),
            options={"mip_rel_gap": mip_rel_gap, "time_limit": time_limit_s, "disp": False},
        )

        elapsed = time.perf_counter() - t0
        if res.x is None:
            return MilpSizingResult(
                status=str(res.message),
                success=False,
                solve_time_s=elapsed,
                solver_backend="scipy.optimize.milp (HiGHS)",
                mip_gap=1.0,
                objective_tac=float("inf"),
                capacities=InstalledCapacities(
                    pv_dc_kwp=0.0, pv_ac_kwac=0.0, bess_energy_kwh=0.0, bess_pcs_kw=0.0,
                    diesel_units_kw=[], diesel_total_kw=0.0,
                ),
                annual_energy_cost=0.0, annual_demand_cost=0.0, annual_export_rev=0.0,
                annual_fuel_cost=0.0, annual_dg_om_start_cost=0.0, annual_bess_wear_cost=0.0,
                annual_shed_cost=0.0, annual_pv_used_kwh=0.0, annual_grid_imp_kwh=0.0,
                annual_diesel_kwh=0.0, max_power_balance_residual=float("inf"), agg_mode=mode,
            )

        x = res.x
        selected_units = [
            float(dg_cfg.units_kw[g]) for g in range(n_dg) if x[v.dg_y[g]] > 0.5
        ]
        wind_units = int(round(x[v.wind_n]))
        wind_kw = round(wind_units * wind_cfg.unit_rated_kw, 3)
        bess_mods: int | None = None
        bess_breakdown = None
        if v.bess_n_mods is not None and len(bess_cfg.discrete_modules) > 0:
            counts = [int(round(float(x[idx]))) for idx in v.bess_n_mods]
            bess_mods = sum(counts)
            bess_breakdown = [
                {
                    "id": m.id,
                    "name": m.name,
                    "count": cnt,
                    "module_kwh": m.module_kwh,
                    "module_pcs_kw": m.module_pcs_kw,
                }
                for m, cnt in zip(bess_cfg.discrete_modules, counts)
                if cnt > 0
            ]
        elif v.bess_n_mod is not None:
            bess_mods = int(round(float(x[v.bess_n_mod])))
            if bess_mods > 0 and bess_cfg.discrete_module_kwh > 0.0:
                bess_breakdown = [
                    {
                        "id": "single_discrete",
                        "name": f"{bess_cfg.discrete_module_kwh:.0f} kWh / {bess_cfg.discrete_module_pcs_kw:.0f} kW",
                        "count": bess_mods,
                        "module_kwh": bess_cfg.discrete_module_kwh,
                        "module_pcs_kw": bess_cfg.discrete_module_pcs_kw,
                    }
                ]

        caps = InstalledCapacities(
            pv_dc_kwp=round(float(x[v.pv_dc]), 3),
            pv_ac_kwac=round(float(x[v.pv_ac]), 3),
            bess_energy_kwh=round(float(x[v.bess_e]), 3),
            bess_pcs_kw=round(float(x[v.pcs_p]), 3),
            diesel_units_kw=selected_units,
            diesel_total_kw=round(sum(selected_units), 3),
            wind_kw=wind_kw,
            wind_units=wind_units,
            bess_modules=bess_mods,
            bess_module_breakdown=bess_breakdown,
            chp_kw=round(float(x[v.chp_p]), 3) if v.chp_p is not None else 0.0,
            tes_kwhth=round(float(x[v.tes_e]), 3) if v.tes_e is not None else 0.0,
            electrolyzer_kw=round(float(x[v.elz_p]), 3) if v.elz_p is not None else 0.0,
            h2_tank_kg=round(float(x[v.h2_tank_cap]), 3) if v.h2_tank_cap is not None else 0.0,
            fuel_cell_kw=round(float(x[v.fc_p]), 3) if v.fc_p is not None else 0.0,
        )

        # Evaluate annual cost terms and verify power balance residual
        p_imp_val = x[v.p_imp]
        p_exp_val = x[v.p_exp]
        p_pv_val = x[v.p_pv]
        p_wind_val = x[v.p_wind]
        p_dis_val = x[v.p_dis]
        p_ch_val = x[v.p_ch]
        p_flex_val = x[v.p_flex]
        p_chp_val = x[v.p_chp] if v.p_chp is not None else np.zeros(n)
        p_fc_val = x[v.p_fc] if v.p_fc is not None else np.zeros(n)
        p_elz_val = x[v.p_elz] if v.p_elz is not None else np.zeros(n)
        p_dg_sum = np.sum(x[v.p_dg], axis=0) if n_dg > 0 else np.zeros(n)
        l_served = (agg.load_t1 - x[v.p_shed1]) + (agg.load_t2 - x[v.p_shed2]) + (agg.load_t3c - x[v.p_shed3]) + p_flex_val
        pb_res = np.abs(
            p_imp_val - p_exp_val + p_pv_val + p_wind_val + p_chp_val + p_fc_val - p_elz_val
            + p_dis_val - p_ch_val + p_dg_sum - l_served
        )
        max_pb_res = float(np.max(pb_res))

        annual_chp_elec = float(np.sum(w * p_chp_val) * dt)
        annual_gas = 0.0
        if v.p_chp is not None and v.q_boiler is not None:
            annual_gas = float(
                np.sum(w * (p_chp_val / th_cfg.chp_elec_eff * th_cfg.chp_fuel_price_per_kwh_th + x[v.q_boiler] / th_cfg.boiler_efficiency * th_cfg.boiler_fuel_price_per_kwh_th)) * dt
            )
        annual_elz = float(np.sum(w * p_elz_val) * dt)
        annual_fc = float(np.sum(w * p_fc_val) * dt)
        annual_h2_sold = float(np.sum(w * x[v.m_h2_sold])) if v.m_h2_sold is not None else 0.0

        annual_e_cost = float(np.sum(w * exp.tou_buy_rate * p_imp_val) * dt)
        annual_exp_rev = float(np.sum(w * exp.export_rate * p_exp_val) * dt)
        annual_d_cost = float(np.sum(x[v.d_bill]) * base_dem_rate)
        for w_idx in range(1, n_win):
            annual_d_cost += float(np.sum(x[v.d_peak[:, w_idx]]) * exp.demand_windows[w_idx].rate_per_unit_month)

        annual_fuel_cost = float(np.sum(w * np.sum(x[v.m_fuel], axis=0)) * dg_cfg.fuel_price_per_l * dt) if n_dg > 0 else 0.0
        annual_dg_om_start = 0.0
        if n_dg > 0:
            for g, p_r in enumerate(dg_cfg.units_kw):
                annual_dg_om_start += float(np.sum(w * x[v.u_dg[g]]) * dg_cfg.om_var_per_h_kw * p_r * dt)
                annual_dg_om_start += float(np.sum(w * x[v.v_start[g]]) * dg_cfg.start_cost_per_event)

        annual_wear = float(
            np.sum(w * bess_cfg.wear_cost_per_kwh * (bess_cfg.eta_ch * p_ch_val + p_dis_val / bess_cfg.eta_dis)) * dt
        )
        annual_shed = float(
            np.sum(w * (voll.tier1 * x[v.p_shed1] + voll.tier2 * x[v.p_shed2] + voll.tier3 * x[v.p_shed3])) * dt
        )

        fixed_ann = crf_val * (fin.sts_mgcc_fixed_capex + fin.flex_retrofit_capex)
        obj_tac = float(res.fun) + fixed_ann

        actual_gap = float(getattr(res, "mip_gap", mip_rel_gap) or 0.0)
        is_ok = bool(res.success) or (res.status == 1 and res.x is not None and actual_gap <= max(0.08, mip_rel_gap * 2.5))

        return MilpSizingResult(
            status=str(res.message) + (" [Feasible Incumbent]" if (not res.success and is_ok) else ""),
            success=is_ok,
            solve_time_s=round(elapsed, 3),
            solver_backend="scipy.optimize.milp (HiGHS)",
            mip_gap=actual_gap,
            objective_tac=round(obj_tac, 2),
            capacities=caps,
            annual_energy_cost=round(annual_e_cost, 2),
            annual_demand_cost=round(annual_d_cost, 2),
            annual_export_rev=round(annual_exp_rev, 2),
            annual_fuel_cost=round(annual_fuel_cost, 2),
            annual_dg_om_start_cost=round(annual_dg_om_start, 2),
            annual_bess_wear_cost=round(annual_wear, 2),
            annual_shed_cost=round(annual_shed, 2),
            annual_pv_used_kwh=round(float(np.sum(w * p_pv_val) * dt), 2),
            annual_grid_imp_kwh=round(float(np.sum(w * p_imp_val) * dt), 2),
            annual_diesel_kwh=round(float(np.sum(w * p_dg_sum) * dt), 2),
            max_power_balance_residual=max_pb_res,
            agg_mode=mode,
            annual_wind_used_kwh=round(float(np.sum(w * p_wind_val) * dt), 2),
            annual_chp_elec_kwh=round(annual_chp_elec, 2),
            annual_gas_cost=round(annual_gas, 2),
            annual_elz_kwh=round(annual_elz, 2),
            annual_fc_kwh=round(annual_fc, 2),
            annual_h2_sold_kg=round(annual_h2_sold, 2),
        )
