export interface LocationConfig {
  lat: number;
  lon: number;
  timezone: string;
}

export interface ProjectMeta {
  project_name: string;
  scenario_template: "overseas_ci" | "island_gfm" | "aidc_microgrid";
  currency: string;
  timestep_h: number;
  project_years: number;
  location: LocationConfig;
}

export interface ScenarioFlags {
  coupling_topology: "ac_coupled" | "dc_coupled";
  enable_kva_demand: boolean;
  enable_pcs_reactive_comp: boolean;
  enable_4tier_soc: boolean;
  enable_gfm_ratio: boolean;
  enable_seamless_check: boolean;
  enable_flex_load: boolean;
  enable_aidc_physics: boolean;
  enable_multi_year_aging: boolean;
}

export interface HourRates {
  peak_hours: number[];
  std_hours: number[] | null;
  peak: number;
  std: number;
  offpeak: number;
}

export interface DayTypeRates {
  weekday: HourRates;
  weekend: HourRates;
}

export interface SeasonDef {
  name: string;
  months: number[];
}

export interface DemandWindowDef {
  window_id: string;
  rate_per_unit_month: number;
  active_hours: "all" | number[];
}

export interface TieredBlockDef {
  up_to_kwh: number;
  multiplier: number;
}

export interface TariffConfig {
  billing_demand_unit: "kW" | "kVA";
  grid_import_limit_kw: number;
  grid_export_limit_kw: number;
  contract_min_demand_kva: number;
  ratchet_ratio: number;
  ratchet_lookback_months: number;
  seasons: SeasonDef[];
  tou_energy_rates: Record<string, DayTypeRates>;
  demand_charges: DemandWindowDef[];
  export_feedin_rate_per_kwh: number;
  grid_escalation_pct: number;
  grid_emission_factor_kg_per_kwh: number;
  tiered_energy_blocks?: TieredBlockDef[] | null;
  net_metering_mode?: "none" | "monthly_rollover" | "annual_rollover";
  nem_credit_ratio?: number;
  nem_annual_trueup_rate_per_kwh?: number;
}

export interface ScheduledOutageEvent {
  start_hour: number;
  duration_hours: number;
  warned: boolean;
  label: string;
}

export interface GridReliabilityConfig {
  outage_mode: "none" | "scheduled" | "stochastic" | "stochastic_plus_scheduled";
  saifi_events_per_year: number;
  saidi_mean_hours_per_event: number;
  advance_notice_hours: number;
  seamless_switch_target_ms: number;
  seamless_critical_scope: "tier1" | "tier1_tier2";
  scheduled_outages: ScheduledOutageEvent[];
  random_seed: number;
}

