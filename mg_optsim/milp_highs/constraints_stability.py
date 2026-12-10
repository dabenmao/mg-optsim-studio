"""Stability, seamless switching, GFL/GFM ratio, and AIDC-specific MILP constraints."""

from __future__ import annotations

import numpy as np

from mg_optsim.milp_highs.model_builder import SparseLPBuilder, VarIndexMap
from mg_optsim.profiles.aggregator import AggregatedProblemData
from mg_optsim.schemas.config import ProjectConfig


def add_stability_and_aidc_constraints(
    builder: SparseLPBuilder,
    v: VarIndexMap,
    config: ProjectConfig,
    agg: AggregatedProblemData,
) -> None:
    flags = config.scenario_flags
    stab = config.assets_candidate.stability
    bess_cfg = config.assets_candidate.bess
    dg_cfg = config.assets_candidate.diesel_pool
    pv_cfg = config.assets_candidate.pv
    wind_cfg = config.assets_candidate.wind
    aidc = config.loads.aidc_params
    has_wind = wind_cfg.max_units > 0 or (wind_cfg.fixed_units or 0) > 0
    n_dg = len(dg_cfg.units_kw)
    dt = agg.timestep_h

    outage_steps = np.where(agg.grid_available < 0.5)[0]

    # 1. Island dynamic operating reserve (when xi_t == 0):
    # (pcs_p - p_dis + p_ch) + sum_g (P_g * u_{g,t} - p_{g,t}) >= r_load * (L1 + L2) + r_pv * p_pv
    if outage_steps.size > 0:
        m_out = outage_steps.size
        k = np.arange(m_out, dtype=np.int32)
        rhs_res = stab.res_load_pct * (agg.load_t1[outage_steps] + agg.load_t2[outage_steps])
        cols_r = [
            np.full(m_out, v.pcs_p, dtype=np.int32),
            v.p_dis[outage_steps],
            v.p_ch[outage_steps],
            v.p_pv[outage_steps],
        ]
        vals_r = [
            np.ones(m_out),
            np.full(m_out, -1.0),
            np.ones(m_out),
            np.full(m_out, -stab.res_pv_pct),
        ]
        if has_wind:
            cols_r.append(v.p_wind[outage_steps])
            vals_r.append(np.full(m_out, -stab.res_pv_pct))
        for g, p_r in enumerate(dg_cfg.units_kw):
            cols_r.append(v.u_dg[g, outage_steps])
            vals_r.append(np.full(m_out, p_r))
            cols_r.append(v.p_dg[g, outage_steps])
            vals_r.append(np.full(m_out, -1.0))

        builder.add_rows(
            m_out,
            np.tile(k, len(cols_r)),
            np.concatenate(cols_r),
            np.concatenate(vals_r),
            lb=rhs_res,
            ub=np.inf,
        )

    # 2. Island GFL/GFM stability ratio constraint (when xi_t == 0 and PV or Wind is GFL)
    pv_gfl = not pv_cfg.is_grid_forming_pv
    wind_gfl = has_wind and (not wind_cfg.is_grid_forming_wind)
    if flags.enable_gfm_ratio and (pv_gfl or wind_gfl) and outage_steps.size > 0:
        m_out = outage_steps.size
        k = np.arange(m_out, dtype=np.int32)
        # alpha * pcs_p + beta * sum_g P_g * u_{g,t} - p_gfl_ren >= 0
        cols_g = [np.full(m_out, v.pcs_p, dtype=np.int32)]
        vals_g = [np.full(m_out, stab.gfl_gfm_alpha)]
        if pv_gfl:
            cols_g.append(v.p_pv[outage_steps])
            vals_g.append(np.full(m_out, -1.0))
        if wind_gfl:
            cols_g.append(v.p_wind[outage_steps])
            vals_g.append(np.full(m_out, -1.0))
        for g, p_r in enumerate(dg_cfg.units_kw):
            cols_g.append(v.u_dg[g, outage_steps])
            vals_g.append(np.full(m_out, stab.gfl_dg_beta * p_r))

        builder.add_rows(
            m_out,
            np.tile(k, len(cols_g)),
            np.concatenate(cols_g),
            np.concatenate(vals_g),
            lb=0.0,
            ub=np.inf,
        )

    # 3. Seamless <=10~20ms instantaneous overload & cold-start bridge energy constraints
    if flags.enable_seamless_check:
        if config.grid_reliability.seamless_critical_scope == "tier1":
            p_crit_peak = float(np.max(agg.load_t1))
        else:
            p_crit_peak = float(np.max(agg.load_t1 + agg.load_t2))

        eff_ov = bess_cfg.pcs_overload_ratio * bess_cfg.pcs_dyn_derate
        # eff_ov * pcs_p >= p_crit_peak
        builder.add_single_row([v.pcs_p], [eff_ov], p_crit_peak, np.inf)

        # (soc_backup - soc_min) * eta_dis * bess_e >= tau_dg_start * p_crit_peak
        soc_margin = max(0.0, bess_cfg.soc_layers.backup - bess_cfg.soc_layers.min)
        if soc_margin > 1e-6 and dg_cfg.cold_start_bridge_h > 0.0:
            bridge_rhs = dg_cfg.cold_start_bridge_h * p_crit_peak
            builder.add_single_row([v.bess_e], [soc_margin * bess_cfg.eta_dis], bridge_rhs, np.inf)

    # 4. AIDC-specific constraints
    if flags.enable_aidc_physics:
        # 4a. Grid import ramp-rate smoothing between adjacent grid-connected steps within each block
        max_ramp_step = aidc.max_grid_ramp_kw_per_h * dt
        prev_list = []
        curr_list = []
        for st, ed in zip(agg.block_starts, agg.block_ends):
            for t in range(st + 1, ed + 1):
                if agg.grid_available[t] > 0.5 and agg.grid_available[t - 1] > 0.5:
                    curr_list.append(t)
                    prev_list.append(t - 1)
        if curr_list:
            c_arr = np.asarray(curr_list, dtype=np.int32)
            p_arr = np.asarray(prev_list, dtype=np.int32)
            m_r = c_arr.shape[0]
            kr = np.arange(m_r, dtype=np.int32)
            builder.add_rows(
                m_r,
                np.concatenate([kr, kr]),
                np.concatenate([v.p_imp[c_arr], v.p_imp[p_arr]]),
                np.concatenate([np.ones(m_r), np.full(m_r, -1.0)]),
                lb=-max_ramp_step,
                ub=max_ramp_step,
            )

        # 4b. Linearized N+1 backup capacity redundancy:
        # sum_g P_g*y_g - dg_max_unit + pcs_p >= P_aidc_crit_peak
        if aidc.n_plus_1_required and n_dg > 0:
            p_aidc_crit = float(np.max(agg.load_t1 + agg.load_t2))
            for g, p_r in enumerate(dg_cfg.units_kw):
                # dg_max_unit - p_r * y_g >= 0
                builder.add_single_row([v.dg_max_unit, int(v.dg_y[g])], [1.0, -p_r], 0.0, np.inf)
            cols_n1 = [int(v.dg_y[g]) for g in range(n_dg)] + [v.dg_max_unit, v.pcs_p]
            vals_n1 = list(dg_cfg.units_kw) + [-1.0, 1.0]
            builder.add_single_row(cols_n1, vals_n1, p_aidc_crit, np.inf)

        # 4c. Annual CFE green energy ratio constraint (scaled in MWh for numerical conditioning):
        # sum_t w_t * p_pv[t] * dt / 1000 >= min_cfe_ratio * sum_t w_t * load_total[t] * dt / 1000
        if aidc.min_cfe_ratio > 0.0:
            total_load_mwh = float(np.sum(agg.step_weights * (agg.load_t1 + agg.load_t2 + agg.load_t3c)) * dt) / 1000.0
            req_green_mwh = aidc.min_cfe_ratio * total_load_mwh
            w_mwh = (agg.step_weights * dt / 1000.0).tolist()
            cols_cfe = v.p_pv.tolist() + (v.p_wind.tolist() if has_wind else [])
            vals_cfe = w_mwh + (w_mwh if has_wind else [])
            builder.add_single_row(cols_cfe, vals_cfe, req_green_mwh, np.inf)
