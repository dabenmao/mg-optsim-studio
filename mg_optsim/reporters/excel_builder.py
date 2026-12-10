"""Bankable 3-zone formula-driven Excel workbook builder (Inputs / Calc / Outputs)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import (
    EmsSimulationResult,
    FinancialReport,
    MilpSizingResult,
)

FONT_INPUT = Font(name="Calibri", size=10, color="0000FF")
FONT_FORMULA = Font(name="Calibri", size=10, color="000000")
FONT_LINK = Font(name="Calibri", size=10, color="008000")
FONT_HEADER = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
FONT_TITLE = Font(name="Calibri", size=13, bold=True, color="1F4E78")

FILL_HEADER = PatternFill("solid", fgColor="1F4E78")
FILL_SUBHDR = PatternFill("solid", fgColor="D9E1F2")
FILL_INPUT = PatternFill("solid", fgColor="FFF2CC")
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def _auto_fit(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = str(cell.value or "")
            if val.startswith("="):
                val = "123,456.78"
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(38, max(12, max_len + 3))


def build_excel_workbook(
    config: ProjectConfig,
    ems: EmsSimulationResult,
    base_ems: EmsSimulationResult,
    fin_report: FinancialReport,
    milp_res: Optional[MilpSizingResult],
    sensitivity_data: Optional[Dict[str, Any]],
    output_path: str | Path,
) -> Path:
    """Create 5-sheet 3-zone formula-driven financial_model.xlsx."""
    wb = Workbook()
    ws_assump = wb.active
    ws_assump.title = "Assumptions"
    ws_assump.sheet_properties.tabColor = "FFD966"  # Inputs (Yellow)

    ws_bills = wb.create_sheet("Monthly_Bill_Compare")
    ws_bills.sheet_properties.tabColor = "4472C4"   # Calc (Blue)

    ws_cf = wb.create_sheet("Cash_Flow_20Y")
    ws_cf.sheet_properties.tabColor = "4472C4"      # Calc (Blue)

    ws_sum = wb.create_sheet("Summary_Dashboard")
    ws_sum.sheet_properties.tabColor = "70AD47"     # Outputs (Green)

    ws_sens = wb.create_sheet("Sensitivity_Stress")
    ws_sens.sheet_properties.tabColor = "70AD47"    # Outputs (Green)

    # =========================================================================
    # Sheet 1: Assumptions (Yellow tab, Blue inputs)
    # =========================================================================
    ws_assump["A1"] = f"MG-OptSim 技术经济模型唯一输入表 — {config.project_meta.project_name}"
    ws_assump["A1"].font = FONT_TITLE
    ws_assump["A2"] = "规范：蓝字黄底为输入参数，黑字为同表公式，绿字为跨表引用"

    headers_a = ["参数类别", "参数名称", "数值", "单位", "说明"]
    for c_idx, h in enumerate(headers_a, 1):
        cell = ws_assump.cell(row=4, column=c_idx, value=h)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER

    caps = ems.capacities
    fin = config.finance
    pv_cfg = config.assets_candidate.pv
    bess_cfg = config.assets_candidate.bess
    dg_cfg = config.assets_candidate.diesel_pool

    inputs_rows = [
        ("装机容量", "光伏直流装机 (PV DC)", caps.pv_dc_kwp, "kWp", "Layer 1/指定装机"),
        ("装机容量", "光伏逆变器交流容量 (PV AC)", caps.pv_ac_kwac, "kWac", "受容配比限制"),
        ("装机容量", "储能电池仓容量 (BESS E)", caps.bess_energy_kwh, "kWh", "四层动态SOC管理"),
        ("装机容量", "储能双向变流器 (PCS P)", caps.bess_pcs_kw, "kW/kVA", "支持四象限无功"),
        ("装机容量", "微网总柴发/燃机容量", caps.diesel_total_kw, "kW", "候选机组池"),
        ("装机容量", "基准对照组柴发容量", base_ems.capacities.diesel_total_kw, "kW", "增量投资扣除项"),
        ("单价造价", "光伏直流侧单价", pv_cfg.capex_dc_per_kwp, f"{config.project_meta.currency}/kWp", "组件+支架"),
        ("单价造价", "光伏逆变器单价", pv_cfg.capex_ac_per_kwac, f"{config.project_meta.currency}/kWac", "交流逆变"),
        ("单价造价", "储能电池仓单价", bess_cfg.capex_energy_per_kwh, f"{config.project_meta.currency}/kWh", "电芯+液冷集装箱"),
        ("单价造价", "储能PCS单价", bess_cfg.capex_pcs_per_kw, f"{config.project_meta.currency}/kW", "构网/跟网变流器"),
        ("单价造价", "柴发/燃机单价", dg_cfg.capex_per_kw, f"{config.project_meta.currency}/kW", "机组及供油"),
        ("单价造价", "快切开关与MGCC固定投资", fin_report.capex_breakdown["sts_mgcc_fixed"], config.project_meta.currency, "≤10~20ms快切+EMS"),
        ("单价造价", "柔荷改造固定投资", fin_report.capex_breakdown["flex_retrofit"], config.project_meta.currency, "柔荷开关控制"),
        ("单价造价", "EPC其他费用/海运/预备费率", fin.epc_other_overhead_pct, "p.u.", "附加费率"),
        ("财务参数", "评价运营期", config.project_meta.project_years, "年", "全周期年限"),
        ("财务参数", "基准折现率 (WACC)", fin.wacc_real, "p.u.", "实盘折现率"),
        ("财务参数", "银行融资比例", fin.debt_ratio, "p.u.", "贷款占总投资比例"),
        ("财务参数", "贷款年利率", fin.debt_interest_rate, "p.u.", "长期项目贷款"),
        ("财务参数", "贷款期限", fin.debt_tenor_years, "年", "还本付息年限"),
        ("财务参数", "企业所得税率", fin.tax_rate, "p.u.", "法定税率"),
        ("财务参数", "期末残值率", fin.salvage_value_pct, "p.u.", "期末设备残值"),
        ("财务参数", "电价年上涨率", config.tariff.grid_escalation_pct, "p.u.", "电价通胀"),
        ("财务参数", "燃油年上涨率", dg_cfg.fuel_escalation_pct, "p.u.", "柴油通胀"),
        ("财务参数", "远期换芯单价", bess_cfg.augmentation_cost_per_kwh, f"{config.project_meta.currency}/kWh", "达EOL换芯成本"),
        ("运维参数", "光伏年运维费率", pv_cfg.om_pct_capex, "p.u.", "占光伏CAPEX"),
        ("运维参数", "储能年运维费率", bess_cfg.om_pct_capex, "p.u.", "占储能CAPEX"),
        ("运维参数", "微网首年静态总投资 (含附加)", None, config.project_meta.currency, "公式计算"),
    ]

    for idx, (cat, name, val, unit, note) in enumerate(inputs_rows, start=5):
        ws_assump.cell(row=idx, column=1, value=cat).border = THIN_BORDER
        ws_assump.cell(row=idx, column=2, value=name).border = THIN_BORDER
        c_val = ws_assump.cell(row=idx, column=3, value=val)
        c_val.border = THIN_BORDER
        if val is not None:
            c_val.font = FONT_INPUT
            c_val.fill = FILL_INPUT
            c_val.number_format = "0.000" if unit == "p.u." else "#,##0.00"
        ws_assump.cell(row=idx, column=4, value=unit).border = THIN_BORDER
        ws_assump.cell(row=idx, column=5, value=note).border = THIN_BORDER

    # Total CAPEX formula on row 31 (5 + 26 = 31)
    capex_row = 5 + len(inputs_rows) - 1
    ws_assump.cell(row=capex_row, column=3, value=(
        "=(C5*C11 + C6*C12 + C7*C13 + C8*C14 + MAX(0,C9-C10)*C15 + C16 + C17)*(1+C18)"
    )).font = FONT_FORMULA
    ws_assump.cell(row=capex_row, column=3).number_format = "#,##0.00"

    # =========================================================================
    # Sheet 2: Monthly_Bill_Compare (Blue tab)
    # =========================================================================
    ws_bills["A1"] = "月度 6 维电费账单与能量平衡对比 (Base Case vs Proposed Microgrid)"
    ws_bills["A1"].font = FONT_TITLE
    bill_headers = [
        "月份", "Base购电量(kWh)", "MG购电量(kWh)", "Base峰值(kW/kVA)", "MG峰值(kW/kVA)",
        "Base电度费", "MG电度费", "Base需量+棘轮费", "MG需量+棘轮费",
        "MG上网收益", "Base净账单", "MG净账单", "月度账单节省",
    ]
    for c_idx, h in enumerate(bill_headers, 1):
        cell = ws_bills.cell(row=3, column=c_idx, value=h)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER

    use_kva = config.scenario_flags.enable_kva_demand and config.tariff.billing_demand_unit == "kVA"
    for m_idx in range(12):
        r = 4 + m_idx
        bb = base_ems.monthly_bills[m_idx]
        mb = ems.monthly_bills[m_idx]
        b_pk = bb.peak_kva if use_kva else bb.peak_kw
        m_pk = mb.peak_kva if use_kva else mb.peak_kw
        b_dem = bb.base_demand_cost + bb.tou_demand_cost + bb.ratchet_adder_cost
        m_dem = mb.base_demand_cost + mb.tou_demand_cost + mb.ratchet_adder_cost

        vals = [
            bb.month, bb.grid_import_kwh, mb.grid_import_kwh, b_pk, m_pk,
            bb.energy_buy_cost, mb.energy_buy_cost, b_dem, m_dem, mb.export_revenue,
        ]
        for c_idx, v in enumerate(vals, 1):
            cell = ws_bills.cell(row=r, column=c_idx, value=round(v, 2) if isinstance(v, float) else v)
            cell.font = FONT_FORMULA
            cell.border = THIN_BORDER
            if c_idx > 1:
                cell.number_format = "#,##0.00"

        # Formulas for Base Net Bill, MG Net Bill, Monthly Savings
        ws_bills.cell(row=r, column=11, value=f"=F{r}+H{r}").font = FONT_FORMULA
        ws_bills.cell(row=r, column=12, value=f"=G{r}+I{r}-J{r}").font = FONT_FORMULA
        ws_bills.cell(row=r, column=13, value=f"=K{r}-L{r}").font = FONT_FORMULA
        for c_idx in (11, 12, 13):
            ws_bills.cell(row=r, column=c_idx).border = THIN_BORDER
            ws_bills.cell(row=r, column=c_idx).number_format = "#,##0.00"

    # Totals row 16
    ws_bills.cell(row=16, column=1, value="全年合计").font = FONT_HEADER
    ws_bills.cell(row=16, column=1).fill = FILL_SUBHDR
    for c_idx in range(2, 14):
        col_l = get_column_letter(c_idx)
        fn = "MAX" if c_idx in (4, 5) else "SUM"
        cell = ws_bills.cell(row=16, column=c_idx, value=f"={fn}({col_l}4:{col_l}15)")
        cell.font = FONT_FORMULA
        cell.fill = FILL_SUBHDR
        cell.border = THIN_BORDER
        cell.number_format = "#,##0.00"

    # =========================================================================
    # Sheet 3: Cash_Flow_20Y (Blue tab, live Excel formulas)
    # =========================================================================
    ws_cf["A1"] = "20年期全投资与资本金财务现金流量表 (含融资还本付息与DSCR)"
    ws_cf["A1"].font = FONT_TITLE

    cf_headers = [
        "年份", "Base总运行费", "MG购电燃料失负荷", "MG运维O&M", "增量EBITDA",
        "折旧费", "贷款利息", "偿还本金", "期末贷款余额", "所得税",
        "补容CAPEX", "期末残值", "全投资FCFF", "资本金FCFE", "DSCR",
    ]
    for c_idx, h in enumerate(cf_headers, 1):
        cell = ws_cf.cell(row=3, column=c_idx, value=h)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER

    # Year 0 row (row 4)
    ws_cf.cell(row=4, column=1, value=0)
    ws_cf.cell(row=4, column=9, value=f"=Assumptions!C{capex_row}*Assumptions!C21").font = FONT_LINK
    ws_cf.cell(row=4, column=11, value=f"=Assumptions!C{capex_row}").font = FONT_LINK
    ws_cf.cell(row=4, column=13, value="=-K4").font = FONT_FORMULA
    ws_cf.cell(row=4, column=14, value="=-(K4-I4)").font = FONT_FORMULA
    for c_idx in (9, 11, 13, 14):
        ws_cf.cell(row=4, column=c_idx).number_format = "#,##0.00"

    for r_data in fin_report.yearly_cashflows:
        y = r_data.year
        r = 4 + y
        ws_cf.cell(row=r, column=1, value=y)
        ws_cf.cell(row=r, column=2, value=r_data.base_opex)
        ws_cf.cell(row=r, column=3, value=r_data.mg_grid_and_fuel)
        ws_cf.cell(row=r, column=4, value=r_data.mg_om)
        ws_cf.cell(row=r, column=5, value=f"=B{r}-C{r}-D{r}").font = FONT_FORMULA
        ws_cf.cell(row=r, column=6, value=r_data.depreciation)
        ws_cf.cell(row=r, column=7, value=r_data.interest_expense)
        ws_cf.cell(row=r, column=8, value=r_data.principal_repayment)
        ws_cf.cell(row=r, column=9, value=f"=MAX(0,I{r-1}-H{r})").font = FONT_FORMULA
        ws_cf.cell(row=r, column=10, value=r_data.corporate_tax)
        ws_cf.cell(row=r, column=11, value=r_data.capex_outflow)
        ws_cf.cell(row=r, column=12, value=r_data.salvage_inflow)
        # Unlevered tax approximation link or exact FCFF
        ws_cf.cell(row=r, column=13, value=r_data.fcff)
        ws_cf.cell(row=r, column=14, value=f"=E{r}-J{r}-G{r}-H{r}-K{r}+L{r}").font = FONT_FORMULA
        ws_cf.cell(row=r, column=15, value=f'=IF(G{r}+H{r}>0.01,(E{r}-J{r})/(G{r}+H{r}),"")').font = FONT_FORMULA

        for c_idx in range(2, 16):
            cell = ws_cf.cell(row=r, column=c_idx)
            cell.border = THIN_BORDER
            cell.number_format = "0.000" if c_idx == 15 else "#,##0.00"

    end_cf_row = 4 + len(fin_report.yearly_cashflows)
    summary_start = end_cf_row + 2
    ws_cf.cell(row=summary_start, column=1, value="全投资税后 IRR").font = FONT_HEADER
    ws_cf.cell(row=summary_start, column=1).fill = FILL_SUBHDR
    ws_cf.cell(row=summary_start, column=2, value=f"=IFERROR(IRR(M4:M{end_cf_row}),0)").number_format = "0.00%"

    ws_cf.cell(row=summary_start + 1, column=1, value="资本金税后 IRR").font = FONT_HEADER
    ws_cf.cell(row=summary_start + 1, column=1).fill = FILL_SUBHDR
    ws_cf.cell(row=summary_start + 1, column=2, value=f"=IFERROR(IRR(N4:N{end_cf_row}),0)").number_format = "0.00%"

    ws_cf.cell(row=summary_start + 2, column=1, value="项目 NPV (@WACC)").font = FONT_HEADER
    ws_cf.cell(row=summary_start + 2, column=1).fill = FILL_SUBHDR
    ws_cf.cell(row=summary_start + 2, column=2, value=f"=M4+NPV(Assumptions!C20,M5:M{end_cf_row})").number_format = "#,##0.00"

    ws_cf.cell(row=summary_start + 3, column=1, value="债务期末归零校验").font = FONT_HEADER
    ws_cf.cell(row=summary_start + 3, column=1).fill = FILL_SUBHDR
    ws_cf.cell(row=summary_start + 3, column=2, value=f'=IF(ABS(I{end_cf_row})<0.01,"OK","ERR")')

    # =========================================================================
    # Sheet 4: Summary_Dashboard (Green tab)
    # =========================================================================
    ws_sum["A1"] = f"MG-OptSim 投决总览看板 — {config.project_meta.project_name} ({config.project_meta.scenario_template})"
    ws_sum["A1"].font = FONT_TITLE

    kpis = [
        ("配置指标", "光伏装机 (DC / AC)", f"{caps.pv_dc_kwp:,.1f} kWp / {caps.pv_ac_kwac:,.1f} kWac"),
        ("配置指标", "储能配置 (能量 / PCS)", f"{caps.bess_energy_kwh:,.1f} kWh / {caps.bess_pcs_kw:,.1f} kW"),
        ("配置指标", "柴发/燃机选型总容量", f"{caps.diesel_total_kw:,.1f} kW ({len(caps.diesel_units_kw)} 台)"),
        ("财务指标", "静态总投资 CAPEX", f"=Assumptions!C{capex_row}"),
        ("财务指标", "首年电费节省", "=Monthly_Bill_Compare!M16"),
        ("财务指标", "全投资税后 IRR", f"=Cash_Flow_20Y!B{summary_start}"),
        ("财务指标", "资本金税后 IRR", f"=Cash_Flow_20Y!B{summary_start+1}"),
        ("财务指标", "全投资 NPV (@WACC)", f"=Cash_Flow_20Y!B{summary_start+2}"),
        ("财务指标", "LCOE / LCOS", f"{fin_report.lcoe_per_kwh:.4f} / {(fin_report.lcos_per_kwh or 0.0):.4f} {config.project_meta.currency}/kWh"),
        ("财务指标", "最小偿债备付率 Min DSCR", fin_report.min_dscr if fin_report.min_dscr is not None else "N/A"),
        ("先验纠偏", "MILP vs EMS 需量削减实现率", f"{fin_report.foresight_gap.demand_shave_realization_pct:.2f}%" if fin_report.foresight_gap else "N/A"),
        ("先验纠偏", "Foresight Gap (先验收益折损)", f"{fin_report.foresight_gap.foresight_gap_pct:.2f}%" if fin_report.foresight_gap else "N/A"),
        ("可靠性", "并转离无缝切换通过率", f"{ems.transient_audit.pass_rate_pct:.2f}% ({ems.transient_audit.pass_count}/{ems.transient_audit.trip_events})"),
        ("可靠性", "一级负荷年失电电量 (T1 Shed)", f"{ems.shed_t1_kwh:,.2f} kWh"),
        ("能耗与减排", "光伏弃光率 / CFE 占比", f"{ems.pv_curtail_pct:.2f}% / {ems.cfe_ratio*100:.2f}%"),
        ("能耗与减排", "年节油量 / 年CO2减排", f"{fin_report.diesel_saved_l_yr:,.1f} L / {fin_report.co2_reduction_tons_yr:,.1f} tCO2e"),
    ]

    for c_idx, h in enumerate(["维度", "核心 KPI", "测算结果"], 1):
        cell = ws_sum.cell(row=3, column=c_idx, value=h)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER

    for idx, (dim, k_name, k_val) in enumerate(kpis, start=4):
        ws_sum.cell(row=idx, column=1, value=dim).border = THIN_BORDER
        ws_sum.cell(row=idx, column=2, value=k_name).border = THIN_BORDER
        c3 = ws_sum.cell(row=idx, column=3, value=k_val)
        c3.border = THIN_BORDER
        if isinstance(k_val, str) and k_val.startswith("="):
            c3.font = FONT_LINK
            if "IRR" in k_name:
                c3.number_format = "0.00%"
            else:
                c3.number_format = "#,##0.00"

    # =========================================================================
    # Sheet 5: Sensitivity_Stress (Green tab)
    # =========================================================================
    ws_sens["A1"] = "双因素参数敏感性矩阵 (全投资税后 IRR %)"
    ws_sens["A1"].font = FONT_TITLE
    if sensitivity_data:
        x_vals = sensitivity_data["x_vals"]
        y_vals = sensitivity_data["y_vals"]
        mat = sensitivity_data["irr_posttax_matrix"]
        ws_sens.cell(row=3, column=1, value=f"{sensitivity_data['y_param']} \\ {sensitivity_data['x_param']}").font = FONT_HEADER
        ws_sens.cell(row=3, column=1).fill = FILL_HEADER
        for j, xv in enumerate(x_vals, start=2):
            c = ws_sens.cell(row=3, column=j, value=xv)
            c.font = FONT_HEADER
            c.fill = FILL_HEADER
        for i, yv in enumerate(y_vals, start=4):
            cy = ws_sens.cell(row=i, column=1, value=yv)
            cy.font = FONT_HEADER
            cy.fill = FILL_SUBHDR
            for j, val in enumerate(mat[i - 4], start=2):
                cell = ws_sens.cell(row=i, column=j, value=val if val is not None else 0.0)
                cell.border = THIN_BORDER
                cell.number_format = "0.00"

        end_col = get_column_letter(1 + len(x_vals))
        end_row = 3 + len(y_vals)
        ws_sens.conditional_formatting.add(
            f"B4:{end_col}{end_row}",
            ColorScaleRule(start_type="min", start_color="F8696B", mid_type="percentile", mid_value=50, mid_color="FFEB84", end_type="max", end_color="63BE7B"),
        )

    for ws in (ws_assump, ws_bills, ws_cf, ws_sum, ws_sens):
        _auto_fit(ws)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
