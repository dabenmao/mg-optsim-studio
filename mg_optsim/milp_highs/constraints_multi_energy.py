"""Multi-Energy Hub MILP constraints: CHP + Boiler + TES thermal bus & Electrolyzer + H2 Tank + Fuel Cell bus."""

from __future__ import annotations

import numpy as np

from mg_optsim.milp_highs.model_builder import SparseLPBuilder, VarIndexMap
from mg_optsim.profiles.aggregator import AggregatedProblemData
from mg_optsim.schemas.config import ProjectConfig


def add_multi_energy_constraints(
    builder: SparseLPBuilder,
    v: VarIndexMap,
    config: ProjectConfig,
    agg: AggregatedProblemData,
) -> None:
    """Add continuous linear thermal-bus and hydrogen-bus constraints (0 extra binaries)."""
    n = agg.n_steps
    dt = agg.timestep_h
    t_idx = np.arange(n, dtype=np.int32)
    th_cfg = config.assets_candidate.thermal
    h2_cfg = config.assets_candidate.hydrogen

    # --- 1. Thermal Bus: CHP + Boiler + TES (+ optional Fuel Cell heat recovery) ---
    if th_cfg.enabled and v.chp_p is not None and v.p_chp is not None:
        # 1a. p_chp[t] - chp_p <= 0
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.p_chp, np.full(n, v.chp_p, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )

        # 1b. Thermal bus balance:
        # r_chp * p_chp + [r_fc * p_fc] + q_boiler + q_tes_dis - q_tes_ch - q_heat_dump == load_thermal_kwth
        rhs_th = agg.load_thermal_kwth if agg.load_thermal_kwth is not None else np.zeros(n, dtype=np.float64)
        cols = [v.p_chp, v.q_boiler, v.q_tes_dis, v.q_tes_ch, v.q_heat_dump]
        vals = [
            np.full(n, th_cfg.chp_heat_recovery_ratio),
            np.ones(n),
            np.ones(n),
            np.full(n, -1.0),
            np.full(n, -1.0),
        ]
        if h2_cfg.enabled and v.p_fc is not None and h2_cfg.fuel_cell_heat_recovery_ratio > 0.0:
            cols.append(v.p_fc)
            vals.append(np.full(n, h2_cfg.fuel_cell_heat_recovery_ratio))
        builder.add_rows(
            n,
            np.tile(t_idx, len(cols)),
            np.concatenate(cols),
            np.concatenate(vals),
            lb=rhs_th,
            ub=rhs_th,
        )

        # 1c. TES capacity & cyclic block energy continuity
        assert v.tes_e is not None and v.e_tes is not None and v.e_tes_init is not None
        assert v.q_tes_ch is not None and v.q_tes_dis is not None
        # e_tes[t] - tes_e <= 0
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.e_tes, np.full(n, v.tes_e, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )
        # q_tes_ch[t] <= 0.5 * tes_e, q_tes_dis[t] <= 0.5 * tes_e
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.q_tes_ch, np.full(n, v.tes_e, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -0.5)]),
            lb=-np.inf,
            ub=0.0,
        )
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.q_tes_dis, np.full(n, v.tes_e, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -0.5)]),
            lb=-np.inf,
            ub=0.0,
        )

        decay = max(0.90, 1.0 - th_cfg.tes_loss_per_h * dt)
        eta_t = th_cfg.tes_eta
        for b_idx, (st, ed) in enumerate(zip(agg.block_starts, agg.block_ends)):
            init_col = int(v.e_tes_init[b_idx])
            # e_tes_init <= tes_e
            builder.add_single_row([init_col, v.tes_e], [1.0, -1.0], -np.inf, 0.0)
            # First step of block: e_tes[st] - decay*e_tes_init - eta*dt*q_ch[st] + (dt/eta)*q_dis[st] == 0
            builder.add_single_row(
                [int(v.e_tes[st]), init_col, int(v.q_tes_ch[st]), int(v.q_tes_dis[st])],
                [1.0, -decay, -eta_t * dt, dt / eta_t],
                0.0,
                0.0,
            )
            if ed > st:
                steps = np.arange(st + 1, ed + 1, dtype=np.int32)
                k = np.arange(steps.size, dtype=np.int32)
                builder.add_rows(
                    steps.size,
                    np.tile(k, 4),
                    np.concatenate([v.e_tes[steps], v.e_tes[steps - 1], v.q_tes_ch[steps], v.q_tes_dis[steps]]),
                    np.concatenate(
                        [
                            np.ones(steps.size),
                            np.full(steps.size, -decay),
                            np.full(steps.size, -eta_t * dt),
                            np.full(steps.size, dt / eta_t),
                        ]
                    ),
                    lb=0.0,
                    ub=0.0,
                )
            # Cyclic block closure: e_tes[ed] >= e_tes_init
            builder.add_single_row([int(v.e_tes[ed]), init_col], [1.0, -1.0], 0.0, np.inf)

    # --- 2. Hydrogen Bus: Electrolyzer + H2 Storage Tank + Fuel Cell ---
    if h2_cfg.enabled and v.elz_p is not None and v.h2_tank_cap is not None and v.fc_p is not None:
        assert v.p_elz is not None and v.p_fc is not None
        assert v.m_h2_level is not None and v.m_h2_init is not None and v.m_h2_sold is not None

        # 2a. p_elz[t] <= elz_p, p_fc[t] <= fc_p
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.p_elz, np.full(n, v.elz_p, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.p_fc, np.full(n, v.fc_p, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )
        # 2b. Tank inventory <= h2_tank_cap
        builder.add_rows(
            n,
            np.concatenate([t_idx, t_idx]),
            np.concatenate([v.m_h2_level, np.full(n, v.h2_tank_cap, dtype=np.int32)]),
            np.concatenate([np.ones(n), np.full(n, -1.0)]),
            lb=-np.inf,
            ub=0.0,
        )

        # 2c. Hydrogen mass balance per block (kg H2):
        # m_h2[t] - m_h2[t-1] - (dt / elz_kwh_per_kg) * p_elz[t] + (dt / fc_kwh_per_kg) * p_fc[t] + m_h2_sold[t] == 0
        c_elz = dt / h2_cfg.electrolyzer_kwh_per_kg
        c_fc = dt / h2_cfg.fuel_cell_kwh_per_kg

        for b_idx, (st, ed) in enumerate(zip(agg.block_starts, agg.block_ends)):
            init_col = int(v.m_h2_init[b_idx])
            builder.add_single_row([init_col, v.h2_tank_cap], [1.0, -1.0], -np.inf, 0.0)
            builder.add_single_row(
                [int(v.m_h2_level[st]), init_col, int(v.p_elz[st]), int(v.p_fc[st]), int(v.m_h2_sold[st])],
                [1.0, -1.0, -c_elz, c_fc, 1.0],
                0.0,
                0.0,
            )
            if ed > st:
                steps = np.arange(st + 1, ed + 1, dtype=np.int32)
                k = np.arange(steps.size, dtype=np.int32)
                builder.add_rows(
                    steps.size,
                    np.tile(k, 5),
                    np.concatenate(
                        [
                            v.m_h2_level[steps],
                            v.m_h2_level[steps - 1],
                            v.p_elz[steps],
                            v.p_fc[steps],
                            v.m_h2_sold[steps],
                        ]
                    ),
                    np.concatenate(
                        [
                            np.ones(steps.size),
                            np.full(steps.size, -1.0),
                            np.full(steps.size, -c_elz),
                            np.full(steps.size, c_fc),
                            np.ones(steps.size),
                        ]
                    ),
                    lb=0.0,
                    ub=0.0,
                )
            # Cyclic closure: m_h2_level[ed] >= m_h2_init
            builder.add_single_row([int(v.m_h2_level[ed]), init_col], [1.0, -1.0], 0.0, np.inf)