export interface ProjectConfig {
  schema_version: string;
  project_meta: ProjectMeta;
  scenario_flags: ScenarioFlags;
  tariff: TariffConfig;
  grid_reliability: GridReliabilityConfig;
  loads: {
    tier1_critical_profile_path: string | null;
    tier2_important_profile_path: string | null;
    tier3_curtailable_profile_path: string | null;
    pv_profile_path: string | null;
    temp_profile_path: string | null;
    synthetic_peak_kw: number;
    tier_shares: [number, number, number];
    default_power_factor: number;
    voll_per_kwh: { tier1: number; tier2: number; tier3: number };
    flex_load: { daily_energy_req_kwh: number; p_min_kw: number; p_max_kw: number };
    aidc_params: {
      pue_base: number;
      a1_free_slope: number;
      a2_chiller_quad: number;
      t_free_c: number;
      t_chiller_c: number;
      it_base_kw: number;
      it_peak_kw: number;
      max_grid_ramp_kw_per_h: number;
      n_plus_1_required: boolean;
      min_cfe_ratio: number;
    };
    ev_charging?: {
      enabled: boolean;
      num_chargers: number;
      charger_power_kw: number;
      daily_sessions_per_charger: number;
      avg_session_kwh: number;
      peak_arrival_hour: number;
      smart_v1g_enabled: boolean;
      service_fee_per_kwh: number;
    };
    demand_response?: {
      enabled: boolean;
      events_per_year: number;
      event_duration_h: number;
      max_curtail_kw: number;
      incentive_per_kwh: number;
      capacity_payment_per_kw_yr: number;
    };
  };
  assets_candidate: {
    pv: {
      allow_sizing: boolean;
      p_dc_min_kwp: number;
      p_dc_max_kwp: number;
      dc_ac_ratio_bounds: [number, number];
      capex_dc_per_kwp: number;
      capex_ac_per_kwac: number;
      om_pct_capex: number;
      annual_degradation_pct: number;
      is_grid_forming_pv: boolean;
      annual_eq_hours_target: number;
    };
    bess: {
      allow_sizing: boolean;
      e_min_kwh: number;
      e_max_kwh: number;
      p_min_kw: number;
      p_max_kw: number;
      c_rate_bounds: [number, number];
      capex_energy_per_kwh: number;
      capex_pcs_per_kw: number;
      om_pct_capex: number;
      soc_layers: { min: number; backup: number; alert: number; work_max: number };
      eta_ch: number;
      eta_dis: number;
      self_discharge_per_h: number;
      wear_cost_per_kwh: number;
      pcs_overload_ratio: number;
      pcs_dyn_derate: number;
      eol_soh_threshold: number;
      augmentation_cost_per_kwh: number;
      aux_cooling_pct: number;
      discrete_module_kwh?: number;
      discrete_module_pcs_kw?: number;
      discrete_modules?: { id: string; name: string; module_kwh: number; module_pcs_kw: number }[];
      cycle_fade_alpha?: number;
    };
    diesel_pool: {
      allow_sizing: boolean;
      units_kw: number[];
      fixed_selected_count: number | null;
      capex_per_kw: number;
      min_load_ratio: number;
      fuel_intercept_l_per_h_kw: number;
      fuel_slope_l_per_kwh: number;
      fuel_price_per_l: number;
      fuel_escalation_pct: number;
      om_var_per_h_kw: number;
      om_fix_per_kw_yr: number;
      start_cost_per_event: number;
      min_up_hours: number;
      min_down_hours: number;
      cold_start_bridge_h: number;
      fuel_emission_kg_per_l: number;
    };
    wind?: {
      allow_sizing: boolean;
      unit_rated_kw: number;
      min_units: number;
      max_units: number;
      fixed_units: number | null;
      hub_height_m: number;
      cut_in_ms: number;
      rated_ms: number;
      cut_out_ms: number;
      mean_wind_ms: number;
      capex_per_kw: number;
      om_pct_capex: number;
      is_grid_forming_wind: boolean;
      wind_profile_path: string | null;
    };
    stability: {
      gfl_gfm_alpha: number;
      gfl_dg_beta: number;
      res_load_pct: number;
      res_pv_pct: number;
      res_energy_bridge_h: number;
    };
    thermal?: {
      enabled: boolean;
      thermal_load_peak_kwth: number;
      chp_allow_sizing: boolean;
      chp_p_min_kw: number;
      chp_p_max_kw: number;
      chp_capex_per_kw: number;
      chp_om_per_kwh: number;
      chp_om_fix_per_kw_yr: number;
      chp_elec_eff: number;
      chp_heat_recovery_ratio: number;
      chp_fuel_price_per_kwh_th: number;
      chp_emission_kg_per_kwh_th: number;
      boiler_efficiency: number;
      boiler_fuel_price_per_kwh_th: number;
      tes_allow_sizing: boolean;
      tes_e_max_kwhth: number;
      tes_capex_per_kwhth: number;
      tes_eta: number;
      tes_loss_per_h: number;
    };
    hydrogen?: {
      enabled: boolean;
      h2_demand_kg_per_day: number;
      h2_sale_price_per_kg: number;
      electrolyzer_allow_sizing: boolean;
      electrolyzer_p_max_kw: number;
      electrolyzer_capex_per_kw: number;
      electrolyzer_kwh_per_kg: number;
      h2_tank_max_kg: number;
      h2_tank_capex_per_kg: number;
      fuel_cell_allow_sizing: boolean;
      fuel_cell_p_max_kw: number;
      fuel_cell_capex_per_kw: number;
      fuel_cell_kwh_per_kg: number;
      fuel_cell_heat_recovery_ratio: number;
      om_pct_capex: number;
    };
  };
  ems_settings: {
    dg_dispatch_mode: "lf" | "cc" | "eco_cruise";
    dg_soc_on: number;
    dg_soc_off: number;
    forecast_horizon_h: number;
    forecast_rmse_pct: number;
    arbitrage_min_spread_ratio: number;
  };
  finance: {
    epc_other_overhead_pct: number;
    sts_mgcc_fixed_capex: number;
    flex_retrofit_capex: number;
    wacc_real: number;
    debt_ratio: number;
    debt_interest_rate: number;
    debt_tenor_years: number;
    repayment_method: "annuity" | "equal_principal";
    tax_rate: number;
    tax_holiday_mode: "none" | "china_3_3";
    depreciation_method: "straight_line" | "macrs_5y";
    salvage_value_pct: number;
    base_case_diesel_units_kw: number[] | null;
    business_model?: "self_owned" | "ppa" | "emc_shared";
    ppa_target_irr_pct?: number;
    emc_host_share_pct?: number;
    itc_credit_pct?: number;
    carbon_price_per_ton?: number;
    rec_price_per_mwh?: number;
  };
}

