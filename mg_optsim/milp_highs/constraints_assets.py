"""Asset constraints: AC/DC bus power balance, PV coupling, 4-tier dynamic SOC, diesel pool UC, flex load."""

from __future__ import annotations

import numpy as np

from mg_optsim.milp_highs.model_builder import SparseLPBuilder, VarIndexMap
from mg_optsim.profiles.aggregator import AggregatedProblemData
from mg_optsim.schemas.config import ProjectConfig


def compute_dynamic_soc_lower_bound_factor(config: ProjectConfig, agg: AggregatedProblemData) -> np.ndarray:
    """
    Compute exogenous time-varying SOC lower bound s_low[t]:
      - If enable_4tier_soc: xi_t * ((1 - psi_t)*soc_backup + psi_t*soc_alert) + (1 - xi_t)*soc_min
      - Else: soc_min
    """
    soc = config.assets_candidate.bess.soc_layers
    if not config.scenario_flags.enable_4tier_soc:
        return np.full(agg.n_steps, soc.min, dtype=np.float64)
    xi = agg.grid_available
    psi = agg.outage_alert
    return xi * ((1.0 - psi) * soc.backup + psi * soc.alert) + (1.0 - xi) * soc.min


def add_asset_constraints(
    builder: SparseLPBuilder,
    v: VarIndexMap,
    config: ProjectConfig,
    agg: AggregatedProblemData,
) -> None:
    n = agg.n_steps
    dt = agg.timestep_h
    flags = config.scenario_flags
    pv_cfg = config.assets_candidate.pv
    bess_cfg = config.assets_candidate.bess
    dg_cfg = config.assets_candidate.diesel_pool
    wind_cfg = config.assets_candidate.wind
    n_dg = len(dg_cfg.units_kw)
    t_idx = np.arange(n, dtype=np.int32)

    # 1. AC bus active power balance:
    # p_imp - p_exp + p_pv + p_wind + p_dis - p_ch + sum_g p_dg + p_shed1 + p_shed2 + p_shed3 - p_flex = L1 + L2 + L3c
    rhs_load = agg.load_t1 + agg.load_t2 + agg.load_t3c
    cols_list = [v.p_imp, v.p_exp, v.p_pv, v.p_wind, v.p_dis, v.p_ch, v.p_shed1, v.p_shed2, v.p_shed3, v.p_flex]
    vals_list = [
        np.ones(n), np.full(n, -1.0), np.ones(n), np.ones(n), np.ones(n), np.full(n, -1.0),
        np.ones(n), np.ones(n), np.ones(n), np.full(n, -1.0),
    ]
    for g in range(n_dg):
        cols_list.append(v.p_dg[g])
        vals_list.append(np.ones(n))
    if v.p_chp is not None:
        cols_list.append(v.p_chp)
        vals_list.append(np.ones(n))
    if v.p_fc is not None:
        cols_list.append(v.p_fc)
        vals_list.append(np.ones(n))
    if v.p_elz is not None:
        cols_list.append(v.p_elz)
        vals_list.append(np.full(n, -1.0))

    n_terms = len(cols_list)
    builder.add_rows(
        n,
        np.tile(t_idx, n_terms),
        np.concatenate(cols_list),
        np.concatenate(vals_list),
        lb=rhs_load,
        ub=rhs_load,
    )

    # 2. PV DC/AC sizing bounds and coupling
    r_lo, r_hi = pv_cfg.dc_ac_ratio_bounds
    builder.add_single_row([v.pv_dc, v.pv_ac], [1.0, -r_lo], 0.0, np.inf)
    builder.add_single_row([v.pv_dc, v.pv_ac], [1.0, -r_hi], -np.inf, 0.0)

    if flags.coupling_topology == "ac_coupled":
        # p_pv + p_pv_curt - pv_pu * pv_dc == 0, p_pv_to_bess == 0, p_pv <= pv_ac
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx, t_idx]),
            np.concatenate([v.p_pv, v.p_pv_curt, np.full(n, v.pv_dc, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.ones(n), -agg.pv_pu]),
            lb=0.0,
            ub=0.0,
        )
        builder.add_rows(n, t_idx, v.p_pv_to_bess, np.ones(n), lb=0.0, ub=0.0)
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.p_pv, np.full(n, v.pv_ac, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )
    else:
        # dc_coupled: p_pv + p_pv_to_bess + p_pv_curt - pv_pu * pv_dc == 0;
        # shared PCS export cap: p_pv + p_dis - pcs_p <= 0; p_pv <= pv_ac (DC/DC converter rating or high cap)
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx, t_idx, t_idx]),
            np.concatenate([v.p_pv, v.p_pv_to_bess, v.p_pv_curt, np.full(n, v.pv_dc, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.ones(n), np.ones(n), -agg.pv_pu]),
            lb=0.0,
            ub=0.0,
        )
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx, t_idx]),
            np.concatenate([v.p_pv, v.p_dis, np.full(n, v.pcs_p, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )

    # 2b. Wind generation balance: p_wind + p_wind_curt - (wind_pu * unit_rated_kw) * wind_n == 0
    if wind_cfg.max_units > 0 or (wind_cfg.fixed_units or 0) > 0:
        wind_pot_per_unit = agg.wind_pu * wind_cfg.unit_rated_kw
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx, t_idx]),
            np.concatenate([v.p_wind, v.p_wind_curt, np.full(n, v.wind_n, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.ones(n), -wind_pot_per_unit]),
            lb=0.0,
            ub=0.0,
        )
    else:
        builder.add_rows(n, t_idx, v.p_wind, np.ones(n), lb=0.0, ub=0.0)
        builder.add_rows(n, t_idx, v.p_wind_curt, np.ones(n), lb=0.0, ub=0.0)

    # 3. BESS multi-container / discrete container coupling or continuous C-rate bounds
    if v.bess_n_mods is not None and len(bess_cfg.discrete_modules) > 0:
        mods = bess_cfg.discrete_modules
        mod_cols = [int(c) for c in v.bess_n_mods]
        builder.add_single_row(
            [v.bess_e] + mod_cols,
            [1.0] + [-m.module_kwh for m in mods],
            0.0,
            0.0,
        )
        builder.add_single_row(
            [v.pcs_p] + mod_cols,
            [1.0] + [-m.module_pcs_kw for m in mods],
            0.0,
            0.0,
        )
    elif v.bess_n_mod is not None and bess_cfg.discrete_module_kwh > 0.0:
        builder.add_single_row([v.bess_e, v.bess_n_mod], [1.0, -bess_cfg.discrete_module_kwh], 0.0, 0.0)
        if bess_cfg.discrete_module_pcs_kw > 0.0:
            builder.add_single_row([v.pcs_p, v.bess_n_mod], [1.0, -bess_cfg.discrete_module_pcs_kw], 0.0, 0.0)
        else:
            c_lo, c_hi = bess_cfg.c_rate_bounds
            builder.add_single_row([v.pcs_p, v.bess_e], [1.0, -c_lo], 0.0, np.inf)
            builder.add_single_row([v.pcs_p, v.bess_e], [1.0, -c_hi], -np.inf, 0.0)
    else:
        c_lo, c_hi = bess_cfg.c_rate_bounds
        builder.add_single_row([v.pcs_p, v.bess_e], [1.0, -c_lo], 0.0, np.inf)
        builder.add_single_row([v.pcs_p, v.bess_e], [1.0, -c_hi], -np.inf, 0.0)

    builder.add_rows(
        n,
        np.concatenate([t_idx, t_idx]),
        np.concatenate([v.p_ch, np.full(n, v.pcs_p, dtype=np.int32)]),
        np.concatenate([np.ones(n), np.full(n, -1.0)]),
        lb=-np.inf,
        ub=0.0,
    )
    builder.add_rows(
        n,
        np.concatenate([t_idx, t_idx]),
        np.concatenate([v.p_dis, np.full(n, v.pcs_p, dtype=np.int32)]),
        np.concatenate([np.ones(n), np.full(n, -1.0)]),
        lb=-np.inf,
        ub=0.0,
    )

    # 4. 4-tier dynamic SOC bounds: s_low[t] * bess_e <= e_soc[t] <= soc_work_max * bess_e
    s_low = compute_dynamic_soc_lower_bound_factor(config, agg)
    s_max = bess_cfg.soc_layers.work_max
    builder.add_rows(
        n,
        np.concatenate([t_idx, t_idx]),
        np.concatenate([v.e_soc, np.full(n, v.bess_e, dtype=np.int32)]),
        np.concatenate([np.ones(n), -s_low]),
        lb=0.0,
        ub=np.inf,
    )
    builder.add_rows(
        n,
        np.concatenate([t_idx, t_idx]),
        np.concatenate([v.e_soc, np.full(n, v.bess_e, dtype=np.int32)]),
        np.concatenate([np.ones(n), np.full(n, -s_max)]),
        lb=-np.inf,
        ub=0.0,
    )

    # 5. Block-wise SOC energy recursion & initial/cyclic closure
    sd_keep = 1.0 - bess_cfg.self_discharge_per_h * dt
    eta_c = bess_cfg.eta_ch
    inv_eta_d = 1.0 / bess_cfg.eta_dis
    soc_layers = bess_cfg.soc_layers

    # Vectorized interior steps across all blocks
    prev_steps = []
    curr_steps = []
    start_steps = []
    start_blocks = []

    for b_idx, (st, ed) in enumerate(zip(agg.block_starts, agg.block_ends)):
        start_steps.append(st)
        start_blocks.append(b_idx)
        if ed > st:
            arr = np.arange(st + 1, ed + 1, dtype=np.int32)
            curr_steps.append(arr)
            prev_steps.append(arr - 1)

        # Initial energy bounds for block b_idx
        e_init_col = int(v.e_block_init[b_idx])
        init_lb = s_low[st]
        init_ub = s_max
        if agg.block_is_outage[b_idx]:
            init_ub = soc_layers.alert if agg.block_pre_alert[b_idx] else soc_layers.backup
            init_lb = min(init_lb, init_ub)

        builder.add_single_row([e_init_col, v.bess_e], [1.0, -init_lb], 0.0, np.inf)
        builder.add_single_row([e_init_col, v.bess_e], [1.0, -init_ub], -np.inf, 0.0)

        # First step of block b_idx: e_soc[st] - sd_keep*e_init - dt*(eta_c*p_ch + eta_c*p_pv_to_bess - p_dis/eta_d) = 0
        builder.add_single_row(
            [int(v.e_soc[st]), e_init_col, int(v.p_ch[st]), int(v.p_pv_to_bess[st]), int(v.p_dis[st])],
            [1.0, -sd_keep, -eta_c * dt, -eta_c * dt, inv_eta_d * dt],
            0.0,
            0.0,
        )

        # Cyclic closure for non-outage blocks: e_soc[ed] >= e_init
        if not agg.block_is_outage[b_idx]:
            builder.add_single_row([int(v.e_soc[ed]), e_init_col], [1.0, -1.0], 0.0, np.inf)

    if curr_steps:
        cs = np.concatenate(curr_steps)
        ps = np.concatenate(prev_steps)
        m_int = cs.shape[0]
        k = np.arange(m_int, dtype=np.int32)
        builder.add_rows(
            m_int,
            np.tile(k, 5),
            np.concatenate([v.e_soc[cs], v.e_soc[ps], v.p_ch[cs], v.p_pv_to_bess[cs], v.p_dis[cs]]),
            np.concatenate([
                np.ones(m_int),
                np.full(m_int, -sd_keep),
                np.full(m_int, -eta_c * dt),
                np.full(m_int, -eta_c * dt),
                np.full(m_int, inv_eta_d * dt),
            ]),
            lb=0.0,
            ub=0.0,
        )

    # 6. Diesel/gas generator pool UC constraints
    r_min = dg_cfg.min_load_ratio
    f0 = dg_cfg.fuel_intercept_l_per_h_kw
    f1 = dg_cfg.fuel_slope_l_per_kwh
    k_on = max(1, int(round(dg_cfg.min_up_hours / dt)))
    k_off = max(1, int(round(dg_cfg.min_down_hours / dt)))

    for g, p_rated in enumerate(dg_cfg.units_kw):
        # Symmetry breaking for identical units (both investment y_g and dispatch merit order u_{g,t})
        if g + 1 < n_dg and abs(dg_cfg.units_kw[g + 1] - p_rated) < 1e-6:
            if dg_cfg.allow_sizing:
                builder.add_single_row([int(v.dg_y[g]), int(v.dg_y[g + 1])], [1.0, -1.0], 0.0, np.inf)
            # Deduplicate identical shared hourly columns before adding rows
            _, uniq_idx = np.unique(v.u_dg[g], return_index=True)
            k_sym = np.arange(uniq_idx.size, dtype=np.int32)
            builder.add_rows(
                uniq_idx.size,
                np.concatenate([k_sym, k_sym]),
                np.concatenate([v.u_dg[g, uniq_idx], v.u_dg[g + 1, uniq_idx]]),
                np.concatenate([np.ones(uniq_idx.size), np.full(uniq_idx.size, -1.0)]),
                lb=0.0,
                ub=np.inf,
            )

        # u_dg[g, t] - y[g] <= 0 (deduplicated for shared hourly UC columns)
        _, uniq_u_idx = np.unique(v.u_dg[g], return_index=True)
        k_u = np.arange(uniq_u_idx.size, dtype=np.int32)
        builder.add_rows(
            uniq_u_idx.size,
            np.concatenate([k_u, k_u]),
            np.concatenate([v.u_dg[g, uniq_u_idx], np.full(uniq_u_idx.size, int(v.dg_y[g]), dtype=np.int32)]),
            np.concatenate([np.ones(uniq_u_idx.size), np.full(uniq_u_idx.size, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )
        # r_min * p_rated * u_dg - p_dg <= 0
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.u_dg[g], v.p_dg[g]]),
            np.concatenate([np.full(n, r_min * p_rated), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )
        # p_dg - p_rated * u_dg <= 0
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.p_dg[g], v.u_dg[g]]),
            np.concatenate([np.ones(n), np.full(n, -p_rated)]),
            lb=-np.inf,
            ub=0.0,
        )
        # Fuel Willans curve: m_fuel - f0*p_rated*u_dg - f1*p_dg >= 0
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx, t_idx]),
            np.concatenate([v.m_fuel[g], v.u_dg[g], v.p_dg[g]]),
            np.concatenate([np.ones(n), np.full(n, -f0 * p_rated), np.full(n, -f1)]),
            lb=0.0,
            ub=np.inf,
        )

        # Start-up indicator & min-up/min-down inside each block
        for st, ed in zip(agg.block_starts, agg.block_ends):
            builder.add_single_row([int(v.v_start[g, st]), int(v.u_dg[g, st])], [1.0, -1.0], 0.0, np.inf)
            if ed > st:
                arr = np.arange(st + 1, ed + 1, dtype=np.int32)
                # Only add v_start transitions where u_dg column actually changes
                diff_mask = v.u_dg[g, arr] != v.u_dg[g, arr - 1]
                if not flags.enable_aidc_physics:
                    diff_mask = diff_mask & ((agg.grid_available[arr] < 0.5) | (agg.grid_available[arr - 1] < 0.5))
                if np.any(diff_mask):
                    arr_d = arr[diff_mask]
                    m_b = arr_d.shape[0]
                    kb = np.arange(m_b, dtype=np.int32)
                    builder.add_rows(
                        m_b,
                        np.concatenate([kb, kb, kb]),
                        np.concatenate([v.v_start[g, arr_d], v.u_dg[g, arr_d], v.u_dg[g, arr_d - 1]]),
                        np.concatenate([np.ones(m_b), np.full(m_b, -1.0), np.ones(m_b)]),
                        lb=0.0,
                        ub=np.inf,
                    )
                # Min-up / Min-down time (skip if covered by 1h shared UC slots or grid-locked steps)
                skip_hourly_covered = flags.enable_aidc_physics and dt < 0.99
                if k_on > 1 and not (skip_hourly_covered and dg_cfg.min_up_hours <= 1.0):
                    for t in range(st + 1, ed + 1):
                        if not flags.enable_aidc_physics and agg.grid_available[t] > 0.5:
                            continue
                        if v.u_dg[g, t] == v.u_dg[g, t - 1]:
                            continue
                        win_ed = min(ed, t + k_on - 1)
                        w_len = win_ed - t + 1
                        cols_on = [int(v.u_dg[g, tau]) for tau in range(t + 1, win_ed + 1)]
                        vals_on = [1.0] * len(cols_on)
                        cols_on.extend([int(v.u_dg[g, t]), int(v.u_dg[g, t - 1])])
                        vals_on.extend([1.0 - float(w_len), float(w_len)])
                        builder.add_single_row(cols_on, vals_on, 0.0, np.inf)
                if k_off > 1 and not (skip_hourly_covered and dg_cfg.min_down_hours <= 1.0):
                    for t in range(st + 1, ed + 1):
                        if not flags.enable_aidc_physics and agg.grid_available[t] > 0.5:
                            continue
                        if v.u_dg[g, t] == v.u_dg[g, t - 1]:
                            continue
                        win_ed = min(ed, t + k_off - 1)
                        w_len = win_ed - t + 1
                        cols_off = [int(v.u_dg[g, tau]) for tau in range(t + 1, win_ed + 1)]
                        vals_off = [1.0] * len(cols_off)
                        cols_off.extend([int(v.u_dg[g, t]), int(v.u_dg[g, t - 1])])
                        vals_off.extend([1.0 - float(w_len), float(w_len)])
                        builder.add_single_row(cols_off, vals_off, -np.inf, float(w_len))

    # 7. Fixed diesel count override if sizing disabled
    if not dg_cfg.allow_sizing and dg_cfg.fixed_selected_count is not None:
        k_fix = min(n_dg, max(0, dg_cfg.fixed_selected_count))
        for g in range(n_dg):
            val = 1.0 if g < k_fix else 0.0
            builder.add_single_row([int(v.dg_y[g])], [1.0], val, val)

    # 8. Flexible deferrable load daily energy budget
    if flags.enable_flex_load and config.loads.flex_load.daily_energy_req_kwh > 0.0:
        req = config.loads.flex_load.daily_energy_req_kwh
        for d_groups in agg.block_day_groups:
            for d_arr in d_groups:
                if d_arr.size == 0:
                    continue
                # Scale req proportionally if partial day
                scale_d = (d_arr.size * dt) / 24.0
                builder.add_single_row(
                    v.p_flex[d_arr].tolist(),
                    [dt] * d_arr.size,
                    req * scale_d,
                    req * scale_d,
                )
