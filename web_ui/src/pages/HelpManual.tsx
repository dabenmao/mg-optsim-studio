import React, { useState } from "react";
import { BookOpen, CheckCircle2, Cloud, Download, HelpCircle, Layers, Search, Sparkles } from "lucide-react";

interface ChapterDef {
  id: string;
  num: string;
  title: string;
  subtitle: string;
  image?: string;
  caption?: string;
  highlights: string[];
  steps: { head: string; body: string }[];
  table?: { headers: string[]; rows: string[][] };
}

const CHAPTERS: ChapterDef[] = [
  {
    id: "overview",
    num: "01",
    title: "产品简介与核心双层混合架构",
    subtitle: "面向海外工商业、海岛构网型与 AIDC 智算中心的全能多能微电网规划与实盘仿真平台",
    highlights: [
      "Layer 1 · 工业级 HiGHS MILP 全局容量寻优（连续/离散储能集装箱、风光柴、热电联产 CHP、绿氢制储发协同寻优）",
      "Layer 2 · 15 分钟 / 1 小时可调步长五状态因果 EMS 实盘回测（真实预报误差、四层 SOC 备电、≤20ms 并转离瞬态审计）",
      "Layer 3 · 投行级 20 年财务与风险清算（业主自投 / PPA 目标 IRR 反算 / EMC 分成 / ITC / 碳汇 REC / 多年分期扩容 / 蒙特卡洛 VaR）",
    ],
    steps: [
      {
        head: "三大标准工程模板开箱即用",
        body: "顶部深海蓝标题栏提供一键切换：『海外工商业 (5MW)』面向弱电网高需量电费与频繁随机停电园区；『海岛构网 (30MW)』面向台风孤岛构网稳定比与海水淡化柔荷移峰；『AIDC 智算 (50MW)』面向受限市电动态增容、温变 PUE 与 Tier-IV 无缝切换。",
      },
      {
        head: "双步长精度自由切换",
        body: "支持 15min（全年 35,040 步，精准还原需量滑窗与短时功率冲击）和 1h（全年 8,760 步，秒级快速方案筛选）两种仿真步长，可随时在顶部工具栏切换。",
      },
      {
        head: "JSON 工程文件持久化",
        body: "点击右上角『保存 JSON』可将当前全套经纬度、设备参数、分时电价、停电规则与投融资边界导出为标准 JSON 配置文件，随时通过『打开 JSON』跨设备复现。",
      },
    ],
    table: {
      headers: ["核心维度", "传统单层规划工具", "MG-OptSim Studio 混合架构"],
      rows: [
        ["容量寻优", "穷举网格搜索，维度爆炸慢", "HiGHS C++ 稀疏 MILP，数秒收敛全局最优"],
        ["控制回测", "完美先验（高估需量削减）", "严格因果五态 EMS，自动审计先验偏差 (Foresight Gap)"],
        ["电价结算", "简单分时电度电价", "6维账单：季节/周末TOU + kVA需量 + 跨月棘轮 + NEM结转 + 阶梯累进"],
        ["多能与风险", "仅电侧静态测算", "电-热-氢耦合 (CHP/TES/H2) + 多年分期扩容 + 蒙特卡洛 P10/P50/P90"],
      ],
    },
  },
  {
    id: "site",
    num: "02",
    title: "选址与气象/负荷资源 (Site)",
    subtitle: "全球交互式地图选点、PVGIS/NASA 卫星辐照与 50m 风速抓取、全年 365×24h 资源数据地图",
    image: "/manual_shots/01_site.png",
    caption: "图 2-1：选址与资源工作台（全球选点、卫星气象抓取、负荷与 50m 风速 365×24h DMap）",
    highlights: [
      "支持全球任意经纬度点击选址或一键切换 8 大海外典型工业区预设坐标",
      "在线自动抓取 PVGIS / NASA POWER 8,760 小时辐照、环境温度与 50m 高度参考风速（网络不可达时自动切换物理气象合成兜底）",
      "仿真前即可在 4 种全年 365×24h 数据地图（总负荷、光伏标幺出力、环境温度、50m 风速）中快速识别峰谷与季节规律",
    ],
    steps: [
      {
        head: "步骤 1 · 定位项目站点与光伏倾角",
        body: "在地图点击或直接输入纬度/经度、光伏倾角、方位角及跟踪方式（固定倾角 / 平单轴跟踪），点击『抓取卫星气象与 50m 风速』按钮，系统将自动生成并绑定 PV、温度与风速 CSV 曲线。",
      },
      {
        head: "步骤 2 · 切换资源数据地图 (DMap) 核验",
        body: "在右侧『全年 365×24h 资源数据地图』中可自由切换『总负荷 (kW)』『光伏标幺 (p.u.)』『环境温度 (°C)』『风速 (50m m/s)』，鼠标悬停即可读取任意天、任意小时的精确数值。",
      },
      {
        head: "步骤 3 · 核查月度分布与典型日负荷曲线",
        body: "底部图表同步呈现 1~12 月电量/等效利用小时分布及工作日 vs 周末 24 小时 T1/T2/T3 分级负荷堆叠波形；若启用 AIDC 模式，顶部 KPI 同步展示温度耦合 PUE 均值与峰值。",
      },
    ],
  },
  {
    id: "design",
    num: "03",
    title: "系统设计：多能拓扑、设备库与商业投融资 (Design)",
    subtitle: "HOMER 风格双母线矢量拓扑图、主流设备目录一键载入、电-热-氢多能母线与商业投融资配置",
    image: "/manual_shots/02_design_multi_energy.png",
    caption: "图 3-1：系统设计工作台（左侧组件树 + 中间参数面板 + 右侧实时联动 HOMER 电气与热/氢双扩展母线拓扑图）",
    highlights: [
      "右侧『系统电气单线拓扑图』实时响应 AC/DC 耦合切换、组件启停状态与预检自检结果（Ready to Calculate）",
      "内置工业设备参数库（储能舱/PCS、柴发机组、光伏组件、风电机组），一键套用并支持储能离散集装箱整数寻优",
      "支持电-热-氢综合能源枢纽：『热电联产 CHP + 锅炉 + 储热 TES』与『绿氢电解槽 + 储氢罐 + 燃料电池 FC』一键启用",
    ],
    steps: [
      {
        head: "直流耦合 vs 交流耦合切换",
        body: "在右侧拓扑图右上角点击『AC耦合 / DC耦合』即可切换光伏逆变器接入位置；拓扑图中的连接线和损耗约束将实时同步更新。",
      },
      {
        head: "配置四层动态 SOC 与构网稳控",
        body: "在『储能与构网 PCS』节点设置 Min / Backup / Alert / WorkMax 四层 SOC 水位线及储能集装箱单舱容量（设为 >0 自动启用 MILP 整数台数寻优）；在『稳控与开关策略』中配置 GFL/GFM 稳定比与 ≤20ms 离网快切范围。",
      },
      {
        head: "启用热电联产 CHP & 绿氢 H2 Hub",
        body: "点击左侧树或右侧拓扑图底部『热母线 CHP & 储热』/『氢母线 绿氢 H2 Hub』卡片，勾选启用或点击『一键载入工业蒸汽 CHP 方案 / 绿氢闭环方案』，即可将热负荷平衡、储热罐、绿氢制储发及外售绿氢收益纳入 MILP 全局寻优。",
      },
      {
        head: "设置商业投融资模式与绿电财税政策",
        body: "点击『投融资与税务』节点，可在『业主自投』『第三方投资 PPA（输入目标资本金 IRR 自动反算达标电价）』『EMC 合同能源管理（设置业主节电分成比例）』三种商业模式间自由切换，并配置 ITC 投资税收抵免、碳减排交易价与绿证 REC 单价。",
      },
    ],
    table: {
      headers: ["组件节点", "关键工程参数", "典型建议范围"],
      rows: [
        ["光伏阵列 (PV)", "直流上限、容配比、年衰减率、是否构网", "容配比 1.1~1.4，衰减 0.4%~0.55%/yr"],
        ["储能电池舱 (BESS)", "四层 SOC 水位、C-Rate、单舱离散容量、循环寿命", "SOC 15%/30%/90%/90%，0.5C (2h) 集装箱"],
        ["热电联产 (CHP & TES)", "峰值热负荷、CHP 电效率/热电比、天然气价、储热罐", "电效 0.36，热电比 1.25，锅炉效 0.88"],
        ["绿氢中心 (H2 Hub)", "电解电耗、储氢容量、FC 发电系数、外售绿氢价格", "电解 52 kWh/kg，FC 18 kWh/kg，售氢 5~9 $/kg"],
        ["投融资与税务", "WACC、贷款比例/利率、折旧税优、PPA 目标 IRR、ITC", "WACC 7%~9%，债务 70%，ITC 0%~30%"],
      ],
    },
  },
  {
    id: "tariff",
    num: "04",
    title: "电价规则与停电可靠性 (Tariff)",
    subtitle: "7 大海外标杆电价库、12×24 分时矩阵交互涂刷、kVA 需量棘轮、净计量结转与阶梯电价",
    image: "/manual_shots/03_tariff.png",
    caption: "图 4-1：电价与停电工作台（海外电价模板库、12×24 分时画刷、需量棘轮、NEM 净计量与阶梯电价、停电配置）",
    highlights: [
      "内置南非 Eskom Megaflex、加州 PG&E B-19、澳大利亚、德国、越南、沙特、中国广东 7 套真实海外工商业电价模板",
      "支持鼠标拖拽涂刷 12 月 × 24 小时尖/峰/平/谷电价矩阵，分别独立设置工作日与周末电价",
      "完整支持 kW/kVA 需量计费、11 个月跨月需量棘轮、零逆流防倒灌、月度/年度净计量结转 (NEM) 与多档阶梯累进倍率",
    ],
    steps: [
      {
        head: "套用国际电价模板或自定义画刷",
        body: "顶部卡片点击任意国家/电网电价模板即可一键覆写全套季节、TOU 与需量条款；也可选择『峰/平/谷』画笔在 12×24 矩阵上直接涂刷修改时段。",
      },
      {
        head: "配置净计量结转 (NEM) 与阶梯电价",
        body: "在左下『需量电费、跨月棘轮与防逆流条款』卡片中，选择净计量模式（关闭 / 月度结转 / 年度结转 True-Up）与抵扣系数；点击『载入 3 档阶梯示例』可快速测试月度累进电价在 MILP 与账单中的联动效果。",
      },
      {
        head: "设置计划停电、随机停电或上传实测 CSV",
        body: "右侧可配置 SAIFI（年均停电次数）、SAIDI（单次平均时长）、预警提前量（驱动储能触发 Alert 预充电），或直接上传现场 8,760 / 35,040 行实测负荷、光伏与温度 CSV 覆盖合成曲线。",
      },
    ],
  },
  {
    id: "optimizer",
    num: "05",
    title: "优化求解与多方案对比 (Results)",
    subtitle: "HiGHS MILP 全局容量寻优、固定装机实盘回测与多方案经济性/可靠性横向对比",
    image: "/manual_shots/04_optimizer.png",
    caption: "图 5-1：优化方案工作台（求解模式选择、实时进度条、已计算方案 KPI 横向对比表）",
    highlights: [
      "支持『HiGHS MILP 全局最优寻优』与『固定装机纯实盘回测』双模式，可先自动寻优再手工微调装机复核",
      "提供『代表块加速求解 (aggregated_fast，数秒完成)』与『全年精确求解 (full_year_exact)』两种 MILP 精度档位",
      "所有已完成方案自动落盘持久化，支持跨方案同屏对比装机规模、CAPEX、LCOE、税后 IRR、NPV、Min DSCR 与切换通过率",
    ],
    steps: [
      {
        head: "一键发起计算寻优",
        body: "在任意页面点击顶部绿色『Calculate · 计算寻优』按钮即可跳转本页；输入方案备注名，勾选是否顺带生成 5×5 敏感性矩阵与 Excel 模型，点击提交后系统在后台线程池运行并实时刷新进度。",
      },
      {
        head: "切入深度分析",
        body: "任务完成后，点击方案列表任意一行或『查看详情』，系统将自动切换至『仿真与财务 (Analytics)』页面加载该方案的全量波形、账单、财务与风险看板。",
      },
    ],
  },
  {
    id: "analytics",
    num: "06",
    title: "核心仿真分析与自由多变量示波器 (Analytics · Plotter)",
    subtitle: "9 大专业分析子页、三纵轴自由多变量示波器 (HOMER Plotter)、全年 DMap、6 维账单与 OST 相图",
    image: "/manual_shots/05_analytics_plotter.png",
    caption: "图 6-1：自由多变量时序示波器 Plotter（左轴功率/无功 + 右一轴 SOC% + 右二轴分时电价/PUE，支持任意天区间与 CSV 导出）",
    highlights: [
      "顶部 6 张高管 KPI 卡 + 绿色物理/财务守恒审计条（实时证明功率平衡残差 < 1e-6、充放互斥 = 0、期末债余 = 0）",
      "『自由多变量示波器 (Plotter)』提供 5 个一键工程预设（含电-热-氢多能协同），支持 26 个物理通道任意叠加、±7 天平移缩放与原始步长 CSV 下载",
      "『月度发电与全年 DMap』对标 HOMER Monthly Production 与 365×24h SOC/柴发/弃光热力地图；『OST 相图』在二维经济参数空间逐格重跑 MILP 识别最优技术路线边界",
    ],
    steps: [
      {
        head: "使用多变量示波器深度排查调度细节",
        body: "切至『自由多变量示波器 (Plotter)』，点击『削峰与电价联动』即可同屏对照负荷、光伏、储能充放电、SOC% 与红线分时电价阶梯；切换『自定义天区间』输入起止天数后点击右上角『导出窗口原始 CSV』即可下载未抽样的原始步长数据用于二次汇报。",
      },
      {
        head: "审计 6 维账单与先验偏差 (Foresight Gap)",
        body: "在『6维账单对比与先验偏差』子页对比 Base 原市电方案与微电网方案的电度费、基础需量、分时需量、棘轮追加与无功 kVA 影响，并定量查看理论 MILP 完美先验与实盘因果 EMS 的需量削减实现率。",
      },
      {
        head: "核验 20 年现金流、商业清算与电池 SOH",
        body: "在『20年现金流、DSCR 与电池 SOH』子页顶部查看商业模式（含反算达标 PPA 电价 / EMC 业主分成）、ITC 抵免及碳汇+REC 首年收益，下方联动呈现 FCFF/FCFE/DSCR（含 1.25x 银行警戒红线）及雨流循环+日历老化 SOH 轨迹。",
      },
    ],
  },
  {
    id: "multiyear_mc",
    num: "07",
    title: "高级决策引擎：多年滚动扩容 & 蒙特卡洛风险分析",
    subtitle: "对标 Xendee 与投行可融资性评估——量化分期延迟投资收益与 P10/P50/P90 风险敞口",
    image: "/manual_shots/06_multi_year.png",
    caption: "图 7-1：多年期滚动分期扩容规划（20 年累计装机 vs 负荷增长曲线、分期 CAPEX 现金流与一次性建满 NPC 对比）",
    highlights: [
      "多年滚动扩容 (Multi-Year)：综合负荷年增长、设备衰减与光伏/储能学习降本，多阶段求解 HiGHS MILP，定量对比『分期滚动扩容 NPC』vs『首日一次性建满 NPC』的延期投资净节省",
      "蒙特卡洛风险分析 (Monte Carlo)：拉丁超立方分层抽样全物理 EMS + 20 年财务清算，同步扰动光照、负荷、电价、燃油、造价、停电 6 大不确定因子",
      "输出银行级风险指标：P10/P50/P90 IRR/NPV/LCOE、NPV>0 胜率、DSCR≥1.25 可贷概率、VaR(95%)/CVaR(95%)、龙卷风归因图与 20 年现金流置信扇形图",
    ],
    steps: [
      {
        head: "运行多年期分期扩容规划",
        body: "进入『仿真与财务』→『多年期滚动扩容规划 (Multi-Year)』，设定负荷年增长率（如 4%/yr）、光伏/储能/风电学习降本率与投建里程碑（如 Y1/Y6/Y11/Y16），点击『运行多年滚动扩容寻优』，约 10 秒即可生成 20 年装机路线图与分期明细表。",
      },
      {
        head: "运行蒙特卡洛概率风险评估",
        body: "进入『蒙特卡洛风险分析 (Monte Carlo)』，选择样本数（20~80 次）并微调 6 大风险因子的标准差 σ%，点击『运行蒙特卡洛风险模拟』，几秒即可生成 PDF/CDF 概率分布直方图（可切换 NPV/IRR/LCOE）、龙卷风风险归因图与 P10/P50/P90 折现现金流扇形图。",
      },
    ],
  },
  {
    id: "export_faq",
    num: "08",
    title: "报告导出、云端部署与常见问题 (Export & FAQ)",
    subtitle: "一键生成中/英双语商业可研建议书（Word/PDF）、投行三区联动 Excel 与全量 CSV",
    image: "/manual_shots/08_export.png",
    caption: "图 8-1：报告导出中心（中英文 Word/PDF 商业建议书、投行三区 Excel 模型与原始逐时数据打包下载）",
    highlights: [
      "中/英双语商业可研建议书：内置高清矢量配图、容量清单、6 维电费对比、20 年财务摘要与 PPA/ITC/碳汇条款，支持 Word (.docx) 与 PDF 直接交付业主与投资方",
      "投行三区联动 Excel 模型 (financial_model.xlsx)：含动态 Excel 公式（NPV/IRR/DSCR 均可直接在 Excel 中改参数重算）",
      "云端 24/7 在线部署：代码库内置 Dockerfile、render.yaml 与 railway.json，推送 GitHub 后即可在 Render / Railway 一键上线，电脑关机也可随时通过浏览器访问",
    ],
    steps: [
      {
        head: "FAQ 1 · 为什么高需量场景下 MILP 求解结果与实盘 EMS 存在 Foresight Gap？",
        body: "这是本平台的特色审计指标：Layer 1 MILP 拥有全年完美先验，能提前 12 小时精准预知尖峰负荷；Layer 2 EMS 严格遵守因果律并叠加预报误差，Foresight Gap 量化了实际运行中因预测不确定性导致的需量节省折损（通常 5%~15%），使项目财务测算更保守、更易通过银行尽调。",
      },
      {
        head: "FAQ 2 · 在线卫星气象抓取失败或网络受限时怎么办？",
        body: "系统在 PVGIS / NASA POWER 接口超时或离线时会自动无缝降级至高精度地理物理合成引擎（依据纬度太阳赤纬角与气压气候模型），同时支持在『电价与停电』页手动上传本地实测 CSV 曲线。",
      },
      {
        head: "FAQ 3 · 如何让 CHP 或绿氢在 MILP 中被优先选中？",
        body: "系统严格按全生命周期净现值成本 (TAC) 最优决策。当天然气价格相对峰段电价存在足够气电价差且热负荷较高时，MILP 会自动配置 CHP 与储热罐；当存在弃光/谷电且外售绿氢单价高于制氢平准成本时，MILP 会自动配置电解槽、储氢罐与燃料电池。",
      },
      {
        head: "FAQ 4 · 如何在云端服务器上获得最快求解速度？",
        body: "建议前期方案探索使用 1h 步长 + 『代表块加速求解 (aggregated_fast)』，单次寻优仅需 1~3 秒；定稿汇报阶段再切回 15min 步长生成精细 CSV 与 Excel 报表。在 Render / Railway 建议选择 ≥ 2 GB 内存实例以确保并发寻优流畅。",
      },
    ],
  },
];

