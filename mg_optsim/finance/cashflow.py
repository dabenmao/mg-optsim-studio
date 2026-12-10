"""Layer 3 Bankable 20-year cash flow, debt schedule, tax shields, IRR/NPV/DSCR/LCOE/Foresight Gap."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
from scipy.optimize import brentq

from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import (
    EmsSimulationResult,
    FinancialReport,
    ForesightGapAudit,
    MilpSizingResult,
    YearlyCashFlowRow,
)

MACRS_5Y = [0.20, 0.32, 0.192, 0.1152, 0.1152, 0.0576]


def compute_irr(cashflows: List[float]) -> Optional[float]:
    """Robustly solve IRR (%) for arbitrary cashflow sequence via bracketed Brent search."""
    cf = np.asarray(cashflows, dtype=np.float64)
    if cf.size < 2 or not (np.any(cf < -1e-9) and np.any(cf > 1e-9)):
        return None

    def npv_fn(r: float) -> float:
        t = np.arange(cf.size, dtype=np.float64)
        return float(np.sum(cf / ((1.0 + r) ** t)))

    # Search brackets in [-0.90, 20.0]
    grid = [-0.85, -0.5, -0.2, -0.05, 0.0, 0.05, 0.10, 0.20, 0.40, 0.80, 1.5, 3.0, 6.0, 12.0, 20.0]
    vals = [npv_fn(g) for g in grid]
    for i in range(len(grid) - 1):
        if vals[i] * vals[i + 1] <= 0.0:
            try:
                root = brentq(npv_fn, grid[i], grid[i + 1], xtol=1e-7, maxiter=200)
                return round(float(root) * 100.0, 3)
            except Exception:
                continue
    return None


def compute_payback(cashflows: List[float], discount_rate: Optional[float] = None) -> Optional[float]:
    """Compute static or discounted payback period in years (linear interpolation)."""
    cum = float(cashflows[0])
    if cum >= 0.0:
        return 0.0
    for y in range(1, len(cashflows)):
        cf_y = cashflows[y] / ((1.0 + discount_rate) ** y) if discount_rate else cashflows[y]
        prev = cum
        cum += cf_y
        if cum >= 0.0 and cf_y > 1e-9:
            frac = -prev / cf_y
            return round((y - 1) + frac, 2)
    return None


class BankableFinancialEvaluator:
    """Evaluates 20-year incremental project finance cash flows & bankability KPIs."""

    def evaluate(
        self,
        config: ProjectConfig,
        ems_result: EmsSimulationResult,
        base_result: EmsSimulationResult,
        milp_result: Optional[MilpSizingResult] = None,
    ) -> FinancialReport:
        fin = config.finance
        pv_cfg = config.assets_candidate.pv
        bess_cfg = config.assets_candidate.bess
        dg_cfg = config.assets_candidate.diesel_pool
        wind_cfg = config.assets_candidate.wind
        caps = ems_result.capacities
        base_caps = base_result.capacities
        n_years = config.project_meta.project_years

        # 1. Incremental EPC CAPEX breakdown (if Base Case already owns base_dg, only incremental DG counts!)
        dg_delta_kw = max(0.0, caps.diesel_total_kw - base_caps.diesel_total_kw)
        th_cfg = config.assets_candidate.thermal
        h2_cfg = config.assets_candidate.hydrogen
        c_pv = caps.pv_dc_kwp * pv_cfg.capex_dc_per_kwp + caps.pv_ac_kwac * pv_cfg.capex_ac_per_kwac
        c_wind = caps.wind_kw * wind_cfg.capex_per_kw
        c_bess_e = caps.bess_energy_kwh * bess_cfg.capex_energy_per_kwh
        c_pcs = caps.bess_pcs_kw * bess_cfg.capex_pcs_per_kw
        c_dg = dg_delta_kw * dg_cfg.capex_per_kw
        c_chp = caps.chp_kw * th_cfg.chp_capex_per_kw
        c_tes = caps.tes_kwhth * th_cfg.tes_capex_per_kwhth
        c_h2 = (
            caps.electrolyzer_kw * h2_cfg.electrolyzer_capex_per_kw
            + caps.h2_tank_kg * h2_cfg.h2_tank_capex_per_kg
            + caps.fuel_cell_kw * h2_cfg.fuel_cell_capex_per_kw
        )
        has_assets = (c_pv + c_wind + c_bess_e + c_pcs + c_dg + c_chp + c_tes + c_h2) > 1e-6
        c_sts = fin.sts_mgcc_fixed_capex if has_assets else 0.0
        c_flex = fin.flex_retrofit_capex if (config.scenario_flags.enable_flex_load and has_assets) else 0.0
        sub_capex = c_pv + c_wind + c_bess_e + c_pcs + c_dg + c_chp + c_tes + c_h2 + c_sts + c_flex
        c_overhead = sub_capex * fin.epc_other_overhead_pct
        total_capex = sub_capex + c_overhead

        capex_breakdown = {
            "pv": round(c_pv, 2),
            "wind": round(c_wind, 2),
            "bess_energy": round(c_bess_e, 2),
            "bess_pcs": round(c_pcs, 2),
            "diesel_incremental": round(c_dg, 2),
            "chp_tes": round(c_chp + c_tes, 2),
            "hydrogen_hub": round(c_h2, 2),
            "sts_mgcc_fixed": round(c_sts, 2),
            "flex_retrofit": round(c_flex, 2),
            "epc_overhead": round(c_overhead, 2),
        }

        # 2. Annual O&M fixed + variable baseline
        om_pv_yr = c_pv * pv_cfg.om_pct_capex
        om_wind_yr = c_wind * wind_cfg.om_pct_capex
        om_bess_yr = (c_bess_e + c_pcs) * bess_cfg.om_pct_capex
        om_dg_fix_yr = dg_delta_kw * dg_cfg.om_fix_per_kw_yr
        om_chp_yr = caps.chp_kw * th_cfg.chp_om_fix_per_kw_yr + ems_result.chp_elec_kwh * th_cfg.chp_om_per_kwh + c_tes * 0.01
        om_h2_yr = (caps.electrolyzer_kw * h2_cfg.electrolyzer_capex_per_kw + caps.fuel_cell_kw * h2_cfg.fuel_cell_capex_per_kw) * h2_cfg.om_pct_capex + caps.h2_tank_kg * h2_cfg.h2_tank_capex_per_kg * 0.01
        mg_y1_om = om_pv_yr + om_wind_yr + om_bess_yr + om_dg_fix_yr + om_chp_yr + om_h2_yr + ems_result.annual_dg_var_om_cost

        base_y1_bill = base_result.bill_summary["total_net_bill"]
        mg_y1_bill = ems_result.bill_summary["total_net_bill"]
        base_y1_opex = (
            base_y1_bill
            + base_result.annual_fuel_cost
            + base_result.annual_gas_cost
            + base_result.annual_dg_var_om_cost
            + base_result.annual_shed_cost
        )

        # 3. Debt schedule
        debt_principal0 = total_capex * fin.debt_ratio
        equity0 = total_capex - debt_principal0
        tenor = min(fin.debt_tenor_years, n_years)
        r_d = fin.debt_interest_rate
        if debt_principal0 > 1e-6 and tenor > 0:
            if fin.repayment_method == "annuity":
                if r_d > 1e-9:
                    pmt = debt_principal0 * (r_d * (1.0 + r_d) ** tenor) / ((1.0 + r_d) ** tenor - 1.0)
                else:
                    pmt = debt_principal0 / tenor
            else:
                pmt = 0.0
        else:
            pmt = 0.0

        # 4. Build 20-year cash flows
        yearly_rows: List[YearlyCashFlowRow] = []
        debt_bal = debt_principal0
        fcff_pretax = [-total_capex]
        fcff_posttax = [-total_capex]
        fcfe_posttax = [-equity0]

        g_elec = config.tariff.grid_escalation_pct
        g_fuel = dg_cfg.fuel_escalation_pct
        pv_deg = pv_cfg.annual_degradation_pct

        aug_years = {rec.year for rec in ems_result.aging_trajectory if rec.augmented_this_year}
        aug_cost = caps.bess_energy_kwh * bess_cfg.augmentation_cost_per_kwh

        # Carbon abatement, REC & ITC policy credits
        diesel_saved_l = max(0.0, base_result.diesel_fuel_l - ems_result.diesel_fuel_l)
        grid_saved_kwh = base_result.grid_imp_kwh - ems_result.grid_imp_kwh
        co2_tons = (
            grid_saved_kwh * config.tariff.grid_emission_factor_kg_per_kwh
            + diesel_saved_l * dg_cfg.fuel_emission_kg_per_l
        ) / 1000.0
        clean_gen_kwh = ems_result.pv_used_kwh + ems_result.wind_used_kwh
        y1_carbon_rec = (
            max(0.0, co2_tons) * fin.carbon_price_per_ton
            + (clean_gen_kwh / 1000.0) * fin.rec_price_per_mwh
        )
        itc_amount = total_capex * fin.itc_credit_pct
        emc_retain = (1.0 - fin.emc_host_share_pct) if fin.business_model == "emc_shared" else 1.0
        emc_host_y1 = (
            max(0.0, (base_y1_bill - mg_y1_bill) + (base_result.annual_fuel_cost - ems_result.annual_fuel_cost))
            * fin.emc_host_share_pct
            if fin.business_model == "emc_shared"
            else 0.0
        )

        npv_mg_cost_stream = total_capex
        npv_energy_served_stream = 0.0
        npv_bess_cost_stream = c_bess_e + c_pcs
        npv_bess_dis_stream = 0.0

        dep_sched: List[float] = []
        tax_sched: List[float] = []
        aug_sched: List[float] = []
        salv_sched: List[float] = []

        for y in range(1, n_years + 1):
            elec_mult = (1.0 + g_elec) ** (y - 1)
            fuel_mult = (1.0 + g_fuel) ** (y - 1)
            pv_factor = (1.0 - pv_deg) ** (y - 1)

            # Scale PV savings by PV degradation factor across years (conservative linear decay)
            y_base_bill = base_y1_bill * elec_mult
            y_base_fuel = (base_result.annual_fuel_cost + base_result.annual_gas_cost) * fuel_mult
            y_base_shed = base_result.annual_shed_cost * elec_mult
            y_base_tot = y_base_bill + y_base_fuel + base_result.annual_dg_var_om_cost + y_base_shed

            bill_save_y1 = base_y1_bill - mg_y1_bill
            y_mg_bill = y_base_bill - bill_save_y1 * elec_mult * (0.35 + 0.65 * pv_factor)
            y_mg_fuel = (ems_result.annual_fuel_cost + ems_result.annual_gas_cost) * fuel_mult
            y_mg_shed = ems_result.annual_shed_cost * elec_mult
            y_dr_rev = ems_result.annual_dr_revenue * elec_mult
            y_h2_rev = ems_result.annual_h2_revenue * elec_mult
            y_crec_rev = y1_carbon_rec * elec_mult
            y_mg_grid_fuel = y_mg_bill + y_mg_fuel + y_mg_shed

            raw_ebitda = y_base_tot - (y_mg_grid_fuel + mg_y1_om) + y_dr_rev + y_h2_rev + y_crec_rev
            if fin.business_model == "emc_shared":
                host_cut = max(0.0, (y_base_bill - y_mg_bill) + (y_base_fuel - y_mg_fuel)) * fin.emc_host_share_pct
                ebitda = raw_ebitda - host_cut
            else:
                ebitda = raw_ebitda

            # Depreciation
            if total_capex <= 1e-6:
                dep = 0.0
            elif fin.depreciation_method == "macrs_5y":
                dep = total_capex * (MACRS_5Y[y - 1] if y <= len(MACRS_5Y) else 0.0)
            else:
                dep = total_capex * (1.0 - fin.salvage_value_pct) / n_years

            # Debt service
            if y <= tenor and debt_bal > 1e-9:
                interest = debt_bal * r_d
                if fin.repayment_method == "annuity":
                    principal = min(debt_bal, pmt - interest)
                else:
                    principal = min(debt_bal, debt_principal0 / tenor)
                debt_bal = max(0.0, debt_bal - principal)
                if y == tenor and debt_bal < 1e-2:
                    principal += debt_bal
                    debt_bal = 0.0
            else:
                interest = 0.0
                principal = 0.0

            # Effective tax rate (supports china_3_3 holiday)
            if fin.tax_holiday_mode == "china_3_3":
                if y <= 3:
                    eff_tax_rate = 0.0
                elif y <= 6:
                    eff_tax_rate = 0.5 * fin.tax_rate
                else:
                    eff_tax_rate = fin.tax_rate
            else:
                eff_tax_rate = fin.tax_rate

            tax_unlev = eff_tax_rate * max(0.0, ebitda - dep)
            tax_lev = eff_tax_rate * max(0.0, ebitda - dep - interest)

            itc_y = itc_amount if y == 1 else 0.0
            aug_outflow = aug_cost if y in aug_years else 0.0
            salvage_in = (total_capex * fin.salvage_value_pct) if y == n_years else 0.0

            row_fcff = ebitda - tax_unlev + itc_y - aug_outflow + salvage_in
            row_fcfe = ebitda - tax_lev - interest - principal + itc_y - aug_outflow + salvage_in
            dscr = ((ebitda - tax_lev + itc_y) / (interest + principal)) if (interest + principal) > 1e-6 else None

            dep_sched.append(dep)
            tax_sched.append(eff_tax_rate)
            aug_sched.append(aug_outflow)
            salv_sched.append(salvage_in)

            yearly_rows.append(
                YearlyCashFlowRow(
                    year=y,
                    base_opex=round(y_base_tot, 2),
                    mg_grid_and_fuel=round(y_mg_grid_fuel, 2),
                    mg_om=round(mg_y1_om, 2),
                    ebitda=round(ebitda, 2),
                    depreciation=round(dep, 2),
                    interest_expense=round(interest, 2),
                    principal_repayment=round(principal, 2),
                    ending_debt_balance=round(debt_bal, 6),
                    corporate_tax=round(tax_lev, 2),
                    capex_outflow=round(aug_outflow, 2),
                    salvage_inflow=round(salvage_in, 2),
                    fcff=round(row_fcff, 2),
                    fcfe=round(row_fcfe, 2),
                    dscr=round(dscr, 3) if dscr is not None else None,
                )
            )

            fcff_pretax.append(ebitda + itc_y - aug_outflow + salvage_in)
            fcff_posttax.append(row_fcff)
            fcfe_posttax.append(row_fcfe)

            disc = (1.0 + fin.wacc_real) ** y
            npv_mg_cost_stream += (y_mg_grid_fuel + mg_y1_om + aug_outflow - salvage_in - y_dr_rev - y_h2_rev - y_crec_rev - itc_y) / disc
            npv_energy_served_stream += ems_result.load_served_kwh / disc
            npv_bess_cost_stream += (om_bess_yr + aug_outflow) / disc
            npv_bess_dis_stream += ems_result.bess_dis_kwh / disc

        wacc = fin.wacc_real
        npv_wacc = sum(fcff_posttax[y] / ((1.0 + wacc) ** y) for y in range(len(fcff_posttax)))
        lcoe = (npv_mg_cost_stream / npv_energy_served_stream) if npv_energy_served_stream > 1e-6 else 0.0
        lcos = (npv_bess_cost_stream / npv_bess_dis_stream) if npv_bess_dis_stream > 1e-6 else None

        dscrs = [r.dscr for r in yearly_rows if r.dscr is not None]
        min_dscr = min(dscrs) if dscrs else None
        avg_dscr = (sum(dscrs) / len(dscrs)) if dscrs else None

        # Back-solve Target-IRR Year-1 PPA rate ($/kWh) on clean energy generation
        solved_ppa: Optional[float] = None
        if total_capex > 1e-6 and clean_gen_kwh > 1000.0:
            r_tgt = fin.ppa_target_irr_pct / 100.0

            def _ppa_npv(ppa_rate: float) -> float:
                npv_p = -total_capex
                for idx_y in range(n_years):
                    y_num = idx_y + 1
                    elec_m = (1.0 + g_elec) ** idx_y
                    pv_f = (1.0 - pv_deg) ** idx_y
                    rev_p = clean_gen_kwh * pv_f * ppa_rate * elec_m + (y1_carbon_rec + ems_result.annual_dr_revenue) * elec_m
                    eb_p = rev_p - mg_y1_om - ems_result.annual_fuel_cost * ((1.0 + g_fuel) ** idx_y)
                    tax_p = tax_sched[idx_y] * max(0.0, eb_p - dep_sched[idx_y])
                    itc_p = itc_amount if y_num == 1 else 0.0
                    cf_p = eb_p - tax_p + itc_p - aug_sched[idx_y] + salv_sched[idx_y]
                    npv_p += cf_p / ((1.0 + r_tgt) ** y_num)
                return npv_p

            try:
                f_lo, f_hi = _ppa_npv(0.005), _ppa_npv(2.5)
                if f_lo * f_hi <= 0.0:
                    solved_ppa = round(float(brentq(_ppa_npv, 0.005, 2.5, xtol=1e-5, maxiter=100)), 4)
            except Exception:
                solved_ppa = None

        # Foresight Gap Audit (Layer 1 vs Layer 2)
        foresight_gap = None
        if milp_result is not None and milp_result.success:
            base_dem = base_result.bill_summary["total_demand_cost"]
            milp_dem_sav = base_dem - milp_result.annual_demand_cost
            ems_dem_sav = base_dem - ems_result.bill_summary["total_demand_cost"]
            real_pct = (100.0 * ems_dem_sav / milp_dem_sav) if abs(milp_dem_sav) > 1e-3 else 100.0

            milp_net_op = base_y1_opex - (
                milp_result.annual_energy_cost
                + milp_result.annual_demand_cost
                - milp_result.annual_export_rev
                + milp_result.annual_fuel_cost
                + milp_result.annual_dg_om_start_cost
                + milp_result.annual_shed_cost
            )
            ems_net_op = base_y1_opex - (
                mg_y1_bill + ems_result.annual_fuel_cost + ems_result.annual_dg_var_om_cost + ems_result.annual_shed_cost
            )
            gap_pct = (100.0 * (1.0 - ems_net_op / milp_net_op)) if abs(milp_net_op) > 1e-3 else 0.0
            foresight_gap = ForesightGapAudit(
                milp_demand_savings=round(milp_dem_sav, 2),
                ems_demand_savings=round(ems_dem_sav, 2),
                demand_shave_realization_pct=round(real_pct, 2),
                milp_net_op_savings=round(milp_net_op, 2),
                ems_net_op_savings=round(ems_net_op, 2),
                foresight_gap_pct=round(gap_pct, 2),
            )

        y1_ebitda = yearly_rows[0].ebitda if yearly_rows else 0.0
        return FinancialReport(
            capex_breakdown=capex_breakdown,
            total_capex=round(total_capex, 2),
            base_y1_bill_total=round(base_y1_bill, 2),
            mg_y1_bill_total=round(mg_y1_bill, 2),
            y1_bill_savings=round(base_y1_bill - mg_y1_bill, 2),
            y1_fuel_savings=round(base_result.annual_fuel_cost - ems_result.annual_fuel_cost, 2),
            y1_ebitda=round(y1_ebitda, 2),
            npc=round(npv_mg_cost_stream, 2),
            lcoe_per_kwh=round(lcoe, 4),
            lcos_per_kwh=round(lcos, 4) if lcos is not None else None,
            project_irr_pretax_pct=compute_irr(fcff_pretax),
            project_irr_posttax_pct=compute_irr(fcff_posttax),
            equity_irr_pct=compute_irr(fcfe_posttax),
            npv_wacc=round(npv_wacc, 2),
            static_payback_yr=compute_payback(fcff_posttax, discount_rate=None),
            dynamic_payback_yr=compute_payback(fcff_posttax, discount_rate=wacc),
            min_dscr=round(min_dscr, 3) if min_dscr is not None else None,
            avg_dscr=round(avg_dscr, 3) if avg_dscr is not None else None,
            ending_debt_balance=round(debt_bal, 6),
            diesel_saved_l_yr=round(diesel_saved_l, 1),
            co2_reduction_tons_yr=round(co2_tons, 2),
            foresight_gap=foresight_gap,
            yearly_cashflows=yearly_rows,
            y1_dr_revenue=round(ems_result.annual_dr_revenue, 2),
            y1_carbon_rec_revenue=round(y1_carbon_rec, 2),
            itc_credit_amount=round(itc_amount, 2),
            solved_ppa_rate_per_kwh=solved_ppa,
            emc_host_annual_savings=round(emc_host_y1, 2),
            business_model=fin.business_model,
            y1_gas_cost=round(ems_result.annual_gas_cost, 2),
            base_y1_boiler_gas_cost=round(base_result.annual_gas_cost, 2),
            y1_h2_revenue=round(ems_result.annual_h2_revenue, 2),
        )
