"""Grid import/export, complementarity relaxation, L=12 kVA polygon, and demand ratchet constraints."""

from __future__ import annotations

import math

import numpy as np

from mg_optsim.milp_highs.model_builder import SparseLPBuilder, VarIndexMap
from mg_optsim.profiles.aggregator import AggregatedProblemData
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.tariff.builder import ExpandedTariff


def add_grid_constraints(
    builder: SparseLPBuilder,
    v: VarIndexMap,
    config: ProjectConfig,
    agg: AggregatedProblemData,
    tariff_exp: ExpandedTariff,
) -> None:
    """
    Add grid constraints:
      1. Outage masking on p_imp / p_exp + local complementarity binaries only where needed
      2. Reactive balance q_imp = q_load - q_pcs (or q_pcs = 0 if reactive comp disabled)
      3. Monthly peak demand d_peak[m, w] in kW mode OR L=12 polygon linearization in kVA mode
      4. PCS 4-quadrant apparent circle L=12 polygon linearization
      5. Cross-month demand ratchet d_bill[m] >= contract_min, d_peak[m,0], gamma * d_peak[m',0]
    """
    n = agg.n_steps
    tariff = config.tariff
    flags = config.scenario_flags
    use_kva = flags.enable_kva_demand and (tariff.billing_demand_unit == "kVA")
    use_q_comp = use_kva and flags.enable_pcs_reactive_comp

    # 1. Local complementarity binary ONLY where buy_rate <= export_rate
    comp_steps = np.where(tariff_exp.needs_grid_binary_mask & (agg.grid_available > 0.5))[0]
    if comp_steps.size > 0 and tariff.grid_export_limit_kw > 0.0:
        u_grid = builder.add_vars("u_grid_comp", comp_steps.size, lb=0.0, ub=1.0, obj=0.0, integrality=1)
        m_imp = tariff.grid_import_limit_kw
        m_exp = tariff.grid_export_limit_kw
        k = np.arange(comp_steps.size, dtype=np.int32)
        # p_imp <= M_imp * u_grid
        builder.add_rows(
            comp_steps.size,
            np.concatenate([k, k]),
            np.concatenate([v.p_imp[comp_steps], u_grid]),
            np.concatenate([np.ones(comp_steps.size), np.full(comp_steps.size, -m_imp)]),
            lb=-np.inf,
            ub=0.0,
        )
        # p_exp <= M_exp * (1 - u_grid)  => p_exp + M_exp * u_grid <= M_exp
        builder.add_rows(
            comp_steps.size,
            np.concatenate([k, k]),
            np.concatenate([v.p_exp[comp_steps], u_grid]),
            np.concatenate([np.ones(comp_steps.size), np.full(comp_steps.size, m_exp)]),
            lb=-np.inf,
            ub=m_exp,
        )

    # 2. Reactive power balance: q_imp + q_pcs = q_load * xi_t (when grid connected)
    if use_kva:
        t_idx = np.arange(n, dtype=np.int32)
        q_rhs = np.where(agg.grid_available > 0.5, agg.q_load_kvar, 0.0)
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.q_imp, v.q_pcs]),
            np.concatenate([np.ones(n), np.ones(n)]),
            lb=q_rhs,
            ub=q_rhs,
        )
        if not use_q_comp:
            # Force q_pcs == 0
            builder.add_rows(n, t_idx, v.q_pcs, np.ones(n), lb=0.0, ub=0.0)

        # L=12 regular polygon linearization for PCS apparent circle (q_pcs >= 0, p_net in [-P_pcs, +P_pcs]):
        # Only upper-half non-axis angles l in {1,2,3,4,5} are non-trivial (l=0,6 covered by p_ch/p_dis <= pcs_p).
        L = 12
        kappa = 0.5 * (1.0 + math.cos(math.pi / L))
        # Restrict q_pcs >= 0 (capacitive reactive support only) and q_imp >= 0
        builder.add_rows(n, t_idx, v.q_pcs, np.ones(n), lb=0.0, ub=np.inf)
        builder.add_rows(n, t_idx, v.q_imp, np.ones(n), lb=0.0, ub=np.inf)

        grid_active_steps = np.where(agg.grid_available > 0.5)[0]
        if grid_active_steps.size > 0 and use_q_comp:
            m_ga = grid_active_steps.size
            k_ga = np.arange(m_ga, dtype=np.int32)
            for l_idx in (1, 2, 3, 4, 5):
                theta = 2.0 * math.pi * l_idx / L
                c_th = math.cos(theta)
                s_th = math.sin(theta)
                if flags.coupling_topology == "dc_coupled":
                    cols = np.concatenate([
                        v.p_pv[grid_active_steps], v.p_dis[grid_active_steps], v.p_ch[grid_active_steps],
                        v.q_pcs[grid_active_steps], np.full(m_ga, v.pcs_p, dtype=np.int32),
                    ])
                    vals = np.concatenate([
                        np.full(m_ga, c_th), np.full(m_ga, c_th), np.full(m_ga, -c_th),
                        np.full(m_ga, s_th), np.full(m_ga, -kappa),
                    ])
                    rows = np.tile(k_ga, 5)
                else:
                    cols = np.concatenate([
                        v.p_dis[grid_active_steps], v.p_ch[grid_active_steps],
                        v.q_pcs[grid_active_steps], np.full(m_ga, v.pcs_p, dtype=np.int32),
                    ])
                    vals = np.concatenate([
                        np.full(m_ga, c_th), np.full(m_ga, -c_th),
                        np.full(m_ga, s_th), np.full(m_ga, -kappa),
                    ])
                    rows = np.tile(k_ga, 4)
                builder.add_rows(m_ga, rows, cols, vals, lb=-np.inf, ub=0.0)
    else:
        # kW mode: disable q_pcs and q_imp
        t_idx = np.arange(n, dtype=np.int32)
        builder.add_rows(n, t_idx, v.q_pcs, np.ones(n), lb=0.0, ub=0.0)
        builder.add_rows(n, t_idx, v.q_imp, np.ones(n), lb=0.0, ub=0.0)

    # 3. Monthly peak demand variables d_peak[m, w]
    n_win = len(tariff_exp.demand_windows)
    L = 12
    kappa = 0.5 * (1.0 + math.cos(math.pi / L))
    for m_idx in range(12):
        m = m_idx + 1
        m_mask = agg.months == m
        for w_idx in range(n_win):
            steps = np.where(m_mask & tariff_exp.demand_window_masks[w_idx] & (agg.grid_available > 0.5))[0]
            if steps.size == 0:
                continue
            k = np.arange(steps.size, dtype=np.int32)
            d_col = int(v.d_peak[m_idx, w_idx])
            if not use_kva:
                # p_imp[t] - d_peak[m, w] <= 0
                builder.add_rows(
                    steps.size,
                    np.concatenate([k, k]),
                    np.concatenate([v.p_imp[steps], np.full(steps.size, d_col, dtype=np.int32)]),
                    np.concatenate([np.ones(steps.size), np.full(steps.size, -1.0)]),
                    lb=-np.inf,
                    ub=0.0,
                )
            else:
                # Quadrant I L=12 polygon (p_imp >= 0, q_imp >= 0): angles l in {0, 1, 2, 3}
                for l_idx in (0, 1, 2, 3):
                    theta = 2.0 * math.pi * l_idx / L
                    c_th = math.cos(theta)
                    s_th = math.sin(theta)
                    col_list = []
                    val_list = []
                    if abs(c_th) > 1e-9:
                        col_list.append(v.p_imp[steps])
                        val_list.append(np.full(steps.size, c_th))
                    if abs(s_th) > 1e-9:
                        col_list.append(v.q_imp[steps])
                        val_list.append(np.full(steps.size, s_th))
                    col_list.append(np.full(steps.size, d_col, dtype=np.int32))
                    val_list.append(np.full(steps.size, -kappa))
                    builder.add_rows(
                        steps.size,
                        np.tile(k, len(col_list)),
                        np.concatenate(col_list),
                        np.concatenate(val_list),
                        lb=-np.inf,
                        ub=0.0,
                    )

    # 4. Cross-month demand ratchet on base window (w=0)
    # d_bill[m] >= d_peak[m, 0] and d_bill[m] >= ratchet_ratio * d_peak[m', 0]
    lookback = tariff.ratchet_lookback_months
    r_ratio = tariff.ratchet_ratio
    for m_idx in range(12):
        # d_bill[m] - d_peak[m, 0] >= 0
        builder.add_single_row([int(v.d_bill[m_idx]), int(v.d_peak[m_idx, 0])], [1.0, -1.0], 0.0, np.inf)
        if r_ratio > 0.0 and lookback > 0:
            start_prev = max(0, m_idx - lookback)
            for prev_m in range(start_prev, m_idx):
                builder.add_single_row(
                    [int(v.d_bill[m_idx]), int(v.d_peak[prev_m, 0])],
                    [1.0, -r_ratio],
                    0.0,
                    np.inf,
                )

    # 5. Convex monthly tiered energy surcharge blocks (when multipliers are non-decreasing and > 1.0)
    dt = agg.timestep_h
    blocks = tariff.tiered_energy_blocks or []
    is_convex_tiers = bool(blocks) and all(
        blocks[i].multiplier >= (blocks[i - 1].multiplier if i > 0 else 1.0) - 1e-9
        for i in range(len(blocks))
    ) and any(b.multiplier > 1.0 + 1e-6 for b in blocks)
    if is_convex_tiers:
        for m_idx in range(12):
            m = m_idx + 1
            m_steps = np.where((agg.months == m) & (agg.grid_available > 0.5))[0]
            if m_steps.size == 0:
                continue
            w_m = agg.step_weights[m_steps]
            mean_m_rate = float(np.average(tariff_exp.tou_buy_rate[m_steps], weights=w_m))
            tier_cols: list[int] = []
            prev_cap = 0.0
            for b_idx, blk in enumerate(blocks):
                is_last = b_idx == len(blocks) - 1
                width = np.inf if is_last else max(0.0, blk.up_to_kwh - prev_cap)
                surcharge = max(0.0, blk.multiplier - 1.0) * mean_m_rate
                col = builder.add_scalar(
                    f"e_tier_{m}_{b_idx}", lb=0.0, ub=width, obj=surcharge
                )
                tier_cols.append(col)
                prev_cap = blk.up_to_kwh
            # sum_b e_tier[m, b] - sum_{t in m} (w_t * dt) * p_imp[t] >= 0
            cols = tier_cols + v.p_imp[m_steps].tolist()
            vals = [1.0] * len(tier_cols) + (-(w_m * dt)).tolist()
            builder.add_single_row(cols, vals, 0.0, np.inf)

    # 6. Net Metering (monthly/annual rollover) linear credit offset in MILP objective
    if tariff.net_metering_mode != "none" and tariff.grid_export_limit_kw > 0.0:
        nem_cols: list[int] = []
        exp_m_steps_list: list[np.ndarray] = []
        for m_idx in range(12):
            m = m_idx + 1
            m_steps = np.where((agg.months == m) & (agg.grid_available > 0.5))[0]
            if m_steps.size == 0:
                nem_col = builder.add_scalar(f"e_nem_off_{m}", lb=0.0, ub=0.0, obj=0.0)
                nem_cols.append(nem_col)
                exp_m_steps_list.append(m_steps)
                continue
            w_m = agg.step_weights[m_steps]
            mean_m_rate = float(np.average(tariff_exp.tou_buy_rate[m_steps], weights=w_m))
            delta_credit = max(0.0, mean_m_rate * tariff.nem_credit_ratio - tariff.export_feedin_rate_per_kwh)
            nem_col = builder.add_scalar(f"e_nem_off_{m}", lb=0.0, ub=np.inf, obj=-delta_credit)
            nem_cols.append(nem_col)
            exp_m_steps_list.append(m_steps)
            # e_nem_off[m] <= sum_{t in m} w_t * dt * p_imp[t]
            builder.add_single_row(
                [nem_col] + v.p_imp[m_steps].tolist(),
                [1.0] + (-(w_m * dt)).tolist(),
                -np.inf,
                0.0,
            )
            if tariff.net_metering_mode == "monthly_rollover":
                builder.add_single_row(
                    [nem_col] + v.p_exp[m_steps].tolist(),
                    [1.0] + (-(w_m * dt)).tolist(),
                    -np.inf,
                    0.0,
                )
        if tariff.net_metering_mode == "annual_rollover":
            # Cumulative banked credits cannot exceed cumulative exports up to month m
            cum_exp_cols: list[int] = []
            cum_exp_vals: list[float] = []
            for m_idx in range(12):
                m_steps = exp_m_steps_list[m_idx]
                if m_steps.size > 0:
                    cum_exp_cols.extend(v.p_exp[m_steps].tolist())
                    cum_exp_vals.extend((-(agg.step_weights[m_steps] * dt)).tolist())
                builder.add_single_row(
                    nem_cols[: m_idx + 1] + cum_exp_cols,
                    [1.0] * (m_idx + 1) + cum_exp_vals,
                    -np.inf,
                    0.0,
                )