export const HelpManual: React.FC = () => {
  const [activeId, setActiveId] = useState<string>(CHAPTERS[0].id);
  const [query, setQuery] = useState<string>("");

  const filtered = CHAPTERS.filter((ch) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    const blob = [
      ch.title,
      ch.subtitle,
      ...ch.highlights,
      ...ch.steps.map((s) => `${s.head} ${s.body}`),
    ]
      .join(" ")
      .toLowerCase();
    return blob.includes(q);
  });

  const scrollTo = (id: string) => {
    setActiveId(id);
    const el = document.getElementById(`manual-ch-${id}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="grid grid-cols-12 gap-4 items-start">
      {/* Left Sticky TOC Sidebar */}
      <aside className="col-span-12 lg:col-span-3 xl:col-span-2 lg:sticky lg:top-16 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden">
        <div className="px-3.5 py-3 border-b border-[#DCE4EE] bg-[#0F2E4D] text-white">
          <div className="flex items-center gap-2 text-xs font-bold">
            <BookOpen className="w-4 h-4 text-emerald-300" />
            <span>使用手册目录</span>
          </div>
          <div className="text-[10.5px] text-sky-200 mt-0.5">MG-OptSim Studio v2.0</div>
        </div>

        <div className="p-2.5 border-b border-slate-100">
          <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs">
            <Search className="w-3.5 h-3.5 text-slate-400 shrink-0" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜索功能 / 参数 / FAQ..."
              className="w-full bg-transparent text-slate-800 focus:outline-none text-xs"
            />
          </div>
        </div>

        <nav className="p-2 space-y-1 text-xs">
          {CHAPTERS.map((ch) => (
            <button
              key={ch.id}
              type="button"
              onClick={() => scrollTo(ch.id)}
              className={`w-full text-left px-2.5 py-2 rounded-lg flex items-start gap-2 transition ${
                activeId === ch.id
                  ? "bg-[#EFF6FF] text-[#1565A8] font-semibold border border-[#BFDBFE]"
                  : "text-slate-600 hover:bg-slate-50 border border-transparent"
              }`}
            >
              <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 shrink-0">
                {ch.num}
              </span>
              <span className="leading-snug">{ch.title}</span>
            </button>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-100 bg-[#F8FAFC]">
          <a
            href="/api/manual/docx"
            download="MG-OptSim_Studio_用户使用手册.docx"
            data-testid="download-manual-docx-sidebar"
            className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] text-white text-xs font-semibold shadow-sm transition"
          >
            <Download className="w-3.5 h-3.5" />
            下载 Word 图文手册
          </a>
        </div>
      </aside>

      {/* Main Illustrated Manual Body */}
      <div className="col-span-12 lg:col-span-9 xl:col-span-10 space-y-4">
        {/* Hero Banner */}
        <div className="rounded-xl border border-[#DCE4EE] bg-gradient-to-r from-[#0F2E4D] via-[#133E68] to-[#1565A8] text-white p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1.5 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/15 text-[11px] font-medium text-emerald-200">
              <Sparkles className="w-3 h-3" /> 全能多能微电网规划与仿真平台 · 官方图文操作手册
            </div>
            <h1 className="text-xl font-bold tracking-tight">MG-OptSim Studio 用户使用手册 (v2.0 商业全能版)</h1>
            <p className="text-xs text-sky-100/90 leading-relaxed">
              完整覆盖海外工商业、海岛构网与 AIDC 智算三大工程场景，涵盖全球卫星风光资源、多能拓扑 (电-热-氢)、6 维复杂电价、HiGHS MILP 全局寻优、因果 EMS 回测、自由多变量示波器、多年期滚动扩容及蒙特卡洛投行风险评估。
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href="/api/manual/docx"
              download="MG-OptSim_Studio_用户使用手册.docx"
              data-testid="download-manual-docx-hero"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] text-white text-xs font-bold shadow transition"
            >
              <Download className="w-4 h-4" />
              下载 Word 图文手册 (.docx)
            </a>
          </div>
        </div>

        {/* Chapters */}
        {filtered.map((ch) => (
          <section
            key={ch.id}
            id={`manual-ch-${ch.id}`}
            className="rounded-xl border border-[#DCE4EE] bg-white p-5 shadow-sm space-y-4 scroll-mt-16"
          >
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded bg-[#1565A8] text-white font-mono text-xs font-bold">
                    第 {ch.num} 章
                  </span>
                  <h2 className="text-base font-bold text-[#0F2E4D]">{ch.title}</h2>
                </div>
                <p className="text-xs text-slate-500 mt-1">{ch.subtitle}</p>
              </div>
              {ch.id === "export_faq" ? (
                <HelpCircle className="w-5 h-5 text-[#1565A8]" />
              ) : ch.id === "design" ? (
                <Layers className="w-5 h-5 text-[#1565A8]" />
              ) : (
                <Cloud className="w-5 h-5 text-[#1565A8]" />
              )}
            </div>

            {/* Key Highlights */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
              {ch.highlights.map((hl, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-emerald-200/80 bg-emerald-50/40 px-3 py-2 text-xs text-slate-700 flex items-start gap-2"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#0D9468] shrink-0 mt-0.5" />
                  <span className="leading-relaxed">{hl}</span>
                </div>
              ))}
            </div>

            {/* Real UI Screenshot */}
            {ch.image && (
              <figure className="rounded-lg border border-[#DCE4EE] bg-[#F8FAFC] p-2.5 space-y-1.5">
                <img
                  src={ch.image}
                  alt={ch.caption || ch.title}
                  loading="lazy"
                  className="w-full rounded border border-slate-200 shadow-sm"
                />
                {ch.caption && (
                  <figcaption className="text-center text-[11px] text-slate-500 font-medium">
                    {ch.caption}
                  </figcaption>
                )}
              </figure>
            )}

            {/* Extra Monte Carlo Screenshot for Chapter 07 */}
            {ch.id === "multiyear_mc" && (
              <figure className="rounded-lg border border-[#DCE4EE] bg-[#F8FAFC] p-2.5 space-y-1.5">
                <img
                  src="/manual_shots/07_monte_carlo.png"
                  alt="蒙特卡洛风险分析界面截图"
                  loading="lazy"
                  className="w-full rounded border border-slate-200 shadow-sm"
                />
                <figcaption className="text-center text-[11px] text-slate-500 font-medium">
                  图 7-2：蒙特卡洛概率风险评估（PDF/CDF 概率分布、6 因子龙卷风归因图与 20 年现金流置信扇形图）
                </figcaption>
              </figure>
            )}

            {/* Detailed Operational Steps */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {ch.steps.map((st, sIdx) => (
                <div key={sIdx} className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-3 space-y-1">
                  <div className="text-xs font-bold text-[#0F2E4D]">{st.head}</div>
                  <p className="text-xs text-slate-600 leading-relaxed">{st.body}</p>
                </div>
              ))}
            </div>

            {/* Reference Parameter Table */}
            {ch.table && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse border border-slate-200 rounded-lg overflow-hidden">
                  <thead>
                    <tr className="bg-[#0F2E4D] text-white text-left">
                      {ch.table.headers.map((h) => (
                        <th key={h} className="py-2 px-3 font-semibold">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {ch.table.rows.map((row, rIdx) => (
                      <tr key={rIdx} className={rIdx % 2 === 0 ? "bg-white" : "bg-[#F8FAFC]"}>
                        {row.map((cell, cIdx) => (
                          <td
                            key={cIdx}
                            className={`py-2 px-3 ${cIdx === 0 ? "font-semibold text-[#0F2E4D] whitespace-nowrap" : "text-slate-700"}`}
                          >
                            {cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ))}

        {filtered.length === 0 && (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-xs text-slate-500">
            未找到匹配 “{query}” 的手册章节，请尝试其他关键词（如：需量、风速、PPA、CHP、绿氢、蒙特卡洛）。
          </div>
        )}
      </div>
    </div>
  );
};