export interface ScenarioTemplate {
  id: "overseas_ci" | "island_gfm" | "aidc_microgrid";
  name: string;
  subtitle: string;
  highlights: string[];
  config: ProjectConfig;
}

export interface InstalledCapacities {
  pv_dc_kwp: number;
  pv_ac_kwac: number;
  bess_energy_kwh: number;
  bess_pcs_kw: number;
  diesel_units_kw: number[];
  diesel_total_kw: number;
  wind_kw?: number;
  wind_units?: number;
  bess_modules?: number | null;
  bess_module_breakdown?: { id: string; name: string; count: number; module_kwh: number; module_pcs_kw: number }[] | null;
  chp_kw?: number;
  tes_kwhth?: number;
  electrolyzer_kw?: number;
  h2_tank_kg?: number;
  fuel_cell_kw?: number;
}

export interface ArtifactInfo {
  exists: boolean;
  filename: string;
  size_bytes: number;
}

export interface JobListItem {
  job_id: string;
  scheme_label: string;
  scenario_template: string;
  status: "queued" | "running" | "completed" | "failed";
  progress_pct: number;
  stage_message: string;
  created_at: string;
  elapsed_s: number;
  run_mode: "optimize_milp" | "fixed_backtest";
  preloaded: boolean;
  error: string | null;
  artifacts: Record<string, ArtifactInfo>;
  kpis?: {
    capacities: InstalledCapacities;
    total_capex: number;
    lcoe_per_kwh: number;
    project_irr_posttax_pct: number | null;
    equity_irr_pct: number | null;
    npv_wacc: number;
    min_dscr: number | null;
    pass_rate_pct: number;
    foresight_gap: {
      milp_demand_savings: number;
      ems_demand_savings: number;
      demand_shave_realization_pct: number;
      milp_net_op_savings: number;
      ems_net_op_savings: number;
      foresight_gap_pct: number;
    } | null;
    currency: string;
    timestep_h: number;
  };
}

export interface SensitivityMatrix {
  x_param: string;
  x_vals: number[];
  y_param: string;
  y_vals: number[];
  irr_posttax_matrix: (number | null)[][];
  npv_matrix: number[][];
}

export interface JobDetail {
  job_id: string;
  scheme_label: string;
  scenario_template: string;
  status: "queued" | "running" | "completed" | "failed";
  progress_pct: number;
  stage_message: string;
  created_at: string;
  elapsed_s: number;
  run_mode: "optimize_milp" | "fixed_backtest";
  preloaded: boolean;
  error: string | null;
  config: ProjectConfig;
  summary: any;
  sensitivity: SensitivityMatrix | null;
  ost?: OstSurfaceResponse | null;
  multi_year?: MultiYearExpansionResponse | null;
  monte_carlo?: MonteCarloRiskResponse | null;
  artifacts: Record<string, ArtifactInfo>;
}

export interface TimeseriesSlice {
  slice_mode: string;
  points: number;
  original_points: number;
  hour_h: number[];
  month: number[];
  grid_available_xi: number[];
  fsm_state: number[];
  load_total_kw: number[];
  load_t1_kw?: number[];
  load_t2_kw?: number[];
  load_t3c_kw?: number[];
  flex_load_kw?: number[];
  dr_curt_kw?: number[];
  pue?: number[];
  pv_used_kw: number[];
  pv_curt_kw: number[];
  wind_used_kw?: number[];
  wind_curt_kw?: number[];
  bess_ch_kw: number[];
  bess_dis_kw: number[];
  bess_soc_pct: number[];
  diesel_total_kw: number[];
  grid_imp_kw: number[];
  grid_exp_kw: number[];
  q_imp_kvar?: number[];
  q_pcs_kvar: number[];
  shed_total_kw: number[];
  chp_elec_kw?: number[];
  chp_heat_kwth?: number[];
  boiler_heat_kwth?: number[];
  tes_soc_pct?: number[];
  elz_kw?: number[];
  fc_kw?: number[];
  h2_soc_pct?: number[];
  tou_rate?: number[];
}

export interface WeatherMonthlyRow {
  month: number;
  pv_eq_hours: number;
  daily_poa_kwh_m2: number;
  temp_mean_c: number;
  temp_max_c: number;
  temp_min_c: number;
  wind_mean_50m_ms?: number;
}

