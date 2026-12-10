"""Bilingual (ZH / EN) Commercial Feasibility Proposal Generator (Word .docx & PDF .pdf)."""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

CJK_FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\simhei.ttf"),
    Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
]
NAVY_RGB = RGBColor(15, 46, 77)
TEAL_RGB = RGBColor(13, 148, 104)


def _fmt_num(val: Any, digits: int = 2, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    try:
        num = float(val)
        if digits == 0:
            return f"{num:,.0f}{suffix}"
        return f"{num:,.{digits}f}{suffix}"
    except Exception:
        return str(val)


def _render_proposal_charts(
    summary: Dict[str, Any],
    monthly_prod: List[Dict[str, Any]],
    currency: str,
    lang: Literal["zh", "en"],
    chart_dir: Path,
) -> Dict[str, Path]:
    paths: Dict[str, Path] = {}

    # 1. Monthly Electric Production Stacked Bar Chart
    if monthly_prod:
        months = [f"M{r['month']}" for r in monthly_prod]
        pv_m = np.array([r.get("pv_used_mwh", 0.0) for r in monthly_prod])
        wind_m = np.array([r.get("wind_mwh", 0.0) for r in monthly_prod])
        dg_m = np.array([r.get("diesel_mwh", 0.0) for r in monthly_prod])
        grid_m = np.array([r.get("grid_imp_mwh", 0.0) for r in monthly_prod])
        load_m = np.array([r.get("load_total_mwh", 0.0) for r in monthly_prod])

        fig, ax = plt.subplots(figsize=(7.6, 3.3), dpi=180)
        x = np.arange(len(months))
        ax.bar(x, pv_m, label="光伏利用 PV" if lang == "zh" else "PV Used", color="#F59E0B")
        bot = pv_m.copy()
        if np.any(wind_m > 0.1):
            ax.bar(x, wind_m, bottom=bot, label="风电 Wind" if lang == "zh" else "Wind", color="#0D9488")
            bot = bot + wind_m
        ax.bar(x, dg_m, bottom=bot, label="柴发 Diesel" if lang == "zh" else "Diesel", color="#EA580C")
        bot = bot + dg_m
        ax.bar(x, grid_m, bottom=bot, label="市电 Grid" if lang == "zh" else "Grid Import", color="#1565A8")
        ax.plot(x, load_m, color="#0F172A", marker="o", linewidth=1.8, markersize=4, label="总负荷 Load" if lang == "zh" else "Total Load")

        ax.set_xticks(x)
        ax.set_xticklabels(months, fontsize=8.5)
        ax.set_ylabel("MWh / Month", fontsize=9)
        ax.set_title(
            "月度分电源发电结构与负荷需求 (MWh)" if lang == "zh" else "Monthly Electric Production & Load Profile (MWh)",
            fontsize=10.5,
            fontweight="bold",
            color="#0F2E4D",
        )
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.legend(loc="upper right", ncol=3, fontsize=7.5, frameon=True)
        fig.tight_layout()
        p_prod = chart_dir / "monthly_prod.png"
        fig.savefig(p_prod, dpi=180)
        plt.close(fig)
        paths["monthly_prod"] = p_prod

    # 2. 6-Dimension Utility Bill Comparison
    b = summary.get("bill_summary_base") or {}
    m = summary.get("bill_summary_mg") or {}
    cats = (
        ["电度电费", "基础需量", "分时需量", "棘轮追加", "kVA影响", "净账单"]
        if lang == "zh"
        else ["Energy", "Base Dem", "TOU Dem", "Ratchet", "kVA Imp", "Net Bill"]
    )
    keys = ["energy_buy_cost", "base_demand_cost", "tou_demand_cost", "ratchet_adder_cost", "pf_kva_impact_cost", "total_net_bill"]
    base_v = [float(b.get(k, 0.0)) / 1000.0 for k in keys]
    mg_v = [float(m.get(k, 0.0)) / 1000.0 for k in keys]

    fig, ax = plt.subplots(figsize=(7.6, 3.2), dpi=180)
    x = np.arange(len(cats))
    w = 0.36
    ax.bar(x - w / 2, base_v, width=w, label="原电网基准方案 Base Case" if lang == "zh" else "Base Case", color="#94A3B8")
    ax.bar(x + w / 2, mg_v, width=w, label="微电网方案 Proposed" if lang == "zh" else "Proposed Microgrid", color="#1565A8")
    ax.set_xticks(x)
    ax.set_xticklabels(cats, fontsize=8.5)
    ax.set_ylabel(f"k {currency} / yr", fontsize=9)
    ax.set_title(
        "首年六维电费账单对比 (千美元/年)" if lang == "zh" else f"Year-1 Utility Bill Breakdown Comparison (k {currency}/yr)",
        fontsize=10.5,
        fontweight="bold",
        color="#0F2E4D",
    )
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8)
    fig.tight_layout()
    p_bill = chart_dir / "bill_compare.png"
    fig.savefig(p_bill, dpi=180)
    plt.close(fig)
    paths["bill_compare"] = p_bill

    # 3. 20-Year Cashflow & Battery SOH Dual Panel
    fin = summary.get("financial_report") or {}
    cf_rows = fin.get("yearly_cashflows") or []
    ag_rows = summary.get("aging_trajectory") or []
    if cf_rows:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.1), dpi=180)
        yrs = [f"Y{r['year']}" for r in cf_rows]
        fcff = [float(r["fcff"]) / 1e6 for r in cf_rows]
        fcfe = [float(r["fcfe"]) / 1e6 for r in cf_rows]
        idx = np.arange(len(yrs))
        ax1.bar(idx - 0.18, fcff, width=0.35, color="#1565A8", label="FCFF")
        ax1.bar(idx + 0.18, fcfe, width=0.35, color="#0D9468", label="FCFE")
        ax1.set_xticks(idx[::2])
        ax1.set_xticklabels([yrs[i] for i in range(0, len(yrs), 2)], fontsize=7.5)
        ax1.set_ylabel(f"M {currency}", fontsize=8.5)
        ax1.set_title("20年税后现金流" if lang == "zh" else "20-Year Cash Flows", fontsize=9.5, fontweight="bold", color="#0F2E4D")
        ax1.grid(axis="y", linestyle="--", alpha=0.4)
        ax1.legend(fontsize=7.5)

        if ag_rows:
            ayrs = [r["year"] for r in ag_rows]
            soh = [float(r["soh_end"]) * 100.0 for r in ag_rows]
            ax2.plot(ayrs, soh, color="#0D9468", linewidth=2.0, marker="o", markersize=3)
            ax2.fill_between(ayrs, soh, 70.0, color="#0D9468", alpha=0.12)
            ax2.set_ylim(72, 102)
            ax2.set_xlabel("Year", fontsize=8.5)
            ax2.set_ylabel("SOH (%)", fontsize=8.5)
            ax2.set_title("电池雨流与日历老化 SOH" if lang == "zh" else "Battery Rainflow SOH Trajectory", fontsize=9.5, fontweight="bold", color="#0F2E4D")
            ax2.grid(linestyle="--", alpha=0.4)

        fig.tight_layout()
        p_cf = chart_dir / "cashflow_soh.png"
        fig.savefig(p_cf, dpi=180)
        plt.close(fig)
        paths["cashflow_soh"] = p_cf

    return paths


