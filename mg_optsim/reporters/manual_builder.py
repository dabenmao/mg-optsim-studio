"""Publication-grade Illustrated Chinese Word (.docx) User Manual Builder for MG-OptSim Studio."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SHOTS_DIR = PROJECT_ROOT / "web_ui" / "public" / "manual_shots"
DEFAULT_MANUAL_PATH = PROJECT_ROOT / "outputs" / "MG-OptSim_Studio_用户使用手册.docx"

NAVY = RGBColor(0x0F, 0x2E, 0x4D)
BLUE = RGBColor(0x15, 0x65, 0xA8)
EMERALD = RGBColor(0x0D, 0x94, 0x68)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{hex_color}"/>')
    tcPr = cell._tc.get_or_add_tcPr()
    for existing in list(tcPr.findall(qn("w:shd"))):
        tcPr.remove(existing)
    tcPr.append(shading)


def _set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for existing in list(tcPr.findall(qn("w:tcMar"))):
        tcPr.remove(existing)
    tcMar = OxmlElement("w:tcMar")
    # Strict OOXML sequence: top, left, bottom, right
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_borders(table, color="CBD5E1") -> None:
    tblPr = table._tbl.tblPr
    for existing in list(tblPr.findall(qn("w:tblBorders"))):
        tblPr.remove(existing)
    # Strict OOXML sequence: top, left, bottom, right, insideH, insideV
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="0F2E4D"/>'
        f'<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f"</w:tblBorders>"
    )
    tblLook = tblPr.find(qn("w:tblLook"))
    if tblLook is not None:
        tblPr.insert(list(tblPr).index(tblLook), borders)
    else:
        tblPr.append(borders)


def _add_field(paragraph, instr: str, font_size: float = 9.0, color: RGBColor = MUTED) -> None:
    run_begin = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = paragraph.add_run()
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = f" {instr} "
    run_instr._r.append(instr_el)

    run_sep = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    run_val = paragraph.add_run("1")
    run_val.font.size = Pt(font_size)
    run_val.font.color.rgb = color

    run_end = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def _style_run(run, font_name: str = "Microsoft YaHei", size: float = 10.5, bold: bool = False, color: RGBColor = SLATE) -> None:
    run.font.name = font_name
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), font_name)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)


def _add_h1(doc: Document, text: str) -> None:
    p = doc.add_heading(level=1)
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _style_run(r, size=18.0, bold=True, color=NAVY)


def _add_h2(doc: Document, text: str) -> None:
    p = doc.add_heading(level=2)
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _style_run(r, size=13.5, bold=True, color=BLUE)


def _add_body(doc: Document, text: str, bold_prefix: Optional[str] = None, space_after: float = 5.0) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.25
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        _style_run(rb, size=10.5, bold=True, color=NAVY)
    r = p.add_run(text)
    _style_run(r, size=10.5, bold=False, color=SLATE)


def _add_callout(doc: Document, title: str, items: List[str], bg_hex: str = "F0FDF4", border_hex: str = "0D9468") -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    # Strict OOXML order in tcPr: tcBorders -> shd -> tcMar
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(tcBorders)
    _set_cell_bg(cell, bg_hex)
    _set_cell_margins(cell, top=110, bottom=110, left=160, right=160)
    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_after = Pt(4)
    rt = p0.add_run(title)
    _style_run(rt, size=11.0, bold=True, color=NAVY)
    for it in items:
        pi = cell.add_paragraph()
        pi.paragraph_format.space_before = Pt(1)
        pi.paragraph_format.space_after = Pt(2)
        pi.paragraph_format.line_spacing = 1.2
        ri = pi.add_run(f"• {it}")
        _style_run(ri, size=10.0, bold=False, color=SLATE)


def _add_table(doc: Document, headers: List[str], rows: List[List[str]]) -> None:
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl)
    for c_idx, h in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        _set_cell_bg(cell, "0F2E4D")
        _set_cell_margins(cell, top=90, bottom=90, left=100, right=100)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        _style_run(r, size=9.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
    for r_idx, row in enumerate(rows):
        bg = "FFFFFF" if r_idx % 2 == 0 else "F8FAFC"
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx + 1, c_idx)
            _set_cell_bg(cell, bg)
            _set_cell_margins(cell, top=70, bottom=70, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            _style_run(r, size=9.5, bold=(c_idx == 0), color=NAVY if c_idx == 0 else SLATE)


def _add_figure(doc: Document, img_path: Path, caption: str) -> None:
    if not img_path.exists():
        return
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Inches(6.2))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(8)
    rc = p_cap.add_run(caption)
    _style_run(rc, size=9.0, bold=False, color=MUTED)


def build_user_manual_docx(output_path: Path = DEFAULT_MANUAL_PATH) -> Path:
    """Build the complete illustrated MG-OptSim Studio Chinese Word (.docx) user manual."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()

    # Configure page setup (A4 with clean margins)
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.85)
    sec.bottom_margin = Inches(0.85)
    sec.left_margin = Inches(0.85)
    sec.right_margin = Inches(0.85)
    sec.different_first_page_header_footer = True

    # Running Header & Dynamic Page-Number Footer (Pages 2+)
    hdr_p = sec.header.paragraphs[0]
    hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hdr_p.add_run("MG-OptSim Studio · 全能多能微电网规划与仿真平台 用户使用手册 (v2.0)")
    _style_run(rh, size=8.5, color=MUTED)

    ftr_p = sec.footer.paragraphs[0]
    ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rf1 = ftr_p.add_run("MG-OptSim Studio 用户使用手册  |  第 ")
    _style_run(rf1, size=8.5, color=MUTED)
    _add_field(ftr_p, "PAGE", font_size=8.5, color=MUTED)
    rf2 = ftr_p.add_run(" 页 / 共 ")
    _style_run(rf2, size=8.5, color=MUTED)
    _add_field(ftr_p, "NUMPAGES", font_size=8.5, color=MUTED)
    rf3 = ftr_p.add_run(" 页")
    _style_run(rf3, size=8.5, color=MUTED)

    # --- COVER PAGE ---
    cover_banner = doc.add_table(rows=1, cols=1)
    cover_banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_cell = cover_banner.cell(0, 0)
    _set_cell_bg(c_cell, "0F2E4D")
    _set_cell_margins(c_cell, top=320, bottom=320, left=280, right=280)
    cp1 = c_cell.paragraphs[0]
    cp1.paragraph_format.space_after = Pt(8)
    r_tag = cp1.add_run("MG-OPTSIM STUDIO · COMMERCIAL MULTI-ENERGY EDITION")
    _style_run(r_tag, size=10.0, bold=True, color=RGBColor(0x6E, 0xE7, 0xB7))

    cp2 = c_cell.add_paragraph()
    cp2.paragraph_format.space_after = Pt(10)
    r_title = cp2.add_run("MG-OptSim Studio\n微电网规划与实盘仿真工作台\n官方图文用户使用手册")
    _style_run(r_title, size=24.0, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    cp3 = c_cell.add_paragraph()
    cp3.paragraph_format.space_after = Pt(0)
    r_sub = cp3.add_run(
        "面向海外工商业微电网、海岛构网型微电网与 AIDC 智算中心微电网\n"
        "HiGHS MILP 全局容量寻优 · 五态因果 EMS 回测 · 电-热-氢多能耦合 · 多年扩容与蒙特卡洛投行风险评估"
    )
    _style_run(r_sub, size=11.0, bold=False, color=RGBColor(0xE0, 0xF2, 0xFE))

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(18)
    p_sp.paragraph_format.space_after = Pt(10)
    r_hl = p_sp.add_run("版本能力全景概览")
    _style_run(r_hl, size=13.0, bold=True, color=NAVY)

    _add_table(
        doc,
        ["核心功能模块", "能力亮点与商业对标"],
        [
            ["全球卫星气象与负荷资源", "全球交互地图选址、PVGIS/NASA POWER 辐照/温度/50m风速抓取、全年 365×24h 资源 DMap"],
            ["多能耦合系统设计", "AC/DC 耦合矢量单线图、风光储柴、四层动态 SOC、EV/DR、热电联产 CHP+TES 与绿氢 H2 Hub"],
            ["6 维复杂电价与可靠性", "7 套国际标杆电价库、12×24 分时涂刷、kVA 需量棘轮、净计量 NEM 结转、月度阶梯电价与 SAIFI/SAIDI"],
            ["双层混合优化与示波器", "HiGHS MILP 全局寻优 + 因果 EMS 实盘回测、先验偏差审计、三纵轴自由多变量 Plotter 与区间 CSV"],
            ["高级商业金融与风险引擎", "业主自投 / PPA 目标 IRR 反算 / EMC 分成、ITC/碳汇/REC、HOMER OST 相图、多年期扩容与蒙特卡洛 VaR"],
            ["一键交付与云端在线运行", "中英双语 Word/PDF 可研建议书、投行三区公式 Excel，支持 Render / Railway 一键公网部署"],
        ],
    )

    _add_callout(
        doc,
        "文档版本与适用说明",
        [
            f"软件版本：MG-OptSim Studio v2.0（第 1~3 阶段商业全能版）  |  更新日期：{datetime.now().strftime('%Y-%m-%d')}",
            "适用读者：微电网规划工程师、储能/新能源售前方案经理、AIDC 能源架构师、海外项目投融资分析团队",
            "在线伴随阅读：本手册全部图文内容已同步内置于软件顶部『帮助手册 (Help)』页面，支持实时全文检索与下载",
        ],
        bg_hex="F8FAFC",
        border_hex="1565A8",
    )

    doc.add_page_break()

    # --- TABLE OF CONTENTS PAGE ---
    _add_h1(doc, "目录 (Table of Contents)")
    p_toc_hint = doc.add_paragraph()
    p_toc_hint.paragraph_format.space_after = Pt(6)
    r_th = p_toc_hint.add_run("提示：在 Microsoft Word 中右键点击下方目录并选择『更新域』即可自动刷新精确页码。")
    _style_run(r_th, size=9.5, color=MUTED)

    p_toc = doc.add_paragraph()
    _add_field(p_toc, 'TOC \\o "1-2" \\h \\z \\u', font_size=10.5, color=SLATE)

    doc.add_page_break()

    # --- CHAPTER 1 ---
    _add_h1(doc, "第 1 章 产品简介与双层混合架构")
    _add_body(
        doc,
        "MG-OptSim Studio 是面向海外工商业微电网、海岛构网型微电网与 AIDC 智算中心微电网打造的全能多能规划与仿真软件。"
        "平台融合了工业级混合整数线性规划（HiGHS MILP）的全局容量寻优能力与高保真因果能源管理系统（EMS）的实盘回测能力，"
        "同时补齐了多能流（电-热-氢）耦合、多年期滚动分期扩容及蒙特卡洛概率风险评估，实现从前期资源勘测到投行可研交付的闭环。",
    )
    _add_h2(doc, "1.1 三层混合计算架构")
    _add_callout(
        doc,
        "核心架构设计原则：先全局寻优，再因果纠偏，最后金融风险清算",
        [
            "Layer 1（全局容量寻优）：使用 SciPy/HiGHS 稀疏 MILP 引擎，在数秒内联合求解光伏、风电、储能（含集装箱离散整数台数）、柴发池、热电联产 CHP、储热罐 TES 及绿氢制储发的全局最优装机配置。",
            "Layer 2（因果 EMS 实盘回测）：按 15 分钟（35,040 步/年）或 1 小时（8,760 步/年）严格因果步进，叠加负荷/光伏预测误差、四层动态 SOC 水位管理、柴发最小负载率与并转离 ≤20ms 瞬态切换审计，并自动核算 Foresight Gap（先验偏差）。",
            "Layer 3（投行级 20 年财务与风险清算）：内置 6 维月度电费结算、雨流循环 + 日历老化 SOH 衰减模型、业主自投 / PPA 目标 IRR 反算 / EMC 合同能源管理、ITC/碳汇/REC、HOMER OST 相图、多年滚动扩容与蒙特卡洛 P10/P50/P90 风险模型。",
        ],
    )
    _add_h2(doc, "1.2 顶部导航与三大预置工程模板")
    _add_table(
        doc,
        ["预置模板", "典型装机量级", "核心物理与商业痛点覆盖"],
        [
            ["海外工商业 (5 MW)", "2~6 MWp 光伏 + 3~10 MWh 储能 + 备柴", "弱电网频繁停电、kVA 视在需量、80% 跨月棘轮、零逆流防倒灌、分时削峰套利"],
            ["海岛构网 (30 MW)", "15~30 MWp 光伏 + 构网储能 + 多台柴发", "72h 超强台风孤岛、GFL/GFM 稳定比约束、四层 SOC 顶窗防弃电、海水淡化柔荷移峰"],
            ["AIDC 智算 (50 MW)", "受限市电 + 动态增容柴发/储能 + 绿电", "市电容量不足动态增容 (Grid-Boost)、温变 PUE 模型、GPU 爬坡平抑、N+1 冗余与 CFE 约束"],
        ],
    )

    # --- CHAPTER 2 ---
    _add_h1(doc, "第 2 章 选址与气象/负荷资源 (Site)")
    _add_body(
        doc,
        "在『选址与资源』工作台，工程师可通过交互式全球地图或直接输入经纬度确定项目场址，在线获取 PVGIS / NASA POWER 的 8,760 小时太阳能辐照、环境温度与 50m 参考高度风速数据，并在正式计算前通过 365×24h 数据地图（DMap）直观校验资源禀赋与负荷形态。",
    )
    _add_figure(doc, SHOTS_DIR / "01_site.png", "图 2-1：选址与气象/负荷资源工作台（全球地图选点、50m 风速与 365×24h DMap）")
    _add_h2(doc, "2.1 在线气象抓取与 50m 风速切变推算")
    _add_body(doc, "点击地图任意位置或选择顶部 8 大海外典型工业区预设坐标，设置光伏倾角、方位角与跟踪模式（固定倾角 / 平单轴跟踪），点击『抓取卫星气象』后，系统自动查询 PVGIS 与 NASA POWER（若遇离线或限流则自动切换地理物理合成模型兜底），同步保存光伏标幺、环境温度及 50m 风速 CSV 文件并自动绑定到风电轮毂高度风切变模型。")
    _add_h2(doc, "2.2 四维全年 365×24h 资源数据地图 (DMap)")
    _add_body(doc, "右侧面板支持一键切换『总负荷 (kW)』『光伏标幺 (p.u.)』『环境温度 (°C)』『风速 (50m m/s)』四种全年热力地图，横轴为 1~365 天，纵轴为 0~23 时，可瞬间定位夏季高温高峰、冬季风速大发期及周末负荷低谷。")

    # --- CHAPTER 3 ---
    _add_h1(doc, "第 3 章 系统设计：多能拓扑、设备库与商业投融资 (Design)")
    _add_body(
        doc,
        "『系统设计』工作台采用经典 HOMER 三栏布局：左侧为工程组件导航树，中间为当前选中节点的工程参数与主流设备参数库，右侧为实时联动的矢量电气单线图（支持 AC/DC 耦合一键切换）与热/氢双扩展母线状态条。",
    )
    _add_figure(doc, SHOTS_DIR / "02_design_multi_energy.png", "图 3-1：系统设计工作台（含电-热-氢三母线拓扑图与绿氢/CHP 快捷参数配置）")
    _add_h2(doc, "3.1 电侧核心资产与离散集装箱寻优")
    _add_body(doc, "在『光伏阵列』『风电机组』『储能与构网 PCS』『柴发/燃机池』节点中，均支持直接套用内置设备目录参数。在储能节点将『单舱离散容量 (kWh)』设为 >0（如 500 kWh 或 3,720 kWh 集装箱）时，MILP 求解器将自动切换为整数集装箱台数寻优，避免出现非标小数容量。")
    _add_h2(doc, "3.2 电-热-氢多能枢纽配置（CHP/储热 TES & 绿氢 H2 Hub）")
    _add_body(doc, "点击左侧导航树或右侧拓扑图下方的『热母线 CHP & 储热』与『氢母线 绿氢 H2 Hub』即可启用多能耦合：", bold_prefix="多能母线一键启用：")
    _add_table(
        doc,
        ["多能子系统", "核心物理设备与约束", "收益来源与适用场景"],
        [
            ["热母线 (CHP & TES)", "燃气热电联产 CHP、备用燃气锅炉、热水/蒸汽储热罐 TES，电热比与余热回收闭环", "工业园区蒸汽、医院/酒店供暖与冷热电三联供，利用气电价差降低用能总成本"],
            ["氢母线 (H2 Hub)", "PEM/碱性电解槽、高压储氢罐、PEM 燃料电池（可选燃料电池余热回热母线）", "高比例风光弃电消纳、长时跨日储能备电，以及外售绿氢（$/kg）直接创收"],
        ],
    )
    _add_h2(doc, "3.3 商业投资模式、PPA 反算与绿电财税激励")
    _add_body(doc, "在『投融资与税务』节点，除常规 WACC、贷款比例/利率、MACRS 5 年折旧及三免三减半税优外，还支持三种商业开发模式与绿电激励：")
    _add_body(doc, "系统按业主全额出资享受全部电费节省与绿电激励核算 IRR/NPV。", bold_prefix="1) 业主自投自持 (self_owned)：")
    _add_body(doc, "投资方设定目标资本金 IRR（如 10%~12%），引擎调用数值求根算法 (Brentq) 反向求解满足目标收益的第 1 年达标绿电 PPA 协议单价。", bold_prefix="2) 第三方投资 PPA (ppa)：")
    _add_body(doc, "按合同能源管理模式将电费与燃油节省按设定比例分给业主（如 20%），核算投资方净回报与业主首年无资本开支分成。", bold_prefix="3) EMC 合同能源管理 (emc_shared)：")
    _add_body(doc, "同步支持 ITC 投资税收抵免比例、碳减排市场价格（$/tCO2）及绿证 REC 交易价格（$/MWh），直接计入 20 年现金流与 LCOE。", bold_prefix="4) 政策激励 (ITC / Carbon / REC)：")

    # --- CHAPTER 4 ---
    _add_h1(doc, "第 4 章 电价规则与停电可靠性 (Tariff)")
    _add_body(
        doc,
        "海外工商业微电网项目的核心盈利往往取决于对复杂电网条款的精准建模。『电价与停电』页面实现了对标 HOMER Grid 的全维电价编辑与停电仿真配置。",
    )
    _add_figure(doc, SHOTS_DIR / "03_tariff.png", "图 4-1：电价规则与停电可靠性配置台（海外电价模板、12×24 矩阵画刷、NEM 净计量与阶梯电价）")
    _add_h2(doc, "4.1 海外电价模板库与 12×24 分时矩阵画刷")
    _add_body(doc, "顶部内置南非 Eskom Megaflex、美国加州 PG&E B-19、澳大利亚、德国、越南、沙特、中国广东 7 套真实电价模板。点击即可一键载入，随后可在 12 月 × 24 小时矩阵上使用尖/峰/平/谷画笔按工作日与周末分别微调。")
    _add_h2(doc, "4.2 需量棘轮、净计量结转 (NEM) 与月度阶梯电价")
    _add_body(doc, "支持 kW/kVA 需量切换（kVA 模式由 MILP 12 边形线性化与 EMS 四象限 PCS 无功补偿协同削峰）、跨月需量棘轮（如取前 11 个月最高需量的 80% 作为保底）与防逆流限额。在卡片下方可选择『月度结转 (Monthly Rollover)』或『年度结转 (Annual True-Up)』净计量机制，并点击『载入 3 档阶梯示例』编辑月度累进电价倍率。")
    _add_h2(doc, "4.3 计划/随机停电与自定义 CSV 曲线上传")
    _add_body(doc, "右侧支持配置计划检修停电事件与 SAIFI/SAIDI 随机停电参数，并可上传本地 8,760 或 35,040 行实测负荷、光伏及环境温度 CSV 文件直接替换合成曲线。")

    # --- CHAPTER 5 ---
    _add_h1(doc, "第 5 章 优化求解与多方案对比 (Results)")
    _add_body(
        doc,
        "完成资源、拓扑与电价配置后，点击顶部绿色『Calculate · 计算寻优』按钮即可进入『优化方案』页面提交计算任务，并对历史多套方案进行同屏横向决策对比。",
    )
    _add_figure(doc, SHOTS_DIR / "04_optimizer.png", "图 5-1：优化求解控制台与多方案 KPI 横向对比表")
    _add_h2(doc, "5.1 求解模式选择建议")
    _add_table(
        doc,
        ["求解模式", "典型耗时", "推荐适用阶段"],
        [
            ["MILP 全局寻优 · 代表块加速 (aggregated_fast)", "1 ~ 5 秒", "前期快速探索、电价敏感性试算、多方案比选（推荐默认）"],
            ["MILP 全局寻优 · 全年精确 (full_year_exact)", "15 ~ 60 秒", "最终定稿方案的高精度复核"],
            ["固定装机实盘回测 (fixed_backtest)", "< 2 秒", "已知业主拟建容量（如固定 2MW/4MWh），直接评估因果运行与财务指标"],
        ],
    )

    # --- CHAPTER 6 ---
    _add_h1(doc, "第 6 章 核心仿真分析与自由多变量示波器 (Analytics)")
    _add_body(
        doc,
        "选中任意已完成的优化方案后，进入『仿真与财务 (Analytics)』工作台。顶部固定呈现 6 张高管级核心指标卡片与物理/财务守恒审计栏（确认功率残差 < 1e-6、充放互斥 = 0、期末债余 = 0），下方按 9 大分析子页组织全维数据透视。",
    )
    _add_figure(doc, SHOTS_DIR / "05_analytics_plotter.png", "图 6-1：自由多变量时序示波器 (HOMER Plotter) —— 三纵轴叠加负荷、光伏、储能 SOC 与分时电价阶梯")
    _add_h2(doc, "6.1 自由多变量示波器 (HOMER Plotter) 与区间 CSV 导出")
    _add_body(doc, "点击『自由多变量示波器 (Plotter)』子页，可使用 5 个工程预设（削峰与电价联动、孤岛构网与 SOC、无功 kVA 与功率因数、风光消纳与弃电、电-热-氢多能协同），也可自由勾选 26 个物理量通道。系统自动将功率/无功分配至左轴、SOC%/储热%/储氢%分配至右一轴、分时电价/PUE 分配至右二轴；切换『自定义天区间』支持『◀ -7天 / +7天 ▶』快速巡检，并可点击右上角按钮一键下载所选区间的未抽样原始步长 CSV。")
    _add_h2(doc, "6.2 月度发电、全年 DMap、6 维账单与 HOMER OST 相图")
    _add_body(doc, "• 月度发电与全年 DMap：提供 kW（HOMER 标准）与 MWh 双口径月度发电堆叠图，及 8 种运行指标（SOC、柴发、弃光、风电、市电等）全年 365×24h 运行地图。")
    _add_body(doc, "• 6 维账单与先验偏差：对比 Base 与 Proposed 方案各项电费明细，展示 Foresight Gap 与并转离逐次跳闸瞬态切换裕度审计。")
    _add_body(doc, "• 20 年现金流、DSCR 与 SOH：顶部汇总商业模式（含反算达标 PPA 电价 / EMC 业主分成）、ITC 与碳汇/REC 收益，下方展示 20 年现金流、DSCR 及电池 SOH 老化曲线。")
    _add_body(doc, "• 5×5 敏感性矩阵与 OST 相图：敏感性矩阵支持在固定装机下快扫经济边界；『OST 最优拓扑边界图』在二维参数空间内逐格真实重跑 HiGHS MILP，自动绘制不同最优技术路线（如纯光储 vs 光储柴）的切换相界。")

    # --- CHAPTER 7 ---
    _add_h1(doc, "第 7 章 高级决策引擎：多年滚动扩容 & 蒙特卡洛风险分析")
    _add_body(
        doc,
        "面向中长期分期建设计划与银行融资尽职调查，平台在『仿真与财务』中内置了两大高级商业决策模块：多年期滚动分期扩容规划（Multi-Year）与蒙特卡洛概率风险评估（Monte Carlo）。",
    )
    _add_h2(doc, "7.1 多年期滚动分期扩容规划 (Multi-Year Rolling Expansion)")
    _add_figure(doc, SHOTS_DIR / "06_multi_year.png", "图 7-1：多年期滚动分期扩容规划（20 年累计装机轨迹、分期投资流与一次性建满 NPC 对比）")
    _add_body(doc, "在园区负荷逐年增长（如年复合增长 4%~8%）且光伏/储能造价沿学习曲线逐年下降的背景下，首日按期末负荷一次性建满会造成严重的资金沉淀与早期闲置。本模块按设定的投建里程碑（如第 1 / 6 / 11 / 16 年）滚动重跑 MILP，保证累计容量单调递增并计入既有设备衰减，最终输出每期新增装机路线图及『分期扩容相对一次性建满的 NPC 净节省金额与比例』。")

    _add_h2(doc, "7.2 蒙特卡洛概率风险评估 (Monte Carlo Bankability & VaR)")
    _add_figure(doc, SHOTS_DIR / "07_monte_carlo.png", "图 7-2：蒙特卡洛风险分析（PDF/CDF 分布、6 因子龙卷风归因图与 20 年折现现金流 P10/P50/P90 扇形图）")
    _add_body(doc, "采用拉丁超立方分层抽样对光照资源、用电负荷、电网电价、燃油价格、初始造价与停电频次 6 大风险因子实施联合扰动，并在每个样本上运行真实物理 EMS 仿真与 20 年财务模型，输出 P10/P50/P90 分位值、NPV>0 盈利胜率、Min DSCR ≥ 1.25 银行可贷概率、VaR(95%)/CVaR(95%) 尾部风险、龙卷风风险归因排名以及 20 年累计折现现金流置信扇形图。")

    # --- CHAPTER 8 ---
    _add_h1(doc, "第 8 章 报告导出、云端部署与常见问题解答")
    _add_figure(doc, SHOTS_DIR / "08_export.png", "图 8-1：报告导出中心（中/英文商业可研 Word/PDF 建议书、投行三区公式 Excel 与逐时 CSV）")
    _add_h2(doc, "8.1 一键导出全套交付物")
    _add_body(doc, "在『报告导出 (Export)』页面可一键下载：中/英文双语商业可研建议书（Word .docx 及 PDF 版）、含动态联动公式的投行三区财务模型（financial_model.xlsx）、全年逐时调度明细（dispatch_timeseries.csv）、最长停电切片（outage_slice.csv）及标准 JSON 配置文件。")

    _add_h2(doc, "8.2 云端公网部署指南（Render / Railway 24/7 在线运行）")
    _add_callout(
        doc,
        "电脑关机也可随时访问：通过 GitHub 一键部署至 Render 或 Railway",
        [
            "项目根目录已内置完整云端容器化与 PaaS 蓝图：Dockerfile（多阶段自动编译 React 前端 + 打包 Python 3.12 + HiGHS 后端）、render.yaml 与 railway.json。",
            "部署流程：将项目推送至您的 GitHub 仓库 → 登录 Render (https://render.com) 或 Railway (https://railway.app) → 选择『New Web Service / Deploy from GitHub Repo』→ 自动识别 Dockerfile 构建并分配公网 HTTPS 网址。",
            "算力建议：HiGHS MILP 与多核蒙特卡洛仿真建议选用 2 GB 及以上内存实例（如 Render Standard / Railway Hobby 按量计费），端口自动适配平台注入的 PORT 环境变量，零人工改代码。",
        ],
        bg_hex="EFF6FF",
        border_hex="1565A8",
    )

    _add_h2(doc, "8.3 常见问题解答 (FAQ)")
    _add_table(
        doc,
        ["常见问题", "排查思路与工程建议"],
        [
            ["为什么实盘 EMS 需量节省低于 MILP？", "MILP 拥有完美先验，EMS 为严格因果控制并含预报误差；两者差值即 Foresight Gap，真实反映现场不确定性折损。"],
            ["在线抓取气象报错或超时怎么办？", "系统自动切换地理物理合成气象兜底，保证项目随时可算；也可在『电价与停电』页上传本地实测 CSV 覆盖。"],
            ["开启 CHP 或绿氢后装机结果为 0？", "说明当前气价/售氢价与电价差下经济性不足；可调低天然气价、提高热负荷或提高外售绿氢单价后重新寻优。"],
            ["如何加速大规模方案对比？", "探索阶段请使用顶部『1h』步长 + 『代表块加速求解』，单次寻优仅需 1~3 秒；终稿汇报再切回『15min』高精度。"],
        ],
    )

    doc.save(str(output_path))
    return output_path