export interface WeatherFetchResponse {
  source: string;
  cached: boolean;
  fallback_reason: string | null;
  lat: number;
  lon: number;
  tilt_deg: number;
  azimuth_deg: number;
  tracking_mode: "fixed" | "single_axis";
  system_loss_pct: number;
  pv_csv_path: string;
  temp_csv_path: string;
  wind_csv_path?: string;
  annual_eq_hours: number;
  annual_poa_kwh_m2: number;
  avg_daily_poa_kwh_m2: number;
  temp_mean_c: number;
  temp_min_c: number;
  temp_max_c: number;
  wind_mean_50m_ms?: number;
  wind_max_50m_ms?: number;
  monthly: WeatherMonthlyRow[];
  pv_dmap: [number, number, number][];
  temp_dmap: [number, number, number][];
  wind_dmap?: [number, number, number][];
}

export interface ProfilePreviewResponse {
  kpis: {
    annual_load_mwh: number;
    flex_annual_mwh: number;
    peak_load_kw: number;
    mean_load_kw: number;
    min_load_kw: number;
    load_factor_pct: number;
    pv_annual_eq_hours: number;
    temp_mean_c: number;
    temp_min_c: number;
    temp_max_c: number;
    wind_mean_ms?: number;
    pue_mean: number;
    pue_max: number;
    outage_events_count: number;
    outage_total_hours: number;
    has_custom_pv_csv: boolean;
    has_custom_temp_csv: boolean;
    has_custom_load_csv: boolean;
  };
  monthly: {
    month: number;
    load_mwh: number;
    load_peak_kw: number;
    load_mean_kw: number;
    load_min_kw: number;
    pv_eq_hours: number;
    temp_mean_c: number;
    pue_mean: number;
    wind_mean_ms?: number;
  }[];
  diurnal: {
    hours: number[];
    weekday_total: number[];
    weekday_t1: number[];
    weekday_t2: number[];
    weekday_t3: number[];
    weekend_total: number[];
    pv_pu_mean: number[];
  };
  dmap: {
    load_kw: [number, number, number][];
    pv_pu: [number, number, number][];
    temp_c: [number, number, number][];
    wind_ms?: [number, number, number][];
  };
}

export interface MonthlyProductionRow {
  month: number;
  pv_used_mwh: number;
  pv_curt_mwh: number;
  wind_mwh?: number;
  diesel_mwh: number;
  grid_imp_mwh: number;
  grid_exp_mwh: number;
  bess_dis_mwh: number;
  bess_ch_mwh: number;
  load_total_mwh: number;
  shed_mwh: number;
  pv_used_avg_kw: number;
  pv_curt_avg_kw: number;
  wind_avg_kw?: number;
  diesel_avg_kw: number;
  grid_imp_avg_kw: number;
  load_avg_kw: number;
  renewable_frac_pct: number;
}

export type OperationalDmapMetric =
  | "soc"
  | "pv_used"
  | "pv_curt"
  | "wind_used"
  | "diesel"
  | "grid_imp"
  | "load"
  | "shed";

export interface JobDmapResponse {
  metric: OperationalDmapMetric;
  unit: string;
  label: string;
  points: [number, number, number][];
  min_val: number;
  max_val: number;
  mean_val: number;
  nonzero_hours: number;
  monthly_production: MonthlyProductionRow[];
}

export interface LibraryHardwareItem {
  id: string;
  name: string;
  vendor: string;
  tag: string;
  certifications?: string[];
  specs: Record<string, any>;
}

export interface LibraryTariffItem {
  id: string;
  country_code?: string;
  country: string;
  region?: string;
  utility?: string;
  tariff_code?: string;
  name: string;
  customer_class?: "industrial" | "commercial";
  voltage_level?: "HV" | "MV" | "LV";
  voltage_desc?: string;
  currency: string;
  local_currency?: string;
  fx_local_per_usd?: number;
  local_rate_summary?: string;
  source_note?: string;
  is_builtin?: boolean;
  enable_kva_demand: boolean;
  location_hint: { lat: number; lon: number; timezone: string };
  summary: string;
  tariff: TariffConfig;
}

export interface TariffCountryFacet {
  country_code: string;
  country: string;
  count: number;
}

export interface TariffSearchResponse {
  items: LibraryTariffItem[];
  total: number;
  all_total: number;
  facets: {
    countries: TariffCountryFacet[];
    voltage_levels: ("HV" | "MV" | "LV")[];
    customer_classes: ("industrial" | "commercial")[];
  };
}

export interface LibraryCatalogResponse {
  bess: LibraryHardwareItem[];
  diesel: LibraryHardwareItem[];
  pv: LibraryHardwareItem[];
  wind: LibraryHardwareItem[];
  tariffs: LibraryTariffItem[];
  tariff_facets?: TariffSearchResponse["facets"];
}

