import React, { useEffect, useMemo, useState } from "react";
import { Download, SlidersHorizontal } from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "./EChartBox";
import type { JobDetail, TimeseriesSlice } from "../types/mg";

interface MultiVarPlotterProps {
  job: JobDetail;
}

type ChannelKey =
  | "load_total_kw"
  | "load_t1_kw"
  | "load_t2_kw"
  | "load_t3c_kw"
  | "flex_load_kw"
  | "dr_curt_kw"
  | "pv_used_kw"
  | "pv_curt_kw"
  | "wind_used_kw"
  | "wind_curt_kw"
  | "bess_ch_kw"
  | "bess_dis_kw"
  | "diesel_total_kw"
  | "grid_imp_kw"
  | "grid_exp_kw"
  | "q_imp_kvar"
  | "q_pcs_kvar"
  | "shed_total_kw"
  | "chp_elec_kw"
  | "chp_heat_kwth"
  | "boiler_heat_kwth"
  | "elz_kw"
  | "fc_kw"
  | "bess_soc_pct"
  | "tes_soc_pct"
  | "h2_soc_pct"
  | "pue"
  | "tou_rate";

interface ChannelDef {
  key: ChannelKey;
  label: string;
  unit: string;
  axis: "left" | "right";
  color: string;
  dashed?: boolean;
  step?: boolean;
}

const CHANNELS: ChannelDef[] = [
  { key: "load_total_kw", label: "总负荷 (kW)", unit: "kW", axis: "left", color: "#0F2E4D" },
  { key: "load_t1_kw", label: "T1 核心负荷", unit: "kW", axis: "left", color: "#334155" },
  { key: "load_t2_kw", label: "T2 关键负荷", unit: "kW", axis: "left", color: "#64748B" },
  { key: "load_t3c_kw", label: "T3 非关键负荷", unit: "kW", axis: "left", color: "#94A3B8" },
  { key: "flex_load_kw", label: "EV/可转移负荷", unit: "kW", axis: "left", color: "#7C3AED" },
  { key: "dr_curt_kw", label: "需求响应削减", unit: "kW", axis: "left", color: "#A855F7" },
  { key: "pv_used_kw", label: "光伏利用", unit: "kW", axis: "left", color: "#D97706" },
  { key: "pv_curt_kw", label: "光伏弃电", unit: "kW", axis: "left", color: "#F59E0B", dashed: true },
  { key: "wind_used_kw", label: "风电利用", unit: "kW", axis: "left", color: "#0D9488" },
  { key: "wind_curt_kw", label: "风电弃电", unit: "kW", axis: "left", color: "#2DD4BF", dashed: true },
  { key: "bess_dis_kw", label: "储能放电", unit: "kW", axis: "left", color: "#0D9468" },
  { key: "bess_ch_kw", label: "储能充电", unit: "kW", axis: "left", color: "#0284C7" },
  { key: "diesel_total_kw", label: "柴发出力", unit: "kW", axis: "left", color: "#EA580C" },
  { key: "grid_imp_kw", label: "市电购电", unit: "kW", axis: "left", color: "#1565A8" },
  { key: "grid_exp_kw", label: "市电上网", unit: "kW", axis: "left", color: "#0891B2", dashed: true },
  { key: "q_imp_kvar", label: "关口无功 (kvar)", unit: "kvar", axis: "left", color: "#6366F1" },
  { key: "q_pcs_kvar", label: "PCS 无功补偿", unit: "kvar", axis: "left", color: "#8B5CF6", dashed: true },
  { key: "shed_total_kw", label: "失电切负荷", unit: "kW", axis: "left", color: "#DC2626" },
  { key: "chp_elec_kw", label: "CHP 发电", unit: "kW", axis: "left", color: "#C2410C" },
  { key: "chp_heat_kwth", label: "CHP 供热 (kWth)", unit: "kWth", axis: "left", color: "#FB923C", dashed: true },
  { key: "boiler_heat_kwth", label: "锅炉补热 (kWth)", unit: "kWth", axis: "left", color: "#F43F5E", dashed: true },
  { key: "elz_kw", label: "电解槽制氢", unit: "kW", axis: "left", color: "#06B6D4" },
  { key: "fc_kw", label: "燃料电池发电", unit: "kW", axis: "left", color: "#0E7490" },
  { key: "bess_soc_pct", label: "储能 SOC (%)", unit: "%", axis: "right", color: "#059669" },
  { key: "tes_soc_pct", label: "储热 SOC (%)", unit: "%", axis: "right", color: "#EA580C", dashed: true },
  { key: "h2_soc_pct", label: "储氢液位 (%)", unit: "%", axis: "right", color: "#0891B2", dashed: true },
  { key: "tou_rate", label: "分时电价", unit: "/kWh", axis: "right", color: "#B91C1C", step: true },
  { key: "pue", label: "AIDC PUE", unit: "p.u.", axis: "right", color: "#2563EB" },
];

