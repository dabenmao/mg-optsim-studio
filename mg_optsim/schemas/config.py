"""Pydantic v2 configuration schemas matching Whitepaper Section 7.2."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple, Union

from pydantic import BaseModel, Field, model_validator


class LocationConfig(BaseModel):
    lat: float = -26.2041
    lon: float = 28.0473
    timezone: str = "UTC"


class ProjectMeta(BaseModel):
    project_name: str = "MG_OptSim_Demo"
    scenario_template: Literal["overseas_ci", "island_gfm", "aidc_microgrid"] = "overseas_ci"
    currency: str = "USD"
    timestep_h: float = 0.25
    project_years: int = Field(default=20, ge=1, le=40)
    location: LocationConfig = Field(default_factory=LocationConfig)

    @model_validator(mode="after")
    def _validate_timestep(self) -> "ProjectMeta":
        if self.timestep_h not in (0.25, 1.0):
            raise ValueError(f"timestep_h must be 0.25 or 1.0, got {self.timestep_h}")
        return self


class ScenarioFlags(BaseModel):
    coupling_topology: Literal["ac_coupled", "dc_coupled"] = "ac_coupled"
    enable_kva_demand: bool = True
    enable_pcs_reactive_comp: bool = True
    enable_4tier_soc: bool = True
    enable_gfm_ratio: bool = True
    enable_seamless_check: bool = True
    enable_flex_load: bool = False
    enable_aidc_physics: bool = False
    enable_multi_year_aging: bool = True


class SeasonDef(BaseModel):
    name: str
    months: List[int]


class HourRates(BaseModel):
    peak_hours: List[int] = Field(default_factory=list)
    std_hours: Optional[List[int]] = None
    peak: float = 0.20
    std: float = 0.12
    offpeak: float = 0.07


class DayTypeRates(BaseModel):
    weekday: HourRates
    weekend: HourRates


class DemandWindowDef(BaseModel):
    window_id: str
    rate_per_unit_month: float = Field(ge=0.0)
    active_hours: Union[Literal["all"], List[int]] = "all"


class TieredBlockDef(BaseModel):
    up_to_kwh: float
    multiplier: float = 1.0


class TariffConfig(BaseModel):
    billing_demand_unit: Literal["kW", "kVA"] = "kVA"
    grid_import_limit_kw: float = Field(default=5000.0, ge=0.0)
    grid_export_limit_kw: float = Field(default=0.0, ge=0.0)
    contract_min_demand_kva: float = Field(default=0.0, ge=0.0)
    ratchet_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    ratchet_lookback_months: int = Field(default=11, ge=0, le=12)
    seasons: List[SeasonDef]
    tou_energy_rates: Dict[str, DayTypeRates]
    demand_charges: List[DemandWindowDef] = Field(default_factory=list)
    export_feedin_rate_per_kwh: float = 0.0
    grid_escalation_pct: float = 0.03
    grid_emission_factor_kg_per_kwh: float = 0.65
    tiered_energy_blocks: Optional[List[TieredBlockDef]] = None
    net_metering_mode: Literal["none", "monthly_rollover", "annual_rollover"] = "none"
    nem_credit_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    nem_annual_trueup_rate_per_kwh: float = Field(default=0.04, ge=0.0)


class ScheduledOutageEvent(BaseModel):
    start_hour: int = Field(ge=0, lt=8760)
    duration_hours: float = Field(gt=0.0)
    warned: bool = True
    label: str = "Scheduled_Outage"


class GridReliabilityConfig(BaseModel):
    outage_mode: Literal["none", "scheduled", "stochastic", "stochastic_plus_scheduled"] = (
        "stochastic_plus_scheduled"
    )
    saifi_events_per_year: float = Field(default=0.0, ge=0.0)
    saidi_mean_hours_per_event: float = Field(default=2.0, ge=0.0)
    advance_notice_hours: float = Field(default=1.0, ge=0.0)
    seamless_switch_target_ms: float = Field(default=20.0, gt=0.0)
    seamless_critical_scope: Literal["tier1", "tier1_tier2"] = "tier1_tier2"
    scheduled_outages: List[ScheduledOutageEvent] = Field(default_factory=list)
    random_seed: int = 2026


class VollConfig(BaseModel):
    tier1: float = 50.0
    tier2: float = 4.5
    tier3: float = 0.8


class FlexLoadConfig(BaseModel):
    daily_energy_req_kwh: float = Field(default=0.0, ge=0.0)
    p_min_kw: float = Field(default=0.0, ge=0.0)
    p_max_kw: float = Field(default=0.0, ge=0.0)


class AidcParamsConfig(BaseModel):
    pue_base: float = Field(default=1.18, ge=1.0)
    a1_free_slope: float = Field(default=0.008, ge=0.0)
    a2_chiller_quad: float = Field(default=0.0005, ge=0.0)
    t_free_c: float = 15.0
    t_chiller_c: float = 26.0
    it_base_kw: float = Field(default=32000.0, ge=0.0)
    it_peak_kw: float = Field(default=38000.0, ge=0.0)
    max_grid_ramp_kw_per_h: float = Field(default=10000.0, ge=0.0)
    n_plus_1_required: bool = False
    min_cfe_ratio: float = Field(default=0.0, ge=0.0, le=1.0)


class EvChargingConfig(BaseModel):
    enabled: bool = False
    num_chargers: int = Field(default=10, ge=0)
    charger_power_kw: float = Field(default=120.0, ge=0.0)
    daily_sessions_per_charger: float = Field(default=4.5, ge=0.0)
    avg_session_kwh: float = Field(default=45.0, ge=0.0)
    peak_arrival_hour: int = Field(default=18, ge=0, le=23)
    smart_v1g_enabled: bool = False
    service_fee_per_kwh: float = Field(default=0.10, ge=0.0)


class DemandResponseConfig(BaseModel):
    enabled: bool = False
    events_per_year: int = Field(default=12, ge=0, le=100)
    event_duration_h: float = Field(default=3.0, ge=0.5, le=24.0)
    max_curtail_kw: float = Field(default=500.0, ge=0.0)
    incentive_per_kwh: float = Field(default=0.85, ge=0.0)
    capacity_payment_per_kw_yr: float = Field(default=35.0, ge=0.0)


class LoadsConfig(BaseModel):
    tier1_critical_profile_path: Optional[str] = None
    tier2_important_profile_path: Optional[str] = None
    tier3_curtailable_profile_path: Optional[str] = None
    pv_profile_path: Optional[str] = None
    temp_profile_path: Optional[str] = None
    synthetic_peak_kw: float = Field(default=5000.0, gt=0.0)
    tier_shares: Tuple[float, float, float] = (0.45, 0.35, 0.20)
    default_power_factor: float = Field(default=0.85, gt=0.1, le=1.0)
    voll_per_kwh: VollConfig = Field(default_factory=VollConfig)
    flex_load: FlexLoadConfig = Field(default_factory=FlexLoadConfig)
    aidc_params: AidcParamsConfig = Field(default_factory=AidcParamsConfig)
    ev_charging: EvChargingConfig = Field(default_factory=EvChargingConfig)
    demand_response: DemandResponseConfig = Field(default_factory=DemandResponseConfig)


class PvCandidateConfig(BaseModel):
    allow_sizing: bool = True
    p_dc_min_kwp: float = Field(default=0.0, ge=0.0)
    p_dc_max_kwp: float = Field(default=10000.0, ge=0.0)
    dc_ac_ratio_bounds: Tuple[float, float] = (1.05, 1.45)
    capex_dc_per_kwp: float = 520.0
    capex_ac_per_kwac: float = 95.0
    om_pct_capex: float = 0.015
    annual_degradation_pct: float = 0.004
    is_grid_forming_pv: bool = False
    annual_eq_hours_target: float = Field(default=1550.0, gt=0.0)


class SocLayersConfig(BaseModel):
    min: float = 0.15
    backup: float = 0.30
    alert: float = 0.90
    work_max: float = 0.90


class DiscreteBessModuleConfig(BaseModel):
    id: str
    name: str
    module_kwh: float = Field(gt=0.0)
    module_pcs_kw: float = Field(gt=0.0)


class BessCandidateConfig(BaseModel):
    allow_sizing: bool = True
    e_min_kwh: float = Field(default=0.0, ge=0.0)
    e_max_kwh: float = Field(default=20000.0, ge=0.0)
    p_min_kw: float = Field(default=0.0, ge=0.0)
    p_max_kw: float = Field(default=20000.0, ge=0.0)
    c_rate_bounds: Tuple[float, float] = (0.25, 1.0)
    capex_energy_per_kwh: float = 145.0
    capex_pcs_per_kw: float = 75.0
    om_pct_capex: float = 0.018
    soc_layers: SocLayersConfig = Field(default_factory=SocLayersConfig)
    eta_ch: float = Field(default=0.94, gt=0.0, le=1.0)
    eta_dis: float = Field(default=0.94, gt=0.0, le=1.0)
    self_discharge_per_h: float = Field(default=0.0001, ge=0.0)
    wear_cost_per_kwh: float = Field(default=0.018, ge=0.0)
    pcs_overload_ratio: float = Field(default=1.5, ge=1.0)
    pcs_dyn_derate: float = Field(default=0.85, gt=0.0, le=1.0)
    eol_soh_threshold: float = Field(default=0.80, gt=0.5, lt=1.0)
    augmentation_cost_per_kwh: float = 95.0
    aux_cooling_pct: float = Field(default=0.015, ge=0.0)
    discrete_module_kwh: float = Field(default=0.0, ge=0.0)
    discrete_module_pcs_kw: float = Field(default=0.0, ge=0.0)
    discrete_modules: List[DiscreteBessModuleConfig] = Field(default_factory=list)
    cycle_fade_alpha: float = Field(default=5.8e-5, gt=0.0, le=1e-2)

    @model_validator(mode="after")
    def _validate_soc_layers(self) -> "BessCandidateConfig":
        s = self.soc_layers
        if not (0.0 <= s.min < s.backup <= s.work_max <= 1.0):
            raise ValueError(
                f"SOC layers must satisfy 0 <= min < backup <= work_max <= 1.0, got {s}"
            )
        if not (s.min <= s.alert <= 1.0):
            raise ValueError(f"SOC alert must be in [min, 1.0], got {s.alert}")
        return self


class DieselPoolConfig(BaseModel):
    allow_sizing: bool = True
    units_kw: List[float] = Field(default_factory=lambda: [1500.0, 1500.0, 1000.0])
    fixed_selected_count: Optional[int] = None
    capex_per_kw: float = 320.0
    min_load_ratio: float = Field(default=0.30, ge=0.0, le=1.0)
    fuel_intercept_l_per_h_kw: float = Field(default=0.025, ge=0.0)
    fuel_slope_l_per_kwh: float = Field(default=0.235, gt=0.0)
    fuel_price_per_l: float = Field(default=1.15, ge=0.0)
    fuel_escalation_pct: float = 0.02
    om_var_per_h_kw: float = Field(default=0.015, ge=0.0)
    om_fix_per_kw_yr: float = Field(default=8.0, ge=0.0)
    start_cost_per_event: float = Field(default=25.0, ge=0.0)
    min_up_hours: float = Field(default=1.0, ge=0.0)
    min_down_hours: float = Field(default=0.5, ge=0.0)
    cold_start_bridge_h: float = Field(default=0.0167, ge=0.0)
    fuel_emission_kg_per_l: float = 2.68


class WindCandidateConfig(BaseModel):
    allow_sizing: bool = False
    unit_rated_kw: float = Field(default=2000.0, gt=0.0)
    min_units: int = Field(default=0, ge=0)
    max_units: int = Field(default=0, ge=0)
    fixed_units: Optional[int] = None
    hub_height_m: float = Field(default=90.0, gt=10.0)
    cut_in_ms: float = Field(default=3.0, ge=0.0)
    rated_ms: float = Field(default=11.5, gt=3.0)
    cut_out_ms: float = Field(default=25.0, gt=12.0)
    mean_wind_ms: float = Field(default=6.8, ge=0.0)
    capex_per_kw: float = Field(default=1150.0, ge=0.0)
    om_pct_capex: float = Field(default=0.025, ge=0.0)
    is_grid_forming_wind: bool = False
    wind_profile_path: Optional[str] = None


class StabilityConfig(BaseModel):
    gfl_gfm_alpha: float = Field(default=2.0, ge=0.0)
    gfl_dg_beta: float = Field(default=1.5, ge=0.0)
    res_load_pct: float = Field(default=0.10, ge=0.0)
    res_pv_pct: float = Field(default=0.25, ge=0.0)
    res_energy_bridge_h: float = Field(default=0.25, ge=0.0)


class ThermalChpConfig(BaseModel):
    enabled: bool = False
    thermal_load_peak_kwth: float = Field(default=800.0, ge=0.0)
    chp_allow_sizing: bool = True
    chp_p_min_kw: float = Field(default=0.0, ge=0.0)
    chp_p_max_kw: float = Field(default=1500.0, ge=0.0)
    chp_capex_per_kw: float = Field(default=1150.0, ge=0.0)
    chp_om_per_kwh: float = Field(default=0.015, ge=0.0)
    chp_om_fix_per_kw_yr: float = Field(default=18.0, ge=0.0)
    chp_elec_eff: float = Field(default=0.36, gt=0.1, le=0.7)
    chp_heat_recovery_ratio: float = Field(default=1.25, ge=0.0, le=3.0)
    chp_fuel_price_per_kwh_th: float = Field(default=0.045, ge=0.0)
    chp_emission_kg_per_kwh_th: float = Field(default=0.20, ge=0.0)
    boiler_efficiency: float = Field(default=0.88, gt=0.3, le=1.0)
    boiler_fuel_price_per_kwh_th: float = Field(default=0.045, ge=0.0)
    tes_allow_sizing: bool = True
    tes_e_max_kwhth: float = Field(default=6000.0, ge=0.0)
    tes_capex_per_kwhth: float = Field(default=35.0, ge=0.0)
    tes_eta: float = Field(default=0.92, gt=0.5, le=1.0)
    tes_loss_per_h: float = Field(default=0.002, ge=0.0, le=0.1)


class HydrogenConfig(BaseModel):
    enabled: bool = False
    h2_demand_kg_per_day: float = Field(default=0.0, ge=0.0)
    h2_sale_price_per_kg: float = Field(default=5.5, ge=0.0)
    electrolyzer_allow_sizing: bool = True
    electrolyzer_p_max_kw: float = Field(default=2000.0, ge=0.0)
    electrolyzer_capex_per_kw: float = Field(default=850.0, ge=0.0)
    electrolyzer_kwh_per_kg: float = Field(default=52.0, gt=33.0, le=80.0)
    h2_tank_max_kg: float = Field(default=1000.0, ge=0.0)
    h2_tank_capex_per_kg: float = Field(default=480.0, ge=0.0)
    fuel_cell_allow_sizing: bool = True
    fuel_cell_p_max_kw: float = Field(default=1000.0, ge=0.0)
    fuel_cell_capex_per_kw: float = Field(default=1200.0, ge=0.0)
    fuel_cell_kwh_per_kg: float = Field(default=18.0, gt=5.0, le=33.0)
    fuel_cell_heat_recovery_ratio: float = Field(default=0.55, ge=0.0, le=2.0)
    om_pct_capex: float = Field(default=0.025, ge=0.0)


class AssetsCandidateConfig(BaseModel):
    pv: PvCandidateConfig = Field(default_factory=PvCandidateConfig)
    bess: BessCandidateConfig = Field(default_factory=BessCandidateConfig)
    diesel_pool: DieselPoolConfig = Field(default_factory=DieselPoolConfig)
    wind: WindCandidateConfig = Field(default_factory=WindCandidateConfig)
    stability: StabilityConfig = Field(default_factory=StabilityConfig)
    thermal: ThermalChpConfig = Field(default_factory=ThermalChpConfig)
    hydrogen: HydrogenConfig = Field(default_factory=HydrogenConfig)


class EmsSettingsConfig(BaseModel):
    dg_dispatch_mode: Literal["lf", "cc", "eco_cruise"] = "eco_cruise"
    dg_soc_on: float = Field(default=0.22, gt=0.0, lt=1.0)
    dg_soc_off: float = Field(default=0.55, gt=0.0, lt=1.0)
    forecast_horizon_h: float = Field(default=12.0, ge=0.25)
    forecast_rmse_pct: float = Field(default=0.08, ge=0.0, le=0.5)
    arbitrage_min_spread_ratio: float = Field(default=1.08, ge=1.0)


class FinanceConfig(BaseModel):
    epc_other_overhead_pct: float = Field(default=0.12, ge=0.0)
    sts_mgcc_fixed_capex: float = Field(default=180000.0, ge=0.0)
    flex_retrofit_capex: float = Field(default=0.0, ge=0.0)
    wacc_real: float = Field(default=0.075, gt=0.0, lt=0.5)
    debt_ratio: float = Field(default=0.70, ge=0.0, le=0.95)
    debt_interest_rate: float = Field(default=0.055, ge=0.0, lt=0.5)
    debt_tenor_years: int = Field(default=12, ge=1, le=30)
    repayment_method: Literal["annuity", "equal_principal"] = "annuity"
    tax_rate: float = Field(default=0.27, ge=0.0, le=0.6)
    tax_holiday_mode: Literal["none", "china_3_3"] = "none"
    depreciation_method: Literal["straight_line", "macrs_5y"] = "macrs_5y"
    salvage_value_pct: float = Field(default=0.04, ge=0.0, le=0.5)
    base_case_diesel_units_kw: Optional[List[float]] = None
    business_model: Literal["self_owned", "ppa", "emc_shared"] = "self_owned"
    ppa_target_irr_pct: float = Field(default=12.0, gt=0.0, le=50.0)
    emc_host_share_pct: float = Field(default=0.20, ge=0.0, le=0.80)
    itc_credit_pct: float = Field(default=0.0, ge=0.0, le=0.60)
    carbon_price_per_ton: float = Field(default=0.0, ge=0.0)
    rec_price_per_mwh: float = Field(default=0.0, ge=0.0)


class ProjectConfig(BaseModel):
    schema_version: str = "1.0.0"
    project_meta: ProjectMeta = Field(default_factory=ProjectMeta)
    scenario_flags: ScenarioFlags = Field(default_factory=ScenarioFlags)
    tariff: TariffConfig
    grid_reliability: GridReliabilityConfig = Field(default_factory=GridReliabilityConfig)
    loads: LoadsConfig = Field(default_factory=LoadsConfig)
    assets_candidate: AssetsCandidateConfig = Field(default_factory=AssetsCandidateConfig)
    ems_settings: EmsSettingsConfig = Field(default_factory=EmsSettingsConfig)
    finance: FinanceConfig = Field(default_factory=FinanceConfig)

    @classmethod
    def from_json_file(cls, path: Union[str, Path]) -> "ProjectConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(raw)

    def to_json_file(self, path: Union[str, Path]) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.model_dump_json(indent=2), encoding="utf-8")