export interface OstArchItem {
  arch_id: number;
  arch_code: string;
  arch_label: string;
  color: string;
  count: number;
}

export interface OstCellItem {
  xi: number;
  yi: number;
  x_val: number;
  y_val: number;
  arch_id: number;
  arch_code: string;
  arch_label: string;
  color: string;
  lcoe: number | null;
  tac: number | null;
  pv_mw: number;
  wind_mw: number;
  bess_mwh: number;
  dg_mw: number;
  success: boolean;
}

export interface OstSurfaceResponse {
  x_param: string;
  y_param: string;
  x_label: string;
  y_label: string;
  x_vals: number[];
  y_vals: number[];
  grid_size: number;
  ost_timestep_h: number;
  solve_total_s: number;
  architectures: OstArchItem[];
  cells: OstCellItem[][];
}

export interface MultiYearPhaseItem {
  phase_index: number;
  start_year: number;
  load_scale: number;
  peak_load_kw: number;
  annual_load_mwh: number;
  added_pv_kwp: number;
  added_bess_kwh: number;
  added_pcs_kw: number;
  added_wind_kw: number;
  added_dg_kw: number;
  cum_pv_kwp: number;
  cum_bess_kwh: number;
  cum_pcs_kw: number;
  cum_wind_kw: number;
  cum_dg_kw: number;
  capex_nominal: number;
  capex_discounted: number;
  annual_opex_nominal: number;
  lcoe_per_kwh: number;
  renewable_frac_pct: number;
  success: boolean;
}

export interface MultiYearScheduleRow {
  year: number;
  phase_index: number;
  peak_load_kw: number;
  annual_load_mwh: number;
  cum_pv_kwp: number;
  cum_bess_kwh: number;
  cum_wind_kw: number;
  cum_dg_kw: number;
  capex_nominal: number;
  capex_discounted: number;
  opex_nominal: number;
  opex_discounted: number;
  lcoe_per_kwh: number;
}

export interface MultiYearExpansionResponse {
  currency: string;
  project_years: number;
  milestones: number[];
  params: {
    load_growth_pct: number;
    pv_capex_decline_pct: number;
    bess_capex_decline_pct: number;
    wind_capex_decline_pct: number;
  };
  kpis: {
    phased_npc: number;
    single_shot_npc: number;
    capex_deferral_savings: number;
    capex_deferral_savings_pct: number;
    total_phased_capex_nominal: number;
    total_phased_capex_discounted: number;
    day1_overbuild_capex: number;
    terminal_peak_load_kw: number;
    terminal_cum_pv_kwp: number;
    terminal_cum_bess_kwh: number;
    terminal_cum_wind_kw: number;
    terminal_cum_dg_kw: number;
  };
  phases: MultiYearPhaseItem[];
  yearly_schedule: MultiYearScheduleRow[];
  solve_total_s: number;
}

export interface RiskStatSummary {
  p10: number | null;
  p50: number | null;
  p90: number | null;
  mean: number | null;
  std: number | null;
  min: number | null;
  max: number | null;
}

export interface RiskHistogram {
  centers: number[];
  counts: number[];
  cdf_pct: number[];
}

export interface TornadoDriver {
  key: string;
  label: string;
  sigma_pct: number;
  correlation: number;
  plus_1sigma_npv_delta: number;
  minus_1sigma_npv_delta: number;
  abs_impact: number;
}

export interface MonteCarloRiskResponse {
  currency: string;
  wacc_pct: number;
  n_trials: number;
  params: {
    pv_sigma_pct: number;
    load_sigma_pct: number;
    tariff_sigma_pct: number;
    fuel_sigma_pct: number;
    capex_sigma_pct: number;
    outage_sigma_pct: number;
    seed: number;
  };
  summary: {
    npv_wacc: RiskStatSummary;
    project_irr_posttax_pct: RiskStatSummary;
    lcoe_per_kwh: RiskStatSummary;
    min_dscr: RiskStatSummary;
    annual_shed_kwh: RiskStatSummary;
  };
  bankability: {
    prob_npv_positive_pct: number;
    prob_irr_above_wacc_pct: number;
    prob_dscr_bankable_pct: number;
    npv_var_95: number;
    npv_cvar_95: number;
  };
  histograms: {
    npv: RiskHistogram;
    irr: RiskHistogram;
    lcoe: RiskHistogram;
  };
  tornado: TornadoDriver[];
  cashflow_fan: {
    years: number[];
    p10: number[];
    p50: number[];
    p90: number[];
  };
  solve_total_s: number;
}
