"""Output and intermediate data models for MG-OptSim."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
from pydantic import BaseModel


@dataclass
class AlignedTimeSeries:
    """Aligned annual time-series arrays (N_T = 35,040 at 15min or 8,760 at 1h)."""

    timestep_h: float
    timestamps_h: np.ndarray
    months: np.ndarray
    days: np.ndarray
    hours_of_day: np.ndarray
    is_weekend: np.ndarray
    pv_pu: np.ndarray
    load_t1: np.ndarray
    load_t2: np.ndarray
    load_t3c: np.ndarray
    q_load_kvar: np.ndarray
    temp_amb_c: np.ndarray
    grid_available: np.ndarray  # xi_t in {0, 1}
    outage_alert: np.ndarray    # psi_t in {0, 1}
    pue_series: np.ndarray
    outage_events: List[Dict[str, Any]] = field(default_factory=list)
    wind_pu: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    wind_50m_ms: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    load_ev: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    dr_event_mask: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    load_thermal_kwth: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))

    @property
    def n_steps(self) -> int:
        return int(self.timestamps_h.shape[0])

    @property
    def load_total(self) -> np.ndarray:
        return self.load_t1 + self.load_t2 + self.load_t3c


class InstalledCapacities(BaseModel):
    pv_dc_kwp: float
    pv_ac_kwac: float
    bess_energy_kwh: float
    bess_pcs_kw: float
    diesel_units_kw: List[float]
    diesel_total_kw: float
    wind_kw: float = 0.0
    wind_units: int = 0
    bess_modules: Optional[int] = None
    bess_module_breakdown: Optional[List[Dict[str, Any]]] = None
    chp_kw: float = 0.0
    tes_kwhth: float = 0.0
    electrolyzer_kw: float = 0.0
    h2_tank_kg: float = 0.0
    fuel_cell_kw: float = 0.0


class MilpSizingResult(BaseModel):
    status: str
    success: bool
    solve_time_s: float
    solver_backend: str
    mip_gap: float
    objective_tac: float
    capacities: InstalledCapacities
    annual_energy_cost: float
    annual_demand_cost: float
    annual_export_rev: float
    annual_fuel_cost: float
    annual_dg_om_start_cost: float
    annual_bess_wear_cost: float
    annual_shed_cost: float
    annual_pv_used_kwh: float
    annual_grid_imp_kwh: float
    annual_diesel_kwh: float
    max_power_balance_residual: float
    agg_mode: str
    annual_wind_used_kwh: float = 0.0
    annual_chp_elec_kwh: float = 0.0
    annual_gas_cost: float = 0.0
    annual_elz_kwh: float = 0.0
    annual_fc_kwh: float = 0.0
    annual_h2_sold_kg: float = 0.0


class MonthlyBillDetail(BaseModel):
    month: int
    grid_import_kwh: float
    grid_export_kwh: float
    peak_kw: float
    peak_kva: float
    billed_demand_units: float
    energy_buy_cost: float
    base_demand_cost: float
    tou_demand_cost: float
    ratchet_adder_cost: float
    pf_kva_impact_cost: float
    export_revenue: float
    total_net_bill: float
    nem_credit_kwh_used: float = 0.0
    nem_bank_end_kwh: float = 0.0


class TransientSwitchAudit(BaseModel):
    trip_events: int
    pass_count: int
    fail_count: int
    pass_rate_pct: float
    min_overload_margin_kw: float
    min_bridge_energy_margin_kwh: float
    events_detail: List[Dict[str, Any]] = []


class AgingYearRecord(BaseModel):
    year: int
    soh_start: float
    soh_end: float
    eq_full_cycles: float
    cycle_fade_pct: float
    calendar_fade_pct: float
    augmented_this_year: bool
    available_kwh: float


@dataclass
class EmsSimulationResult:
    """Full causal EMS year-1 simulation arrays + aggregated KPIs."""

    capacities: InstalledCapacities
    p_imp: np.ndarray
    p_exp: np.ndarray
    q_imp: np.ndarray
    q_pcs: np.ndarray
    p_pv_used: np.ndarray
    p_pv_curt: np.ndarray
    p_ch: np.ndarray
    p_dis: np.ndarray
    e_soc: np.ndarray
    p_dg_total: np.ndarray
    p_dg_units: np.ndarray  # shape (n_units, N_T)
    p_flex: np.ndarray
    p_shed_t1: np.ndarray
    p_shed_t2: np.ndarray
    p_shed_t3: np.ndarray
    fuel_l: np.ndarray
    fsm_state: np.ndarray  # int codes 1..5

    monthly_bills: List[MonthlyBillDetail]
    bill_summary: Dict[str, float]
    transient_audit: TransientSwitchAudit
    aging_trajectory: List[AgingYearRecord]

    # Energy KPIs
    load_total_kwh: float
    load_served_kwh: float
    pv_raw_kwh: float
    pv_used_kwh: float
    pv_curt_kwh: float
    pv_curtail_pct: float
    bess_chg_kwh: float
    bess_dis_kwh: float
    bess_eq_cycles: float
    diesel_gen_kwh: float
    diesel_fuel_l: float
    diesel_hours: float
    diesel_starts: int
    grid_imp_kwh: float
    grid_exp_kwh: float
    flex_load_kwh: float
    shed_t1_kwh: float
    shed_t2_kwh: float
    shed_t3_kwh: float
    cfe_ratio: float
    annual_fuel_cost: float
    annual_dg_var_om_cost: float
    annual_shed_cost: float

    # Physics invariants
    max_power_balance_residual: float
    max_simul_ch_dis: float
    max_simul_imp_exp: float
    max_soc_violation: float
    max_gfm_violation: float
    max_dg_min_load_violation: float
    p_wind_used: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    p_wind_curt: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    p_dr_curt: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    wind_raw_kwh: float = 0.0
    wind_used_kwh: float = 0.0
    wind_curt_kwh: float = 0.0
    ev_load_kwh: float = 0.0
    dr_curt_kwh: float = 0.0
    annual_dr_revenue: float = 0.0
    p_chp: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    q_chp_th: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    q_boiler_th: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    tes_soc_pct: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    p_elz: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    p_fc: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    h2_soc_pct: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    chp_elec_kwh: float = 0.0
    chp_heat_kwhth: float = 0.0
    boiler_heat_kwhth: float = 0.0
    thermal_load_kwhth: float = 0.0
    annual_gas_cost: float = 0.0
    electrolyzer_kwh: float = 0.0
    h2_produced_kg: float = 0.0
    h2_fc_used_kg: float = 0.0
    h2_sold_kg: float = 0.0
    fuel_cell_kwh: float = 0.0
    annual_h2_revenue: float = 0.0


class ForesightGapAudit(BaseModel):
    milp_demand_savings: float
    ems_demand_savings: float
    demand_shave_realization_pct: float
    milp_net_op_savings: float
    ems_net_op_savings: float
    foresight_gap_pct: float


class YearlyCashFlowRow(BaseModel):
    year: int
    base_opex: float
    mg_grid_and_fuel: float
    mg_om: float
    ebitda: float
    depreciation: float
    interest_expense: float
    principal_repayment: float
    ending_debt_balance: float
    corporate_tax: float
    capex_outflow: float
    salvage_inflow: float
    fcff: float
    fcfe: float
    dscr: Optional[float]


class FinancialReport(BaseModel):
    capex_breakdown: Dict[str, float]
    total_capex: float
    base_y1_bill_total: float
    mg_y1_bill_total: float
    y1_bill_savings: float
    y1_fuel_savings: float
    y1_ebitda: float
    npc: float
    lcoe_per_kwh: float
    lcos_per_kwh: Optional[float]
    project_irr_pretax_pct: Optional[float]
    project_irr_posttax_pct: Optional[float]
    equity_irr_pct: Optional[float]
    npv_wacc: float
    static_payback_yr: Optional[float]
    dynamic_payback_yr: Optional[float]
    min_dscr: Optional[float]
    avg_dscr: Optional[float]
    ending_debt_balance: float
    diesel_saved_l_yr: float
    co2_reduction_tons_yr: float
    foresight_gap: Optional[ForesightGapAudit]
    yearly_cashflows: List[YearlyCashFlowRow]
    y1_dr_revenue: float = 0.0
    y1_carbon_rec_revenue: float = 0.0
    itc_credit_amount: float = 0.0
    solved_ppa_rate_per_kwh: Optional[float] = None
    emc_host_annual_savings: float = 0.0
    business_model: str = "self_owned"
    y1_gas_cost: float = 0.0
    base_y1_boiler_gas_cost: float = 0.0
    y1_h2_revenue: float = 0.0


class SimulationSummary(BaseModel):
    project_name: str
    scenario_template: str
    timestep_h: float
    capacities: InstalledCapacities
    milp_result: Optional[MilpSizingResult]
    ems_kpis: Dict[str, float]
    bill_summary_base: Dict[str, float]
    bill_summary_mg: Dict[str, float]
    transient_audit: TransientSwitchAudit
    aging_trajectory: List[AgingYearRecord]
    financial_report: FinancialReport
    invariants: Dict[str, float]
