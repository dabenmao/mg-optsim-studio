"""Authoritative SQLite-backed Multi-Region / Multi-Voltage Asia-Pacific Utility Tariff Database."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mg_optsim.schemas.config import TariffConfig

SEED_VERSION = "2026.05_v1"
BUILTIN_DB_PATH = Path(__file__).resolve().parent / "tariffs_apac.db"
CUSTOM_DB_PATH = Path(__file__).resolve().parents[2] / "outputs" / "custom_tariffs.db"

_ALL_MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]


def _make_flat_tou(season_name: str, rate_usd: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    r = round(rate_usd, 4)
    return (
        [{"name": season_name, "months": _ALL_MONTHS}],
        {
            season_name: {
                "weekday": {"peak_hours": [], "std_hours": [], "peak": r, "std": r, "offpeak": r},
                "weekend": {"peak_hours": [], "std_hours": [], "peak": r, "std": r, "offpeak": r},
            }
        },
    )


def _make_single_season_tou(
    season_name: str,
    wk_peak_hours: List[int],
    wk_std_hours: List[int],
    wk_rates: Tuple[float, float, float],
    we_peak_hours: List[int],
    we_std_hours: List[int],
    we_rates: Tuple[float, float, float],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    return (
        [{"name": season_name, "months": _ALL_MONTHS}],
        {
            season_name: {
                "weekday": {
                    "peak_hours": wk_peak_hours,
                    "std_hours": wk_std_hours,
                    "peak": round(wk_rates[0], 4),
                    "std": round(wk_rates[1], 4),
                    "offpeak": round(wk_rates[2], 4),
                },
                "weekend": {
                    "peak_hours": we_peak_hours,
                    "std_hours": we_std_hours,
                    "peak": round(we_rates[0], 4),
                    "std": round(we_rates[1], 4),
                    "offpeak": round(we_rates[2], 4),
                },
            }
        },
    )


def _rec(
    *,
    id: str,
    country_code: str,
    country: str,
    region: str,
    utility: str,
    tariff_code: str,
    name: str,
    customer_class: str,
    voltage_level: str,
    voltage_desc: str,
    local_currency: str,
    fx_local_per_usd: float,
    local_rate_summary: str,
    summary: str,
    source_note: str,
    location_hint: Dict[str, Any],
    tariff: Dict[str, Any],
    enable_kva_demand: bool = False,
    currency: str = "USD",
) -> Dict[str, Any]:
    validated = TariffConfig.model_validate(tariff).model_dump()
    return {
        "id": id,
        "country_code": country_code,
        "country": country,
        "region": region,
        "utility": utility,
        "tariff_code": tariff_code,
        "name": name,
        "customer_class": customer_class,
        "voltage_level": voltage_level,
        "voltage_desc": voltage_desc,
        "currency": currency,
        "local_currency": local_currency,
        "fx_local_per_usd": float(fx_local_per_usd),
        "local_rate_summary": local_rate_summary,
        "summary": summary,
        "source_note": source_note,
        "enable_kva_demand": bool(enable_kva_demand),
        "location_hint": location_hint,
        "tariff": validated,
        "is_builtin": True,
    }


def _build_builtin_tariffs() -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []

    # =========================================================================
    # 1. PHILIPPINES (PH) - FX reference 57.5 PHP/USD (6 templates)
    # =========================================================================
    ph_fx = 57.5
    ph_manila = {"lat": 14.599, "lon": 120.984, "timezone": "Asia/Manila"}
    ph_cebu = {"lat": 10.316, "lon": 123.885, "timezone": "Asia/Manila"}
    ph_davao = {"lat": 7.073, "lon": 125.613, "timezone": "Asia/Manila"}

    def _ph_seasonal_tou(
        dry_php: float, wet_php: float, demand_php: float, ratchet_ratio: float = 0.0, ratchet_lb: int = 0
    ) -> Dict[str, Any]:
        dry_usd = round(dry_php / ph_fx, 4)
        wet_usd = round(wet_php / ph_fx, 4)
        dem_usd = round(demand_php / ph_fx, 2)
        d_charges = (
            [{"window_id": "gp_demand_kw", "rate_per_unit_month": dem_usd, "active_hours": "all"}]
            if demand_php > 0
            else []
        )
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 0.0,
            "contract_min_demand_kva": 40.0 if demand_php > 0 else 0.0,
            "ratchet_ratio": ratchet_ratio,
            "ratchet_lookback_months": ratchet_lb,
            "seasons": [
                {"name": "DrySummer_MarJun", "months": [3, 4, 5, 6]},
                {"name": "WetSeason_JulFeb", "months": [1, 2, 7, 8, 9, 10, 11, 12]},
            ],
            "tou_energy_rates": {
                "DrySummer_MarJun": {
                    "weekday": {"peak_hours": [], "std_hours": [], "peak": dry_usd, "std": dry_usd, "offpeak": dry_usd},
                    "weekend": {"peak_hours": [], "std_hours": [], "peak": dry_usd, "std": dry_usd, "offpeak": dry_usd},
                },
                "WetSeason_JulFeb": {
                    "weekday": {"peak_hours": [], "std_hours": [], "peak": wet_usd, "std": wet_usd, "offpeak": wet_usd},
                    "weekend": {"peak_hours": [], "std_hours": [], "peak": wet_usd, "std": wet_usd, "offpeak": wet_usd},
                },
            },
            "demand_charges": d_charges,
            "export_feedin_rate_per_kwh": 0.0,
            "grid_escalation_pct": 0.035,
            "grid_emission_factor_kg_per_kwh": 0.71,
        }

    records.extend(
        [
            _rec(
                id="ph_meralco_gsb_lv_com",
                country_code="PH",
                country="菲律宾 Philippines",
                region="吕宋 Luzon",
                utility="Meralco",
                tariff_code="GS-B (LV)",
                name="Meralco 低压商业 GS-B (5–39 kW)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="230/400V, 5–39 kW",
                local_currency="PHP",
                fx_local_per_usd=ph_fx,
                local_rate_summary="干季 ₱11.20 / 雨季 ₱10.40/kWh · 无需量费",
                summary="干季 $0.1948 / 雨季 $0.1809/kWh · 纯电量计费 (1 USD = 57.5 PHP)",
                source_note="Meralco ERC Schedule GS-B (2025参考全含电价，含发电/输配/线损/UC，不含12% VAT)",
                location_hint=ph_manila,
                tariff=_ph_seasonal_tou(11.20, 10.40, 0.0),
            ),
            _rec(
                id="ph_meralco_gp_sec_com",
                country_code="PH",
                country="菲律宾 Philippines",
                region="吕宋 Luzon",
                utility="Meralco",
                tariff_code="GP Secondary",
                name="Meralco 低压大商业 GP Secondary (≥40 kW)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="≤480V, ≥40 kW",
                local_currency="PHP",
                fx_local_per_usd=ph_fx,
                local_rate_summary="干季 ₱9.60 / 雨季 ₱8.90/kWh · 需量 ₱340/kW·月 (70% GMBD)",
                summary="干季 $0.1670 / 雨季 $0.1548/kWh · 需量 $5.91/kW·月 · 70%棘轮",
                source_note="Meralco ERC General Power Secondary (配电₱232–290+NGCP输电需量约₱340/kW，2025参考不含VAT)",
                location_hint=ph_manila,
                tariff=_ph_seasonal_tou(9.60, 8.90, 340.0, 0.70, 11),
            ),
            _rec(
                id="ph_meralco_gp_34kv_ind",
                country_code="PH",
                country="菲律宾 Philippines",
                region="吕宋 Luzon",
                utility="Meralco",
                tariff_code="GP 34.5kV",
                name="Meralco 中压工业 GP Primary (34.5 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="34.5 kV",
                local_currency="PHP",
                fx_local_per_usd=ph_fx,
                local_rate_summary="干季 ₱8.95 / 雨季 ₱8.25/kWh · 需量 ₱265/kW·月 (70% GMBD)",
                summary="干季 $0.1557 / 雨季 $0.1435/kWh · 需量 $4.61/kW·月 · 70%棘轮",
                source_note="Meralco ERC General Power 34.5 kV (配电₱179–223+NGCP输电需量约₱265/kW，2025参考不含VAT)",
                location_hint=ph_manila,
                tariff=_ph_seasonal_tou(8.95, 8.25, 265.0, 0.70, 11),
            ),
            _rec(
                id="ph_meralco_gp_115kv_ind",
                country_code="PH",
                country="菲律宾 Philippines",
                region="吕宋 Luzon",
                utility="Meralco",
                tariff_code="GP 115kV",
                name="Meralco 高压工业 GP High Voltage (69/115 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="69 / 115 kV",
                local_currency="PHP",
                fx_local_per_usd=ph_fx,
                local_rate_summary="干季 ₱8.35 / 雨季 ₱7.75/kWh · 需量 ₱210/kW·月 (70% GMBD)",
                summary="干季 $0.1452 / 雨季 $0.1348/kWh · 需量 $3.65/kW·月 · 70%棘轮",
                source_note="Meralco ERC General Power 69/115 kV (配电₱140–175+NGCP输电需量约₱210/kW，2025参考不含VAT)",
                location_hint=ph_manila,
                tariff=_ph_seasonal_tou(8.35, 7.75, 210.0, 0.70, 11),
            ),
            _rec(
                id="ph_veco_cebu_mv_com",
                country_code="PH",
                country="菲律宾 Philippines",
                region="维萨亚 宿务 Cebu",
                utility="VECO",
                tariff_code="VECO MV C&I",
                name="VECO 宿务中压工商业电价 (13.8–34.5 kV)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="13.8–34.5 kV",
                local_currency="PHP",
                fx_local_per_usd=ph_fx,
                local_rate_summary="干季 ₱11.20 / 雨季 ₱10.20/kWh · 需量 ₱290/kW·月",
                summary="干季 $0.1948 / 雨季 $0.1774/kWh · 需量 $5.04/kW·月",
                source_note="Visayan Electric (VECO) 2025 ERC费率结构（维萨亚电网WESM现货敞口较高，不含VAT）",
                location_hint=ph_cebu,
                tariff=_ph_seasonal_tou(11.20, 10.20, 290.0, 0.70, 11),
            ),
            _rec(
                id="ph_dlpc_davao_mv_ind",
                country_code="PH",
                country="菲律宾 Philippines",
                region="棉兰老 达沃 Davao",
                utility="DLPC",
                tariff_code="DLPC MV Ind",
                name="DLPC 达沃中压工业电价 (13.8–34.5 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="13.8–34.5 kV",
                local_currency="PHP",
                fx_local_per_usd=ph_fx,
                local_rate_summary="干季 ₱8.60 / 雨季 ₱7.90/kWh · 需量 ₱230/kW·月",
                summary="干季 $0.1496 / 雨季 $0.1374/kWh · 需量 $4.00/kW·月",
                source_note="Davao Light (DLPC) 2025 ERC费率结构（棉兰老水电/基荷比例高，不含VAT）",
                location_hint=ph_davao,
                tariff=_ph_seasonal_tou(8.60, 7.90, 230.0, 0.70, 11),
            ),
        ]
    )

    # =========================================================================
    # 2. THAILAND (TH) - FX reference 34.0 THB/USD, Ft +0.1623 THB/kWh (6 templates)
    # =========================================================================
    th_fx = 34.0
    th_ft = 0.1623
    th_bkk = {"lat": 13.756, "lon": 100.502, "timezone": "Asia/Bangkok"}
    th_ryg = {"lat": 12.681, "lon": 101.282, "timezone": "Asia/Bangkok"}
    th_cb = {"lat": 13.361, "lon": 100.985, "timezone": "Asia/Bangkok"}
    th_cm = {"lat": 18.788, "lon": 98.985, "timezone": "Asia/Bangkok"}

    def _th_tou(base_peak_thb: float, base_off_thb: float, demand_thb: float) -> Dict[str, Any]:
        pk_all = base_peak_thb + th_ft
        off_all = base_off_thb + th_ft
        pk_usd = round(pk_all / th_fx, 4)
        off_usd = round(off_all / th_fx, 4)
        dem_usd = round(demand_thb / th_fx, 2)
        seasons, tou_rates = _make_single_season_tou(
            "AllYear_TH",
            list(range(9, 22)),
            [],
            (pk_usd, off_usd, off_usd),
            [],
            [],
            (off_usd, off_usd, off_usd),
        )
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 0.0,
            "contract_min_demand_kva": 300.0,
            "ratchet_ratio": 0.70,
            "ratchet_lookback_months": 11,
            "seasons": seasons,
            "tou_energy_rates": tou_rates,
            "demand_charges": [
                {
                    "window_id": "onpeak_demand_kw",
                    "rate_per_unit_month": dem_usd,
                    "active_hours": list(range(9, 22)),
                }
            ],
            "export_feedin_rate_per_kwh": 0.0,
            "grid_escalation_pct": 0.03,
            "grid_emission_factor_kg_per_kwh": 0.49,
        }

    records.extend(
        [
            _rec(
                id="th_mea_hv_ind",
                country_code="TH",
                country="泰国 Thailand",
                region="曼谷首都圈 MEA",
                utility="MEA",
                tariff_code="Schedule 4.2 TOU ≥69kV",
                name="MEA 曼谷大工业高压 TOU (≥69 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="≥69 kV",
                local_currency="THB",
                fx_local_per_usd=th_fx,
                local_rate_summary="峰 4.1025+Ft(4.2648) / 谷 2.5849+Ft(2.7472) THB/kWh · 需量 74.14 THB/kW",
                summary="峰 $0.1254 / 谷及周末 $0.0808/kWh · 峰段需量 $2.18/kW · 70%棘轮",
                source_note="泰国ERC MEA 2025-2026官方Schedule 4.2 TOU（含Ft +0.1623 THB/kWh，工作日09–22h峰段，不含7% VAT）",
                location_hint=th_bkk,
                tariff=_th_tou(4.1025, 2.5849, 74.14),
            ),
            _rec(
                id="th_mea_mv_com",
                country_code="TH",
                country="泰国 Thailand",
                region="曼谷首都圈 MEA",
                utility="MEA",
                tariff_code="Schedule 3.2/4.2 TOU 12–24kV",
                name="MEA 曼谷中压商业/园区 TOU (12–24 kV)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="12–24 kV",
                local_currency="THB",
                fx_local_per_usd=th_fx,
                local_rate_summary="峰 4.1839+Ft(4.3462) / 谷 2.6037+Ft(2.7660) THB/kWh · 需量 132.93 THB/kW",
                summary="峰 $0.1278 / 谷及周末 $0.0814/kWh · 峰段需量 $3.91/kW · 70%棘轮",
                source_note="泰国ERC MEA 官方Schedule 3.2/4.2 TOU 12–24 kV（含Ft +0.1623 THB/kWh，不含7% VAT）",
                location_hint=th_bkk,
                tariff=_th_tou(4.1839, 2.6037, 132.93),
            ),
            _rec(
                id="th_mea_lv_com",
                country_code="TH",
                country="泰国 Thailand",
                region="曼谷首都圈 MEA",
                utility="MEA",
                tariff_code="Schedule 2.2/3.2 TOU <12kV",
                name="MEA 曼谷低压工商业 TOU (<12 kV)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="<12 kV",
                local_currency="THB",
                fx_local_per_usd=th_fx,
                local_rate_summary="峰 4.3297+Ft(4.4920) / 谷 2.6369+Ft(2.7992) THB/kWh · 需量 210.00 THB/kW",
                summary="峰 $0.1321 / 谷及周末 $0.0823/kWh · 峰段需量 $6.18/kW · 70%棘轮",
                source_note="泰国ERC MEA 官方低压工商业TOU <12 kV（含Ft +0.1623 THB/kWh，不含7% VAT）",
                location_hint=th_bkk,
                tariff=_th_tou(4.3297, 2.6369, 210.00),
            ),
            _rec(
                id="th_pea_hv_ind",
                country_code="TH",
                country="泰国 Thailand",
                region="外府工业区 PEA (罗勇 EEC)",
                utility="PEA",
                tariff_code="Schedule 4.2 TOU ≥69kV",
                name="PEA 外府大工业高压 TOU (≥69 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="≥69 kV",
                local_currency="THB",
                fx_local_per_usd=th_fx,
                local_rate_summary="峰 4.1025+Ft(4.2648) / 谷 2.5849+Ft(2.7472) THB/kWh · 需量 74.14 THB/kW",
                summary="峰 $0.1254 / 谷及周末 $0.0808/kWh · 峰段需量 $2.18/kW · 70%棘轮",
                source_note="泰国ERC PEA 2025-2026官方Schedule 4.2 TOU ≥69 kV（含Ft +0.1623 THB/kWh，不含7% VAT）",
                location_hint=th_ryg,
                tariff=_th_tou(4.1025, 2.5849, 74.14),
            ),
            _rec(
                id="th_pea_mv_ind",
                country_code="TH",
                country="泰国 Thailand",
                region="外府工业区 PEA (春武里 EEC)",
                utility="PEA",
                tariff_code="Schedule 3.2/4.2 TOU 22–33kV",
                name="PEA 外府中压制造业 TOU (22–33 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="22–33 kV",
                local_currency="THB",
                fx_local_per_usd=th_fx,
                local_rate_summary="峰 4.1839+Ft(4.3462) / 谷 2.6037+Ft(2.7660) THB/kWh · 需量 132.93 THB/kW",
                summary="峰 $0.1278 / 谷及周末 $0.0814/kWh · 峰段需量 $3.91/kW · 70%棘轮",
                source_note="泰国ERC PEA 官方Schedule 3.2/4.2 TOU 22–33 kV（含Ft +0.1623 THB/kWh，不含7% VAT）",
                location_hint=th_cb,
                tariff=_th_tou(4.1839, 2.6037, 132.93),
            ),
            _rec(
                id="th_pea_lv_ind",
                country_code="TH",
                country="泰国 Thailand",
                region="外府工业区 PEA (清迈/外省)",
                utility="PEA",
                tariff_code="Schedule 2.2 TOU <22kV",
                name="PEA 外府低压中小工业 TOU (<22 kV)",
                customer_class="industrial",
                voltage_level="LV",
                voltage_desc="<22 kV",
                local_currency="THB",
                fx_local_per_usd=th_fx,
                local_rate_summary="峰 4.3297+Ft(4.4920) / 谷 2.6369+Ft(2.7992) THB/kWh · 需量 210.00 THB/kW",
                summary="峰 $0.1321 / 谷及周末 $0.0823/kWh · 峰段需量 $6.18/kW · 70%棘轮",
                source_note="泰国ERC PEA 官方低压TOU <22 kV（含Ft +0.1623 THB/kWh，不含7% VAT）",
                location_hint=th_cm,
                tariff=_th_tou(4.3297, 2.6369, 210.00),
            ),
        ]
    )

    # =========================================================================
    # 3. MALAYSIA (MY) - FX reference 4.40 MYR/USD (9 templates across 3 grids)
    # =========================================================================
    my_fx = 4.40
    my_kl = {"lat": 3.139, "lon": 101.687, "timezone": "Asia/Kuala_Lumpur"}
    my_pg = {"lat": 5.414, "lon": 100.329, "timezone": "Asia/Kuala_Lumpur"}
    my_jb = {"lat": 1.493, "lon": 103.741, "timezone": "Asia/Kuala_Lumpur"}
    my_kch = {"lat": 1.553, "lon": 110.359, "timezone": "Asia/Kuching"}
    my_btu = {"lat": 3.171, "lon": 113.042, "timezone": "Asia/Kuching"}
    my_bki = {"lat": 5.980, "lon": 116.073, "timezone": "Asia/Kuching"}

    def _my_tariff(
        wk_pk_hours: List[int],
        pk_myr: float,
        off_myr: float,
        md_myr: float,
        md_active: Any,
        ef: float = 0.61,
        nem_mode: str = "monthly_rollover",
    ) -> Dict[str, Any]:
        pk_usd = round(pk_myr / my_fx, 4)
        off_usd = round(off_myr / my_fx, 4)
        dem_usd = round(md_myr / my_fx, 2)
        if wk_pk_hours:
            seasons, tou_rates = _make_single_season_tou(
                "AllYear_MY",
                wk_pk_hours,
                [],
                (pk_usd, off_usd, off_usd),
                [],
                [],
                (off_usd, off_usd, off_usd),
            )
        else:
            seasons, tou_rates = _make_flat_tou("AllYear_MY", pk_usd)
        d_charges = (
            [{"window_id": "md_demand_kw", "rate_per_unit_month": dem_usd, "active_hours": md_active}]
            if md_myr > 0
            else []
        )
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 1000.0,
            "contract_min_demand_kva": 300.0 if md_myr > 0 else 0.0,
            "ratchet_ratio": 0.0,
            "ratchet_lookback_months": 0,
            "seasons": seasons,
            "tou_energy_rates": tou_rates,
            "demand_charges": d_charges,
            "export_feedin_rate_per_kwh": 0.0,
            "net_metering_mode": nem_mode,
            "nem_credit_ratio": 0.85,
            "grid_escalation_pct": 0.03,
            "grid_emission_factor_kg_per_kwh": ef,
        }

    records.extend(
        [
            _rec(
                id="my_tnb_lv_gen_com",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="马来半岛 Peninsular",
                utility="TNB",
                tariff_code="RP4 LV General",
                name="TNB RP4 非居民低压通用电价 (<1 kV)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="<1 kV (230/400V)",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="电度27.03+容量8.83+网络14.82 = 50.68 sen/kWh · 无MD需量",
                summary="全时平价 $0.1152/kWh (0.5068 RM) · 固定零售费 RM20/月 (1 USD = 4.40 RM)",
                source_note="马来西亚TNB RP4官方费率 (2025年7月1日生效，含Energy+Capacity+Network分拆项)",
                location_hint=my_kl,
                tariff=_my_tariff([], 0.5068, 0.5068, 0.0, "all"),
            ),
            _rec(
                id="my_tnb_lv_tou_com",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="马来半岛 Peninsular",
                utility="TNB",
                tariff_code="RP4 LV ToU",
                name="TNB RP4 非居民低压峰谷 ToU (<1 kV)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="<1 kV (230/400V)",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="峰(14-22h) 52.17 sen / 谷 48.08 sen/kWh (含8.83+14.82)",
                summary="峰段 $0.1186 / 谷及周末 $0.1093/kWh · 工作日 14:00–22:00 尖峰",
                source_note="马来西亚TNB RP4 Non-Domestic LV ToU (2025年7月生效，Peak 28.52/Off-Peak 24.43+Cap/Net 23.65 sen)",
                location_hint=my_kl,
                tariff=_my_tariff(list(range(14, 22)), 0.5217, 0.4808, 0.0, "all"),
            ),
            _rec(
                id="my_tnb_mv_gen_ind",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="马来半岛 Peninsular (槟城/雪兰莪)",
                utility="TNB",
                tariff_code="RP4 MV General",
                name="TNB RP4 中压通用工商业电价 (11/33 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="电度 29.83 sen/kWh · MD 需量 89.27 RM/kW (Cap 29.43 + Net 59.84)",
                summary="全时平价 $0.0678/kWh · 全时段 MD $20.29/kW·月",
                source_note="马来西亚TNB RP4 Medium Voltage General (2025年7月生效，原C1/E1升级版)",
                location_hint=my_pg,
                tariff=_my_tariff([], 0.2983, 0.2983, 89.27, "all"),
            ),
            _rec(
                id="my_tnb_mv_tou_ind",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="马来半岛 Peninsular",
                utility="TNB",
                tariff_code="RP4 MV ToU",
                name="TNB RP4 中压峰谷工业电价 (11/33 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="峰(14-22h) 31.32 sen / 谷 27.23 sen/kWh · 峰期MD 97.06 RM/kW",
                summary="峰 $0.0712 / 谷及周末 $0.0619/kWh · 14–22h MD $22.06/kW·月",
                source_note="马来西亚TNB RP4 Medium Voltage ToU (2025年7月生效，原C2/E2升级版，周一至五14:00–22:00为峰段)",
                location_hint=my_kl,
                tariff=_my_tariff(list(range(14, 22)), 0.3132, 0.2723, 97.06, list(range(14, 22))),
            ),
            _rec(
                id="my_tnb_hv_tou_ind",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="马来半岛 Peninsular (柔佛/新山)",
                utility="TNB",
                tariff_code="RP4 HV ToU",
                name="TNB RP4 高压大工业峰谷电价 (≥132 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="≥132 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="峰 44.52 sen / 谷 40.43 sen/kWh · 峰期MD 44.82 RM/kW",
                summary="峰 $0.1012 / 谷及周末 $0.0919/kWh · 14–22h MD $10.19/kW·月",
                source_note="马来西亚TNB RP4 High Voltage ToU (2025年7月生效，原C3/E3升级版，适用数据中心/重工业)",
                location_hint=my_jb,
                tariff=_my_tariff(list(range(14, 22)), 0.4452, 0.4043, 44.82, list(range(14, 22))),
            ),
            _rec(
                id="my_sesco_sarawak_c3_com",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="砂拉越 Sarawak (古晋)",
                utility="SESCO (Sarawak Energy)",
                tariff_code="Tariff C3",
                name="SESCO 砂拉越商业峰谷电价 (Tariff C3)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="峰 24.50 sen / 谷 13.90 sen/kWh · MD 20.00 RM/kW·月",
                summary="峰 $0.0557 / 谷 $0.0316/kWh · MD $4.55/kW·月 (水电低排放电网)",
                source_note="Sarawak Energy (SESCO) 官方Tariff C3 Peak/Off-Peak Commercial (水电主导低碳电网)",
                location_hint=my_kch,
                tariff=_my_tariff(list(range(8, 22)), 0.245, 0.139, 20.0, list(range(8, 22)), ef=0.25),
            ),
            _rec(
                id="my_sesco_sarawak_i2_ind",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="砂拉越 Sarawak (民都鲁)",
                utility="SESCO (Sarawak Energy)",
                tariff_code="Tariff I2",
                name="SESCO 砂拉越工业需量电价 (Tariff I2)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="电度 21.70 sen/kWh · MD 16.00 RM/kW·月",
                summary="工业平价 $0.0493/kWh · MD $3.64/kW·月",
                source_note="Sarawak Energy (SESCO) 官方Tariff I2 Industrial Demand",
                location_hint=my_btu,
                tariff=_my_tariff([], 0.217, 0.217, 16.0, "all", ef=0.25),
            ),
            _rec(
                id="my_sesb_sabah_cm2_com",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="沙巴 Sabah (亚庇)",
                utility="SESB",
                tariff_code="Tariff CM2",
                name="SESB 沙巴中压商业电价 (Tariff CM2)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="电度 32.40 sen/kWh · MD 23.20 RM/kW·月",
                summary="商业平价 $0.0736/kWh · MD $5.27/kW·月 (最低消费 RM1,000/月)",
                source_note="Sabah Electricity (SESB) 官方Tariff CM2 Medium Voltage General Commercial",
                location_hint=my_bki,
                tariff=_my_tariff([], 0.324, 0.324, 23.2, "all", ef=0.58),
            ),
            _rec(
                id="my_sesb_sabah_id2_ind",
                country_code="MY",
                country="马来西亚 Malaysia",
                region="沙巴 Sabah (亚庇)",
                utility="SESB",
                tariff_code="Tariff ID2",
                name="SESB 沙巴中压工业电价 (Tariff ID2)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV",
                local_currency="MYR",
                fx_local_per_usd=my_fx,
                local_rate_summary="电度 26.80 sen/kWh · MD 21.75 RM/kW·月",
                summary="工业平价 $0.0609/kWh · MD $4.94/kW·月 (最低消费 RM1,000/月)",
                source_note="Sabah Electricity (SESB) 官方Tariff ID2 Medium Voltage General Industrial",
                location_hint=my_bki,
                tariff=_my_tariff([], 0.268, 0.268, 21.75, "all", ef=0.58),
            ),
        ]
    )

    # =========================================================================
    # 4. INDONESIA (ID) - FX reference 16,000 IDR/USD (5 templates)
    # =========================================================================
    id_fx = 16000.0
    id_jkt = {"lat": -6.209, "lon": 106.846, "timezone": "Asia/Jakarta"}
    id_bks = {"lat": -6.301, "lon": 107.299, "timezone": "Asia/Jakarta"}
    id_sby = {"lat": -7.257, "lon": 112.752, "timezone": "Asia/Jakarta"}
    id_clg = {"lat": -6.002, "lon": 106.011, "timezone": "Asia/Jakarta"}

    def _id_tariff(wbp_idr: float, lwbp_idr: float, is_kva: bool) -> Dict[str, Any]:
        wbp_usd = round(wbp_idr / id_fx, 4)
        lwbp_usd = round(lwbp_idr / id_fx, 4)
        if abs(wbp_idr - lwbp_idr) < 1e-3:
            seasons, tou_rates = _make_flat_tou("AllYear_PLN", lwbp_usd)
        else:
            seasons, tou_rates = _make_single_season_tou(
                "AllYear_PLN",
                [17, 18, 19, 20, 21],
                [],
                (wbp_usd, lwbp_usd, lwbp_usd),
                [17, 18, 19, 20, 21],
                [],
                (wbp_usd, lwbp_usd, lwbp_usd),
            )
        return {
            "billing_demand_unit": "kVA" if is_kva else "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 0.0,
            "contract_min_demand_kva": 250.0 if is_kva else 0.0,
            "ratchet_ratio": 0.0,
            "ratchet_lookback_months": 0,
            "seasons": seasons,
            "tou_energy_rates": tou_rates,
            "demand_charges": [],
            "export_feedin_rate_per_kwh": 0.0,
            "grid_escalation_pct": 0.03,
            "grid_emission_factor_kg_per_kwh": 0.78,
        }

    records.extend(
        [
            _rec(
                id="id_pln_b2_lv_com",
                country_code="ID",
                country="印度尼西亚 Indonesia",
                region="爪哇-巴厘 / 全国 PLN",
                utility="PT PLN",
                tariff_code="B-2 / TR",
                name="PLN B-2/TR 非补贴低压商业电价 (6.6–200 kVA)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="6.6–200 kVA (220/380V)",
                local_currency="IDR",
                fx_local_per_usd=id_fx,
                local_rate_summary="平价 1,444.70 IDR/kWh · 零逆流上网",
                summary="商业平价 $0.0903/kWh · 1 USD = 16,000 IDR",
                source_note="印尼Permen ESDM 7/2024 Tariff Adjustment (2024-2026冻结执行) · Permen ESDM 2/2024禁止余电上网补贴",
                location_hint=id_jkt,
                tariff=_id_tariff(1444.70, 1444.70, False),
            ),
            _rec(
                id="id_pln_b3_mv_com",
                country_code="ID",
                country="印度尼西亚 Indonesia",
                region="爪哇-巴厘 / 全国 PLN",
                utility="PT PLN",
                tariff_code="B-3 / TM",
                name="PLN B-3/TM 中压大型商业 WBP/LWBP (>200 kVA)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc=">200 kVA (20 kV)",
                local_currency="IDR",
                fx_local_per_usd=id_fx,
                local_rate_summary="WBP(17-22h, K=1.4) 1,450.09 / LWBP 1,035.78 IDR/kWh",
                summary="晚高峰 WBP $0.0906 / 平谷 LWBP $0.0647/kWh · kVA最低40h",
                source_note="PLN B-3/TM (ESDM 7/2024)：LWBP 1,035.78 IDR；K=1.4；PF<0.85另收无功罚金Rp 1,114.74/kVArh",
                location_hint=id_jkt,
                enable_kva_demand=True,
                tariff=_id_tariff(1450.09, 1035.78, True),
            ),
            _rec(
                id="id_pln_i3_mv_ind",
                country_code="ID",
                country="印度尼西亚 Indonesia",
                region="西爪哇 勿加泗/卡拉旺",
                utility="PT PLN",
                tariff_code="I-3 / TM (K=1.4)",
                name="PLN I-3/TM 中压工业 WBP/LWBP (>200 kVA, K=1.4)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc=">200 kVA (20 kV)",
                local_currency="IDR",
                fx_local_per_usd=id_fx,
                local_rate_summary="WBP(17-22h, K=1.4) 1,450.09 / LWBP 1,035.78 IDR/kWh",
                summary="晚高峰 WBP $0.0906 / LWBP $0.0647/kWh · 零逆流 (kVA)",
                source_note="PLN I-3/TM (ESDM 7/2024)：LWBP 1,035.78 IDR；K=1.4；最低40h Rekening Min及kVArh 1,114.74条款",
                location_hint=id_bks,
                enable_kva_demand=True,
                tariff=_id_tariff(1450.09, 1035.78, True),
            ),
            _rec(
                id="id_pln_i3_mv_ind_k15",
                country_code="ID",
                country="印度尼西亚 Indonesia",
                region="东爪哇 泗水 / 外岛工业区",
                utility="PT PLN",
                tariff_code="I-3 / TM (K=1.5)",
                name="PLN I-3/TM 中压工业区域系数 K=1.5 (>200 kVA)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc=">200 kVA (20 kV)",
                local_currency="IDR",
                fx_local_per_usd=id_fx,
                local_rate_summary="WBP(17-22h, K=1.5) 1,553.67 / LWBP 1,035.78 IDR/kWh",
                summary="晚高峰 WBP $0.0971 / LWBP $0.0647/kWh · 区域尖峰倍率 K=1.5",
                source_note="PLN I-3/TM 外岛/紧平衡区域系数 K=1.5 (ESDM公式 K∈[1.4, 2.0]) · 零逆流",
                location_hint=id_sby,
                enable_kva_demand=True,
                tariff=_id_tariff(1553.67, 1035.78, True),
            ),
            _rec(
                id="id_pln_i4_hv_ind",
                country_code="ID",
                country="印度尼西亚 Indonesia",
                region="万丹 芝勒贡重工业区",
                utility="PT PLN",
                tariff_code="I-4 / TT",
                name="PLN I-4/TT 高压特大型工业电价 (≥30 MVA)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="≥30 MVA (150 kV)",
                local_currency="IDR",
                fx_local_per_usd=id_fx,
                local_rate_summary="全天平价 996.74 IDR/kWh · 高压直供",
                summary="重工业高压 $0.0623/kWh (996.74 IDR/kWh) · 零逆流",
                source_note="印尼Permen ESDM 7/2024 I-4/TT 统一基准电价 996.74 IDR/kWh (≥30,000 kVA)",
                location_hint=id_clg,
                enable_kva_demand=True,
                tariff=_id_tariff(996.74, 996.74, True),
            ),
        ]
    )

    # =========================================================================
    # 5. VIETNAM (VN) - FX reference 25,500 VND/USD, Decision 1279/QD-BCT (7 templates)
    # =========================================================================
    vn_fx = 25500.0
    vn_hcmc = {"lat": 10.823, "lon": 106.630, "timezone": "Asia/Ho_Chi_Minh"}
    vn_bd = {"lat": 10.980, "lon": 106.652, "timezone": "Asia/Ho_Chi_Minh"}
    vn_bn = {"lat": 21.186, "lon": 106.076, "timezone": "Asia/Ho_Chi_Minh"}
    vn_hn = {"lat": 21.028, "lon": 105.854, "timezone": "Asia/Ho_Chi_Minh"}
    vn_dn = {"lat": 16.054, "lon": 108.202, "timezone": "Asia/Ho_Chi_Minh"}

    def _vn_tou(peak_vnd: int, norm_vnd: int, off_vnd: int) -> Dict[str, Any]:
        pk_u = round(peak_vnd / vn_fx, 4)
        nm_u = round(norm_vnd / vn_fx, 4)
        of_u = round(off_vnd / vn_fx, 4)
        # Official EVN: Mon-Sat Peak 09:30-11:30 & 17:00-20:00 -> [10,11,17,18,19];
        # Normal 04:00-09:30, 11:30-17:00, 20:00-22:00 -> [4,5,6,7,8,9,12,13,14,15,16,20,21];
        # Sunday: no Peak, Normal [4..21], Off-peak [22..3]
        seasons, tou_rates = _make_single_season_tou(
            "AllYear_EVN",
            [10, 11, 17, 18, 19],
            [4, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16, 20, 21],
            (pk_u, nm_u, of_u),
            [],
            list(range(4, 22)),
            (nm_u, nm_u, of_u),
        )
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 0.0,
            "contract_min_demand_kva": 0.0,
            "ratchet_ratio": 0.0,
            "ratchet_lookback_months": 0,
            "seasons": seasons,
            "tou_energy_rates": tou_rates,
            "demand_charges": [],
            "export_feedin_rate_per_kwh": 0.0,
            "grid_escalation_pct": 0.035,
            "grid_emission_factor_kg_per_kwh": 0.68,
        }

    records.extend(
        [
            _rec(
                id="vn_evn_ind_110kv",
                country_code="VN",
                country="越南 Vietnam",
                region="北部工业区 (北宁/海防)",
                utility="EVN",
                tariff_code="1279 生产 ≥110kV",
                name="EVN 工业生产高压三段 TOU (≥110 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="≥110 kV",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 3,266 / 平 1,811 / 谷 1,146 VND/kWh · 单一部制无需量费",
                summary="峰 $0.1281 / 平 $0.0710 / 谷 $0.0449/kWh (1 USD = 25,500 VND)",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月10日生效，不含8%/10% VAT，单一电量电价)",
                location_hint=vn_bn,
                tariff=_vn_tou(3266, 1811, 1146),
            ),
            _rec(
                id="vn_evn_ind_22_110kv",
                country_code="VN",
                country="越南 Vietnam",
                region="南部工业区 (平阳/胡志明)",
                utility="EVN",
                tariff_code="1279 生产 22–110kV",
                name="EVN 工业生产中压三段 TOU (22 kV – <110 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="22 kV – <110 kV",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 3,398 / 平 1,833 / 谷 1,190 VND/kWh · 零逆流自发自用",
                summary="峰 $0.1333 / 平 $0.0719 / 谷 $0.0467/kWh · 工业园最常见电压等级",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月生效，22kV–110kV制造业标准费率，不含VAT)",
                location_hint=vn_bd,
                tariff=_vn_tou(3398, 1833, 1190),
            ),
            _rec(
                id="vn_evn_ind_6_22kv",
                country_code="VN",
                country="越南 Vietnam",
                region="全国 EVN",
                utility="EVN",
                tariff_code="1279 生产 6–22kV",
                name="EVN 工业生产中压三段 TOU (6 kV – <22 kV)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="6 kV – <22 kV",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 3,467 / 平 1,870 / 谷 1,234 VND/kWh",
                summary="峰 $0.1360 / 平 $0.0733 / 谷 $0.0484/kWh",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月生效，6–22 kV制造业，不含VAT)",
                location_hint=vn_hcmc,
                tariff=_vn_tou(3467, 1870, 1234),
            ),
            _rec(
                id="vn_evn_ind_lv",
                country_code="VN",
                country="越南 Vietnam",
                region="全国 EVN",
                utility="EVN",
                tariff_code="1279 生产 <6kV",
                name="EVN 工业生产低压三段 TOU (<6 kV)",
                customer_class="industrial",
                voltage_level="LV",
                voltage_desc="<6 kV (0.4 kV)",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 3,640 / 平 1,987 / 谷 1,300 VND/kWh",
                summary="峰 $0.1427 / 平 $0.0779 / 谷 $0.0510/kWh",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月生效，<6 kV制造业，不含VAT)",
                location_hint=vn_hn,
                tariff=_vn_tou(3640, 1987, 1300),
            ),
            _rec(
                id="vn_evn_com_22kv",
                country_code="VN",
                country="越南 Vietnam",
                region="南部商业中心 (胡志明)",
                utility="EVN",
                tariff_code="1279 商业 ≥22kV",
                name="EVN 商业服务中压三段 TOU (≥22 kV)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="≥22 kV",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 5,025 / 平 2,887 / 谷 1,609 VND/kWh",
                summary="峰 $0.1971 / 平 $0.1132 / 谷 $0.0631/kWh · 峰谷价差极高",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月生效，商业/酒店/写字楼 ≥22kV，不含VAT)",
                location_hint=vn_hcmc,
                tariff=_vn_tou(5025, 2887, 1609),
            ),
            _rec(
                id="vn_evn_com_6_22kv",
                country_code="VN",
                country="越南 Vietnam",
                region="北部商业中心 (河内)",
                utility="EVN",
                tariff_code="1279 商业 6–22kV",
                name="EVN 商业服务中压三段 TOU (6 kV – <22 kV)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="6 kV – <22 kV",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 5,202 / 平 3,108 / 谷 1,829 VND/kWh",
                summary="峰 $0.2040 / 平 $0.1219 / 谷 $0.0717/kWh",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月生效，商业服务 6–22kV，不含VAT)",
                location_hint=vn_hn,
                tariff=_vn_tou(5202, 3108, 1829),
            ),
            _rec(
                id="vn_evn_com_lv",
                country_code="VN",
                country="越南 Vietnam",
                region="中部商业 (岘港 / 全国)",
                utility="EVN",
                tariff_code="1279 商业 <6kV",
                name="EVN 商业服务低压三段 TOU (<6 kV)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="<6 kV (0.4 kV)",
                local_currency="VND",
                fx_local_per_usd=vn_fx,
                local_rate_summary="峰 5,422 / 平 3,152 / 谷 1,918 VND/kWh",
                summary="峰 $0.2126 / 平 $0.1236 / 谷 $0.0752/kWh",
                source_note="越南工贸部第1279/QĐ-BCT号决定 (2025年5月生效，商业服务 <6kV，不含VAT)",
                location_hint=vn_dn,
                tariff=_vn_tou(5422, 3152, 1918),
            ),
        ]
    )

    # =========================================================================
    # 6. JAPAN (JP) - FX reference 152.0 JPY/USD (6 templates across TEPCO/KEPCO/Kyushu)
    # =========================================================================
    jp_fx = 152.0
    jp_tokyo = {"lat": 35.676, "lon": 139.650, "timezone": "Asia/Tokyo"}
    jp_osaka = {"lat": 34.694, "lon": 135.502, "timezone": "Asia/Tokyo"}
    jp_fuk = {"lat": 33.590, "lon": 130.402, "timezone": "Asia/Tokyo"}

    def _jp_tariff(
        summer_jpy: float,
        other_jpy: float,
        basic_jpy: float,
        ratchet_ratio: float = 1.0,
        ratchet_lb: int = 11,
        export_jpy: float = 8.5,
    ) -> Dict[str, Any]:
        sm_u = round(summer_jpy / jp_fx, 4)
        ot_u = round(other_jpy / jp_fx, 4)
        dem_u = round(basic_jpy / jp_fx, 2)
        exp_u = round(export_jpy / jp_fx, 4)
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 1000.0,
            "contract_min_demand_kva": 50.0 if basic_jpy < 1500 else 500.0,
            "ratchet_ratio": ratchet_ratio,
            "ratchet_lookback_months": ratchet_lb,
            "seasons": [
                {"name": "Summer_JulSep", "months": [7, 8, 9]},
                {"name": "Other_OctJun", "months": [1, 2, 3, 4, 5, 6, 10, 11, 12]},
            ],
            "tou_energy_rates": {
                "Summer_JulSep": {
                    "weekday": {"peak_hours": [], "std_hours": [], "peak": sm_u, "std": sm_u, "offpeak": sm_u},
                    "weekend": {"peak_hours": [], "std_hours": [], "peak": sm_u, "std": sm_u, "offpeak": sm_u},
                },
                "Other_OctJun": {
                    "weekday": {"peak_hours": [], "std_hours": [], "peak": ot_u, "std": ot_u, "offpeak": ot_u},
                    "weekend": {"peak_hours": [], "std_hours": [], "peak": ot_u, "std": ot_u, "offpeak": ot_u},
                },
            },
            "demand_charges": [{"window_id": "basic_contract_kw", "rate_per_unit_month": dem_u, "active_hours": "all"}],
            "export_feedin_rate_per_kwh": exp_u,
            "grid_escalation_pct": 0.025,
            "grid_emission_factor_kg_per_kwh": 0.44,
        }

    jp_note = "含10%消费税官方基准电价（不含月度燃料费调整/JEPX市场调整及再エネ賦課金，1 USD = 152 JPY）"
    records.extend(
        [
            _rec(
                id="jp_tepco_lv_com",
                country_code="JP",
                country="日本 Japan",
                region="关东/东京 Kanto",
                utility="TEPCO (東京電力EP)",
                tariff_code="低圧電力 200V",
                name="TEPCO 东京低压动力电价 (低圧電力 200V)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="200V (<50 kW)",
                local_currency="JPY",
                fx_local_per_usd=jp_fx,
                local_rate_summary="基本 ¥1,071.00/kW·月 · 夏季 ¥13.20 / 其他 ¥12.16/kWh",
                summary="夏季 $0.0868 / 其他 $0.0800/kWh · 基本费 $7.05/kW·月",
                source_note=f"TEPCO Energy Partner 官方低圧電力标准费率；{jp_note}",
                location_hint=jp_tokyo,
                tariff=_jp_tariff(13.20, 12.16, 1071.0, ratchet_ratio=0.0, ratchet_lb=0, export_jpy=9.0),
            ),
            _rec(
                id="jp_tepco_hv_com",
                country_code="JP",
                country="日本 Japan",
                region="关东/东京 Kanto",
                utility="TEPCO (東京電力EP)",
                tariff_code="高圧電力 6.6kV",
                name="TEPCO 东京高压商业/工厂电价 (高圧 6.6kV · 100%实量棘轮)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="6.6 kV (50–2,000 kW)",
                local_currency="JPY",
                fx_local_per_usd=jp_fx,
                local_rate_summary="基本 ¥2,530/kW·月 · 夏季 ¥17.43 / 其他 ¥16.56/kWh (实量制)",
                summary="夏季 $0.1147 / 其他 $0.1089/kWh · 12月100%需量棘轮 $16.64/kW",
                source_note=f"TEPCO 高圧ベーシックプラン (2025-2026过网调价基准范围¥2,530–3,030/kW)；{jp_note}",
                location_hint=jp_tokyo,
                tariff=_jp_tariff(17.43, 16.56, 2530.0),
            ),
            _rec(
                id="jp_tepco_ehv_ind",
                country_code="JP",
                country="日本 Japan",
                region="关东/东京 Kanto",
                utility="TEPCO (東京電力EP)",
                tariff_code="特別高圧 ≥20kV",
                name="TEPCO 东京特别高压大工业/AIDC电价 (≥20 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="20 / 22 / 66 kV+",
                local_currency="JPY",
                fx_local_per_usd=jp_fx,
                local_rate_summary="基本 ¥2,980/kW·月 · 夏季 ¥15.27 / 其他 ¥15.22/kWh",
                summary="夏季 $0.1005 / 其他 $0.1001/kWh · 100%实量棘轮 $19.61/kW",
                source_note=f"TEPCO 特別高圧标准菜单 (基本¥2,980–3,160/kW, 电度¥15.22–15.27/kWh)；{jp_note}",
                location_hint=jp_tokyo,
                tariff=_jp_tariff(15.27, 15.22, 2980.0),
            ),
            _rec(
                id="jp_kepco_hv_com",
                country_code="JP",
                country="日本 Japan",
                region="关西/大阪 Kansai",
                utility="KEPCO (関西電力)",
                tariff_code="高圧電力 6.6kV",
                name="KEPCO 关西高压工商业电价 (高圧 6.6kV)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="6.6 kV (50–2,000 kW)",
                local_currency="JPY",
                fx_local_per_usd=jp_fx,
                local_rate_summary="基本 ¥2,350/kW·月 · 夏季 ¥16.78 / 其他 ¥16.48/kWh",
                summary="夏季 $0.1104 / 其他 $0.1084/kWh · 100%实量棘轮 $15.46/kW",
                source_note=f"関西電力 高圧标准菜单 (2025基准¥2,350–2,850/kW, ¥16.48–16.78/kWh)；{jp_note}",
                location_hint=jp_osaka,
                tariff=_jp_tariff(16.78, 16.48, 2350.0),
            ),
            _rec(
                id="jp_kepco_ehv_ind",
                country_code="JP",
                country="日本 Japan",
                region="关西/大阪 Kansai",
                utility="KEPCO (関西電力)",
                tariff_code="特別高圧電力A",
                name="KEPCO 关西特别高压工业电价 (特別高圧A 20–70 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="20 / 30 / 70 kV",
                local_currency="JPY",
                fx_local_per_usd=jp_fx,
                local_rate_summary="基本 ¥1,944/kW·月 · 夏季 ¥17.56 / 其他 ¥16.59/kWh",
                summary="夏季 $0.1155 / 其他 $0.1091/kWh · 100%实量棘轮 $12.79/kW",
                source_note=f"関西電力 官方特別高圧電力A基准费率；{jp_note}",
                location_hint=jp_osaka,
                tariff=_jp_tariff(17.56, 16.59, 1944.0),
            ),
            _rec(
                id="jp_kyushu_ehv_ind",
                country_code="JP",
                country="日本 Japan",
                region="九州/福冈 Kyushu",
                utility="Kyushu EPCO (九州電力)",
                tariff_code="特別高圧 ≥20kV",
                name="九州电力 特别高压工业电价 (高光伏渗透区)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc="≥20 kV",
                local_currency="JPY",
                fx_local_per_usd=jp_fx,
                local_rate_summary="基本 ¥2,840/kW·月 · 基准电度 ¥14.82/kWh",
                summary="全季基准 $0.0975/kWh · 100%实量棘轮 $18.68/kW",
                source_note=f"九州電力 特別高圧标准基准 (¥2,840/kW, ¥14.82/kWh)；{jp_note}",
                location_hint=jp_fuk,
                tariff=_jp_tariff(14.82, 14.82, 2840.0, export_jpy=6.5),
            ),
        ]
    )

    # =========================================================================
    # 7. MYANMAR (MM) - Commercial FX ref 3,500 MMK/USD (3 templates)
    # =========================================================================
    mm_fx = 3500.0
    mm_ygn = {"lat": 16.841, "lon": 96.174, "timezone": "Asia/Yangon"}
    mm_mdl = {"lat": 21.959, "lon": 96.089, "timezone": "Asia/Yangon"}
    mm_thl = {"lat": 16.678, "lon": 96.265, "timezone": "Asia/Yangon"}

    def _mm_tiered_tariff(base_mmk: float, blocks: Optional[List[Dict[str, float]]]) -> Dict[str, Any]:
        base_usd = round(base_mmk / mm_fx, 4)
        seasons, tou_rates = _make_flat_tou("AllYear_MM", base_usd)
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 0.0,
            "contract_min_demand_kva": 0.0,
            "ratchet_ratio": 0.0,
            "ratchet_lookback_months": 0,
            "seasons": seasons,
            "tou_energy_rates": tou_rates,
            "demand_charges": [],
            "tiered_energy_blocks": blocks,
            "export_feedin_rate_per_kwh": 0.0,
            "grid_escalation_pct": 0.04,
            "grid_emission_factor_kg_per_kwh": 0.42,
        }

    mm_std_blocks = [
        {"up_to_kwh": 5000.0, "multiplier": 1.0},
        {"up_to_kwh": 20000.0, "multiplier": 1.6},
        {"up_to_kwh": 1000000000.0, "multiplier": 2.0},
    ]

    records.extend(
        [
            _rec(
                id="mm_yesc_yangon_std_ind",
                country_code="MM",
                country="缅甸 Myanmar",
                region="仰光 YESC",
                utility="YESC / MOEP",
                tariff_code="MOEP 2024 非居民3档",
                name="仰光 YESC 工业标准3档阶梯电价 (常规电网)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV (非居民常规)",
                local_currency="MMK",
                fx_local_per_usd=mm_fx,
                local_rate_summary="1–5k度 250 / 5k–20k度 400 / >20k度 500 MMK/kWh",
                summary="3档阶梯 $0.0714 / $0.1143 / $0.1429/kWh (按商业参考汇率3,500 MMK/USD)",
                source_note="缅甸电力部 MOEP 2024年9月1日起官方非居民阶梯电价：250/400/500 MMK/kWh (央行官方牌价2,100 MMK/USD)",
                location_hint=mm_ygn,
                tariff=_mm_tiered_tariff(250.0, mm_std_blocks),
            ),
            _rec(
                id="mm_mesc_mandalay_std_com",
                country_code="MM",
                country="缅甸 Myanmar",
                region="曼德勒 MESC",
                utility="MESC / MOEP",
                tariff_code="MOEP 2024 商业3档",
                name="曼德勒 MESC 商业标准3档阶梯电价 (常规电网)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="0.4–11 kV (非居民常规)",
                local_currency="MMK",
                fx_local_per_usd=mm_fx,
                local_rate_summary="1–5k度 250 / 5k–20k度 400 / >20k度 500 MMK/kWh",
                summary="3档阶梯 $0.0714 / $0.1143 / $0.1429/kWh · 常规限电园区需配柴储备电",
                source_note="缅甸电力部 MOEP 2024年9月1日全国非居民3档费率 (1–5,000 / 5,001–20,000 / >20,001 kWh)",
                location_hint=mm_mdl,
                tariff=_mm_tiered_tariff(250.0, mm_std_blocks),
            ),
            _rec(
                id="mm_moep_lng_24h_ind",
                country_code="MM",
                country="缅甸 Myanmar",
                region="仰光迪洛瓦经济特区 Thilawa SEZ",
                utility="MOEP / YESC",
                tariff_code="Notification 89/2026 LNG",
                name="MOEP 24h不间断 LNG专线工业电价 (经济费率)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="11 / 33 kV (24h专线)",
                local_currency="MMK",
                fx_local_per_usd=mm_fx,
                local_rate_summary="统一平价 900 MMK/kWh (24h不断电 LNG专项供电)",
                summary="专线平价 $0.2571/kWh (900 MMK/kWh) · 替代高价柴油发电基准",
                source_note="缅甸MOEP第89/2026号公告 (2026年2月1日生效)：工业区自愿选择24小时LNG供电执行900 MMK/kWh",
                location_hint=mm_thl,
                tariff=_mm_tiered_tariff(900.0, None),
            ),
        ]
    )

    # =========================================================================
    # 8. CAMBODIA (KH) - Official USD-pegged rates (5 templates)
    # =========================================================================
    kh_pp = {"lat": 11.556, "lon": 104.928, "timezone": "Asia/Phnom_Penh"}
    kh_shv = {"lat": 10.625, "lon": 103.523, "timezone": "Asia/Phnom_Penh"}
    kh_sr = {"lat": 13.363, "lon": 103.856, "timezone": "Asia/Phnom_Penh"}

    def _kh_tariff(
        rate_day_usd: float, rate_night_usd: Optional[float] = None
    ) -> Dict[str, Any]:
        if rate_night_usd is None:
            seasons, tou_rates = _make_flat_tou("AllYear_EDC", rate_day_usd)
        else:
            # 07:00-21:00 Mon-Sat day/peak vs 21:00-07:00 & Sun off-peak
            seasons, tou_rates = _make_single_season_tou(
                "AllYear_EDC",
                list(range(7, 21)),
                [],
                (rate_day_usd, rate_night_usd, rate_night_usd),
                [],
                [],
                (rate_night_usd, rate_night_usd, rate_night_usd),
            )
        return {
            "billing_demand_unit": "kW",
            "grid_import_limit_kw": 5000.0,
            "grid_export_limit_kw": 0.0,
            "contract_min_demand_kva": 0.0,
            "ratchet_ratio": 0.0,
            "ratchet_lookback_months": 0,
            "seasons": seasons,
            "tou_energy_rates": tou_rates,
            "demand_charges": [],
            "export_feedin_rate_per_kwh": 0.0,
            "grid_escalation_pct": 0.03,
            "grid_emission_factor_kg_per_kwh": 0.65,
        }

    records.extend(
        [
            _rec(
                id="kh_edc_hv_ind",
                country_code="KH",
                country="柬埔寨 Cambodia",
                region="金边 / 主干变电站 Phnom Penh",
                utility="EDC",
                tariff_code="EAC HV >35kV",
                name="EDC 高压大工业变电站直供电价 (>35 kV / 115 kV)",
                customer_class="industrial",
                voltage_level="HV",
                voltage_desc=">35 kV / 115 kV",
                local_currency="USD",
                fx_local_per_usd=1.0,
                local_rate_summary="$0.125/kWh 官价美金结算 (范围 $0.124–$0.126/kWh)",
                summary="高压大工业 $0.1250/kWh · EAC标准美元电价",
                source_note="柬埔寨EAC / EDC官方高压大用户费率 ($0.124–$0.126/kWh)；若自建光伏并网受EAC Decision 101补偿条款约束",
                location_hint=kh_pp,
                tariff=_kh_tariff(0.1250),
            ),
            _rec(
                id="kh_edc_mv_ind",
                country_code="KH",
                country="柬埔寨 Cambodia",
                region="西哈努克港 / 特区 SEZ",
                utility="EDC",
                tariff_code="EAC MV Ind 22kV TOU",
                name="EDC 中压工业园区 TOU 电价 (22 kV, 变电站侧)",
                customer_class="industrial",
                voltage_level="MV",
                voltage_desc="22 kV (工业/经济特区)",
                local_currency="USD",
                fx_local_per_usd=1.0,
                local_rate_summary="日间(07-21h) $0.1545 / 夜间及周日 $0.1370/kWh",
                summary="日间 $0.1545 / 夜间 $0.1370/kWh · 官价美元直接结算",
                source_note="柬埔寨EAC / EDC 22kV中压变电站直供基准 ($0.1545/kWh) 与工业TOU错峰折扣价 ($0.1370/kWh)",
                location_hint=kh_shv,
                tariff=_kh_tariff(0.1545, 0.1370),
            ),
            _rec(
                id="kh_edc_mv_com",
                country_code="KH",
                country="柬埔寨 Cambodia",
                region="金边 Phnom Penh",
                utility="EDC",
                tariff_code="EAC MV Com 22kV",
                name="EDC 中压大型商业/办公电价 (22 kV 配网)",
                customer_class="commercial",
                voltage_level="MV",
                voltage_desc="22 kV (配网线接入)",
                local_currency="USD",
                fx_local_per_usd=1.0,
                local_rate_summary="$0.1720/kWh 官价美金结算",
                summary="中压商业平价 $0.1720/kWh · 适合商场/酒店/写字楼",
                source_note="柬埔寨EAC / EDC 中压商业配网接入标准电价 ($0.172/kWh)",
                location_hint=kh_pp,
                tariff=_kh_tariff(0.1720),
            ),
            _rec(
                id="kh_edc_lv_com_own_tx",
                country_code="KH",
                country="柬埔寨 Cambodia",
                region="金边 Phnom Penh",
                utility="EDC",
                tariff_code="EAC LV 自备变",
                name="EDC 低压工商业 (用户自备专变 <600V)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="<600V (用户自备变压器)",
                local_currency="USD",
                fx_local_per_usd=1.0,
                local_rate_summary="$0.1760/kWh 官价美金结算",
                summary="用户专变低压 $0.1760/kWh",
                source_note="柬埔寨EAC / EDC 低压计量 (用户自备变压器 Meter on Consumer TX: $0.176/kWh)",
                location_hint=kh_pp,
                tariff=_kh_tariff(0.1760),
            ),
            _rec(
                id="kh_edc_lv_com_edc_tx",
                country_code="KH",
                country="柬埔寨 Cambodia",
                region="暹粒 / 省会城市",
                utility="EDC",
                tariff_code="EAC LV EDC公变",
                name="EDC 低压工商业 (EDC公变计量 <600V)",
                customer_class="commercial",
                voltage_level="LV",
                voltage_desc="<600V (EDC公用变压器)",
                local_currency="USD",
                fx_local_per_usd=1.0,
                local_rate_summary="$0.1840/kWh 官价美金结算",
                summary="公变低压工商业 $0.1840/kWh · 光储替代经济性突出",
                source_note="柬埔寨EAC / EDC 低压计量 (EDC公用变压器 Meter on EDC TX: $0.184/kWh)",
                location_hint=kh_sr,
                tariff=_kh_tariff(0.1840),
            ),
        ]
    )

    return records


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tariffs (
            id TEXT PRIMARY KEY,
            country_code TEXT NOT NULL,
            country TEXT NOT NULL,
            region TEXT NOT NULL,
            utility TEXT NOT NULL,
            tariff_code TEXT NOT NULL,
            name TEXT NOT NULL,
            customer_class TEXT NOT NULL,
            voltage_level TEXT NOT NULL,
            voltage_desc TEXT NOT NULL,
            currency TEXT NOT NULL,
            local_currency TEXT NOT NULL,
            fx_local_per_usd REAL NOT NULL,
            local_rate_summary TEXT NOT NULL,
            summary TEXT NOT NULL,
            source_note TEXT NOT NULL,
            enable_kva_demand INTEGER NOT NULL,
            location_hint_json TEXT NOT NULL,
            tariff_json TEXT NOT NULL,
            is_builtin INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0
        )
        """
    )