def _collect_sections_data(
    config: Dict[str, Any],
    summary: Dict[str, Any],
    lang: Literal["zh", "en"],
) -> Dict[str, Any]:
    meta = config.get("project_meta") or {}
    loc = meta.get("location") or {}
    curr = meta.get("currency", "USD")
    caps = summary.get("capacities") or {}
    fin = summary.get("financial_report") or {}
    kpis = summary.get("ems_kpis") or {}
    ta = summary.get("transient_audit") or {}
    fg = fin.get("foresight_gap") or {}
    inv = summary.get("invariants") or {}

    dg_units = caps.get("diesel_units_kw") or []
    bess_mod_txt = f" ({caps['bess_modules']} modules)" if caps.get("bess_modules") else ""

    if lang == "zh":
        cap_rows = [
            ["设备资产", "推荐装机规模", "工程关键指标 / 备注"],
            ["光伏阵列 (PV)", f"{_fmt_num(caps.get('pv_dc_kwp'), 0)} kWp DC / {_fmt_num(caps.get('pv_ac_kwac'), 0)} kWac", f"年发电利用 {_fmt_num(kpis.get('pv_used_kwh', 0) / 1000.0, 1)} MWh (弃光率 {_fmt_num(kpis.get('pv_curtail_pct'), 2)}%)"],
            ["风电机组 (Wind)", f"{_fmt_num(caps.get('wind_kw'), 0)} kW ({caps.get('wind_units', 0)} 台)", f"年风电消纳 {_fmt_num(kpis.get('wind_used_kwh', 0) / 1000.0, 1)} MWh"],
            ["储能与构网 PCS (BESS)", f"{_fmt_num(caps.get('bess_energy_kwh'), 0)} kWh{bess_mod_txt} / {_fmt_num(caps.get('bess_pcs_kw'), 0)} kW", f"年等效循环 {_fmt_num(kpis.get('bess_eq_cycles'), 1)} 次/年"],
            ["柴发 / 燃机备用池", f"{_fmt_num(caps.get('diesel_total_kw'), 0)} kW ({len(dg_units)} 台)", f"年发电 {_fmt_num(kpis.get('diesel_gen_kwh', 0) / 1000.0, 1)} MWh · 耗油 {_fmt_num(kpis.get('diesel_fuel_l'), 0)} L"],
            ["受限市电关口", f"上限 {_fmt_num((config.get('tariff') or {}).get('grid_import_limit_kw'), 0)} kW", f"年购电 {_fmt_num(kpis.get('grid_imp_kwh', 0) / 1000.0, 1)} MWh · CFE 绿电占比 {_fmt_num(kpis.get('cfe_ratio', 0) * 100.0, 1)}%"],
        ]
        fin_rows = [
            ["投融资与银行可融资性指标", "数值", "财务说明 / 评估口径"],
            ["静态总投资 CAPEX", f"{_fmt_num(fin.get('total_capex'), 0)} {curr}", "含 EPC 预备费与 STS/MGCC"],
            ["首年净节费 (含需量与DR)", f"{_fmt_num((fin.get('y1_bill_savings', 0) + fin.get('y1_fuel_savings', 0) + fin.get('y1_dr_revenue', 0)), 0)} {curr}/yr", f"DR 收益 {_fmt_num(fin.get('y1_dr_revenue', 0), 0)} {curr}/yr"],
            ["平准化度电成本 LCOE", f"{_fmt_num(fin.get('lcoe_per_kwh'), 4)} {curr}/kWh", "20年全生命周期折现成本口径"],
            ["项目税后全投资 IRR", f"{_fmt_num(fin.get('project_irr_posttax_pct'), 2)}%", f"净现值 NPV(WACC): {_fmt_num(fin.get('npv_wacc'), 0)} {curr}"],
            ["资本金杠杆后 IRR", f"{_fmt_num(fin.get('equity_irr_pct'), 2)}%", f"动态投资回收期: {_fmt_num(fin.get('dynamic_payback_yr'), 2)} 年"],
            ["最低偿债备付率 Min DSCR", f"{_fmt_num(fin.get('min_dscr'), 2)}x", f"债务期末余额: {_fmt_num(inv.get('ending_debt_balance', 0), 2)}"],
            ["商业模式 / PPA 测算电价", f"{fin.get('business_model', 'self_owned')} · {_fmt_num(fin.get('solved_ppa_rate_per_kwh'), 4, f' {curr}/kWh')}", f"ITC 抵免 {_fmt_num(fin.get('itc_credit_amount', 0), 0)} {curr} · 碳/绿证 {_fmt_num(fin.get('y1_carbon_rec_revenue', 0), 0)} {curr}/yr"],
            ["年二氧化碳减排量 CO₂", f"{_fmt_num(fin.get('co2_reduction_tons_yr'), 1)} 吨/年", f"年节省柴油 {_fmt_num(fin.get('diesel_saved_l_yr'), 0)} L"],
        ]
        tech_rows = [
            ["工程校核与物理守恒审计项", "实盘仿真结果", "工程准入标准"],
            ["并转离无缝切换通过率", f"{_fmt_num(ta.get('pass_rate_pct'), 1)}% ({ta.get('pass_count', 0)}/{ta.get('trip_events', 0)})", "PCS 短时过载 + 冷启动桥接"],
            ["核心 T1 负荷年失电电量", f"{_fmt_num(kpis.get('shed_t1_kwh'), 2)} kWh", "T1 核心保电优先"],
            ["Foresight Gap (先验偏差)", f"{_fmt_num(fg.get('foresight_gap_pct'), 2)}%", f"需量削减实现率 {_fmt_num(fg.get('demand_shave_realization_pct'), 1)}%"],
            ["EMS 全年能量守恒最大残差", f"{float(inv.get('ems_power_balance_res', 0)):.2e} kW", "< 1e-6 kW (零账实误差)"],
            ["SOC / 构网比 / 柴发低载违规", f"{_fmt_num(inv.get('ems_soc_violation', 0), 2)} / {_fmt_num(inv.get('ems_gfm_violation', 0), 2)} / {_fmt_num(inv.get('ems_dg_min_load_violation', 0), 2)}", "全过程 0 违规运行"],
        ]
    else:
        cap_rows = [
            ["Asset Component", "Recommended Sizing", "Key Operational Notes"],
            ["Solar PV Array", f"{_fmt_num(caps.get('pv_dc_kwp'), 0)} kWp DC / {_fmt_num(caps.get('pv_ac_kwac'), 0)} kWac", f"PV Used {_fmt_num(kpis.get('pv_used_kwh', 0) / 1000.0, 1)} MWh (Curtail {_fmt_num(kpis.get('pv_curtail_pct'), 2)}%)"],
            ["Wind Turbine Fleet", f"{_fmt_num(caps.get('wind_kw'), 0)} kW ({caps.get('wind_units', 0)} units)", f"Wind Used {_fmt_num(kpis.get('wind_used_kwh', 0) / 1000.0, 1)} MWh"],
            ["BESS & Grid-Forming PCS", f"{_fmt_num(caps.get('bess_energy_kwh'), 0)} kWh{bess_mod_txt} / {_fmt_num(caps.get('bess_pcs_kw'), 0)} kW", f"Equivalent Cycles {_fmt_num(kpis.get('bess_eq_cycles'), 1)} cyc/yr"],
            ["Diesel / Gas Genset Pool", f"{_fmt_num(caps.get('diesel_total_kw'), 0)} kW ({len(dg_units)} units)", f"Gen {_fmt_num(kpis.get('diesel_gen_kwh', 0) / 1000.0, 1)} MWh · Fuel {_fmt_num(kpis.get('diesel_fuel_l'), 0)} L"],
            ["Utility Grid Tie", f"Import Limit {_fmt_num((config.get('tariff') or {}).get('grid_import_limit_kw'), 0)} kW", f"Grid Import {_fmt_num(kpis.get('grid_imp_kwh', 0) / 1000.0, 1)} MWh · CFE {_fmt_num(kpis.get('cfe_ratio', 0) * 100.0, 1)}%"],
        ]
        fin_rows = [
            ["Bankable Financial Metric", "Value", "Assessment Basis"],
            ["Total Static CAPEX", f"{_fmt_num(fin.get('total_capex'), 0)} {curr}", "Incl. EPC contingency & STS/MGCC"],
            ["Year-1 Net Operating Savings", f"{_fmt_num((fin.get('y1_bill_savings', 0) + fin.get('y1_fuel_savings', 0) + fin.get('y1_dr_revenue', 0)), 0)} {curr}/yr", f"DR Revenue {_fmt_num(fin.get('y1_dr_revenue', 0), 0)} {curr}/yr"],
            ["Levelized Cost of Energy (LCOE)", f"{_fmt_num(fin.get('lcoe_per_kwh'), 4)} {curr}/kWh", "20-Year discounted lifecycle basis"],
            ["Post-Tax Project IRR (Unlevered)", f"{_fmt_num(fin.get('project_irr_posttax_pct'), 2)}%", f"NPV @ WACC: {_fmt_num(fin.get('npv_wacc'), 0)} {curr}"],
            ["Equity IRR (Levered)", f"{_fmt_num(fin.get('equity_irr_pct'), 2)}%", f"Discounted Payback: {_fmt_num(fin.get('dynamic_payback_yr'), 2)} yrs"],
            ["Min Debt Service Coverage (DSCR)", f"{_fmt_num(fin.get('min_dscr'), 2)}x", f"Ending Debt Balance: {_fmt_num(inv.get('ending_debt_balance', 0), 2)}"],
            ["Business Model / Back-Solved PPA", f"{fin.get('business_model', 'self_owned')} · {_fmt_num(fin.get('solved_ppa_rate_per_kwh'), 4, f' {curr}/kWh')}", f"ITC {_fmt_num(fin.get('itc_credit_amount', 0), 0)} {curr} · Carbon/REC {_fmt_num(fin.get('y1_carbon_rec_revenue', 0), 0)} {curr}/yr"],
            ["Annual CO₂ Abatement", f"{_fmt_num(fin.get('co2_reduction_tons_yr'), 1)} tCO₂/yr", f"Diesel Saved {_fmt_num(fin.get('diesel_saved_l_yr'), 0)} L/yr"],
        ]
        tech_rows = [
            ["Engineering & Physics Audit Item", "Causal Simulation Result", "Criteria"],
            ["Seamless Island Switch Pass Rate", f"{_fmt_num(ta.get('pass_rate_pct'), 1)}% ({ta.get('pass_count', 0)}/{ta.get('trip_events', 0)})", "PCS overload & cold-start bridge"],
            ["Critical Tier-1 Unserved Energy", f"{_fmt_num(kpis.get('shed_t1_kwh'), 2)} kWh", "T1 protected priority"],
            ["Foresight Gap (MILP vs Causal)", f"{_fmt_num(fg.get('foresight_gap_pct'), 2)}%", f"Demand realization {_fmt_num(fg.get('demand_shave_realization_pct'), 1)}%"],
            ["Max EMS Energy Balance Residual", f"{float(inv.get('ems_power_balance_res', 0)):.2e} kW", "< 1e-6 kW strict conservation"],
            ["SOC / GFM / DG Min-Load Violations", f"{_fmt_num(inv.get('ems_soc_violation', 0), 2)} / {_fmt_num(inv.get('ems_gfm_violation', 0), 2)} / {_fmt_num(inv.get('ems_dg_min_load_violation', 0), 2)}", "Zero-violation operation"],
        ]

    return {
        "project_name": meta.get("project_name", "MG-OptSim Project"),
        "scenario": meta.get("scenario_template", "overseas_ci"),
        "coords": f"Lat {loc.get('lat', 0):.3f}°, Lon {loc.get('lon', 0):.3f}° ({loc.get('timezone', 'UTC')})",
        "timestep": "15-min" if meta.get("timestep_h") == 0.25 else "1-hour",
        "cap_rows": cap_rows,
        "fin_rows": fin_rows,
        "tech_rows": tech_rows,
    }


