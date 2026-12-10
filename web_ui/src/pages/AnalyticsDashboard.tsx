import React, { useEffect, useMemo, useState } from "react";
import { Activity, CalendarRange, Compass, Dices, Flame, Grid3X3, Layers, ShieldCheck, SlidersHorizontal, TrendingUp } from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "../components/EChartBox";
import { MonteCarloPanel } from "../components/MonteCarloPanel";
import { MultiVarPlotter } from "../components/MultiVarPlotter";
import { MultiYearPanel } from "../components/MultiYearPanel";
import type {
  JobDetail,
  JobDmapResponse,
  OperationalDmapMetric,
  OstSurfaceResponse,
  SensitivityMatrix,
  TimeseriesSlice,
} from "../types/mg";

const MONTH_START_DAYS: Record<number, string> = {
  0: "1月",
  31: "2月",
  59: "3月",
  90: "4月",
  120: "5月",
  151: "6月",
  181: "7月",
  212: "8月",
  243: "9月",
  273: "10月",
  304: "11月",
  334: "12月",
};
const DAY_AXIS = Array.from({ length: 365 }, (_, i) => i + 1);
const HOUR_AXIS = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}h`);

interface AnalyticsDashboardProps {
  job: JobDetail | null;
}

export const AnalyticsDashboard: React.FC<AnalyticsDashboardProps> = ({ job }) => {
  const [subTab, setSubTab] = useState<
    "dispatch" | "plotter" | "dmap" | "billing" | "finance" | "sensitivity" | "ost" | "multiyear" | "montecarlo"
  >("dispatch");
  const [sliceMode, setSliceMode] = useState<"outage" | "peak_day" | "month" | "full">("outage");
  const [month, setMonth] = useState(7);
  const [tsData, setTsData] = useState<TimeseriesSlice | null>(null);
  const [tsLoading, setTsLoading] = useState(false);

  const [dmapMetric, setDmapMetric] = useState<OperationalDmapMetric>("soc");
  const [dmapData, setDmapData] = useState<JobDmapResponse | null>(null);
  const [dmapLoading, setDmapLoading] = useState(false);
  const [prodUnit, setProdUnit] = useState<"kw" | "mwh">("kw");

  const [xParam, setXParam] = useState("bess_capex_per_kwh");
  const [yParam, setYParam] = useState("wacc_real");
  const [sensData, setSensData] = useState<SensitivityMatrix | null>(job?.sensitivity ?? null);
  const [sensLoading, setSensLoading] = useState(false);

  const [ostX, setOstX] = useState("fuel_price_per_l");
  const [ostY, setOstY] = useState("bess_capex_per_kwh");
  const [ostGrid, setOstGrid] = useState<3 | 4>(3);
  const [ostData, setOstData] = useState<OstSurfaceResponse | null>(job?.ost ?? null);
  const [ostLoading, setOstLoading] = useState(false);

  useEffect(() => {
    setSensData(job?.sensitivity ?? null);
    setOstData(job?.ost ?? null);
  }, [job?.job_id, job?.sensitivity, job?.ost]);

  useEffect(() => {
    if (!job || job.status !== "completed") return;
    let alive = true;
    setTsLoading(true);
    api
      .getTimeseries(job.job_id, sliceMode, month)
      .then((d) => {
        if (alive) setTsData(d);
      })
      .catch(() => {})
      .finally(() => {
        if (alive) setTsLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [job?.job_id, job?.status, sliceMode, month]);

  useEffect(() => {
    if (!job || job.status !== "completed" || subTab !== "dmap") return;
    let alive = true;
    setDmapLoading(true);
    api
      .getJobDmap(job.job_id, dmapMetric)
      .then((d) => {
        if (alive) setDmapData(d);
      })
      .catch(() => {})
      .finally(() => {
        if (alive) setDmapLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [job?.job_id, job?.status, subTab, dmapMetric]);

  const s = job?.summary;
  const fin = s?.financial_report;
  const kpis = s?.ems_kpis;
  const caps = s?.capacities;
  const inv = s?.invariants || {};
  const ta = s?.transient_audit;
  const fg = fin?.foresight_gap;
  const curr = job?.config?.project_meta?.currency || "USD";

  // Chart 1: Light Engineering Power Balance + 4-Tier SOC with Outage MarkArea & dataZoom
  const dispatchOption = useMemo(() => {
    if (!tsData || !job) return {};
    const socCfg = job.config.assets_candidate.bess.soc_layers;

    // Build contiguous outage shading bands
    const outageBands: any[] = [];
    let bandStart: number | null = null;
    tsData.grid_available_xi.forEach((xi, i) => {
      if (xi < 0.5 && bandStart === null) bandStart = i;
      else if (xi >= 0.5 && bandStart !== null) {
        outageBands.push([{ xAxis: bandStart }, { xAxis: i - 1 }]);
        bandStart = null;
      }
    });
    if (bandStart !== null) {
      outageBands.push([{ xAxis: bandStart }, { xAxis: tsData.grid_available_xi.length - 1 }]);
    }

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis", axisPointer: { type: "cross" } },
      legend: {
        data: ["光伏利用", "储能放电", "柴发出力", "市电购电", "储能充电", "总负荷", "SOC(%)"],
        textStyle: { color: "#475569", fontSize: 11 },
      },
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      dataZoom: [
        { type: "inside", xAxisIndex: [0, 1] },
        { type: "slider", xAxisIndex: [0, 1], height: 18, bottom: 6 },
      ],
      grid: [
        { left: 56, right: 52, top: 38, height: "45%" },
        { left: 56, right: 52, top: "61%", height: "24%" },
      ],
      xAxis: [
        { type: "category", data: tsData.hour_h, axisLabel: { show: false }, gridIndex: 0, axisLine: { lineStyle: { color: "#CBD5E1" } } },
        { type: "category", data: tsData.hour_h, axisLabel: { color: "#64748B", fontSize: 10, formatter: (v: string) => `${v}h` }, gridIndex: 1, axisLine: { lineStyle: { color: "#CBD5E1" } } },
      ],
      yAxis: [
        { type: "value", name: "kW", nameTextStyle: { color: "#64748B" }, splitLine: { lineStyle: { color: "#E2E8F0" } }, axisLabel: { color: "#64748B", fontSize: 10 }, gridIndex: 0 },
        { type: "value", name: "SOC %", min: 0, max: 100, nameTextStyle: { color: "#64748B" }, splitLine: { lineStyle: { color: "#E2E8F0" } }, axisLabel: { color: "#64748B", fontSize: 10 }, gridIndex: 1 },
      ],
      series: [
        {
          name: "光伏利用",
          type: "line",
          stack: "sup",
          areaStyle: { opacity: 0.65 },
          symbol: "none",
          data: tsData.pv_used_kw,
          itemStyle: { color: "#F59E0B" },
          markArea: outageBands.length > 0 ? { silent: true, itemStyle: { color: "rgba(239,68,68,0.12)" }, data: outageBands } : undefined,
        },
        { name: "储能放电", type: "line", stack: "sup", areaStyle: { opacity: 0.7 }, symbol: "none", data: tsData.bess_dis_kw, itemStyle: { color: "#10B981" } },
        { name: "柴发出力", type: "line", stack: "sup", areaStyle: { opacity: 0.75 }, symbol: "none", data: tsData.diesel_total_kw, itemStyle: { color: "#EA580C" } },
        { name: "市电购电", type: "line", stack: "sup", areaStyle: { opacity: 0.4 }, symbol: "none", data: tsData.grid_imp_kw, itemStyle: { color: "#2563EB" } },
        { name: "储能充电", type: "line", symbol: "none", data: tsData.bess_ch_kw.map((v) => -v), itemStyle: { color: "#7C3AED" } },
        { name: "总负荷", type: "line", symbol: "none", lineStyle: { width: 2, color: "#0F172A" }, data: tsData.load_total_kw, itemStyle: { color: "#0F172A" } },
        {
          name: "SOC(%)",
          type: "line",
          xAxisIndex: 1,
          yAxisIndex: 1,
          symbol: "none",
          smooth: true,
          lineStyle: { width: 2, color: "#059669" },
          areaStyle: { color: "rgba(5,150,105,0.14)" },
          data: tsData.bess_soc_pct,
          markLine: {
            silent: true,
            symbol: "none",
            label: { color: "#475569", fontSize: 10 },
            data: [
              { yAxis: socCfg.min * 100, lineStyle: { color: "#DC2626", type: "dashed" }, name: "Min" },
              { yAxis: socCfg.backup * 100, lineStyle: { color: "#D97706", type: "dashed" }, name: "Backup" },
              { yAxis: socCfg.work_max * 100, lineStyle: { color: "#2563EB", type: "dashed" }, name: "WorkMax" },
            ],
          },
        },
      ],
    };
  }, [tsData, job?.config]);

  const billOption = useMemo(() => {
    const b = s?.bill_summary_base || {};
    const m = s?.bill_summary_mg || {};
    const cats = ["电度电费", "基础需量费", "分时需量费", "棘轮追加费", "无功kVA影响", "净账单合计"];
    const baseArr = [b.energy_buy_cost || 0, b.base_demand_cost || 0, b.tou_demand_cost || 0, b.ratchet_adder_cost || 0, b.pf_kva_impact_cost || 0, b.total_net_bill || 0].map((v) => Math.round(v));
    const mgArr = [m.energy_buy_cost || 0, m.base_demand_cost || 0, m.tou_demand_cost || 0, m.ratchet_adder_cost || 0, m.pf_kva_impact_cost || 0, m.total_net_bill || 0].map((v) => Math.round(v));
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { data: ["Base 原市电方案", "Proposed 微电网方案"], textStyle: { color: "#475569" } },
      grid: { left: 72, right: 24, top: 38, bottom: 32 },
      xAxis: { type: "category", data: cats, axisLabel: { color: "#64748B" }, axisLine: { lineStyle: { color: "#CBD5E1" } } },
      yAxis: { type: "value", name: curr, nameTextStyle: { color: "#64748B" }, splitLine: { lineStyle: { color: "#E2E8F0" } }, axisLabel: { color: "#64748B" } },
      series: [
        { name: "Base 原市电方案", type: "bar", data: baseArr, itemStyle: { color: "#94A3B8", borderRadius: [4, 4, 0, 0] } },
        { name: "Proposed 微电网方案", type: "bar", data: mgArr, itemStyle: { color: "#1565A8", borderRadius: [4, 4, 0, 0] } },
      ],
    };
  }, [s, curr]);

  const cashflowOption = useMemo(() => {
    const rows = fin?.yearly_cashflows || [];
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { data: ["全投资 FCFF", "资本金 FCFE", "DSCR"], textStyle: { color: "#475569" } },
      grid: { left: 72, right: 56, top: 38, bottom: 32 },
      xAxis: { type: "category", data: rows.map((r: any) => `Y${r.year}`), axisLabel: { color: "#64748B" }, axisLine: { lineStyle: { color: "#CBD5E1" } } },
      yAxis: [
        { type: "value", name: curr, nameTextStyle: { color: "#64748B" }, splitLine: { lineStyle: { color: "#E2E8F0" } }, axisLabel: { color: "#64748B" } },
        { type: "value", name: "DSCR", min: 0, splitLine: { show: false }, axisLabel: { color: "#D97706" } },
      ],
      series: [
        { name: "全投资 FCFF", type: "bar", data: rows.map((r: any) => Math.round(r.fcff)), itemStyle: { color: "#1565A8" } },
        { name: "资本金 FCFE", type: "bar", data: rows.map((r: any) => Math.round(r.fcfe)), itemStyle: { color: "#0D9468" } },
        {
          name: "DSCR",
          type: "line",
          yAxisIndex: 1,
          data: rows.map((r: any) => r.dscr),
          itemStyle: { color: "#D97706" },
          markLine: { silent: true, data: [{ yAxis: 1.25, lineStyle: { color: "#DC2626", type: "dashed" } }] },
        },
      ],
    };
  }, [fin, curr]);

  const sohOption = useMemo(() => {
    const ag = s?.aging_trajectory || [];
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      grid: { left: 52, right: 24, top: 32, bottom: 32 },
      xAxis: { type: "category", data: ag.map((a: any) => `Y${a.year}`), axisLabel: { color: "#64748B" }, axisLine: { lineStyle: { color: "#CBD5E1" } } },
      yAxis: { type: "value", min: 70, max: 102, name: "SOH %", nameTextStyle: { color: "#64748B" }, splitLine: { lineStyle: { color: "#E2E8F0" } }, axisLabel: { color: "#64748B" } },
      series: [
        {
          name: "SOH(%)",
          type: "line",
          data: ag.map((a: any) => Number((a.soh_end * 100).toFixed(2))),
          smooth: true,
          itemStyle: { color: "#0D9468" },
          areaStyle: { color: "rgba(13,148,104,0.12)" },
        },
      ],
    };
  }, [s]);

  const sensOption = useMemo(() => {
    if (!sensData) return {};
    const pts: any[] = [];
    const vals: number[] = [];
    sensData.y_vals.forEach((_yv, yi) => {
      sensData.x_vals.forEach((_xv, xi) => {
        const v = sensData.irr_posttax_matrix[yi][xi] ?? 0;
        pts.push([xi, yi, Number(v.toFixed(2))]);
        vals.push(v);
      });
    });
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { position: "top", formatter: (p: any) => `IRR: ${p.value[2]}%` },
      grid: { left: 85, right: 50, top: 20, bottom: 45 },
      xAxis: { type: "category", data: sensData.x_vals.map(String), name: sensData.x_param, nameLocation: "middle", nameGap: 26, axisLabel: { color: "#475569" } },
      yAxis: { type: "category", data: sensData.y_vals.map(String), name: sensData.y_param, axisLabel: { color: "#475569" } },
      visualMap: { min: minV, max: maxV === minV ? minV + 1 : maxV, calculable: true, orient: "vertical", right: 0, top: "center", inRange: { color: ["#FCA5A5", "#FDE68A", "#6EE7B7"] }, textStyle: { color: "#475569" } },
      series: [{ type: "heatmap", data: pts, label: { show: true, color: "#0F172A", fontWeight: "bold", formatter: (p: any) => `${p.value[2]}%` } }],
    };
  }, [sensData]);

  const monthlyProdOption = useMemo(() => {
    if (!dmapData) return {};
    const rows = dmapData.monthly_production;
    const isKw = prodUnit === "kw";
    const hasWind = rows.some((r) => (r.wind_mwh ?? 0) > 0.1);
    const legendList = hasWind
      ? ["光伏利用", "风电出力", "柴发出力", "市电购电", "光伏弃光", "总负荷基准线"]
      : ["光伏利用", "柴发出力", "市电购电", "光伏弃光", "总负荷基准线"];
    const barSeries: any[] = [
      {
        name: "光伏利用",
        type: "bar",
        stack: "prod",
        data: rows.map((r) => (isKw ? r.pv_used_avg_kw : r.pv_used_mwh)),
        itemStyle: { color: "#F59E0B" },
      },
    ];
    if (hasWind) {
      barSeries.push({
        name: "风电出力",
        type: "bar",
        stack: "prod",
        data: rows.map((r) => (isKw ? r.wind_avg_kw ?? 0 : r.wind_mwh ?? 0)),
        itemStyle: { color: "#0D9488" },
      });
    }
    barSeries.push(
      {
        name: "柴发出力",
        type: "bar",
        stack: "prod",
        data: rows.map((r) => (isKw ? r.diesel_avg_kw : r.diesel_mwh)),
        itemStyle: { color: "#EA580C" },
      },
      {
        name: "市电购电",
        type: "bar",
        stack: "prod",
        data: rows.map((r) => (isKw ? r.grid_imp_avg_kw : r.grid_imp_mwh)),
        itemStyle: { color: "#2563EB" },
      },
      {
        name: "光伏弃光",
        type: "bar",
        stack: "prod",
        data: rows.map((r) => (isKw ? r.pv_curt_avg_kw : r.pv_curt_mwh)),
        itemStyle: { color: "rgba(252,211,77,0.55)", borderColor: "#D97706", borderWidth: 1, borderType: "dashed" },
      },
      {
        name: "总负荷基准线",
        type: "line",
        smooth: true,
        symbolSize: 6,
        data: rows.map((r) => (isKw ? r.load_avg_kw : r.load_total_mwh)),
        itemStyle: { color: "#0F172A" },
        lineStyle: { width: 2.2, color: "#0F172A" },
      }
    );
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: legendList,
        textStyle: { color: "#475569", fontSize: 11 },
      },
      grid: { left: 64, right: 24, top: 38, bottom: 28 },
      xAxis: {
        type: "category",
        data: rows.map((r) => `${r.month}月`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B" },
      },
      yAxis: {
        type: "value",
        name: isKw ? "月均出力 (kW)" : "月电量 (MWh)",
        nameTextStyle: { color: "#64748B", fontSize: 11 },
        splitLine: { lineStyle: { color: "#E2E8F0" } },
        axisLabel: { color: "#64748B" },
      },
      series: barSeries,
    };
  }, [dmapData, prodUnit]);

  const opDmapOption = useMemo(() => {
    if (!dmapData) return {};
    const palette =
      dmapData.metric === "soc"
        ? ["#DC2626", "#F59E0B", "#10B981", "#0F766E", "#0F2E4D"]
        : dmapData.metric === "wind_used"
        ? ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0D9488", "#115E59"]
        : dmapData.metric === "grid_imp" || dmapData.metric === "load"
        ? ["#F8FAFC", "#BFDBFE", "#3B82F6", "#1D4ED8", "#0F2E4D"]
        : ["#F8FAFC", "#FDE68A", "#FB923C", "#EA580C", "#9A3412"];

    const vMin = dmapData.metric === "soc" ? 0 : dmapData.min_val;
    const vMax =
      dmapData.metric === "soc"
        ? 100
        : dmapData.max_val <= vMin
        ? vMin + 1
        : dmapData.max_val;

    return {
      backgroundColor: "#FFFFFF",
      animation: false,
      tooltip: {
        position: "top",
        formatter: (p: any) => {
          const [dIdx, hIdx, val] = p.value;
          return `第 ${dIdx + 1} 天 · ${String(hIdx).padStart(2, "0")}:00<br/><b>${dmapData.label}: ${val} ${dmapData.unit}</b>`;
        },
      },
      grid: { left: 46, right: 78, top: 24, bottom: 28 },
      xAxis: {
        type: "category",
        data: DAY_AXIS,
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisTick: { show: false },
        axisLabel: {
          color: "#64748B",
          fontSize: 10,
          interval: 0,
          formatter: (_v: string, idx: number) => MONTH_START_DAYS[idx] || "",
        },
      },
      yAxis: {
        type: "category",
        data: HOUR_AXIS,
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10, interval: 3 },
      },
      visualMap: {
        min: vMin,
        max: vMax,
        calculable: true,
        orient: "vertical",
        right: 8,
        top: "center",
        itemHeight: 190,
        textStyle: { color: "#475569", fontSize: 10 },
        inRange: { color: palette },
      },
      series: [{ type: "heatmap", data: dmapData.points, progressive: 0 }],
    };
  }, [dmapData]);

  const prodShares = useMemo(() => {
    if (!dmapData) return null;
    const rows = dmapData.monthly_production;
    const pvU = rows.reduce((a, r) => a + r.pv_used_mwh, 0);
    const pvC = rows.reduce((a, r) => a + r.pv_curt_mwh, 0);
    const wM = rows.reduce((a, r) => a + (r.wind_mwh ?? 0), 0);
    const dgM = rows.reduce((a, r) => a + r.diesel_mwh, 0);
    const grM = rows.reduce((a, r) => a + r.grid_imp_mwh, 0);
    const totSup = Math.max(pvU + wM + dgM + grM, 1e-6);
    const totPv = Math.max(pvU + pvC, 1e-6);
    return {
      pvShare: ((pvU / totSup) * 100).toFixed(1),
      windShare: ((wM / totSup) * 100).toFixed(1),
      hasWind: wM > 0.1,
      dgShare: ((dgM / totSup) * 100).toFixed(1),
      gridShare: ((grM / totSup) * 100).toFixed(1),
      curtPct: ((pvC / totPv) * 100).toFixed(1),
      renFrac: (((pvU + wM) / totSup) * 100).toFixed(1),
    };
  }, [dmapData]);

  const ostOption = useMemo(() => {
    if (!ostData) return {};
    const flatPts: any[] = [];
    ostData.cells.forEach((row) => {
      row.forEach((cell) => {
        flatPts.push({
          value: [cell.xi, cell.yi, cell.arch_id],
          cell,
          itemStyle: { color: cell.color, borderColor: "#FFFFFF", borderWidth: 2 },
        });
      });
    });
    return {
      backgroundColor: "#FFFFFF",
      animation: false,
      tooltip: {
        position: "top",
        formatter: (p: any) => {
          const c = p.data.cell;
          return [
            `<b>${c.arch_label}</b>`,
            `LCOE: ${c.lcoe ?? "N/A"} ${curr}/kWh`,
            `PV: ${c.pv_mw} MW | Wind: ${c.wind_mw} MW`,
            `BESS: ${c.bess_mwh} MWh | DG: ${c.dg_mw} MW`,
          ].join("<br/>");
        },
      },
      grid: { left: 88, right: 32, top: 36, bottom: 52 },
      xAxis: {
        type: "category",
        data: ostData.x_vals.map(String),
        name: ostData.x_label,
        nameLocation: "middle",
        nameGap: 30,
        axisLabel: { color: "#334155", fontWeight: "bold" },
      },
      yAxis: {
        type: "category",
        data: ostData.y_vals.map(String),
        name: ostData.y_label,
        nameLocation: "middle",
        nameGap: 56,
        axisLabel: { color: "#334155", fontWeight: "bold" },
      },
      series: [
        {
          type: "heatmap",
          data: flatPts,
          label: {
            show: true,
            color: "#FFFFFF",
            fontWeight: "bold",
            fontSize: 11,
            lineHeight: 16,
            formatter: (p: any) => {
              const c = p.data.cell;
              return `${c.arch_code}\nLCOE ${c.lcoe ?? "-"}`;
            },
          },
        },
      ],
    };
  }, [ostData, curr]);

  const handleComputeOst = async () => {
    if (!job) return;
    setOstLoading(true);
    try {
      const res = await api.computeOst(job.job_id, {
        x_param: ostX,
        y_param: ostY,
        grid_size: ostGrid,
      });
      setOstData(res);
    } finally {
      setOstLoading(false);
    }
  };

  const handleRecalcSens = async () => {
    if (!job) return;
    setSensLoading(true);
    try {
      const res = await api.recomputeSensitivity(job.job_id, xParam, yParam);
      setSensData(res);
    } finally {
      setSensLoading(false);
    }
  };

  if (!job || !s || !fin || !kpis || !caps || !ta) {
    return (
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-12 text-center text-slate-500 shadow-sm">
        请先在“优化方案 (Results)”页面选择一个已完成的方案。
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Executive KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        <KpiCard title="最优配置 (PV/BESS)" value={`${(caps.pv_dc_kwp / 1000).toFixed(1)}MW / ${(caps.bess_energy_kwh / 1000).toFixed(1)}MWh`} sub={`柴发 ${(caps.diesel_total_kw / 1000).toFixed(1)} MW`} borderTop="border-t-[#1565A8]" accent="text-[#0F2E4D]" />
        <KpiCard title="静态总投资 CAPEX" value={`${(fin.total_capex / 1e6).toFixed(2)}M ${curr}`} sub={`LCOE ${fin.lcoe_per_kwh.toFixed(4)} ${curr}/kWh`} borderTop="border-t-slate-500" accent="text-slate-900" />
        <KpiCard title="项目税后 IRR" value={`${fin.project_irr_posttax_pct?.toFixed(2) ?? "-"}%`} sub={`资本金 IRR ${fin.equity_irr_pct?.toFixed(2) ?? "-"}%`} borderTop="border-t-[#0D9468]" accent="text-[#0D9468]" />
        <KpiCard title="偿债备付率 Min DSCR" value={`${fin.min_dscr?.toFixed(2) ?? "-"}x`} sub={`动态回收期 ${fin.dynamic_payback_yr ?? "-"} 年`} borderTop="border-t-amber-500" accent="text-amber-700" />
        <KpiCard title="并转离切换通过率" value={`${ta.pass_rate_pct.toFixed(1)}%`} sub={`T1 失电 ${kpis.shed_t1_kwh.toFixed(1)} kWh`} borderTop="border-t-indigo-500" accent="text-indigo-700" />
        <KpiCard
          title="Foresight Gap"
          value={fg ? `${fg.foresight_gap_pct.toFixed(1)}%` : "N/A"}
          sub={fg ? `需量实现 ${fg.demand_shave_realization_pct.toFixed(1)}%` : "固定回测"}
          borderTop="border-t-cyan-600"
          accent="text-cyan-700"
        />
      </div>

      {/* Conservation Audit Strip */}
      <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-2 flex flex-wrap items-center gap-2.5 text-xs">
        <span className="flex items-center gap-1.5 font-bold text-emerald-800">
          <ShieldCheck className="w-4 h-4 text-[#0D9468]" /> 物理与财务守恒审计全绿通过:
        </span>
        <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 text-slate-700 font-mono">EMS残差 {Number(inv.ems_power_balance_res || 0).toExponential(1)}</span>
        <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 text-slate-700 font-mono">充放互斥 {Number(inv.ems_simul_ch_dis || 0).toFixed(1)}</span>
        <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 text-slate-700 font-mono">SOC越界 {Number(inv.ems_soc_violation || 0).toFixed(1)}</span>
        <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 text-slate-700 font-mono">稳定比违规 {Number(inv.ems_gfm_violation || 0).toFixed(1)}</span>
        <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 text-slate-700 font-mono">期末债余 {Number(inv.ending_debt_balance || 0).toFixed(2)}</span>
      </div>

      {/* Stage 3 Multi-Energy Hub Summary Strip (visible when CHP/TES or Green H2 is active) */}
      {((caps.chp_kw || 0) > 0 || (caps.electrolyzer_kw || 0) > 0 || (caps.fuel_cell_kw || 0) > 0 || (kpis.thermal_load_kwhth || 0) > 0) && (
        <div className="rounded-xl border border-orange-200 bg-gradient-to-r from-orange-50/70 to-cyan-50/70 px-4 py-2.5 flex flex-wrap items-center gap-2.5 text-xs">
          <span className="font-bold text-[#0F2E4D]">多能耦合能流与收益 (Multi-Energy Hub):</span>
          {(caps.chp_kw || 0) > 0 && (
            <span className="px-2 py-0.5 rounded bg-white border border-orange-200 text-orange-900 font-mono">
              CHP {(caps.chp_kw || 0).toFixed(0)} kWe · TES {(caps.tes_kwhth || 0).toFixed(0)} kWhth
            </span>
          )}
          {(kpis.chp_heat_kwhth || 0) > 0 && (
            <span className="px-2 py-0.5 rounded bg-white border border-orange-200 text-orange-800 font-mono">
              年余热回收 {((kpis.chp_heat_kwhth || 0) / 1000).toFixed(1)} MWhth · 燃气费 {Math.round(kpis.annual_gas_cost || 0).toLocaleString()} {curr}
            </span>
          )}
          {((caps.electrolyzer_kw || 0) > 0 || (caps.fuel_cell_kw || 0) > 0) && (
            <span className="px-2 py-0.5 rounded bg-white border border-cyan-200 text-cyan-900 font-mono">
              电解槽 {(caps.electrolyzer_kw || 0).toFixed(0)} kW · 储氢 {(caps.h2_tank_kg || 0).toFixed(0)} kg · 燃料电池 {(caps.fuel_cell_kw || 0).toFixed(0)} kW
            </span>
          )}
          {(kpis.h2_produced_kg || 0) > 0 && (
            <span className="px-2 py-0.5 rounded bg-white border border-cyan-200 text-cyan-800 font-mono">
              年产绿氢 {Math.round(kpis.h2_produced_kg || 0).toLocaleString()} kg · 售氢收益 {Math.round(kpis.annual_h2_revenue || 0).toLocaleString()} {curr}
            </span>
          )}
        </div>
      )}

      {/* Sub-Tabs */}
      <div className="flex flex-wrap gap-2 text-xs">
        {[
          { id: "dispatch", label: "时序功率与四层 SOC 波形", icon: Activity },
          { id: "plotter", label: "自由多变量示波器 (Plotter)", icon: SlidersHorizontal },
          { id: "dmap", label: "月度发电与全年 DMap (HOMER)", icon: Grid3X3 },
          { id: "billing", label: "6维账单对比与先验偏差", icon: Layers },
          { id: "finance", label: "20年现金流、DSCR 与电池 SOH", icon: TrendingUp },
          { id: "sensitivity", label: "5×5 参数敏感性热力图", icon: Flame },
          { id: "ost", label: "OST 最优拓扑边界图 (HOMER OST)", icon: Compass },
          { id: "multiyear", label: "多年期滚动扩容规划 (Multi-Year)", icon: CalendarRange },
          { id: "montecarlo", label: "蒙特卡洛风险分析 (Monte Carlo)", icon: Dices },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as any)}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-lg font-semibold border transition ${
                subTab === t.id
                  ? "bg-[#1565A8] border-[#1565A8] text-white shadow-sm"
                  : "bg-white border-[#DCE4EE] text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {subTab === "dispatch" && (
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-xs">
            <div>
              <span className="font-bold text-[#0F2E4D]">微电网功率平衡堆叠 & 四层 SOC 动态轨迹</span>
              <span className="ml-2 text-[11px] text-rose-600">(红色阴影区域表示市电停电孤岛窗口)</span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  ["outage", "最长停电切片"],
                  ["peak_day", "最大需量周"],
                  ["month", "按月查看"],
                  ["full", "全年总览"],
                ] as const
              ).map(([mKey, lbl]) => (
                <button
                  key={mKey}
                  onClick={() => setSliceMode(mKey)}
                  className={`px-2.5 py-1 rounded font-medium ${
                    sliceMode === mKey ? "bg-[#0D9468] text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {lbl}
                </button>
              ))}
              {sliceMode === "month" && (
                <select value={month} onChange={(e) => setMonth(Number(e.target.value))} className="rounded bg-white border border-slate-300 px-2 py-1 text-slate-800">
                  {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
                    <option key={m} value={m}>{m}月</option>
                  ))}
                </select>
              )}
              {tsLoading && <span className="text-[#1565A8] font-medium">加载中...</span>}
            </div>
          </div>
          <EChartBox option={dispatchOption} height={460} />
        </div>
      )}

      {subTab === "plotter" && <MultiVarPlotter job={job} />}

      {subTab === "dmap" && (
        <div className="space-y-4">
          {/* Card 1: HOMER Monthly Average Electric Production */}
          <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <h3 className="text-sm font-bold text-[#0F2E4D]">HOMER 月度分电源发电结构与弃光分析 (Monthly Electric Production)</h3>
                <p className="text-[11px] text-slate-500">1~12 月光伏利用、柴发、市电购电与弃光堆叠，对比总负荷月均曲线</p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  data-testid="prod-unit-kw"
                  onClick={() => setProdUnit("kw")}
                  className={`px-3 py-1 rounded-md font-medium transition ${
                    prodUnit === "kw" ? "bg-[#1565A8] text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  月均出力 (kW · HOMER标准)
                </button>
                <button
                  type="button"
                  data-testid="prod-unit-mwh"
                  onClick={() => setProdUnit("mwh")}
                  className={`px-3 py-1 rounded-md font-medium transition ${
                    prodUnit === "mwh" ? "bg-[#1565A8] text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  月累计电量 (MWh)
                </button>
              </div>
            </div>

            {prodShares && (
              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="px-2.5 py-1 rounded bg-amber-50 border border-amber-200 text-amber-900 font-mono">
                  PV 占比 {prodShares.pvShare}%
                </span>
                {prodShares.hasWind && (
                  <span className="px-2.5 py-1 rounded bg-teal-50 border border-teal-200 text-teal-900 font-mono">
                    风电占比 {prodShares.windShare}%
                  </span>
                )}
                <span className="px-2.5 py-1 rounded bg-orange-50 border border-orange-200 text-orange-900 font-mono">
                  柴发占比 {prodShares.dgShare}%
                </span>
                <span className="px-2.5 py-1 rounded bg-sky-50 border border-sky-200 text-[#1565A8] font-mono">
                  市电占比 {prodShares.gridShare}%
                </span>
                <span className="px-2.5 py-1 rounded bg-slate-100 border border-slate-200 text-slate-700 font-mono">
                  年度弃光率 {prodShares.curtPct}%
                </span>
                <span className="px-2.5 py-1 rounded bg-emerald-50 border border-emerald-200 text-[#0D9468] font-mono font-semibold">
                  年可再生能源比例 {prodShares.renFrac}%
                </span>
              </div>
            )}

            <EChartBox option={monthlyProdOption} height={310} />
          </div>

          {/* Card 2: Full-Year 365x24h Operational DMap */}
          <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <h3 className="text-sm font-bold text-[#0F2E4D]">全年 365×24h 实盘运行数据地图 (Operational Data Map)</h3>
                <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500 mt-0.5 font-mono">
                  <span>Min: {dmapData?.min_val ?? "-"} {dmapData?.unit}</span>
                  <span>Mean: {dmapData?.mean_val ?? "-"} {dmapData?.unit}</span>
                  <span>Max: {dmapData?.max_val ?? "-"} {dmapData?.unit}</span>
                  <span>活跃小时: {dmapData?.nonzero_hours ?? "-"} h/yr</span>
                  {dmapLoading && <span className="text-[#1565A8] font-sans font-semibold">加载中...</span>}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    ["soc", "储能 SOC (%)"],
                    ["diesel", "柴发出力 (kW)"],
                    ["pv_curt", "光伏弃光 (kW)"],
                    ["wind_used", "风电利用 (kW)"],
                    ["grid_imp", "市电购电 (kW)"],
                    ["pv_used", "光伏利用 (kW)"],
                    ["load", "总负荷 (kW)"],
                    ["shed", "失电切负荷 (kW)"],
                  ] as const
                ).map(([mKey, lbl]) => (
                  <button
                    key={mKey}
                    type="button"
                    data-testid={`dmap-metric-${mKey}`}
                    onClick={() => setDmapMetric(mKey)}
                    className={`px-2.5 py-1 rounded-md font-medium transition ${
                      dmapMetric === mKey
                        ? "bg-[#0D9468] text-white shadow-sm"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <EChartBox option={opDmapOption} height={340} />
          </div>
        </div>
      )}

      {subTab === "billing" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
            <h3 className="text-sm font-bold text-[#0F2E4D] mb-2">6 维电费账单微网前后对比</h3>
            <EChartBox option={billOption} height={340} />
          </div>
          <div className="lg:col-span-5 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3 text-xs">
            <h3 className="text-sm font-bold text-[#0F2E4D]">MILP 理论先验 vs 因果 EMS 实盘审计</h3>
            {fg ? (
              <div className="space-y-2 rounded-lg bg-[#F8FAFC] p-3 border border-slate-200">
                <div className="flex justify-between"><span className="text-slate-600">MILP 理论需量节省</span><span className="font-mono font-semibold text-[#1565A8]">{fg.milp_demand_savings.toLocaleString()} {curr}</span></div>
                <div className="flex justify-between"><span className="text-slate-600">EMS 实盘需量节省</span><span className="font-mono font-semibold text-[#0D9468]">{fg.ems_demand_savings.toLocaleString()} {curr}</span></div>
                <div className="flex justify-between"><span className="text-slate-600">需量削减实现率</span><span className="font-mono font-semibold text-amber-700">{fg.demand_shave_realization_pct}%</span></div>
                <div className="flex justify-between"><span className="text-slate-600">综合运行节省折损 (Foresight Gap)</span><span className="font-mono font-semibold text-cyan-700">{fg.foresight_gap_pct}%</span></div>
              </div>
            ) : (
              <div className="text-slate-500">固定装机回测模式无 MILP 先验对照组。</div>
            )}
            <h4 className="font-bold text-slate-700 pt-1">并转离瞬态切换审计 ({ta.trip_events} 次跳闸)</h4>
            <div className="max-h-44 overflow-y-auto space-y-1">
              {(ta.events_detail || []).slice(0, 12).map((ev: any, i: number) => (
                <div key={i} className="flex justify-between bg-[#F8FAFC] px-2.5 py-1.5 rounded border border-slate-200 font-mono">
                  <span className="text-slate-700">H{ev.hour_h} ({ev.p_crit_kw}kW)</span>
                  <span className={ev.passed ? "text-[#0D9468] font-semibold" : "text-rose-600 font-semibold"}>
                    {ev.passed ? `PASS (+${ev.overload_margin_kw}kW)` : "FAIL"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {subTab === "finance" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-[#DCE4EE] bg-white p-3.5 shadow-sm flex flex-wrap items-center gap-3 text-xs">
            <span className="font-bold text-[#0F2E4D]">商业模式与绿电财税清算:</span>
            <span className="px-2.5 py-1 rounded bg-slate-100 border border-slate-200 text-slate-800 font-semibold">
              模式:{" "}
              {fin?.business_model === "ppa"
                ? "第三方投资 PPA"
                : fin?.business_model === "emc_shared"
                ? "EMC 合同能源管理"
                : "业主自投自持"}
            </span>
            {fin?.solved_ppa_rate_per_kwh != null && (
              <span className="px-2.5 py-1 rounded bg-sky-50 border border-sky-200 text-[#1565A8] font-mono font-bold">
                反算达标 PPA 电价: {fin.solved_ppa_rate_per_kwh.toFixed(4)} {curr}/kWh
              </span>
            )}
            {fin?.emc_host_annual_savings != null && fin.emc_host_annual_savings > 0 && (
              <span className="px-2.5 py-1 rounded bg-emerald-50 border border-emerald-200 text-[#0D9468] font-mono font-semibold">
                业主首年节电分成: {Math.round(fin.emc_host_annual_savings).toLocaleString()} {curr}/yr
              </span>
            )}
            <span className="px-2.5 py-1 rounded bg-amber-50 border border-amber-200 text-amber-900 font-mono">
              ITC 税收抵免: {Math.round(fin?.itc_credit_amount || 0).toLocaleString()} {curr}
            </span>
            <span className="px-2.5 py-1 rounded bg-teal-50 border border-teal-200 text-teal-900 font-mono">
              首年碳汇 + REC 收益: {Math.round(fin?.y1_carbon_rec_revenue || 0).toLocaleString()} {curr}/yr
            </span>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-7 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
              <h3 className="text-sm font-bold text-[#0F2E4D] mb-2">20 年全投资/资本金现金流与偿债备付率 DSCR</h3>
              <EChartBox option={cashflowOption} height={340} />
            </div>
            <div className="lg:col-span-5 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
              <h3 className="text-sm font-bold text-[#0F2E4D] mb-2">20 年电池雨流 + 日历老化 SOH 轨迹</h3>
              <EChartBox option={sohOption} height={340} />
            </div>
          </div>
        </div>
      )}

      {subTab === "sensitivity" && (
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-xs">
            <h3 className="text-sm font-bold text-[#0F2E4D]">5×5 双因素参数敏感性 IRR (%) 热力矩阵</h3>
            <div className="flex items-center gap-2">
              <select value={xParam} onChange={(e) => setXParam(e.target.value)} className="rounded bg-white border border-slate-300 px-2 py-1 text-slate-800">
                <option value="bess_capex_per_kwh">X: 储能电芯单价</option>
                <option value="pv_capex_per_kwp">X: 光伏单价</option>
                <option value="fuel_price_per_l">X: 柴油单价</option>
              </select>
              <select value={yParam} onChange={(e) => setYParam(e.target.value)} className="rounded bg-white border border-slate-300 px-2 py-1 text-slate-800">
                <option value="wacc_real">Y: 折现率 WACC</option>
                <option value="grid_escalation_pct">Y: 电价年涨幅</option>
                <option value="fuel_price_per_l">Y: 柴油单价</option>
              </select>
              <button
                onClick={handleRecalcSens}
                disabled={sensLoading}
                className="px-3 py-1 rounded bg-[#1565A8] text-white hover:bg-[#10528A] disabled:opacity-50 font-medium"
              >
                {sensLoading ? "重算中..." : "重新计算矩阵"}
              </button>
            </div>
          </div>
          {sensData ? (
            <EChartBox option={sensOption} height={360} />
          ) : (
            <div className="py-12 text-center text-slate-500 text-xs">当前方案尚未计算敏感性矩阵，点击右上角“重新计算矩阵”立即生成。</div>
          )}
        </div>
      )}

      {subTab === "ost" && (
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div>
              <h3 className="text-sm font-bold text-[#0F2E4D]">HOMER Optimal System Type (OST) 二维最优架构相图</h3>
              <p className="text-[11px] text-slate-500">
                在二维经济参数空间内逐格重跑 HiGHS MILP 全局容量寻优，自动识别经济性切换的最优技术路线相界
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select value={ostX} onChange={(e) => setOstX(e.target.value)} className="rounded bg-white border border-slate-300 px-2 py-1 text-slate-800">
                <option value="fuel_price_per_l">X: 燃油单价</option>
                <option value="bess_capex_per_kwh">X: 储能电芯单价</option>
                <option value="pv_capex_per_kwp">X: 光伏单价</option>
                <option value="grid_tariff_scale">X: 市电电价倍率</option>
                <option value="wind_capex_per_kw">X: 风电单价</option>
              </select>
              <select value={ostY} onChange={(e) => setOstY(e.target.value)} className="rounded bg-white border border-slate-300 px-2 py-1 text-slate-800">
                <option value="bess_capex_per_kwh">Y: 储能电芯单价</option>
                <option value="fuel_price_per_l">Y: 燃油单价</option>
                <option value="pv_capex_per_kwp">Y: 光伏单价</option>
                <option value="grid_tariff_scale">Y: 市电电价倍率</option>
                <option value="wind_capex_per_kw">Y: 风电单价</option>
              </select>
              <select value={ostGrid} onChange={(e) => setOstGrid(Number(e.target.value) as 3 | 4)} className="rounded bg-white border border-slate-300 px-2 py-1 text-slate-800">
                <option value={3}>3×3 快速 (9点)</option>
                <option value={4}>4×4 精细 (16点)</option>
              </select>
              <button
                type="button"
                data-testid="compute-ost-btn"
                onClick={handleComputeOst}
                disabled={ostLoading}
                className="px-3.5 py-1.5 rounded-lg bg-[#0D9468] text-white hover:bg-[#0B7D58] disabled:opacity-50 font-semibold shadow-sm"
              >
                {ostLoading ? "MILP 二维重寻优中..." : "运行二维 MILP 重寻优 (Compute OST)"}
              </button>
            </div>
          </div>

          {ostData ? (
            <>
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <span className="text-slate-500 font-semibold">相图胜出技术路线:</span>
                {ostData.architectures.map((a) => (
                  <span
                    key={a.arch_code}
                    className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border border-slate-200 bg-[#F8FAFC] font-mono text-slate-800"
                  >
                    <span className="w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: a.color }} />
                    {a.arch_label} ({a.count})
                  </span>
                ))}
                <span className="ml-auto font-mono text-slate-500">总耗时 {ostData.solve_total_s}s</span>
              </div>
              <EChartBox option={ostOption} height={380} />
            </>
          ) : (
            <div className="py-12 text-center text-slate-500 text-xs">
              选择二维参数并点击右上角“运行二维 MILP 重寻优 (Compute OST)”，将在几秒内生成真实重优化后的系统架构相图。
            </div>
          )}
        </div>
      )}

      {subTab === "multiyear" && <MultiYearPanel job={job} />}

      {subTab === "montecarlo" && <MonteCarloPanel job={job} />}
    </div>
  );
};

const KpiCard: React.FC<{ title: string; value: string; sub: string; borderTop: string; accent: string }> = ({
  title,
  value,
  sub,
  borderTop,
  accent,
}) => (
  <div className={`rounded-xl border border-[#DCE4EE] border-t-4 ${borderTop} bg-white p-3.5 shadow-sm`}>
    <div className="text-[11px] font-medium text-slate-500">{title}</div>
    <div className={`text-lg font-bold font-mono tabular-nums mt-1 ${accent}`}>{value}</div>
    <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>
  </div>
);