def init_tariff_db(force: bool = False) -> None:
    """Create or upgrade the authoritative built-in SQLite tariff database."""
    BUILTIN_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    need_seed = force or (not BUILTIN_DB_PATH.exists())
    if not need_seed:
        try:
            with sqlite3.connect(str(BUILTIN_DB_PATH)) as conn:
                row = conn.execute("SELECT value FROM meta WHERE key = 'seed_version'").fetchone()
                if not row or row[0] != SEED_VERSION:
                    need_seed = True
        except sqlite3.Error:
            need_seed = True

    if need_seed:
        records = _build_builtin_tariffs()
        with sqlite3.connect(str(BUILTIN_DB_PATH)) as conn:
            _ensure_table(conn)
            conn.execute("DELETE FROM tariffs WHERE is_builtin = 1")
            for idx, r in enumerate(records):
                conn.execute(
                    """
                    INSERT OR REPLACE INTO tariffs (
                        id, country_code, country, region, utility, tariff_code, name,
                        customer_class, voltage_level, voltage_desc, currency,
                        local_currency, fx_local_per_usd, local_rate_summary, summary,
                        source_note, enable_kva_demand, location_hint_json, tariff_json,
                        is_builtin, sort_order
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        r["id"],
                        r["country_code"],
                        r["country"],
                        r["region"],
                        r["utility"],
                        r["tariff_code"],
                        r["name"],
                        r["customer_class"],
                        r["voltage_level"],
                        r["voltage_desc"],
                        r["currency"],
                        r["local_currency"],
                        r["fx_local_per_usd"],
                        r["local_rate_summary"],
                        r["summary"],
                        r["source_note"],
                        1 if r["enable_kva_demand"] else 0,
                        json.dumps(r["location_hint"], ensure_ascii=False),
                        json.dumps(r["tariff"], ensure_ascii=False),
                        idx,
                    ),
                )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('seed_version', ?)",
                (SEED_VERSION,),
            )
            conn.commit()


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "country_code": row["country_code"],
        "country": row["country"],
        "region": row["region"],
        "utility": row["utility"],
        "tariff_code": row["tariff_code"],
        "name": row["name"],
        "customer_class": row["customer_class"],
        "voltage_level": row["voltage_level"],
        "voltage_desc": row["voltage_desc"],
        "currency": row["currency"],
        "local_currency": row["local_currency"],
        "fx_local_per_usd": float(row["fx_local_per_usd"]),
        "local_rate_summary": row["local_rate_summary"],
        "summary": row["summary"],
        "source_note": row["source_note"],
        "enable_kva_demand": bool(row["enable_kva_demand"]),
        "location_hint": json.loads(row["location_hint_json"]),
        "tariff": json.loads(row["tariff_json"]),
        "is_builtin": bool(row["is_builtin"]),
    }


def _read_all_rows(include_custom: bool = True) -> List[Dict[str, Any]]:
    init_tariff_db()
    items: List[Dict[str, Any]] = []
    with sqlite3.connect(str(BUILTIN_DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM tariffs ORDER BY sort_order ASC, id ASC").fetchall()
        items.extend(_row_to_dict(r) for r in rows)

    if include_custom and CUSTOM_DB_PATH.exists():
        try:
            with sqlite3.connect(str(CUSTOM_DB_PATH)) as conn:
                conn.row_factory = sqlite3.Row
                _ensure_table(conn)
                c_rows = conn.execute("SELECT * FROM tariffs ORDER BY sort_order ASC, id ASC").fetchall()
                existing_ids = {it["id"] for it in items}
                for r in c_rows:
                    d = _row_to_dict(r)
                    if d["id"] not in existing_ids:
                        items.append(d)
        except sqlite3.Error:
            pass
    return items


def query_tariffs(
    country_code: Optional[str] = None,
    region: Optional[str] = None,
    customer_class: Optional[str] = None,
    voltage_level: Optional[str] = None,
    q: Optional[str] = None,
    include_custom: bool = True,
) -> Dict[str, Any]:
    """Filter tariff database records and compute facet counts."""
    all_items = _read_all_rows(include_custom=include_custom)

    country_counts: Dict[Tuple[str, str], int] = {}
    for it in all_items:
        key = (it["country_code"], it["country"])
        country_counts[key] = country_counts.get(key, 0) + 1

    countries_facet = [
        {"country_code": cc, "country": cname, "count": cnt}
        for (cc, cname), cnt in country_counts.items()
    ]

    filtered: List[Dict[str, Any]] = []
    q_low = (q or "").strip().lower()
    for it in all_items:
        if country_code and it["country_code"].upper() != country_code.strip().upper():
            continue
        if region and region.strip().lower() not in it["region"].lower():
            continue
        if customer_class and it["customer_class"] != customer_class.strip().lower():
            continue
        if voltage_level and it["voltage_level"].upper() != voltage_level.strip().upper():
            continue
        if q_low:
            hay = " ".join(
                [
                    it["country"],
                    it["country_code"],
                    it["region"],
                    it["utility"],
                    it["tariff_code"],
                    it["name"],
                    it["voltage_desc"],
                    it["local_rate_summary"],
                    it["summary"],
                    it["source_note"],
                ]
            ).lower()
            if q_low not in hay:
                continue
        filtered.append(it)

    return {
        "items": filtered,
        "total": len(filtered),
        "all_total": len(all_items),
        "facets": {
            "countries": countries_facet,
            "voltage_levels": ["HV", "MV", "LV"],
            "customer_classes": ["industrial", "commercial"],
        },
    }


def save_custom_tariff(item: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and persist a custom tariff template into the SQLite custom database."""
    CUSTOM_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    tariff_validated = TariffConfig.model_validate(item["tariff"]).model_dump()
    tid = str(item.get("id") or "").strip() or f"custom_{int(abs(hash(json.dumps(tariff_validated))) % 10**9)}"
    country = str(item.get("country") or "自定义国家").strip()
    country_code = str(item.get("country_code") or "CUSTOM").strip().upper()[:8] or "CUSTOM"
    region = str(item.get("region") or "自定义地区").strip()
    utility = str(item.get("utility") or "Custom Utility").strip()
    tariff_code = str(item.get("tariff_code") or "Custom TOU").strip()
    name = str(item.get("name") or "自定义工商业分时电价").strip()
    customer_class = str(item.get("customer_class") or "industrial").strip().lower()
    if customer_class not in ("industrial", "commercial"):
        customer_class = "industrial"
    voltage_level = str(item.get("voltage_level") or "MV").strip().upper()
    if voltage_level not in ("HV", "MV", "LV"):
        voltage_level = "MV"
    voltage_desc = str(item.get("voltage_desc") or voltage_level).strip()
    currency = str(item.get("currency") or "USD").strip().upper()
    local_currency = str(item.get("local_currency") or currency).strip().upper()
    fx_val = float(item.get("fx_local_per_usd") or 1.0)
    summary = str(item.get("summary") or "").strip()
    local_rate_summary = str(item.get("local_rate_summary") or summary).strip()
    source_note = str(item.get("source_note") or "用户手动创建自定义电价模板").strip()
    enable_kva = bool(item.get("enable_kva_demand") or tariff_validated.get("billing_demand_unit") == "kVA")
    loc_hint = item.get("location_hint") or {"lat": 0.0, "lon": 0.0, "timezone": "UTC"}

    with sqlite3.connect(str(CUSTOM_DB_PATH)) as conn:
        _ensure_table(conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO tariffs (
                id, country_code, country, region, utility, tariff_code, name,
                customer_class, voltage_level, voltage_desc, currency,
                local_currency, fx_local_per_usd, local_rate_summary, summary,
                source_note, enable_kva_demand, location_hint_json, tariff_json,
                is_builtin, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 9999)
            """,
            (
                tid,
                country_code,
                country,
                region,
                utility,
                tariff_code,
                name,
                customer_class,
                voltage_level,
                voltage_desc,
                currency,
                local_currency,
                fx_val,
                local_rate_summary,
                summary,
                source_note,
                1 if enable_kva else 0,
                json.dumps(loc_hint, ensure_ascii=False),
                json.dumps(tariff_validated, ensure_ascii=False),
            ),
        )
        conn.commit()

    return {
        "id": tid,
        "country_code": country_code,
        "country": country,
        "region": region,
        "utility": utility,
        "tariff_code": tariff_code,
        "name": name,
        "customer_class": customer_class,
        "voltage_level": voltage_level,
        "voltage_desc": voltage_desc,
        "currency": currency,
        "local_currency": local_currency,
        "fx_local_per_usd": fx_val,
        "local_rate_summary": local_rate_summary,
        "summary": summary,
        "source_note": source_note,
        "enable_kva_demand": enable_kva,
        "location_hint": loc_hint,
        "tariff": tariff_validated,
        "is_builtin": False,
    }


def delete_custom_tariff(tariff_id: str) -> bool:
    """Delete a user-created custom tariff from SQLite custom DB."""
    if not CUSTOM_DB_PATH.exists():
        return False
    with sqlite3.connect(str(CUSTOM_DB_PATH)) as conn:
        _ensure_table(conn)
        cur = conn.execute("DELETE FROM tariffs WHERE id = ? AND is_builtin = 0", (tariff_id,))
        conn.commit()
        return cur.rowcount > 0
