"""Curated commercial hardware models and international utility TOU/demand tariff schedules."""

from __future__ import annotations

from typing import Any, Dict, List

from mg_optsim.library.tariff_db import query_tariffs


def get_library_catalog() -> Dict[str, Any]:
    bess_catalog: List[Dict[str, Any]] = [
        {
            "id": "sungrow_powertitan2_5mwh",
            "name": "Sungrow PowerTitan 2.0 (5.0 MWh / 2.5 MW)",
            "vendor": "阳光电源 Sungrow",
            "tag": "20尺液冷集装箱 · 0.5C",
            "specs": {
                "discrete_module_kwh": 5000.0,
                "discrete_module_pcs_kw": 2500.0,
                "capex_energy_per_kwh": 135.0,
                "capex_pcs_per_kw": 68.0,
                "eta_ch": 0.945,
                "eta_dis": 0.945,
                "pcs_overload_ratio": 1.5,
                "c_rate_bounds": [0.5, 0.5],
                "eol_soh_threshold": 0.80,
                "wear_cost_per_kwh": 0.015,
            },
        },
        {
            "id": "catl_enerc_plus_4mwh",
            "name": "CATL EnerC Plus (4.07 MWh / 2.0 MW)",
            "vendor": "宁德时代 CATL",
            "tag": "液冷储能舱 · 长寿命电芯",
            "specs": {
                "discrete_module_kwh": 4070.0,
                "discrete_module_pcs_kw": 2000.0,
                "capex_energy_per_kwh": 142.0,
                "capex_pcs_per_kw": 72.0,
                "eta_ch": 0.945,
                "eta_dis": 0.945,
                "pcs_overload_ratio": 1.4,
                "c_rate_bounds": [0.49, 0.5],
                "eol_soh_threshold": 0.80,
                "wear_cost_per_kwh": 0.014,
            },
        },
        {
            "id": "byd_mc_cube_6mwh",
            "name": "BYD MC Cube-T (6.43 MWh / 3.2 MW)",
            "vendor": "比亚迪 BYD",
            "tag": "刀片储能魔方 · 大型微网",
            "specs": {
                "discrete_module_kwh": 6430.0,
                "discrete_module_pcs_kw": 3200.0,
                "capex_energy_per_kwh": 128.0,
                "capex_pcs_per_kw": 65.0,
                "eta_ch": 0.94,
                "eta_dis": 0.94,
                "pcs_overload_ratio": 1.5,
                "c_rate_bounds": [0.49, 0.5],
                "eol_soh_threshold": 0.80,
                "wear_cost_per_kwh": 0.015,
            },
        },
        {
            "id": "ci_liquid_215kwh",
            "name": "工商业液冷一体柜 (215 kWh / 100 kW)",
            "vendor": "通用标准柜 Standard C&I",
            "tag": "分布式工商业拼装柜 · 0.46C",
            "specs": {
                "discrete_module_kwh": 215.0,
                "discrete_module_pcs_kw": 100.0,
                "capex_energy_per_kwh": 165.0,
                "capex_pcs_per_kw": 85.0,
                "eta_ch": 0.935,
                "eta_dis": 0.935,
                "pcs_overload_ratio": 1.35,
                "c_rate_bounds": [0.46, 0.5],
                "eol_soh_threshold": 0.80,
                "wear_cost_per_kwh": 0.018,
            },
        },
        {
            "id": "aidc_1c_2mwh",
            "name": "AIDC 1C 高倍率构网舱 (2.0 MWh / 2.0 MW)",
            "vendor": "AIDC 专供 High-Rate",
            "tag": "1C脉冲平抑 + ≤10ms构网",
            "specs": {
                "discrete_module_kwh": 2000.0,
                "discrete_module_pcs_kw": 2000.0,
                "capex_energy_per_kwh": 175.0,
                "capex_pcs_per_kw": 90.0,
                "eta_ch": 0.945,
                "eta_dis": 0.945,
                "pcs_overload_ratio": 1.6,
                "c_rate_bounds": [1.0, 1.0],
                "eol_soh_threshold": 0.80,
                "wear_cost_per_kwh": 0.019,
            },
        },
    ]

    diesel_catalog: List[Dict[str, Any]] = [
        {
            "id": "cat_3512b_1500",
            "name": "Caterpillar 3512B (1,500 kW)",
            "vendor": "Caterpillar",
            "tag": "主力重型柴油机 · 高热效率",
            "specs": {
                "unit_kw": 1500.0,
                "default_pool": [1500.0, 1500.0, 1500.0],
                "capex_per_kw": 340.0,
                "min_load_ratio": 0.30,
                "fuel_intercept_l_per_h_kw": 0.024,
                "fuel_slope_l_per_kwh": 0.232,
                "om_var_per_h_kw": 0.014,
            },
        },
        {
            "id": "cummins_c2000d5",
            "name": "Cummins C2000D5 (2,000 kW)",
            "vendor": "Cummins",
            "tag": "港口/海岛及数据中心标配",
            "specs": {
                "unit_kw": 2000.0,
                "default_pool": [2000.0, 2000.0, 2000.0, 2000.0],
                "capex_per_kw": 325.0,
                "min_load_ratio": 0.30,
                "fuel_intercept_l_per_h_kw": 0.025,
                "fuel_slope_l_per_kwh": 0.236,
                "om_var_per_h_kw": 0.015,
            },
        },
        {
            "id": "mtu_16v4000_2500",
            "name": "MTU 16V4000 G84 (2,500 kW)",
            "vendor": "Rolls-Royce MTU",
            "tag": "AIDC Tier-IV 快速冷启动 (≤12s)",
            "specs": {
                "unit_kw": 2500.0,
                "default_pool": [2500.0, 2500.0, 2500.0],
                "capex_per_kw": 380.0,
                "min_load_ratio": 0.30,
                "fuel_intercept_l_per_h_kw": 0.022,
                "fuel_slope_l_per_kwh": 0.228,
                "om_var_per_h_kw": 0.016,
            },
        },
        {
            "id": "perkins_4008_1000",
            "name": "Perkins 4008-30TAG2 (1,000 kW)",
            "vendor": "Perkins",
            "tag": "中小工商业园区备用机组",
            "specs": {
                "unit_kw": 1000.0,
                "default_pool": [1000.0, 1000.0, 1000.0],
                "capex_per_kw": 310.0,
                "min_load_ratio": 0.32,
                "fuel_intercept_l_per_h_kw": 0.026,
                "fuel_slope_l_per_kwh": 0.240,
                "om_var_per_h_kw": 0.013,
            },
        },
        {
            "id": "jenbacher_j420_1500",
            "name": "INNIO Jenbacher J420 燃气内燃机 (1,500 kW)",
            "vendor": "INNIO Jenbacher",
            "tag": "天然气长时带基荷/增容",
            "specs": {
                "unit_kw": 1500.0,
                "default_pool": [1500.0, 1500.0, 1500.0],
                "capex_per_kw": 520.0,
                "min_load_ratio": 0.45,
                "fuel_intercept_l_per_h_kw": 0.030,
                "fuel_slope_l_per_kwh": 0.215,
                "om_var_per_h_kw": 0.018,
            },
        },
    ]

    pv_catalog: List[Dict[str, Any]] = [
        {
            "id": "topcon_620_string",
            "name": "N-Type TOPCon 620Wp + 组串式逆变器",
            "vendor": "Tier-1 工业屋顶/园区",
            "tag": "高性价比工商业标准版",
            "specs": {
                "dc_ac_ratio_bounds": [1.10, 1.35],
                "capex_dc_per_kwp": 500.0,
                "capex_ac_per_kwac": 92.0,
                "om_pct_capex": 0.014,
                "annual_degradation_pct": 0.004,
                "is_grid_forming_pv": False,
            },
        },
        {
            "id": "bifacial_700_central",
            "name": "双面双玻 700Wp + 集中式逆变器",
            "vendor": "地面电站/大型微网",
            "tag": "高容配比 1.25~1.45",
            "specs": {
                "dc_ac_ratio_bounds": [1.15, 1.45],
                "capex_dc_per_kwp": 465.0,
                "capex_ac_per_kwac": 78.0,
                "om_pct_capex": 0.012,
                "annual_degradation_pct": 0.004,
                "is_grid_forming_pv": False,
            },
        },
        {
            "id": "gfm_pv_gridforming",
            "name": "构网型光储耦合光伏阵列 (GFM PV)",
            "vendor": "Grid-Forming PV",
            "tag": "解除离网跟网/构网比例限制",
            "specs": {
                "dc_ac_ratio_bounds": [1.05, 1.30],
                "capex_dc_per_kwp": 525.0,
                "capex_ac_per_kwac": 120.0,
                "om_pct_capex": 0.015,
                "annual_degradation_pct": 0.004,
                "is_grid_forming_pv": True,
            },
        },
    ]

    wind_catalog: List[Dict[str, Any]] = [
        {
            "id": "goldwind_gw121_2mw",
            "name": "金风 GW121/2.0MW 陆上风电机组",
            "vendor": "Goldwind",
            "tag": "中低风速园区/海岛主力机型",
            "specs": {
                "unit_rated_kw": 2000.0,
                "hub_height_m": 90.0,
                "cut_in_ms": 3.0,
                "rated_ms": 10.5,
                "cut_out_ms": 25.0,
                "mean_wind_ms": 6.8,
                "capex_per_kw": 1120.0,
                "om_pct_capex": 0.024,
                "is_grid_forming_wind": False,
            },
        },
        {
            "id": "vestas_v150_4_2mw",
            "name": "Vestas V150-4.2 MW 大叶轮机组",
            "vendor": "Vestas",
            "tag": "大型港口/智算中心绿电基地",
            "specs": {
                "unit_rated_kw": 4200.0,
                "hub_height_m": 105.0,
                "cut_in_ms": 3.0,
                "rated_ms": 11.0,
                "cut_out_ms": 25.0,
                "mean_wind_ms": 7.5,
                "capex_per_kw": 1180.0,
                "om_pct_capex": 0.022,
                "is_grid_forming_wind": False,
            },
        },
        {
            "id": "dist_wind_500kw",
            "name": "园区分布式永磁直驱 500 kW",
            "vendor": "Distributed Wind",
            "tag": "中小型工商业微网补充",
            "specs": {
                "unit_rated_kw": 500.0,
                "hub_height_m": 60.0,
                "cut_in_ms": 2.8,
                "rated_ms": 11.5,
                "cut_out_ms": 24.0,
                "mean_wind_ms": 6.2,
                "capex_per_kw": 1350.0,
                "om_pct_capex": 0.026,
                "is_grid_forming_wind": False,
            },
        },
    ]

    tariff_res = query_tariffs()

    return {
        "bess": bess_catalog,
        "diesel": diesel_catalog,
        "pv": pv_catalog,
        "wind": wind_catalog,
        "tariffs": tariff_res["items"],
        "tariff_facets": tariff_res["facets"],
    }
