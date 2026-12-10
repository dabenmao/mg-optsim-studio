"""Layer 2 Causal Five-State EMS Simulator (S1..S5) with Peak-Breach Ratchet & Aging."""

from __future__ import annotations

import math

import numpy as np

from mg_optsim.aging.degradation import evaluate_multi_year_degradation
from mg_optsim.ems_sim.dispatch_dg import DieselFleetController
from mg_optsim.ems_sim.forecast import CausalForecaster
from mg_optsim.ems_sim.transient_check import TransientAuditor
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import (
    AlignedTimeSeries,
    EmsSimulationResult,
    InstalledCapacities,
)
from mg_optsim.tariff.billing import compute_annual_utility_bill
from mg_optsim.tariff.builder import expand_tariff_series


class FiveStateEmsSimulator:
    """
    Causal 5-state finite state machine EMS simulator:
      1: S1_GRID_NORMAL (Peak-breach ratchet demand control + TOU arbitrage + PF comp)
      2: S2_PRE_OUTAGE_ALERT (Pre-storm charge to SOC_alert)
      3: S3_SEAMLESS_SWITCH_CHECK (Grid-to-island edge transition check)
      4: S4_ISLAND_GFM_PV_BESS (Grid-forming PV+BESS island supply)
      5: S5_ISLAND_HYBRID_DIESEL (Hybrid PV+BESS+Diesel island supply)
    """

    def simulate(
        self,
        config: ProjectConfig,
        timeseries: AlignedTimeSeries,
        capacities: InstalledCapacities,
        multi_year_aging: bool = True,
        is_base_case: bool = False,
    ) -> EmsSimulationResult:
        ts = timeseries
        n = ts.n_steps
        dt = ts.timestep_h
        flags = config.scenario_flags
        tariff = config.tariff
        expanded = expand_tariff_series(ts, tariff)

        pv_cfg = config.assets_candidate.pv
        bess_cfg = config.assets_candidate.bess
        dg_cfg = config.assets_candidate.diesel_pool
        wind_cfg = config.assets_candidate.wind
        stab = config.assets_candidate.stability
        th_cfg = config.assets_candidate.thermal
        h2_cfg = config.assets_candidate.hydrogen
        flex_cfg = config.loads.flex_load
        dr_cfg = config.loads.demand_response

        pv_dc = capacities.pv_dc_kwp
        pv_ac = capacities.pv_ac_kwac
        wind_kw = capacities.wind_kw
        e_cap = capacities.bess_energy_kwh
        pcs_cap = capacities.bess_pcs_kw
        chp_cap = capacities.chp_kw if (th_cfg.enabled and not is_base_case) else 0.0
        tes_cap = capacities.tes_kwhth if (th_cfg.enabled and not is_base_case) else 0.0
        elz_cap = capacities.electrolyzer_kw if (h2_cfg.enabled and not is_base_case) else 0.0
        h2_tank_cap = capacities.h2_tank_kg if (h2_cfg.enabled and not is_base_case) else 0.0
        fc_cap = capacities.fuel_cell_kw if (h2_cfg.enabled and not is_base_case) else 0.0

        soc_min = bess_cfg.soc_layers.min
        soc_backup = bess_cfg.soc_layers.backup if flags.enable_4tier_soc else bess_cfg.soc_layers.min
        soc_alert = bess_cfg.soc_layers.alert if flags.enable_4tier_soc else bess_cfg.soc_layers.work_max
        soc_max = bess_cfg.soc_layers.work_max

        eta_c = bess_cfg.eta_ch
        eta_d = bess_cfg.eta_dis
        sd_keep = 1.0 - bess_cfg.self_discharge_per_h * dt
        use_kva = flags.enable_kva_demand and (tariff.billing_demand_unit == "kVA")
        use_q_comp = use_kva and flags.enable_pcs_reactive_comp

        # Output arrays
        p_imp = np.zeros(n, dtype=np.float64)
        p_exp = np.zeros(n, dtype=np.float64)
        q_imp = np.zeros(n, dtype=np.float64)
        q_pcs = np.zeros(n, dtype=np.float64)
        p_pv_used = np.zeros(n, dtype=np.float64)
        p_pv_curt = np.zeros(n, dtype=np.float64)
        p_wind_used = np.zeros(n, dtype=np.float64)
        p_wind_curt = np.zeros(n, dtype=np.float64)
        p_dr_curt = np.zeros(n, dtype=np.float64)
        p_ch = np.zeros(n, dtype=np.float64)
        p_dis = np.zeros(n, dtype=np.float64)
        e_soc = np.zeros(n, dtype=np.float64)
        n_dg = len(capacities.diesel_units_kw)
        p_dg_units = np.zeros((n_dg, n), dtype=np.float64)
        p_dg_total = np.zeros(n, dtype=np.float64)
        p_flex = np.zeros(n, dtype=np.float64)
        p_shed_t1 = np.zeros(n, dtype=np.float64)
        p_shed_t2 = np.zeros(n, dtype=np.float64)
        p_shed_t3 = np.zeros(n, dtype=np.float64)
        fuel_l = np.zeros(n, dtype=np.float64)
        fsm_state = np.ones(n, dtype=np.int32)
        p_chp = np.zeros(n, dtype=np.float64)
        q_chp_th = np.zeros(n, dtype=np.float64)
        q_boiler_th = np.zeros(n, dtype=np.float64)
        tes_soc_pct = np.zeros(n, dtype=np.float64)
        p_elz = np.zeros(n, dtype=np.float64)
        p_fc = np.zeros(n, dtype=np.float64)
        h2_soc_pct = np.zeros(n, dtype=np.float64)
        e_tes_cur = 0.5 * tes_cap
        h2_level = 0.5 * h2_tank_cap
        h2_sold_total = 0.0
        h2_step_demand_kg = (h2_cfg.h2_demand_kg_per_day / 24.0) * dt if (h2_cfg.enabled and not is_base_case) else 0.0

        forecaster = CausalForecaster(ts, config.ems_settings, seed=config.grid_reliability.random_seed)
        auditor = TransientAuditor(config, capacities)
        dg_ctrl = DieselFleetController(capacities.diesel_units_kw, dg_cfg, config.ems_settings, dt)

        # Initialize SOC at backup threshold (or 0 if no BESS)
        e_cur = (soc_backup * e_cap) if e_cap > 1e-6 else 0.0

        # Track monthly causal peak target & ratchet history
        current_month = 0
        d_target = 0.0
        hist_month_peaks: list[float] = []
        month_actual_peak = 0.0

        # Daily flex load energy tracker
        steps_per_day = int(round(24.0 / dt))
        flex_daily_delivered = 0.0
        current_day = -1

        # Invariant monitors
        max_pb_res = 0.0
        max_sim_cd = 0.0
        max_sim_ie = 0.0
        max_soc_viol = 0.0
        max_gfm_viol = 0.0
        max_dg_viol = 0.0
        total_starts = 0

        # Mean TOU price for arbitrage threshold check
        mean_peak_rate = float(np.max(expanded.tou_buy_rate))

        for t in range(n):
            m = int(ts.months[t])
            d = int(ts.days[t])
            if d != current_day:
                current_day = d
                flex_daily_delivered = 0.0

            if m != current_month:
                if current_month > 0:
                    hist_month_peaks.append(month_actual_peak)
                current_month = m
                month_actual_peak = 0.0
                look_k = tariff.ratchet_lookback_months
                ratchet_floor = (
                    tariff.ratchet_ratio * max(hist_month_peaks[-look_k:])
                    if (look_k > 0 and hist_month_peaks)
                    else 0.0
                )
                prev_peak = hist_month_peaks[-1] if hist_month_peaks else 0.0
                d_target = forecaster.initial_month_demand_target(
                    m, prev_peak, pcs_cap, e_cap, pv_ac, tariff.contract_min_demand_kva, ratchet_floor
                )

            xi = ts.grid_available[t] > 0.5
            psi = ts.outage_alert[t] > 0.5
            l1 = float(ts.load_t1[t])
            l2 = float(ts.load_t2[t])
            l3_raw = float(ts.load_t3c[t])
            dr_cut_t = 0.0
            if (
                dr_cfg.enabled
                and (not is_base_case)
                and xi
                and ts.dr_event_mask.size == n
                and ts.dr_event_mask[t] > 0.5
            ):
                dr_cut_t = min(dr_cfg.max_curtail_kw, l3_raw)
            l3 = l3_raw - dr_cut_t
            q_load = float(ts.q_load_kvar[t])

            # Raw PV potential after inverter clipping + AC Wind turbine potential
            pv_dc_pot = float(ts.pv_pu[t]) * pv_dc
            pv_ac_pot = min(pv_dc_pot, pv_ac) if flags.coupling_topology == "ac_coupled" else pv_dc_pot
            wind_pot = (float(ts.wind_pu[t]) * wind_kw) if (wind_kw > 0.0 and ts.wind_pu.size == n) else 0.0

            # Flexible load target for step t
            p_fl = 0.0
            if flags.enable_flex_load and flex_cfg.daily_energy_req_kwh > 0.0:
                rem_steps_day = max(1, (d + 1) * steps_per_day - t)
                rem_req = max(0.0, flex_cfg.daily_energy_req_kwh - flex_daily_delivered)
                if not xi:
                    # During outage, drop flex to minimum
                    p_fl = flex_cfg.p_min_kw
                else:
                    # Shift flex into midday solar surplus or offpeak hours
                    avg_needed = rem_req / (rem_steps_day * dt)
                    if pv_ac_pot > l1 + l2 + l3 or expanded.period_labels[t] == 0:
                        p_fl = min(flex_cfg.p_max_kw, max(flex_cfg.p_min_kw, rem_req / dt, avg_needed * 1.4))
                    else:
                        p_fl = min(flex_cfg.p_max_kw, max(flex_cfg.p_min_kw, avg_needed * 0.7))
                    # Ensure enough room to finish daily budget in remaining hours
                    max_later = (rem_steps_day - 1) * dt * flex_cfg.p_max_kw
                    min_needed_now = max(flex_cfg.p_min_kw, (rem_req - max_later) / dt)
                    p_fl = min(flex_cfg.p_max_kw, max(p_fl, min_needed_now))

            # Self-discharge tick
            e_avail_start = e_cur * sd_keep

            # Check grid-to-island transition edge
            if t > 0 and (ts.grid_available[t - 1] > 0.5) and (not xi):
                if flags.enable_seamless_check:
                    auditor.audit_edge(t, float(ts.timestamps_h[t]), l1, l2, float(p_pv_used[t - 1]), e_cur)

            # Stage 3 Multi-Energy pre-dispatch: CHP electric + Fuel Cell electric (never exceeds electric demand)
            p_chp_t = 0.0
            q_chp_t = 0.0
            q_boiler_t = 0.0
            p_fc_t = 0.0
            p_elz_t = 0.0
            elz_pv_t = 0.0
            elec_gross_t = l1 + l2 + l3 + p_fl
            th_req_t = float(ts.load_thermal_kwth[t]) if (th_cfg.enabled and ts.load_thermal_kwth.size == n) else 0.0

            if th_cfg.enabled:
                if is_base_case or chp_cap <= 1e-6:
                    q_boiler_t = th_req_t
                else:
                    e_tes_cur *= max(0.90, 1.0 - th_cfg.tes_loss_per_h * dt)
                    chp_var = th_cfg.chp_fuel_price_per_kwh_th / th_cfg.chp_elec_eff + th_cfg.chp_om_per_kwh
                    heat_val = th_cfg.chp_heat_recovery_ratio * (th_cfg.boiler_fuel_price_per_kwh_th / th_cfg.boiler_efficiency)
                    eff_chp_cost = chp_var - heat_val
                    tou_t = float(expanded.tou_buy_rate[t])
                    if (not xi) or tou_t > chp_var:
                        p_chp_t = min(chp_cap, elec_gross_t)
                    elif th_req_t > 1e-6 or tou_t > eff_chp_cost:
                        tes_room = max(0.0, 0.75 * tes_cap - e_tes_cur) * 0.25
                        p_heat_led = (th_req_t + tes_room) / max(th_cfg.chp_heat_recovery_ratio, 0.1)
                        p_chp_t = min(chp_cap, p_heat_led, elec_gross_t)
                    q_chp_t = p_chp_t * th_cfg.chp_heat_recovery_ratio

            if h2_cfg.enabled and (not is_base_case) and fc_cap > 1e-6 and h2_tank_cap > 1e-6:
                h2_reserve = 0.08 * h2_tank_cap
                avail_h2 = max(0.0, h2_level - h2_reserve)
                if avail_h2 > 1e-6 and ((not xi) or (expanded.period_labels[t] == 2 and float(expanded.tou_buy_rate[t]) > 0.15)):
                    max_fc_h2 = avail_h2 * h2_cfg.fuel_cell_kwh_per_kg / dt
                    p_fc_t = min(fc_cap, max_fc_h2, max(0.0, elec_gross_t - p_chp_t))

            if th_cfg.enabled and (not is_base_case) and chp_cap > 1e-6:
                q_rec_tot = q_chp_t + p_fc_t * (h2_cfg.fuel_cell_heat_recovery_ratio if h2_cfg.enabled else 0.0)
                if q_rec_tot >= th_req_t:
                    q_surp = q_rec_tot - th_req_t
                    if tes_cap > 1e-6:
                        q_ch_max = min(0.5 * tes_cap, max(0.0, tes_cap - e_tes_cur) / (th_cfg.tes_eta * dt))
                        q_tes_ch_t = min(q_surp, q_ch_max)
                        e_tes_cur = min(tes_cap, e_tes_cur + q_tes_ch_t * th_cfg.tes_eta * dt)
                    q_boiler_t = 0.0
                else:
                    q_def = th_req_t - q_rec_tot
                    q_tes_dis_t = 0.0
                    if tes_cap > 1e-6 and e_tes_cur > 1e-6:
                        q_dis_max = min(0.5 * tes_cap, e_tes_cur * th_cfg.tes_eta / dt)
                        q_tes_dis_t = min(q_def, q_dis_max)
                        e_tes_cur = max(0.0, e_tes_cur - q_tes_dis_t * dt / th_cfg.tes_eta)
                    q_boiler_t = max(0.0, q_def - q_tes_dis_t)

            p_me_gen = p_chp_t + p_fc_t

            if xi:
                # --- GRID CONNECTED: S1_GRID_NORMAL or S2_PRE_OUTAGE_ALERT ---
                load_req = max(0.0, l1 + l2 + l3 + p_fl - p_me_gen)
                # Enforce minimum floor = soc_min (and target recovery to soc_backup if dipped after outage)
                e_floor_dis = soc_backup * e_cap
                e_ceil = soc_max * e_cap

                max_ch_pcs = pcs_cap if e_cap > 1e-6 else 0.0
                max_dis_pcs = pcs_cap if e_cap > 1e-6 else 0.0
                if flags.coupling_topology == "dc_coupled" and pcs_cap > 1e-6:
                    # Shared PCS limits PV_ac + P_dis <= pcs_cap
                    pv_ac_pot_eff = min(pv_ac_pot, pcs_cap)
                else:
                    pv_ac_pot_eff = pv_ac_pot

                max_ch_e = max(0.0, (e_ceil - e_avail_start) / (eta_c * dt)) if e_cap > 1e-6 else 0.0
                max_dis_e = max(0.0, (e_avail_start - e_floor_dis) * eta_d / dt) if e_cap > 1e-6 else 0.0
                p_ch_lim = min(max_ch_pcs, max_ch_e)
                p_dis_lim = min(max_dis_pcs, max_dis_e)

                # Step A: Renewables (PV + Wind) serve load first
                ren_pot = pv_ac_pot_eff + wind_pot
                ren_to_load = min(ren_pot, load_req)
                ren_surplus = max(0.0, ren_pot - ren_to_load)
                net_load = load_req - ren_to_load
                pv_frac = (pv_ac_pot_eff / ren_pot) if ren_pot > 1e-9 else 0.0
                pv_to_load = ren_to_load * pv_frac
                pv_surplus = ren_surplus * pv_frac
                wind_used_t = ren_to_load - pv_to_load
                wind_surplus = ren_surplus - pv_surplus

                # AIDC ramp-rate target bounds if enabled
                imp_cap = tariff.grid_import_limit_kw
                imp_floor = 0.0
                if flags.enable_aidc_physics and t > 0 and (ts.grid_available[t - 1] > 0.5):
                    max_ramp = config.loads.aidc_params.max_grid_ramp_kw_per_h * dt
                    imp_cap = min(imp_cap, p_imp[t - 1] + max_ramp)
                    imp_floor = max(0.0, p_imp[t - 1] - max_ramp)

                p_ch_t = 0.0
                ch_from_pv = 0.0
                exp_pv_t = 0.0
                p_dis_t = 0.0
                p_imp_t = 0.0
                p_exp_t = 0.0
                p_dg_u = np.zeros(n_dg, dtype=np.float64)
                f_step = 0.0

                if psi:
                    # S2_PRE_OUTAGE_ALERT: charge aggressively up to soc_alert within grid limit
                    fsm_state[t] = 2
                    e_alert_tgt = soc_alert * e_cap
                    need_alert_ch = max(0.0, (e_alert_tgt - e_avail_start) / (eta_c * dt)) if e_cap > 1e-6 else 0.0
                    ren_surp_tot = pv_surplus + wind_surplus
                    ch_from_ren = min(ren_surp_tot, p_ch_lim, need_alert_ch)
                    ch_pv_share = ch_from_ren * (pv_surplus / ren_surp_tot) if ren_surp_tot > 1e-9 else 0.0
                    ch_from_pv = ch_pv_share
                    ch_from_wind = ch_from_ren - ch_pv_share
                    p_ch_t += ch_from_ren
                    pv_surplus -= ch_pv_share
                    wind_surplus -= ch_from_wind
                    wind_used_t += ch_from_wind
                    rem_alert = max(0.0, need_alert_ch - ch_from_ren)
                    grid_headroom = max(0.0, imp_cap - net_load)
                    ch_from_grid = min(rem_alert, max(0.0, p_ch_lim - p_ch_t), grid_headroom)
                    p_ch_t += ch_from_grid
                    p_imp_t = net_load + ch_from_grid
                else:
                    fsm_state[t] = 1
                    # S1_GRID_NORMAL
                    # 1) Absorb surplus PV/Wind into BESS before exporting/curtailing
                    ren_surp_tot = pv_surplus + wind_surplus
                    if ren_surp_tot > 1e-6 and p_ch_lim > 1e-6:
                        ch_from_ren = min(ren_surp_tot, p_ch_lim)
                        ch_pv_share = ch_from_ren * (pv_surplus / ren_surp_tot)
                        ch_from_pv = ch_pv_share
                        ch_from_wind = ch_from_ren - ch_pv_share
                        p_ch_t += ch_from_ren
                        pv_surplus -= ch_pv_share
                        wind_surplus -= ch_from_wind
                        wind_used_t += ch_from_wind

                    # 2) Post-outage safety recharge if SOC is below soc_backup
                    ch_from_grid = 0.0
                    if e_avail_start < e_floor_dis - 1e-6 and e_cap > 1e-6:
                        rec_need = (e_floor_dis - e_avail_start) / (eta_c * dt)
                        rec_ch = min(rec_need, max(0.0, p_ch_lim - p_ch_t), max(0.0, imp_cap - net_load))
                        p_ch_t += rec_ch
                        ch_from_grid += rec_ch

                    # 3) Peak shaving against causal monthly target d_target (and grid_import_limit_kw)
                    eff_target = min(d_target, imp_cap)
                    if net_load > eff_target and p_ch_t < 1e-6:
                        need_shave = net_load - eff_target
                        dis_shave = min(need_shave, p_dis_lim)
                        p_dis_t += dis_shave
                        net_load -= dis_shave

                    # 4) TOU arbitrage (charge in offpeak if spread covers RTE + wear; discharge in peak if above target)
                    spread_ok = (mean_peak_rate * eta_c * eta_d - float(expanded.tou_buy_rate[t])) > (
                        bess_cfg.wear_cost_per_kwh * 1.15
                    )
                    if expanded.period_labels[t] == 0 and spread_ok and p_dis_t < 1e-6 and e_avail_start < e_ceil - 1e-6:
                        headroom_arb = max(0.0, eff_target - net_load - ch_from_grid)
                        ch_arb = min(headroom_arb, max(0.0, p_ch_lim - p_ch_t))
                        p_ch_t += ch_arb
                        ch_from_grid += ch_arb
                    elif expanded.period_labels[t] == 2 and p_ch_t < 1e-6 and net_load > imp_floor:
                        if not config.scenario_flags.enable_aidc_physics:
                            dis_econ = min(max(0.0, net_load - imp_floor), max(0.0, p_dis_lim - p_dis_t))
                            p_dis_t += dis_econ
                            net_load -= dis_econ

                    p_imp_t = net_load + ch_from_grid

                    # 4b) Electrolyzer absorbs surplus PV/Wind (and off-peak grid for H2 demand) before export/curtailment
                    if h2_cfg.enabled and (not is_base_case) and elz_cap > 1e-6 and h2_tank_cap > 1e-6:
                        h2_after_fc = max(0.0, h2_level - p_fc_t * dt / h2_cfg.fuel_cell_kwh_per_kg)
                        h2_room_kg = max(0.0, h2_tank_cap - h2_after_fc) + h2_step_demand_kg
                        elz_lim_t = min(elz_cap, h2_room_kg * h2_cfg.electrolyzer_kwh_per_kg / dt)
                        ren_surp_h2 = pv_surplus + wind_surplus
                        if ren_surp_h2 > 1e-6 and elz_lim_t > 1e-6:
                            elz_ren = min(ren_surp_h2, elz_lim_t)
                            elz_pv_t = elz_ren * (pv_surplus / ren_surp_h2)
                            elz_wind_t = elz_ren - elz_pv_t
                            pv_surplus -= elz_pv_t
                            wind_surplus -= elz_wind_t
                            wind_used_t += elz_wind_t
                            p_elz_t += elz_ren
                        if (
                            h2_step_demand_kg > 1e-9
                            and h2_after_fc < 0.40 * h2_tank_cap
                            and expanded.period_labels[t] == 0
                            and elz_lim_t > p_elz_t + 1e-6
                        ):
                            grid_room_h2 = max(0.0, min(d_target, imp_cap) - p_imp_t)
                            elz_grid = min(elz_lim_t - p_elz_t, grid_room_h2)
                            p_elz_t += elz_grid
                            p_imp_t += elz_grid

                    # 5) Export remaining PV/Wind surplus up to grid_export_limit_kw
                    ren_surp_exp = pv_surplus + wind_surplus
                    if ren_surp_exp > 1e-6 and p_imp_t < 1e-6 and tariff.grid_export_limit_kw > 0.0:
                        p_exp_t = min(ren_surp_exp, tariff.grid_export_limit_kw)
                        exp_pv_t = p_exp_t * (pv_surplus / ren_surp_exp)
                        exp_wind_t = p_exp_t - exp_pv_t
                        pv_surplus -= exp_pv_t
                        wind_surplus -= exp_wind_t
                        wind_used_t += exp_wind_t

                # Handle Grid-Boosting DG (if grid cap exceeded & diesel available) or shed
                shed1 = shed2 = shed3 = 0.0
                if p_imp_t > imp_cap + 1e-6 and n_dg > 0 and flags.enable_aidc_physics:
                    boost_need = p_imp_t - imp_cap
                    p_dg_u, f_step, n_st = dg_ctrl.step(
                        boost_need, e_avail_start / max(e_cap, 1.0), 0.0, p_dis_lim,
                        is_island=False, force_grid_boost=True,
                    )
                    total_starts += n_st
                    dg_out = float(np.sum(p_dg_u))
                    if dg_out <= boost_need + 1e-6:
                        p_imp_t -= dg_out
                    else:
                        extra_dg = dg_out - boost_need
                        p_imp_t = imp_cap
                        if p_dis_t < 1e-6:
                            add_ch = min(extra_dg, max(0.0, p_ch_lim - p_ch_t))
                            p_ch_t += add_ch
                            extra_dg -= add_ch
                        if extra_dg > 1e-6:
                            red_imp = min(extra_dg, p_imp_t)
                            p_imp_t -= red_imp
                            extra_dg -= red_imp
                        if extra_dg > 1e-6:
                            curt_pv = min(extra_dg, pv_to_load + ch_from_pv)
                            if curt_pv <= ch_from_pv:
                                ch_from_pv -= curt_pv
                                p_ch_t -= curt_pv
                            else:
                                rem_c = curt_pv - ch_from_pv
                                p_ch_t -= ch_from_pv
                                ch_from_pv = 0.0
                                pv_to_load -= rem_c
                else:
                    _, _, n_st = dg_ctrl.step(0.0, e_avail_start / max(e_cap, 1.0), 0.0, 0.0, is_island=False)
                    total_starts += n_st

                if p_imp_t > tariff.grid_import_limit_kw + 1e-6:
                    over = p_imp_t - tariff.grid_import_limit_kw
                    trim_ch = min(over, ch_from_grid)
                    ch_from_grid -= trim_ch
                    p_ch_t -= trim_ch
                    p_imp_t -= trim_ch
                    over -= trim_ch
                if p_imp_t > tariff.grid_import_limit_kw + 1e-6:
                    over = p_imp_t - tariff.grid_import_limit_kw
                    p_imp_t = tariff.grid_import_limit_kw
                    s3 = min(over, l3)
                    shed3 += s3
                    over -= s3
                    s2 = min(over, l2)
                    shed2 += s2
                    over -= s2
                    s1 = min(over, l1)
                    shed1 += s1

                # Reactive power compensation by 4-quadrant PCS
                q_pcs_t = 0.0
                if use_q_comp and pcs_cap > 1e-6:
                    p_pcs_net = p_dis_t - p_ch_t
                    q_avail = math.sqrt(max(0.0, pcs_cap ** 2 - p_pcs_net ** 2))
                    q_pcs_t = min(q_load, q_avail)
                q_imp_t = max(0.0, q_load - q_pcs_t) if use_kva else 0.0

                # Update peak breach ratchet
                apparent_imp = math.hypot(p_imp_t, q_imp_t) if use_kva else p_imp_t
                month_actual_peak = max(month_actual_peak, apparent_imp)
                if apparent_imp > d_target:
                    d_target = apparent_imp

                pv_used_t = pv_to_load + ch_from_pv + exp_pv_t + elz_pv_t
                pv_curt_t = max(0.0, pv_dc_pot - pv_used_t)
                wind_curt_t = max(0.0, wind_pot - wind_used_t)

            else:
                # --- ISLAND MODE (xi == 0): S4 or S5 ---
                p_imp_t = 0.0
                p_exp_t = 0.0
                q_imp_t = 0.0
                q_pcs_t = 0.0

                # Unlock backup SOC down to soc_min
                e_floor_isl = soc_min * e_cap
                e_ceil = soc_max * e_cap
                max_dis_pcs = pcs_cap if e_cap > 1e-6 else 0.0
                max_ch_pcs = pcs_cap if e_cap > 1e-6 else 0.0
                max_dis_e = max(0.0, (e_avail_start - e_floor_isl) * eta_d / dt) if e_cap > 1e-6 else 0.0
                max_ch_e = max(0.0, (e_ceil - e_avail_start) / (eta_c * dt)) if e_cap > 1e-6 else 0.0
                p_dis_lim = min(max_dis_pcs, max_dis_e)
                p_ch_lim = min(max_ch_pcs, max_ch_e)

                # In island mode, start by evaluating T1 + T2 (T3c shed first if needed)
                # First try serving T1 + T2 + T3c with PV + BESS
                crit_req = l1 + l2 + p_fl
                full_req = crit_req + l3

                # GFL stability limit with 0 diesel initially
                gfm_lim_no_dg = (
                    stab.gfl_gfm_alpha * pcs_cap
                    if flags.enable_gfm_ratio
                    else (pv_ac_pot + wind_pot)
                )
                pv_is_gfl = not pv_cfg.is_grid_forming_pv
                wind_is_gfl = not wind_cfg.is_grid_forming_wind
                gfl_raw_no_dg = (pv_ac_pot if pv_is_gfl else 0.0) + (wind_pot if wind_is_gfl else 0.0)
                if flags.enable_gfm_ratio and gfl_raw_no_dg > gfm_lim_no_dg + 1e-9:
                    scale_gfl = gfm_lim_no_dg / gfl_raw_no_dg
                    pv_avail_no_dg = pv_ac_pot * scale_gfl if pv_is_gfl else pv_ac_pot
                    wind_avail_no_dg = wind_pot * scale_gfl if wind_is_gfl else wind_pot
                else:
                    pv_avail_no_dg = pv_ac_pot
                    wind_avail_no_dg = wind_pot

                soc_frac = (e_avail_start / e_cap) if e_cap > 1e-6 else 0.0
                net_deficit_crit = max(0.0, crit_req - pv_avail_no_dg - wind_avail_no_dg - p_me_gen)

                # Engage DieselFleetController if SOC low or PV+Wind+BESS cannot cover critical load
                p_dg_u, f_step, n_st = dg_ctrl.step(
                    net_deficit_crit, soc_frac, p_ch_lim, p_dis_lim, is_island=True
                )
                total_starts += n_st
                p_dg_t = float(np.sum(p_dg_u))
                p_dump_t = 0.0

                # Prevent diesel minimum-load overflow when BESS+PV+Wind can already cover full_req
                if p_dg_t > full_req + p_ch_lim + 1e-6:
                    if full_req <= pv_avail_no_dg + wind_avail_no_dg + p_dis_lim + 1e-6:
                        dg_ctrl.online[:] = False
                        dg_ctrl.on_steps[:] = 0
                        dg_ctrl.fleet_active = False
                        p_dg_u[:] = 0.0
                        p_dg_t = 0.0
                        f_step = 0.0
                    else:
                        p_dump_t = p_dg_t - full_req - p_ch_lim

                dg_rated_online = sum(
                    capacities.diesel_units_kw[g] for g in range(n_dg) if dg_ctrl.online[g]
                )

                fsm_state[t] = 5 if dg_rated_online > 1e-6 else 4

                # Recompute GFL/GFM PV+Wind limit with online diesel
                gfm_pv_lim = (
                    stab.gfl_gfm_alpha * pcs_cap + stab.gfl_dg_beta * dg_rated_online
                    if flags.enable_gfm_ratio
                    else (pv_ac_pot + wind_pot)
                )
                if flags.enable_gfm_ratio and gfl_raw_no_dg > gfm_pv_lim + 1e-9:
                    scale_gfl2 = gfm_pv_lim / gfl_raw_no_dg
                    pv_avail = pv_ac_pot * scale_gfl2 if pv_is_gfl else pv_ac_pot
                    wind_avail = wind_pot * scale_gfl2 if wind_is_gfl else wind_pot
                else:
                    pv_avail = pv_ac_pot
                    wind_avail = wind_pot

                # Balance supply = pv_avail + wind_avail + p_dg_t + p_me_gen against full_req -> crit_req -> l1
                ren_avail = pv_avail + wind_avail
                supply_now = ren_avail + p_dg_t + p_me_gen
                shed1 = shed2 = shed3 = 0.0
                p_ch_t = 0.0
                p_dis_t = 0.0

                if supply_now >= full_req:
                    surplus = supply_now - full_req
                    p_ch_t = min(surplus, p_ch_lim)
                    rem_surplus = max(0.0, surplus - p_ch_t)
                    if h2_cfg.enabled and (not is_base_case) and elz_cap > 1e-6 and h2_tank_cap > 1e-6 and rem_surplus > 1e-6:
                        h2_after_fc = max(0.0, h2_level - p_fc_t * dt / h2_cfg.fuel_cell_kwh_per_kg)
                        h2_room_kg = max(0.0, h2_tank_cap - h2_after_fc) + h2_step_demand_kg
                        elz_isl = min(rem_surplus, elz_cap, h2_room_kg * h2_cfg.electrolyzer_kwh_per_kg / dt)
                        p_elz_t = elz_isl
                        rem_surplus = max(0.0, rem_surplus - elz_isl)
                    ren_curt_part = min(ren_avail, rem_surplus)
                    if ren_avail > 1e-9 and ren_curt_part > 0.0:
                        pv_curt_part = ren_curt_part * (pv_avail / ren_avail)
                        wind_curt_part = ren_curt_part - pv_curt_part
                    else:
                        pv_curt_part = wind_curt_part = 0.0
                    pv_used_t = pv_avail - pv_curt_part
                    wind_used_t = wind_avail - wind_curt_part
                    p_dump_t = max(0.0, rem_surplus - ren_curt_part)
                else:
                    deficit = full_req - supply_now
                    p_dis_t = min(deficit, p_dis_lim)
                    rem_def = deficit - p_dis_t
                    pv_used_t = pv_avail
                    wind_used_t = wind_avail

                    if rem_def > 1e-6:
                        s3 = min(rem_def, l3)
                        shed3 = s3
                        rem_def -= s3
                        s2 = min(rem_def, l2)
                        shed2 = s2
                        rem_def -= s2
                        s1 = min(rem_def, l1)
                        shed1 = s1
                        rem_def -= s1
                        if rem_def > 1e-6 and p_fl > 0.0:
                            cut_fl = min(rem_def, p_fl)
                            p_fl -= cut_fl

                pv_curt_t = max(0.0, pv_dc_pot - pv_used_t)
                wind_curt_t = max(0.0, wind_pot - wind_used_t)

                # Monitor island GFM violation
                gfl_used_total = (pv_used_t if pv_is_gfl else 0.0) + (wind_used_t if wind_is_gfl else 0.0)
                if flags.enable_gfm_ratio and gfl_used_total > 0.0:
                    max_gfm_viol = max(max_gfm_viol, max(0.0, gfl_used_total - gfm_pv_lim))

                # Monitor diesel min load ratio
                for g in range(n_dg):
                    if dg_ctrl.online[g] and p_dg_u[g] > 1e-6:
                        viol = max(0.0, dg_cfg.min_load_ratio * capacities.diesel_units_kw[g] - p_dg_u[g])
                        max_dg_viol = max(max_dg_viol, viol)

            # Update battery energy and record step
            if e_cap > 1e-6:
                e_next = e_avail_start + (eta_c * p_ch_t - p_dis_t / eta_d) * dt
                e_next = min(soc_max * e_cap, max(soc_min * e_cap, e_next))
            else:
                e_next = 0.0
                p_ch_t = 0.0
                p_dis_t = 0.0

            p_imp[t] = p_imp_t
            p_exp[t] = p_exp_t
            q_imp[t] = q_imp_t
            q_pcs[t] = q_pcs_t
            p_pv_used[t] = pv_used_t
            p_pv_curt[t] = pv_curt_t
            p_wind_used[t] = wind_used_t
            p_wind_curt[t] = wind_curt_t
            p_dr_curt[t] = dr_cut_t
            p_ch[t] = p_ch_t
            p_dis[t] = p_dis_t
            e_soc[t] = e_next
            if n_dg > 0:
                p_dg_units[:, t] = p_dg_u
                p_dg_total[t] = float(np.sum(p_dg_u))
            p_flex[t] = p_fl
            flex_daily_delivered += p_fl * dt
            p_shed_t1[t] = shed1
            p_shed_t2[t] = shed2
            p_shed_t3[t] = shed3
            fuel_l[t] = f_step
            e_cur = e_next

            # Update hydrogen tank & record multi-energy arrays
            p_chp[t] = p_chp_t
            q_chp_th[t] = q_chp_t
            q_boiler_th[t] = q_boiler_t
            tes_soc_pct[t] = (100.0 * e_tes_cur / tes_cap) if tes_cap > 1e-6 else 0.0
            p_elz[t] = p_elz_t
            p_fc[t] = p_fc_t
            if h2_cfg.enabled and (not is_base_case) and h2_tank_cap > 1e-6:
                h2_level = max(
                    0.0,
                    h2_level
                    + (p_elz_t * dt / h2_cfg.electrolyzer_kwh_per_kg)
                    - (p_fc_t * dt / h2_cfg.fuel_cell_kwh_per_kg),
                )
                sold_t = min(h2_step_demand_kg, h2_level)
                h2_level = min(h2_tank_cap, max(0.0, h2_level - sold_t))
                h2_sold_total += sold_t
                h2_soc_pct[t] = 100.0 * h2_level / h2_tank_cap

            if xi:
                p_dump_t = 0.0
            # Invariant accumulation
            l_served = (l1 - shed1) + (l2 - shed2) + (l3 - shed3) + p_fl + p_elz_t + p_dump_t
            res_t = abs(
                p_imp_t - p_exp_t + pv_used_t + wind_used_t + p_chp_t + p_fc_t + p_dis_t - p_ch_t + p_dg_total[t] - l_served
            )
            max_pb_res = max(max_pb_res, res_t)
            max_sim_cd = max(max_sim_cd, p_ch_t * p_dis_t)
            max_sim_ie = max(max_sim_ie, p_imp_t * p_exp_t)
            if e_cap > 1e-6:
                max_soc_viol = max(max_soc_viol, max(0.0, soc_min * e_cap - e_next), max(0.0, e_next - soc_max * e_cap))

        # Compute monthly bills
        monthly_bills, bill_summary = compute_annual_utility_bill(
            ts, tariff, expanded, p_imp, p_exp, q_imp, enable_kva_demand=flags.enable_kva_demand
        )

        # Multi-year aging evaluation
        soc_pu = (e_soc / e_cap) if e_cap > 1e-6 else np.zeros(n, dtype=np.float64)
        proj_years = config.project_meta.project_years if multi_year_aging else 1
        aging_traj = evaluate_multi_year_degradation(
            soc_pu, ts.temp_amb_c, p_ch, p_dis, e_cap, dt, proj_years, bess_cfg
        )

        # Aggregate KPIs
        dr_curt_kwh = float(np.sum(p_dr_curt) * dt)
        ev_load_kwh = float(np.sum(ts.load_ev) * dt) if ts.load_ev.size == n else 0.0
        load_tot_kwh = float(np.sum(ts.load_total) * dt + np.sum(p_flex) * dt - dr_curt_kwh)
        shed1_kwh = float(np.sum(p_shed_t1) * dt)
        shed2_kwh = float(np.sum(p_shed_t2) * dt)
        shed3_kwh = float(np.sum(p_shed_t3) * dt)
        load_served_kwh = load_tot_kwh - (shed1_kwh + shed2_kwh + shed3_kwh)

        pv_raw_kwh = float(np.sum(ts.pv_pu) * pv_dc * dt)
        pv_used_kwh = float(np.sum(p_pv_used) * dt)
        pv_curt_kwh = max(0.0, pv_raw_kwh - pv_used_kwh)
        pv_curt_pct = (100.0 * pv_curt_kwh / pv_raw_kwh) if pv_raw_kwh > 1e-6 else 0.0

        wind_raw_kwh = float(np.sum(ts.wind_pu) * wind_kw * dt) if (wind_kw > 0.0 and ts.wind_pu.size == n) else 0.0
        wind_used_kwh = float(np.sum(p_wind_used) * dt)
        wind_curt_kwh = max(0.0, wind_raw_kwh - wind_used_kwh)
        annual_dr_rev = (
            (dr_curt_kwh * dr_cfg.incentive_per_kwh + dr_cfg.max_curtail_kw * dr_cfg.capacity_payment_per_kw_yr)
            if (dr_cfg.enabled and not is_base_case)
            else 0.0
        )

        bess_chg_kwh = float(np.sum(p_ch) * dt)
        bess_dis_kwh = float(np.sum(p_dis) * dt)
        bess_eq_cycles = (bess_dis_kwh / e_cap) if e_cap > 1e-6 else 0.0

        dg_gen_kwh = float(np.sum(p_dg_total) * dt)
        dg_fuel_tot = float(np.sum(fuel_l))
        dg_hours = float(np.sum(p_dg_total > 1e-6) * dt)
        grid_imp_kwh = float(np.sum(p_imp) * dt)
        grid_exp_kwh = float(np.sum(p_exp) * dt)
        flex_kwh = float(np.sum(p_flex) * dt)

        cfe_ratio = ((pv_used_kwh + wind_used_kwh) / load_served_kwh) if load_served_kwh > 1e-6 else 0.0

        voll = config.loads.voll_per_kwh
        annual_fuel_cost = dg_fuel_tot * dg_cfg.fuel_price_per_l
        annual_dg_var_om = (
            float(np.sum(p_dg_units > 1e-6) * dt * dg_cfg.om_var_per_h_kw * (capacities.diesel_total_kw / max(n_dg, 1)))
            + total_starts * dg_cfg.start_cost_per_event
            if n_dg > 0
            else 0.0
        )
        annual_shed_cost = shed1_kwh * voll.tier1 + shed2_kwh * voll.tier2 + shed3_kwh * voll.tier3

        chp_elec_kwh = float(np.sum(p_chp) * dt)
        chp_heat_kwhth = float(np.sum(q_chp_th) * dt)
        boiler_heat_kwhth = float(np.sum(q_boiler_th) * dt)
        thermal_load_kwhth = float(np.sum(ts.load_thermal_kwth) * dt) if (th_cfg.enabled and ts.load_thermal_kwth.size == n) else 0.0
        annual_gas_cost = (
            (chp_elec_kwh / th_cfg.chp_elec_eff) * th_cfg.chp_fuel_price_per_kwh_th
            + (boiler_heat_kwhth / th_cfg.boiler_efficiency) * th_cfg.boiler_fuel_price_per_kwh_th
            if th_cfg.enabled
            else 0.0
        )
        electrolyzer_kwh = float(np.sum(p_elz) * dt)
        h2_produced_kg = electrolyzer_kwh / h2_cfg.electrolyzer_kwh_per_kg if h2_cfg.enabled else 0.0
        fuel_cell_kwh = float(np.sum(p_fc) * dt)
        h2_fc_used_kg = fuel_cell_kwh / h2_cfg.fuel_cell_kwh_per_kg if h2_cfg.enabled else 0.0
        annual_h2_rev = h2_sold_total * h2_cfg.h2_sale_price_per_kg if h2_cfg.enabled else 0.0

        return EmsSimulationResult(
            capacities=capacities,
            p_imp=p_imp,
            p_exp=p_exp,
            q_imp=q_imp,
            q_pcs=q_pcs,
            p_pv_used=p_pv_used,
            p_pv_curt=p_pv_curt,
            p_ch=p_ch,
            p_dis=p_dis,
            e_soc=e_soc,
            p_dg_total=p_dg_total,
            p_dg_units=p_dg_units,
            p_flex=p_flex,
            p_shed_t1=p_shed_t1,
            p_shed_t2=p_shed_t2,
            p_shed_t3=p_shed_t3,
            fuel_l=fuel_l,
            fsm_state=fsm_state,
            monthly_bills=monthly_bills,
            bill_summary=bill_summary,
            transient_audit=auditor.summary(),
            aging_trajectory=aging_traj,
            load_total_kwh=round(load_tot_kwh, 2),
            load_served_kwh=round(load_served_kwh, 2),
            pv_raw_kwh=round(pv_raw_kwh, 2),
            pv_used_kwh=round(pv_used_kwh, 2),
            pv_curt_kwh=round(pv_curt_kwh, 2),
            pv_curtail_pct=round(pv_curt_pct, 3),
            bess_chg_kwh=round(bess_chg_kwh, 2),
            bess_dis_kwh=round(bess_dis_kwh, 2),
            bess_eq_cycles=round(bess_eq_cycles, 2),
            diesel_gen_kwh=round(dg_gen_kwh, 2),
            diesel_fuel_l=round(dg_fuel_tot, 2),
            diesel_hours=round(dg_hours, 2),
            diesel_starts=total_starts,
            grid_imp_kwh=round(grid_imp_kwh, 2),
            grid_exp_kwh=round(grid_exp_kwh, 2),
            flex_load_kwh=round(flex_kwh, 2),
            shed_t1_kwh=round(shed1_kwh, 3),
            shed_t2_kwh=round(shed2_kwh, 3),
            shed_t3_kwh=round(shed3_kwh, 3),
            cfe_ratio=round(cfe_ratio, 4),
            annual_fuel_cost=round(annual_fuel_cost, 2),
            annual_dg_var_om_cost=round(annual_dg_var_om, 2),
            annual_shed_cost=round(annual_shed_cost, 2),
            max_power_balance_residual=max_pb_res,
            max_simul_ch_dis=max_sim_cd,
            max_simul_imp_exp=max_sim_ie,
            max_soc_violation=max_soc_viol,
            max_gfm_violation=max_gfm_viol,
            max_dg_min_load_violation=max_dg_viol,
            p_wind_used=p_wind_used,
            p_wind_curt=p_wind_curt,
            p_dr_curt=p_dr_curt,
            wind_raw_kwh=round(wind_raw_kwh, 2),
            wind_used_kwh=round(wind_used_kwh, 2),
            wind_curt_kwh=round(wind_curt_kwh, 2),
            ev_load_kwh=round(ev_load_kwh, 2),
            dr_curt_kwh=round(dr_curt_kwh, 2),
            annual_dr_revenue=round(annual_dr_rev, 2),
            p_chp=p_chp,
            q_chp_th=q_chp_th,
            q_boiler_th=q_boiler_th,
            tes_soc_pct=tes_soc_pct,
            p_elz=p_elz,
            p_fc=p_fc,
            h2_soc_pct=h2_soc_pct,
            chp_elec_kwh=round(chp_elec_kwh, 2),
            chp_heat_kwhth=round(chp_heat_kwhth, 2),
            boiler_heat_kwhth=round(boiler_heat_kwhth, 2),
            thermal_load_kwhth=round(thermal_load_kwhth, 2),
            annual_gas_cost=round(annual_gas_cost, 2),
            electrolyzer_kwh=round(electrolyzer_kwh, 2),
            h2_produced_kg=round(h2_produced_kg, 2),
            h2_fc_used_kg=round(h2_fc_used_kg, 2),
            h2_sold_kg=round(h2_sold_total, 2),
            fuel_cell_kwh=round(fuel_cell_kwh, 2),
            annual_h2_revenue=round(annual_h2_rev, 2),
        )
