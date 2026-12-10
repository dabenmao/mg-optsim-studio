"""Scenario Template B: Island grid-forming microgrid (30 MW port/industrial benchmark)."""

from __future__ import annotations

from mg_optsim.schemas.config import (
    AssetsCandidateConfig,
    BessCandidateConfig,
    DayTypeRates,
    DemandWindowDef,
    DieselPoolConfig,
    EmsSettingsConfig,
    FinanceConfig,
    FlexLoadConfig,
    GridReliabilityConfig,
    HourRates,
    LoadsConfig,
    LocationConfig,
    ProjectConfig,
    ProjectMeta,
    PvCandidateConfig,
    ScenarioFlags,
    ScheduledOutageEvent,
    SeasonDef,
    SocLayersConfig,
    StabilityConfig,
    TariffConfig,
    VollConfig,
)


def build_island_gfm_config(fixed_s3_benchmark: bool = False) -> ProjectConfig:
    """
    30 MW Island GFM Microgrid template matching the 14 outage events (240h/yr incl. 72h typhoon)
    from the reference feasible study model.
    """
    outages = [
        ScheduledOutageEvent(start_hour=427, duration_hours=6, warned=False, label="GridTrip_EveningPeak"),
        ScheduledOutageEvent(start_hour=1188, duration_hours=6, warned=True, label="SpringMaint"),
        ScheduledOutageEvent(start_hour=1963, duration_hours=8, warned=False, label="SpringThunderstorm"),
        ScheduledOutageEvent(start_hour=2652, duration_hours=6, warned=False, label="MiddayHighPVTrip"),
        ScheduledOutageEvent(start_hour=3428, duration_hours=8, warned=False, label="EarlySummerFault"),
        ScheduledOutageEvent(start_hour=4122, duration_hours=6, warned=False, label="CraneImpactTrip"),
        ScheduledOutageEvent(start_hour=4680, duration_hours=72, warned=True, label="SuperTyphoonA_72h"),
        ScheduledOutageEvent(start_hour=5227, duration_hours=8, warned=False, label="SummerLowFreqTrip"),
        ScheduledOutageEvent(start_hour=5890, duration_hours=60, warned=True, label="StrongTyphoonB_60h"),
        ScheduledOutageEvent(start_hour=6421, duration_hours=6, warned=False, label="AutumnExportTrip"),
        ScheduledOutageEvent(start_hour=6980, duration_hours=36, warned=True, label="AutumnTyphoon_36h"),
        ScheduledOutageEvent(start_hour=7458, duration_hours=6, warned=True, label="SubstationMaint"),
        ScheduledOutageEvent(start_hour=7987, duration_hours=6, warned=False, label="WinterGaleFault"),
        ScheduledOutageEvent(start_hour=8467, duration_hours=6, warned=False, label="YearEndTrip"),
    ]

    pv_cfg = PvCandidateConfig(
        allow_sizing=not fixed_s3_benchmark,
        p_dc_min_kwp=40000.0 if fixed_s3_benchmark else 0.0,
        p_dc_max_kwp=55000.0,
        dc_ac_ratio_bounds=(1.2, 1.2) if fixed_s3_benchmark else (1.05, 1.40),
        capex_dc_per_kwp=570.0,
        capex_ac_per_kwac=60.0,
        om_pct_capex=0.013,
        annual_eq_hours_target=1380.0,
    )
    bess_cfg = BessCandidateConfig(
        allow_sizing=not fixed_s3_benchmark,
        e_min_kwh=50000.0 if fixed_s3_benchmark else 0.0,
        e_max_kwh=80000.0,
        p_min_kw=20000.0 if fixed_s3_benchmark else 0.0,
        p_max_kw=35000.0,
        c_rate_bounds=(0.25, 0.8),
        capex_energy_per_kwh=125.0,
        capex_pcs_per_kw=60.0,
        om_pct_capex=0.018,
        soc_layers=SocLayersConfig(min=0.15, backup=0.30, alert=0.90, work_max=0.90),
        eta_ch=0.927,
        eta_dis=0.927,
        pcs_overload_ratio=1.5,
        pcs_dyn_derate=0.85,
        augmentation_cost_per_kwh=65.0,
    )
    dg_cfg = DieselPoolConfig(
        allow_sizing=not fixed_s3_benchmark,
        units_kw=[2000.0] * 8,
        fixed_selected_count=7 if fixed_s3_benchmark else None,
        capex_per_kw=340.0,
        min_load_ratio=0.30,
        fuel_intercept_l_per_h_kw=0.022,
        fuel_slope_l_per_kwh=0.228,
        fuel_price_per_l=1.20,
        om_var_per_h_kw=0.012,
        start_cost_per_event=30.0,
        min_up_hours=1.0,
        min_down_hours=1.0,
        cold_start_bridge_h=0.0167,
    )

    return ProjectConfig(
        project_meta=ProjectMeta(
            project_name="Island_Port_30MW_GFM_Microgrid",
            scenario_template="island_gfm",
            currency="USD",
            timestep_h=1.0,
            project_years=20,
            location=LocationConfig(lat=20.0, lon=110.3, timezone="Asia/Shanghai"),
        ),
        scenario_flags=ScenarioFlags(
            coupling_topology="ac_coupled",
            enable_kva_demand=False,
            enable_pcs_reactive_comp=False,
            enable_4tier_soc=True,
            enable_gfm_ratio=True,
            enable_seamless_check=True,
            enable_flex_load=True,
            enable_aidc_physics=False,
            enable_multi_year_aging=True,
        ),
        tariff=TariffConfig(
            billing_demand_unit="kW",
            grid_import_limit_kw=26000.0,
            grid_export_limit_kw=2000.0,
            contract_min_demand_kva=0.0,
            ratchet_ratio=0.0,
            ratchet_lookback_months=0,
            seasons=[SeasonDef(name="AllYear", months=list(range(1, 13)))],
            tou_energy_rates={
                "AllYear": DayTypeRates(
                    weekday=HourRates(peak_hours=[9, 10, 17, 18, 19, 20, 21], std_hours=[7, 8, 15, 16, 22], peak=0.18, std=0.12, offpeak=0.072),
                    weekend=HourRates(peak_hours=[9, 10, 17, 18, 19, 20, 21], std_hours=[7, 8, 15, 16, 22], peak=0.18, std=0.12, offpeak=0.072),
                )
            },
            demand_charges=[DemandWindowDef(window_id="w0_all_hours", rate_per_unit_month=0.0, active_hours="all")],
            export_feedin_rate_per_kwh=0.054,
            grid_escalation_pct=0.015,
            grid_emission_factor_kg_per_kwh=0.58,
        ),
        grid_reliability=GridReliabilityConfig(
            outage_mode="scheduled",
            advance_notice_hours=4.0,
            seamless_switch_target_ms=20.0,
            seamless_critical_scope="tier1_tier2",
            scheduled_outages=outages,
            random_seed=2026,
        ),
        loads=LoadsConfig(
            synthetic_peak_kw=30000.0,
            default_power_factor=0.90,
            voll_per_kwh=VollConfig(tier1=50.0, tier2=0.65, tier3=0.15),
            flex_load=FlexLoadConfig(daily_energy_req_kwh=95000.0, p_min_kw=1000.0, p_max_kw=6000.0),
        ),
        assets_candidate=AssetsCandidateConfig(
            pv=pv_cfg,
            bess=bess_cfg,
            diesel_pool=dg_cfg,
            stability=StabilityConfig(gfl_gfm_alpha=2.0, gfl_dg_beta=1.5),
        ),
        ems_settings=EmsSettingsConfig(
            dg_dispatch_mode="eco_cruise",
            dg_soc_on=0.22,
            dg_soc_off=0.55,
            forecast_horizon_h=12.0,
            forecast_rmse_pct=0.05,
        ),
        finance=FinanceConfig(
            epc_other_overhead_pct=0.12,
            sts_mgcc_fixed_capex=2300000.0,
            flex_retrofit_capex=540000.0,
            wacc_real=0.065,
            debt_ratio=0.70,
            debt_interest_rate=0.038,
            debt_tenor_years=15,
            tax_rate=0.25,
            tax_holiday_mode="china_3_3",
            depreciation_method="straight_line",
            salvage_value_pct=0.04,
            base_case_diesel_units_kw=[2000.0] * 7,
        ),
    )