def build_word_proposal(
    config: Dict[str, Any],
    summary: Dict[str, Any],
    monthly_prod: List[Dict[str, Any]],
    output_path: Path,
    lang: Literal["zh", "en"] = "zh",
) -> Path:
    """Generate a structured 5-chapter commercial feasibility Word (.docx) proposal."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    curr = (config.get("project_meta") or {}).get("currency", "USD")
    data = _collect_sections_data(config, summary, lang)

    with tempfile.TemporaryDirectory() as tmpdir:
        charts = _render_proposal_charts(summary, monthly_prod, curr, lang, Path(tmpdir))

        doc = Document()
        normal_style = doc.styles["Normal"]
        normal_style.font.name = "Microsoft YaHei" if lang == "zh" else "Calibri"
        normal_style.font.size = Pt(10)

        # Title Header
        p_title = doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_t = p_title.add_run(
            "微电网工程规划与投资可行性研究报告"
            if lang == "zh"
            else "Microgrid Engineering Design & Bankable Feasibility Proposal"
        )
        run_t.bold = True
        run_t.font.size = Pt(18)
        run_t.font.color.rgb = NAVY_RGB

        p_sub = doc.add_paragraph()
        p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_s = p_sub.add_run(
            f"{data['project_name']} · {data['coords']} · {data['timestep']} | MG-OptSim Studio ({datetime.now().strftime('%Y-%m-%d')})"
        )
        run_s.font.size = Pt(10)
        run_s.font.color.rgb = TEAL_RGB

        def _add_h1(txt: str) -> None:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(txt)
            r.bold = True
            r.font.size = Pt(13)
            r.font.color.rgb = NAVY_RGB

        def _add_table(rows: List[List[str]]) -> None:
            tbl = doc.add_table(rows=len(rows), cols=len(rows[0]))
            tbl.style = "Table Grid"
            for r_i, row in enumerate(rows):
                for c_i, val in enumerate(row):
                    cell = tbl.cell(r_i, c_i)
                    cell.text = ""
                    run = cell.paragraphs[0].add_run(str(val))
                    run.font.size = Pt(9)
                    if r_i == 0:
                        run.bold = True
                        run.font.color.rgb = NAVY_RGB

        _add_h1("1. 执行摘要与最优装机配置" if lang == "zh" else "1. Executive Summary & Recommended System Architecture")
        doc.add_paragraph(
            "本报告基于双层混合求解内核（Layer 1 HiGHS MILP 全局容量联合寻优 + Layer 2 因果五态机 EMS 实盘回测 + Layer 3 二十年投行级现金流评价）编制，涵盖物理守恒校验、电价需量棘轮结算及多能协同运行分析。"
            if lang == "zh"
            else "Prepared via the dual-layer MG-OptSim engine (Layer 1 HiGHS MILP global sizing + Layer 2 causal five-state EMS backtest + Layer 3 20-year project finance evaluation), verifying physics conservation, utility ratchet billing, and bankability metrics."
        )
        _add_table(data["cap_rows"])

        _add_h1("2. 分电源月度发电与能量供需平衡" if lang == "zh" else "2. Monthly Energy Balance & Generation Mix")
        if "monthly_prod" in charts:
            doc.add_picture(str(charts["monthly_prod"]), width=Inches(6.2))

        _add_h1("3. 六维电费账单对比与二十年财务收益" if lang == "zh" else "3. Utility Bill Analytics & 20-Year Bankability")
        _add_table(data["fin_rows"])
        if "bill_compare" in charts:
            doc.add_paragraph()
            doc.add_picture(str(charts["bill_compare"]), width=Inches(6.2))
        if "cashflow_soh" in charts:
            doc.add_paragraph()
            doc.add_picture(str(charts["cashflow_soh"]), width=Inches(6.2))

        _add_h1("4. 瞬态切换、先验偏差与守恒审计" if lang == "zh" else "4. Transient Switching, Foresight Gap & Physics Audit")
        _add_table(data["tech_rows"])

        doc.save(str(output_path))
    return output_path


def build_pdf_proposal(
    config: Dict[str, Any],
    summary: Dict[str, Any],
    monthly_prod: List[Dict[str, Any]],
    output_path: Path,
    lang: Literal["zh", "en"] = "zh",
) -> Path:
    """Generate a styled multi-page commercial feasibility PDF (.pdf) report."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    curr = (config.get("project_meta") or {}).get("currency", "USD")
    data = _collect_sections_data(config, summary, lang)

    font_name = "Helvetica"
    font_bold = "Helvetica-Bold"
    if lang == "zh":
        for fpath in CJK_FONT_CANDIDATES:
            if fpath.exists():
                try:
                    reg_name = "MGOptSimCJK"
                    if reg_name not in pdfmetrics.getRegisteredFontNames():
                        if fpath.suffix.lower() == ".ttc":
                            pdfmetrics.registerFont(TTFont(reg_name, str(fpath), subfontIndex=0))
                        else:
                            pdfmetrics.registerFont(TTFont(reg_name, str(fpath)))
                    font_name = reg_name
                    font_bold = reg_name
                    break
                except Exception:
                    continue

    styles = getSampleStyleSheet()
    st_title = ParagraphStyle(
        "PropTitle",
        parent=styles["Heading1"],
        fontName=font_bold,
        fontSize=16,
        leading=21,
        textColor=colors.HexColor("#0F2E4D"),
        spaceAfter=4,
    )
    st_sub = ParagraphStyle(
        "PropSub",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#0D9468"),
        spaceAfter=12,
    )
    st_h2 = ParagraphStyle(
        "PropH2",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#0F2E4D"),
        spaceBefore=10,
        spaceAfter=6,
    )
    st_body = ParagraphStyle(
        "PropBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9,
        leading=14,
        textColor=colors.HexColor("#334155"),
        spaceAfter=6,
    )
    st_cell = ParagraphStyle(
        "PropCell",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8.2,
        leading=11,
        textColor=colors.HexColor("#1E293B"),
    )
    st_cell_hdr = ParagraphStyle(
        "PropCellHdr",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=8.5,
        leading=11,
        textColor=colors.white,
    )

    def _pdf_table(rows: List[List[str]]) -> Table:
        wrapped = [
            [Paragraph(str(val), st_cell_hdr if r_i == 0 else st_cell) for val in row]
            for r_i, row in enumerate(rows)
        ]
        tbl = Table(wrapped, colWidths=[4.7 * cm, 4.9 * cm, 7.6 * cm], repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2E4D")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return tbl

    with tempfile.TemporaryDirectory() as tmpdir:
        charts = _render_proposal_charts(summary, monthly_prod, curr, lang, Path(tmpdir))

        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=A4,
            leftMargin=1.8 * cm,
            rightMargin=1.8 * cm,
            topMargin=1.6 * cm,
            bottomMargin=1.6 * cm,
        )
        story: List[Any] = [
            Paragraph(
                "微电网工程规划与投资可行性研究报告"
                if lang == "zh"
                else "Microgrid Engineering & Bankable Feasibility Proposal",
                st_title,
            ),
            Paragraph(
                f"{data['project_name']} | {data['coords']} | {data['timestep']} | {datetime.now().strftime('%Y-%m-%d')}",
                st_sub,
            ),
            Paragraph(
                "1. 执行摘要与最优装机配置" if lang == "zh" else "1. Executive Summary & Optimal Architecture",
                st_h2,
            ),
            Paragraph(
                "基于 HiGHS MILP 全局寻优与五态因果 EMS 实盘回测，给出推荐硬件定容方案与年化运行表现如下："
                if lang == "zh"
                else "Recommended hardware sizing and annual operational performance derived from HiGHS MILP optimization and causal five-state EMS simulation:",
                st_body,
            ),
            _pdf_table(data["cap_rows"]),
            Spacer(1, 10),
        ]

        if "monthly_prod" in charts:
            story.append(
                Paragraph("2. 月度分电源发电结构" if lang == "zh" else "2. Monthly Generation Mix", st_h2)
            )
            story.append(RLImage(str(charts["monthly_prod"]), width=16.8 * cm, height=7.2 * cm))
            story.append(Spacer(1, 8))

        story.append(
            Paragraph(
                "3. 投融资可融资性指标与电费收益对比"
                if lang == "zh"
                else "3. Financial Bankability & Utility Bill Savings",
                st_h2,
            )
        )
        story.append(_pdf_table(data["fin_rows"]))
        story.append(Spacer(1, 8))

        if "bill_compare" in charts:
            story.append(RLImage(str(charts["bill_compare"]), width=16.8 * cm, height=7.0 * cm))
            story.append(Spacer(1, 8))

        if "cashflow_soh" in charts:
            story.append(RLImage(str(charts["cashflow_soh"]), width=16.8 * cm, height=6.8 * cm))
            story.append(Spacer(1, 8))

        story.append(
            Paragraph(
                "4. 并转离切换、先验偏差与物理守恒审计"
                if lang == "zh"
                else "4. Transient Audit, Foresight Gap & Conservation Verification",
                st_h2,
            )
        )
        story.append(_pdf_table(data["tech_rows"]))

        doc.build(story)

    return output_path