const PRESETS: { id: string; label: string; slice: "outage" | "peak_day" | "range"; channels: ChannelKey[] }[] = [
  {
    id: "peak_tou",
    label: "削峰与电价联动",
    slice: "peak_day",
    channels: ["load_total_kw", "pv_used_kw", "grid_imp_kw", "bess_dis_kw", "bess_ch_kw", "bess_soc_pct", "tou_rate"],
  },
  {
    id: "island_soc",
    label: "孤岛构网与 SOC",
    slice: "outage",
    channels: ["load_total_kw", "pv_used_kw", "diesel_total_kw", "bess_dis_kw", "shed_total_kw", "bess_soc_pct"],
  },
  {
    id: "reactive_kva",
    label: "无功 kVA 与功率因数",
    slice: "peak_day",
    channels: ["grid_imp_kw", "q_imp_kvar", "q_pcs_kvar", "load_total_kw"],
  },
  {
    id: "re_curtail",
    label: "风光消纳与弃电",
    slice: "range",
    channels: ["pv_used_kw", "pv_curt_kw", "wind_used_kw", "wind_curt_kw", "load_total_kw", "bess_soc_pct"],
  },
  {
    id: "multi_energy",
    label: "电-热-氢多能协同",
    slice: "peak_day",
    channels: ["chp_elec_kw", "chp_heat_kwth", "boiler_heat_kwth", "elz_kw", "fc_kw", "tes_soc_pct", "h2_soc_pct"],
  },
];

