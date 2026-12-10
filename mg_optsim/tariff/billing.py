"""6-dimensional monthly utility billing engine (TOU, kW/kVA demand, ratchet, PF impact, export)."""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np

from mg_optsim.schemas.config import TariffConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries, MonthlyBillDetail
from mg_optsim.tariff.builder import ExpandedTariff


def compute_annual_utility_bill(
    ts: AlignedTimeSeries,
    tariff: TariffConfig,
    expanded: ExpandedTariff,
    p_imp: np.ndarray,
    p_exp: np.ndarray,
    q_imp: np.ndarray,
    enable_kva_demand: bool = True,
) -> Tuple[List[MonthlyBillDetail], Dict[str, float]]:
    """
    Compute exact monthly 6-dimensional utility bill breakdown:
      1. energy_buy_cost (with optional tiered blocks)
      2. base_demand_cost (w=0 actual peak * base rate)
      3. tou_demand_cost (w>=1 overlapping TOU peaks)
      4. ratchet_adder_cost (incremental cost due to ratchet/contract floor > actual peak)
      5. pf_kva_impact_cost (incremental cost of kVA vs kW demand due to reactive power)
      6. export_revenue
    """
    dt = ts.timestep_h
    use_kva = enable_kva_demand and (tariff.billing_demand_unit == "kVA")
    s_imp = np.hypot(p_imp, np.maximum(0.0, q_imp))

    monthly_details: List[MonthlyBillDetail] = []
    # Track actual base-window peak demand per month for cross-month ratchet lookback
    hist_actual_base_peaks: List[float] = []
    nem_bank_kwh = 0.0

    base_rate = expanded.demand_windows[0].rate_per_unit_month if expanded.demand_windows else 0.0

    def _apply_tiered(kwh: float, avg_rate: float) -> float:
        if kwh <= 1e-9 or avg_rate <= 0.0:
            return 0.0
        if not tariff.tiered_energy_blocks:
            return kwh * avg_rate
        rem = kwh
        prev_cap = 0.0
        cost = 0.0
        for blk in tariff.tiered_energy_blocks:
            cap = max(0.0, blk.up_to_kwh - prev_cap)
            take = min(rem, cap)
            cost += take * avg_rate * blk.multiplier
            rem -= take
            prev_cap = blk.up_to_kwh
            if rem <= 1e-9:
                break
        if rem > 1e-9:
            cost += rem * avg_rate * tariff.tiered_energy_blocks[-1].multiplier
        return cost

    for m in range(1, 13):
        m_mask = ts.months == m
        imp_kwh = float(np.sum(p_imp[m_mask]) * dt)
        exp_kwh = float(np.sum(p_exp[m_mask]) * dt)

        # Tiered or standard TOU energy cost + optional Net Metering rollover
        base_energy_cost = float(np.sum(p_imp[m_mask] * expanded.tou_buy_rate[m_mask]) * dt)
        weighted_rate = (base_energy_cost / imp_kwh) if imp_kwh > 1e-9 else 0.0
        nem_used = 0.0

        if tariff.net_metering_mode != "none":
            nem_bank_kwh += exp_kwh
            nem_used = min(imp_kwh, nem_bank_kwh)
            nem_bank_kwh = max(0.0, nem_bank_kwh - nem_used)
            net_imp_kwh = max(0.0, imp_kwh - nem_used)
            # NEM offset removes net_imp portion; apply tiered blocks to net_imp plus partial non-offset ratio
            energy_cost = _apply_tiered(net_imp_kwh, weighted_rate) + nem_used * weighted_rate * (1.0 - tariff.nem_credit_ratio)
            if tariff.net_metering_mode == "monthly_rollover":
                export_rev = nem_bank_kwh * tariff.export_feedin_rate_per_kwh
                nem_bank_kwh = 0.0
            else:
                # annual_rollover: settle leftover surplus credits at month 12 true-up rate
                if m == 12 and nem_bank_kwh > 1e-9:
                    export_rev = nem_bank_kwh * tariff.nem_annual_trueup_rate_per_kwh
                    nem_bank_kwh = 0.0
                else:
                    export_rev = 0.0
        else:
            if tariff.tiered_energy_blocks and imp_kwh > 0.0:
                energy_cost = _apply_tiered(imp_kwh, weighted_rate)
            else:
                energy_cost = base_energy_cost
            export_rev = float(np.sum(p_exp[m_mask] * expanded.export_rate[m_mask]) * dt)

        peak_kw = float(np.max(p_imp[m_mask])) if np.any(m_mask) else 0.0
        peak_kva = float(np.max(s_imp[m_mask])) if np.any(m_mask) else 0.0

        # Window 0: base demand
        w0_mask = m_mask & expanded.demand_window_masks[0]
        actual_w0_kw = float(np.max(p_imp[w0_mask])) if np.any(w0_mask) else 0.0
        actual_w0_kva = float(np.max(s_imp[w0_mask])) if np.any(w0_mask) else 0.0
        actual_w0 = actual_w0_kva if use_kva else actual_w0_kw

        # Lookback ratchet
        lookback_k = tariff.ratchet_lookback_months
        if lookback_k > 0 and hist_actual_base_peaks:
            recent = hist_actual_base_peaks[-lookback_k:]
            ratchet_floor = tariff.ratchet_ratio * max(recent)
        else:
            ratchet_floor = 0.0

        billed_base = max(actual_w0, tariff.contract_min_demand_kva, ratchet_floor)
        hist_actual_base_peaks.append(actual_w0)

        base_demand_cost = actual_w0 * base_rate
        ratchet_adder_cost = max(0.0, billed_base - actual_w0) * base_rate

        # Overlapping TOU windows (w >= 1)
        tou_demand_cost = 0.0
        pf_kva_impact_cost = (max(0.0, actual_w0_kva - actual_w0_kw) * base_rate) if use_kva else 0.0

        for w_idx in range(1, len(expanded.demand_windows)):
            w_def = expanded.demand_windows[w_idx]
            wm = m_mask & expanded.demand_window_masks[w_idx]
            if not np.any(wm):
                continue
            w_kw = float(np.max(p_imp[wm]))
            w_kva = float(np.max(s_imp[wm]))
            w_val = w_kva if use_kva else w_kw
            tou_demand_cost += w_val * w_def.rate_per_unit_month
            if use_kva:
                pf_kva_impact_cost += max(0.0, w_kva - w_kw) * w_def.rate_per_unit_month

        total_net = energy_cost + base_demand_cost + tou_demand_cost + ratchet_adder_cost - export_rev

        monthly_details.append(
            MonthlyBillDetail(
                month=m,
                grid_import_kwh=imp_kwh,
                grid_export_kwh=exp_kwh,
                peak_kw=peak_kw,
                peak_kva=peak_kva,
                billed_demand_units=billed_base,
                energy_buy_cost=energy_cost,
                base_demand_cost=base_demand_cost,
                tou_demand_cost=tou_demand_cost,
                ratchet_adder_cost=ratchet_adder_cost,
                pf_kva_impact_cost=pf_kva_impact_cost,
                export_revenue=export_rev,
                total_net_bill=total_net,
                nem_credit_kwh_used=round(nem_used, 2),
                nem_bank_end_kwh=round(nem_bank_kwh, 2),
            )
        )

    summary = {
        "energy_buy_cost": sum(d.energy_buy_cost for d in monthly_details),
        "base_demand_cost": sum(d.base_demand_cost for d in monthly_details),
        "tou_demand_cost": sum(d.tou_demand_cost for d in monthly_details),
        "ratchet_adder_cost": sum(d.ratchet_adder_cost for d in monthly_details),
        "pf_kva_impact_cost": sum(d.pf_kva_impact_cost for d in monthly_details),
        "export_revenue": sum(d.export_revenue for d in monthly_details),
        "total_demand_cost": sum(d.base_demand_cost + d.tou_demand_cost + d.ratchet_adder_cost for d in monthly_details),
        "total_net_bill": sum(d.total_net_bill for d in monthly_details),
        "nem_credit_kwh_total": sum(d.nem_credit_kwh_used for d in monthly_details),
    }
    return monthly_details, summary