export const MultiVarPlotter: React.FC<MultiVarPlotterProps> = ({ job }) => {
  const [sliceMode, setSliceMode] = useState<"outage" | "peak_day" | "range" | "full">("range");
  const [startDay, setStartDay] = useState<number>(1);
  const [endDay, setEndDay] = useState<number>(7);
  const [selected, setSelected] = useState<ChannelKey[]>(PRESETS[0].channels);
  const [ts, setTs] = useState<TimeseriesSlice | null>(null);
  const [loading, setLoading] = useState(false);

  const curr = job.config?.project_meta?.currency || "USD";

  useEffect(() => {
    let active = true;
    setLoading(true);
    const sDay = Math.max(1, Math.min(365, startDay));
    const eDay = Math.max(sDay, Math.min(365, endDay));
    api
      .getTimeseries(job.job_id, sliceMode, 7, sDay, eDay)
      .then((res) => {
        if (active) setTs(res);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [job.job_id, sliceMode, startDay, endDay]);

  const toggleChannel = (key: ChannelKey) => {
    setSelected((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  };

  const applyPreset = (p: (typeof PRESETS)[number]) => {
    setSelected(p.channels);
    if (p.slice !== sliceMode) {
      setSliceMode(p.slice);
    }
  };

  const shiftDays = (delta: number) => {
    const span = Math.max(1, endDay - startDay);
    let nextStart = Math.max(1, Math.min(365 - span, startDay + delta));
    let nextEnd = Math.min(365, nextStart + span);
    setSliceMode("range");
    setStartDay(nextStart);
    setEndDay(nextEnd);
  };

  const chartOption = useMemo(() => {
    if (!ts || !ts.hour_h.length) return {};
    const xLabels = ts.hour_h.map((h) => {
      const day = Math.floor(h / 24) + 1;
      const hr = (h % 24).toFixed(h % 1 === 0 ? 0 : 2);
      return `D${day} ${hr}h`;
    });

    const outageAreas: any[] = [];
    let inOut = false;
    let startIdx = 0;
    ts.grid_available_xi.forEach((xi, i) => {
      if (xi === 0 && !inOut) {
        inOut = true;
        startIdx = i;
      } else if (xi === 1 && inOut) {
        inOut = false;
        outageAreas.push([{ xAxis: startIdx }, { xAxis: i }]);
      }
    });
    if (inOut) outageAreas.push([{ xAxis: startIdx }, { xAxis: ts.grid_available_xi.length - 1 }]);

    const activeDefs = CHANNELS.filter((c) => selected.includes(c.key));
    const hasThirdAxis = activeDefs.some((c) => c.key === "tou_rate" || c.key === "pue");
    const hasSoc = activeDefs.some((c) => c.key === "bess_soc_pct" || c.key === "tes_soc_pct" || c.key === "h2_soc_pct");

    const rateVals: number[] = [];
    if (selected.includes("tou_rate") && ts.tou_rate) rateVals.push(...ts.tou_rate);
    if (selected.includes("pue") && ts.pue) rateVals.push(...ts.pue);
    const rateMaxRaw = rateVals.length ? Math.max(...rateVals) : 0.1;
    const rateAxisMax = Math.max(0.05, Math.ceil(rateMaxRaw * 1.2 * 20) / 20);

    const series = activeDefs.map((ch, idx) => {
      const raw = (ts as any)[ch.key] as number[] | undefined;
      const values = raw && raw.length === ts.hour_h.length ? raw : ts.hour_h.map(() => 0);
      const yAxisIdx =
        ch.axis === "left"
          ? 0
          : ch.key === "bess_soc_pct" || ch.key === "tes_soc_pct" || ch.key === "h2_soc_pct"
          ? 1
          : hasSoc
          ? 2
          : 1;
      return {
        name: ch.key === "tou_rate" ? `${ch.label} (${curr}/kWh)` : ch.label,
        type: "line",
        yAxisIndex: yAxisIdx,
        clip: true,
        ...(ch.key === "tou_rate" ? { z: 5 } : {}),
        step: ch.step ? "end" : false,
        showSymbol: false,
        lineStyle: {
          width: ch.axis === "right" ? 2.1 : 1.8,
          type: ch.dashed ? "dashed" : "solid",
          color: ch.color,
        },
        itemStyle: { color: ch.color },
        data: values,
        ...(idx === 0 && outageAreas.length > 0
          ? {
              markArea: {
                silent: true,
                itemStyle: { color: "rgba(220, 38, 38, 0.09)" },
                data: outageAreas,
              },
            }
          : {}),
      };
    });

    const yAxes: any[] = [
      {
        type: "value",
        name: "功率 / 无功 (kW / kvar)",
        nameGap: 16,
        nameTextStyle: { color: "#334155", fontSize: 11 },
        axisLabel: { color: "#64748B" },
        splitLine: { lineStyle: { color: "#E2E8F0" } },
      },
      {
        type: "value",
        name: hasSoc ? "SOC (%)" : `电价 (${curr}/kWh) / PUE`,
        nameLocation: "middle",
        nameGap: hasSoc ? 32 : 40,
        min: 0,
        max: hasSoc ? 100 : rateAxisMax,
        nameTextStyle: { color: "#059669", fontSize: 11 },
        axisLabel: { color: "#64748B" },
        splitLine: { show: false },
      },
    ];
    if (hasSoc && hasThirdAxis) {
      yAxes.push({
        type: "value",
        position: "right",
        offset: 58,
        name: `电价 (${curr}/kWh) / PUE`,
        nameLocation: "middle",
        nameGap: 40,
        min: 0,
        max: rateAxisMax,
        nameTextStyle: { color: "#B91C1C", fontSize: 11 },
        axisLabel: { color: "#B91C1C", fontSize: 10 },
        splitLine: { show: false },
      });
    }

    return {
      tooltip: { trigger: "axis" },
      legend: { type: "scroll", top: 0, textStyle: { color: "#334155", fontSize: 11 } },
      grid: { left: 60, right: hasSoc && hasThirdAxis ? 124 : 68, top: 44, bottom: 58 },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 18, bottom: 6 }],
      xAxis: {
        type: "category",
        data: xLabels,
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      yAxis: yAxes,
      series,
    };
  }, [ts, selected, curr]);

  const exportUrl = useMemo(() => {
    const sDay = Math.max(1, Math.min(365, startDay));
    const eDay = Math.max(sDay, Math.min(365, endDay));
    return api.exportTimeseriesSliceUrl(job.job_id, sDay, eDay);
  }, [job.job_id, startDay, endDay]);

  return (
    <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3">
      {/* Header + Presets + Time Window */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-[#1565A8]" />
          <div>
            <div className="font-bold text-[#0F2E4D]">自由多变量时序示波器 (HOMER Plotter)</div>
            <div className="text-[11px] text-slate-500">
              自由勾选双Y轴多物理量叠加对比，支持任意起止天数切片与原始步长 CSV 导出 (红底为停电孤岛窗口)
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              data-testid={`plotter-preset-${p.id}`}
              onClick={() => applyPreset(p)}
              className="px-2.5 py-1 rounded-md border border-slate-200 bg-slate-50 text-slate-700 hover:bg-sky-50 hover:border-sky-300 hover:text-[#1565A8] font-medium"
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Window Controls + CSV Export */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-[#F8FAFC] px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-slate-500 font-semibold mr-1">时间窗口:</span>
          {(
            [
              ["range", "自定义天区间"],
              ["outage", "最长停电窗口"],
              ["peak_day", "最大需量周"],
              ["full", "全年抽样总览"],
            ] as const
          ).map(([mKey, lbl]) => (
            <button
              key={mKey}
              type="button"
              onClick={() => setSliceMode(mKey)}
              className={`px-2.5 py-1 rounded font-medium ${
                sliceMode === mKey ? "bg-[#0D9468] text-white" : "bg-white border border-slate-200 text-slate-700 hover:bg-slate-100"
              }`}
            >
              {lbl}
            </button>
          ))}

          {sliceMode === "range" && (
            <div className="flex items-center gap-1.5 ml-2">
              <button
                type="button"
                onClick={() => shiftDays(-7)}
                className="px-2 py-1 rounded bg-white border border-slate-300 text-slate-700 hover:bg-slate-100 font-mono"
              >
                ◀ -7天
              </button>
              <span className="text-slate-500">Day</span>
              <input
                type="number"
                min={1}
                max={365}
                value={startDay}
                onChange={(e) => setStartDay(Math.max(1, Math.min(365, Number(e.target.value) || 1)))}
                className="w-14 rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-slate-900 text-center"
              />
              <span className="text-slate-500">~</span>
              <input
                type="number"
                min={1}
                max={365}
                value={endDay}
                onChange={(e) => setEndDay(Math.max(1, Math.min(365, Number(e.target.value) || 1)))}
                className="w-14 rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-slate-900 text-center"
              />
              <button
                type="button"
                onClick={() => shiftDays(7)}
                className="px-2 py-1 rounded bg-white border border-slate-300 text-slate-700 hover:bg-slate-100 font-mono"
              >
                +7天 ▶
              </button>
            </div>
          )}
          {loading && <span className="text-[#1565A8] font-medium ml-2">读取中...</span>}
        </div>

        <a
          href={exportUrl}
          download
          data-testid="plotter-export-csv"
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-md bg-[#1565A8] text-white hover:bg-[#10528A] font-semibold shadow-sm"
        >
          <Download className="w-3.5 h-3.5" />
          导出窗口原始 CSV ({startDay}~{endDay}日)
        </a>
      </div>

      {/* Multi-variable Channel Selector Pills */}
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-slate-500 font-semibold mr-1">左轴 (kW / kvar):</span>
          {CHANNELS.filter((c) => c.axis === "left").map((ch) => {
            const on = selected.includes(ch.key);
            return (
              <button
                key={ch.key}
                type="button"
                onClick={() => toggleChannel(ch.key)}
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border transition ${
                  on ? "bg-slate-900 border-slate-900 text-white font-semibold" : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: ch.color }} />
                {ch.label}
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-slate-500 font-semibold mr-1">右轴 (SOC% / 电价 / PUE):</span>
          {CHANNELS.filter((c) => c.axis === "right").map((ch) => {
            const on = selected.includes(ch.key);
            return (
              <button
                key={ch.key}
                type="button"
                onClick={() => toggleChannel(ch.key)}
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border transition ${
                  on ? "bg-[#0D9468] border-[#0D9468] text-white font-semibold" : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: ch.color }} />
                {ch.label}
              </button>
            );
          })}
          {ts && (
            <span className="ml-auto font-mono text-slate-500">
              当前点数: {ts.points} (原始 {ts.original_points})
            </span>
          )}
        </div>
      </div>

      <EChartBox option={chartOption} height={470} />
    </div>
  );
};
