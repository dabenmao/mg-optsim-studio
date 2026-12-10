import React, { useEffect, useMemo, useState } from "react";
import { EChartBox } from "./EChartBox";
import type { ProjectConfig } from "../types/mg";

export const DieselWillansCurve: React.FC<{
  dg: ProjectConfig["assets_candidate"]["diesel_pool"];
  currency: string;
}> = ({ dg, currency }) => {
  const pRated = Math.max(...(dg.units_kw.length ? dg.units_kw : [1000]), 100);
  const f0 = Math.max(0, dg.fuel_intercept_l_per_h_kw);
  const f1 = Math.max(0.05, dg.fuel_slope_l_per_kwh);
  const minPct = Math.round(dg.min_load_ratio * 100);

  const fullLoadLph = pRated * (f0 + f1);
  const fullLoadEffPct = (1.0 / ((f0 + f1) * 9.84)) * 100.0;
  const fullLoadFuelCost = (f0 + f1) * dg.fuel_price_per_l;

  const option = useMemo(() => {
    const ratios = Array.from({ length: 20 }, (_, i) => (i + 1) * 5); // 5..100%
    const flowData = ratios.map((pct) => Number((pRated * (f0 + f1 * (pct / 100))).toFixed(1)));
    const specEffData = ratios.map((pct) => {
      const r = pct / 100;
      return Number((r / (f0 + f1 * r)).toFixed(2));
    });

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["小时耗油率 (L/h)", "比发电效率 (kWh/L)"],
        textStyle: { color: "#475569", fontSize: 10.5 },
        top: 2,
      },
      grid: { left: 52, right: 48, top: 34, bottom: 26 },
      xAxis: {
        type: "category",
        data: ratios.map((p) => `${p}%`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10, interval: 1 },
      },
      yAxis: [
        {
          type: "value",
          name: "L/h",
          nameTextStyle: { color: "#EA580C", fontSize: 10 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B", fontSize: 10 },
        },
        {
          type: "value",
          name: "kWh/L",
          nameTextStyle: { color: "#1565A8", fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: "#1565A8", fontSize: 10 },
        },
      ],
      series: [
        {
          name: "小时耗油率 (L/h)",
          type: "line",
          smooth: false,
          symbolSize: 5,
          data: flowData,
          itemStyle: { color: "#EA580C" },
          lineStyle: { width: 2.2, color: "#EA580C" },
          markArea: {
            silent: true,
            data: [
              [
                {
                  xAxis: "5%",
                  itemStyle: { color: "rgba(239,68,68,0.12)" },
                  label: { show: true, position: "insideTop", formatter: "湿堆禁区", color: "#DC2626", fontSize: 10 },
                },
                { xAxis: `${Math.min(95, Math.max(5, Math.round(minPct / 5) * 5))}%` },
              ],
              [
                {
                  xAxis: "70%",
                  itemStyle: { color: "rgba(13,148,104,0.10)" },
                  label: { show: true, position: "insideTop", formatter: "经济巡航区", color: "#0D9468", fontSize: 10 },
                },
                { xAxis: "85%" },
              ],
            ],
          },
        },
        {
          name: "比发电效率 (kWh/L)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 4,
          data: specEffData,
          itemStyle: { color: "#1565A8" },
          lineStyle: { width: 2.2, color: "#1565A8" },
        },
      ],
    };
  }, [pRated, f0, f1, minPct]);

  return (
    <div className="rounded-xl border border-orange-200 bg-[#FFFBF5] p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-orange-950">Willans 实时油耗与比发电效率特性曲线 (单机参考 {pRated} kW)</span>
        <div className="flex flex-wrap gap-2 font-mono text-[10.5px]">
          <span className="px-2 py-0.5 rounded bg-white border border-orange-200 text-orange-800">
            满载油耗 {fullLoadLph.toFixed(1)} L/h
          </span>
          <span className="px-2 py-0.5 rounded bg-white border border-sky-200 text-[#1565A8]">
            电效率 {fullLoadEffPct.toFixed(1)}%
          </span>
          <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
            满载油费 {fullLoadFuelCost.toFixed(3)} {currency}/kWh
          </span>
        </div>
      </div>
      <div className="rounded-lg border border-orange-100 bg-white overflow-hidden">
        <EChartBox option={option} height={240} />
      </div>
    </div>
  );
};

export const BessAgingCurve: React.FC<{
  bess: ProjectConfig["assets_candidate"]["bess"];
  onPatchBess?: (mutator: (b: ProjectConfig["assets_candidate"]["bess"]) => void) => void;
}> = ({ bess, onPatchBess }) => {
  const alphaCyc = Math.max(1e-6, bess.cycle_fade_alpha ?? 5.8e-5);
  const betaDod = 1.65;
  const eol = bess.eol_soh_threshold;
  const rte = Math.max(0.36, bess.eta_ch * bess.eta_dis);

  const cRate = useMemo(() => {
    const mods = bess.discrete_modules ?? [];
    if (mods.length > 0) {
      const avg = mods.reduce((acc, m) => acc + m.module_pcs_kw / Math.max(m.module_kwh, 1.0), 0) / mods.length;
      return Math.max(0.1, avg);
    }
    if ((bess.discrete_module_kwh ?? 0) > 0 && (bess.discrete_module_pcs_kw ?? 0) > 0) {
      return Math.max(0.1, (bess.discrete_module_pcs_kw ?? 0) / Math.max(bess.discrete_module_kwh ?? 1, 1));
    }
    return Math.min(bess.c_rate_bounds[1], bess.p_max_kw / Math.max(bess.e_max_kwh, 1.0));
  }, [bess.discrete_modules, bess.discrete_module_kwh, bess.discrete_module_pcs_kw, bess.c_rate_bounds, bess.p_max_kw, bess.e_max_kwh]);

  const cStress = Math.exp(0.18 * cRate);
  const workDod = Math.max(0.1, bess.soc_layers.work_max - bess.soc_layers.backup);
  const workDodExactPct = Math.round(workDod * 100);
  const workDodSnapPct = Math.max(10, Math.min(95, Math.round((workDod * 100) / 5) * 5));
  const cyclesAtWork = Math.round((1.0 - eol) / (alphaCyc * Math.pow(workDod, betaDod) * cStress));

  const [dodDraft, setDodDraft] = useState<string>(String(workDodExactPct));
  const [cycDraft, setCycDraft] = useState<string>(String(cyclesAtWork));
  const [eolDraft, setEolDraft] = useState<string>(String(Math.round(eol * 100)));
  const [rteDraft, setRteDraft] = useState<string>((rte * 100).toFixed(1));

  useEffect(() => {
    setDodDraft(String(workDodExactPct));
  }, [workDodExactPct]);

  useEffect(() => {
    setCycDraft(String(cyclesAtWork));
  }, [cyclesAtWork]);

  useEffect(() => {
    setEolDraft(String(Math.round(eol * 100)));
  }, [eol]);

  useEffect(() => {
    setRteDraft((rte * 100).toFixed(1));
  }, [rte]);

  const computeWearCost = (augCost: number, cyc: number, dodFrac: number, rteFrac: number) => {
    const raw = Math.max(20, augCost || 95) / Math.max(1.0, cyc * dodFrac * rteFrac);
    return Number(Math.max(0.002, Math.min(0.25, raw)).toFixed(4));
  };

  const applyDodChange = (rawPct: number) => {
    if (!onPatchBess || !Number.isFinite(rawPct)) return;
    onPatchBess((b) => {
      const sMin = b.soc_layers.min;
      const maxAllowed = Math.max(0.15, 0.98 - (sMin + 0.02));
      const dod = Math.max(0.10, Math.min(maxAllowed, rawPct / 100));
      let nextBackup = b.soc_layers.backup;
      if (nextBackup <= sMin) nextBackup = sMin + 0.02;
      if (nextBackup + dod > 0.98) {
        nextBackup = Math.max(sMin + 0.02, Number((0.98 - dod).toFixed(3)));
      }
      const nextWorkMax = Number(Math.min(1.0, nextBackup + dod).toFixed(3));
      b.soc_layers.backup = Number(nextBackup.toFixed(3));
      b.soc_layers.work_max = nextWorkMax;
      if (b.soc_layers.alert < sMin) b.soc_layers.alert = sMin;
      if (b.soc_layers.alert > 1.0) b.soc_layers.alert = 1.0;

      const curAlpha = Math.max(1e-6, b.cycle_fade_alpha ?? 5.8e-5);
      const curRte = Math.max(0.36, b.eta_ch * b.eta_dis);
      const newCyc = (1.0 - b.eol_soh_threshold) / (curAlpha * Math.pow(dod, betaDod) * cStress);
      b.wear_cost_per_kwh = computeWearCost(b.augmentation_cost_per_kwh, newCyc, dod, curRte);
    });
  };

  const applyCyclesChange = (rawCycles: number) => {
    if (!onPatchBess || !Number.isFinite(rawCycles)) return;
    const targetCyc = Math.max(200, Math.min(50000, rawCycles));
    onPatchBess((b) => {
      const dod = Math.max(0.1, b.soc_layers.work_max - b.soc_layers.backup);
      const newAlpha = (1.0 - b.eol_soh_threshold) / (targetCyc * Math.pow(dod, betaDod) * cStress);
      b.cycle_fade_alpha = Number(Math.max(1e-6, Math.min(1e-2, newAlpha)).toExponential(4));
      const curRte = Math.max(0.36, b.eta_ch * b.eta_dis);
      b.wear_cost_per_kwh = computeWearCost(b.augmentation_cost_per_kwh, targetCyc, dod, curRte);
    });
  };

  const applyEolChange = (rawEolPct: number) => {
    if (!onPatchBess || !Number.isFinite(rawEolPct)) return;
    const nextEol = Number((Math.max(55, Math.min(95, rawEolPct)) / 100).toFixed(3));
    onPatchBess((b) => {
      b.eol_soh_threshold = nextEol;
      const dod = Math.max(0.1, b.soc_layers.work_max - b.soc_layers.backup);
      const curAlpha = Math.max(1e-6, b.cycle_fade_alpha ?? 5.8e-5);
      const curRte = Math.max(0.36, b.eta_ch * b.eta_dis);
      const newCyc = (1.0 - nextEol) / (curAlpha * Math.pow(dod, betaDod) * cStress);
      b.wear_cost_per_kwh = computeWearCost(b.augmentation_cost_per_kwh, newCyc, dod, curRte);
    });
  };

  const applyRteChange = (rawRtePct: number) => {
    if (!onPatchBess || !Number.isFinite(rawRtePct)) return;
    const clampedRte = Math.max(60, Math.min(99, rawRtePct)) / 100;
    const singleEff = Number(Math.sqrt(clampedRte).toFixed(4));
    onPatchBess((b) => {
      b.eta_ch = singleEff;
      b.eta_dis = singleEff;
      const dod = Math.max(0.1, b.soc_layers.work_max - b.soc_layers.backup);
      const curAlpha = Math.max(1e-6, b.cycle_fade_alpha ?? 5.8e-5);
      const newCyc = (1.0 - b.eol_soh_threshold) / (curAlpha * Math.pow(dod, betaDod) * cStress);
      b.wear_cost_per_kwh = computeWearCost(b.augmentation_cost_per_kwh, newCyc, dod, clampedRte);
    });
  };

  const option = useMemo(() => {
    const dods = Array.from({ length: 19 }, (_, i) => (i + 2) * 5); // 10..100%
    const cycArr = dods.map((pct) => {
      const d = pct / 100;
      return Math.round((1.0 - eol) / (alphaCyc * Math.pow(d, betaDod) * cStress));
    });
    const eqFullArr = dods.map((pct, idx) => Math.round((pct / 100) * cycArr[idx]));

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["循环寿命 (Cycles to EOL)", "全生命周期等效满充放 (EFC)"],
        textStyle: { color: "#475569", fontSize: 10.5 },
        top: 2,
      },
      grid: { left: 56, right: 54, top: 34, bottom: 26 },
      xAxis: {
        type: "category",
        data: dods.map((d) => `${d}%`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10, interval: 1 },
      },
      yAxis: [
        {
          type: "value",
          name: "Cycles",
          nameTextStyle: { color: "#0D9468", fontSize: 10 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B", fontSize: 10 },
        },
        {
          type: "value",
          name: "EFC",
          nameTextStyle: { color: "#1565A8", fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: "#1565A8", fontSize: 10 },
        },
      ],
      series: [
        {
          name: "循环寿命 (Cycles to EOL)",
          type: "line",
          smooth: true,
          symbolSize: 4,
          data: cycArr,
          itemStyle: { color: "#0D9468" },
          lineStyle: { width: 2.3, color: "#0D9468" },
          markLine: {
            silent: true,
            symbol: "none",
            label: { formatter: `工作 DoD ${workDodExactPct}% (${cyclesAtWork.toLocaleString()}次)`, color: "#0F2E4D", fontSize: 10 },
            lineStyle: { color: "#0F2E4D", type: "dashed", width: 1.5 },
            data: [{ xAxis: `${workDodSnapPct}%` }],
          },
        },
        {
          name: "全生命周期等效满充放 (EFC)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 4,
          lineStyle: { width: 2, type: "dashed", color: "#1565A8" },
          itemStyle: { color: "#1565A8" },
          data: eqFullArr,
        },
      ],
    };
  }, [alphaCyc, eol, cStress, workDodSnapPct, workDodExactPct, cyclesAtWork]);

  return (
    <div className="rounded-xl border border-emerald-200 bg-[#F4FBF8] p-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-emerald-950">
          LFP 电芯 DoD 放电深度与雨流老化寿命曲线 (C-rate {cRate.toFixed(2)}C)
        </span>
        <span className="text-[10.5px] font-mono text-emerald-800">
          SOC工作区 [{(bess.soc_layers.backup * 100).toFixed(0)}% ~ {(bess.soc_layers.work_max * 100).toFixed(0)}%] · η={(bess.eta_ch * 100).toFixed(2)}%
        </span>
      </div>

      {/* Interactive Bidirectional Coupled Parameter Controls */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
        <div className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5">
          <label className="block text-[10px] text-slate-500 font-medium">工作 DoD (%)</label>
          <div className="flex items-center gap-1 mt-0.5">
            <input
              type="number"
              data-testid="bess-aging-dod-input"
              min={10}
              max={90}
              step={1}
              value={dodDraft}
              disabled={!onPatchBess}
              onChange={(e) => {
                setDodDraft(e.target.value);
                const v = Number(e.target.value);
                if (e.target.value.trim() !== "" && Number.isFinite(v) && v >= 10 && v <= 90) {
                  applyDodChange(v);
                }
              }}
              onBlur={() => {
                const v = Math.max(10, Math.min(90, Number(dodDraft) || workDodExactPct));
                setDodDraft(String(Math.round(v)));
                applyDodChange(v);
              }}
              className="w-full font-mono font-bold text-[#0D9468] focus:outline-none tabular-nums"
            />
            <span className="text-[10px] text-slate-400">%</span>
          </div>
        </div>

        <div className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5">
          <label className="block text-[10px] text-slate-500 font-medium">工作循环寿命 (次)</label>
          <div className="flex items-center gap-1 mt-0.5">
            <input
              type="number"
              data-testid="bess-aging-cycles-input"
              min={200}
              max={50000}
              step={100}
              value={cycDraft}
              disabled={!onPatchBess}
              onChange={(e) => {
                setCycDraft(e.target.value);
                const v = Number(e.target.value);
                if (e.target.value.trim() !== "" && Number.isFinite(v) && v >= 500 && v <= 50000) {
                  applyCyclesChange(v);
                }
              }}
              onBlur={() => {
                const v = Math.max(200, Math.min(50000, Number(cycDraft) || cyclesAtWork));
                setCycDraft(String(Math.round(v)));
                applyCyclesChange(v);
              }}
              className="w-full font-mono font-bold text-[#1565A8] focus:outline-none tabular-nums"
            />
            <span className="text-[10px] text-slate-400">次</span>
          </div>
        </div>

        <div className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5">
          <label className="block text-[10px] text-slate-500 font-medium">EOL 退运阈值 (%)</label>
          <div className="flex items-center gap-1 mt-0.5">
            <input
              type="number"
              data-testid="bess-aging-eol-input"
              min={55}
              max={95}
              step={1}
              value={eolDraft}
              disabled={!onPatchBess}
              onChange={(e) => {
                setEolDraft(e.target.value);
                const v = Number(e.target.value);
                if (e.target.value.trim() !== "" && Number.isFinite(v) && v >= 55 && v <= 95) {
                  applyEolChange(v);
                }
              }}
              onBlur={() => {
                const v = Math.max(55, Math.min(95, Number(eolDraft) || Math.round(eol * 100)));
                setEolDraft(String(Math.round(v)));
                applyEolChange(v);
              }}
              className="w-full font-mono font-bold text-slate-800 focus:outline-none tabular-nums"
            />
            <span className="text-[10px] text-slate-400">%</span>
          </div>
        </div>

        <div className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5">
          <label className="block text-[10px] text-slate-500 font-medium">系统往返效率 RTE (%)</label>
          <div className="flex items-center gap-1 mt-0.5">
            <input
              type="number"
              data-testid="bess-aging-rte-input"
              min={60}
              max={99}
              step={0.5}
              value={rteDraft}
              disabled={!onPatchBess}
              onChange={(e) => {
                setRteDraft(e.target.value);
                const v = Number(e.target.value);
                if (e.target.value.trim() !== "" && Number.isFinite(v) && v >= 60 && v <= 99) {
                  applyRteChange(v);
                }
              }}
              onBlur={() => {
                const v = Math.max(60, Math.min(99, Number(rteDraft) || Number((rte * 100).toFixed(1))));
                setRteDraft(v.toFixed(1));
                applyRteChange(v);
              }}
              className="w-full font-mono font-bold text-emerald-700 focus:outline-none tabular-nums"
            />
            <span className="text-[10px] text-slate-400">%</span>
          </div>
        </div>
      </div>

      <div
        data-testid="bess-aging-coupling-note"
        className="text-[10px] text-emerald-900 bg-white/80 border border-emerald-100 rounded px-2.5 py-1 font-mono"
      >
        参数已双向联动: 老化系数 α={alphaCyc.toExponential(2)} · 等效满充放 {Math.round(cyclesAtWork * workDod).toLocaleString()} EFC · 联动吞吐磨损 ${bess.wear_cost_per_kwh.toFixed(4)}/kWh
      </div>

      <div className="rounded-lg border border-emerald-100 bg-white overflow-hidden">
        <EChartBox option={option} height={240} />
      </div>
    </div>
  );
};

export const PvCharacteristicCurve: React.FC<{
  pv: ProjectConfig["assets_candidate"]["pv"];
  lat: number;
}> = ({ pv, lat }) => {
  const dcMax = Math.max(pv.p_dc_max_kwp, 100);
  const ratioMax = Math.max(1.0, pv.dc_ac_ratio_bounds[1]);
  const ratioMin = Math.max(1.0, pv.dc_ac_ratio_bounds[0]);
  const acCap = dcMax / ratioMax;
  const estAnnualMwh = (dcMax * pv.annual_eq_hours_target) / 1000.0;

  const option = useMemo(() => {
    const hours = Array.from({ length: 24 }, (_, h) => h);
    const dcCurve = hours.map((h) => {
      if (h < 6 || h > 18) return 0;
      const s = Math.sin((Math.PI * (h - 6)) / 12);
      const latFactor = 0.96 - Math.min(0.18, Math.abs(lat) * 0.0025);
      return Number((dcMax * Math.max(0, s) * latFactor).toFixed(1));
    });
    const acCurve = dcCurve.map((v) => Number(Math.min(v, acCap).toFixed(1)));

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["晴日直流侧理论出力 (kWdc)", "逆变器限幅后交流输出 (kWac)"],
        textStyle: { color: "#475569", fontSize: 10.5 },
        top: 2,
      },
      grid: { left: 56, right: 24, top: 34, bottom: 26 },
      xAxis: {
        type: "category",
        data: hours.map((h) => `${String(h).padStart(2, "0")}:00`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10, interval: 2 },
      },
      yAxis: {
        type: "value",
        name: "kW",
        nameTextStyle: { color: "#64748B", fontSize: 10 },
        splitLine: { lineStyle: { color: "#E2E8F0" } },
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      series: [
        {
          name: "晴日直流侧理论出力 (kWdc)",
          type: "line",
          smooth: true,
          symbol: "none",
          areaStyle: { color: "rgba(251,191,36,0.22)" },
          lineStyle: { width: 2, type: "dashed", color: "#D97706" },
          itemStyle: { color: "#D97706" },
          data: dcCurve,
        },
        {
          name: "逆变器限幅后交流输出 (kWac)",
          type: "line",
          smooth: true,
          symbol: "none",
          areaStyle: { color: "rgba(245,158,11,0.35)" },
          lineStyle: { width: 2.3, color: "#EA580C" },
          itemStyle: { color: "#EA580C" },
          data: acCurve,
          markLine: {
            silent: true,
            symbol: "none",
            label: { formatter: `AC 限幅 ${Math.round(acCap)} kWac (容配比 ${ratioMax.toFixed(2)})`, color: "#1565A8", fontSize: 10 },
            lineStyle: { color: "#1565A8", type: "dashed" },
            data: [{ yAxis: Number(acCap.toFixed(1)) }],
          },
        },
      ],
    };
  }, [dcMax, acCap, ratioMax, lat]);

  return (
    <div className="rounded-xl border border-amber-200 bg-[#FFFDF5] p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-amber-950">光伏直流/交流容配比限幅 (Clipping) 与年产能预估</span>
        <div className="flex flex-wrap gap-2 font-mono text-[10.5px]">
          <span className="px-2 py-0.5 rounded bg-white border border-amber-200 text-amber-800">
            AC逆变区间 {Math.round(dcMax / ratioMax)}~{Math.round(dcMax / ratioMin)} kWac
          </span>
          <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 text-[#0D9468]">
            满装机年发电 ~{Math.round(estAnnualMwh).toLocaleString()} MWh/yr
          </span>
        </div>
      </div>
      <div className="rounded-lg border border-amber-100 bg-white overflow-hidden">
        <EChartBox option={option} height={240} />
      </div>
    </div>
  );
};

export const LoadCharacteristicCurve: React.FC<{
  loads: ProjectConfig["loads"];
  flags: ProjectConfig["scenario_flags"];
  currency: string;
}> = ({ loads, flags, currency }) => {
  const aidc = loads.aidc_params;

  const option = useMemo(() => {
    if (flags.enable_aidc_physics) {
      const temps = Array.from({ length: 23 }, (_, i) => i * 2); // 0..44 C
      const pueArr = temps.map((t) => {
        const df = Math.max(0, t - aidc.t_free_c);
        const dc = Math.max(0, t - aidc.t_chiller_c);
        return Number((aidc.pue_base + aidc.a1_free_slope * df + aidc.a2_chiller_quad * dc * dc).toFixed(3));
      });
      const facPeakArr = pueArr.map((p) => Number(((aidc.it_peak_kw * p) / 1000).toFixed(2)));
      const tFreeLabel = `${Math.min(44, Math.max(0, Math.round(aidc.t_free_c / 2) * 2))}°C`;
      const tChillLabel = `${Math.min(44, Math.max(0, Math.round(aidc.t_chiller_c / 2) * 2))}°C`;

      return {
        backgroundColor: "#FFFFFF",
        tooltip: { trigger: "axis" },
        legend: {
          data: ["动态 PUE(T)", "IT 峰值总功耗 (MW)"],
          textStyle: { color: "#475569", fontSize: 10.5 },
          top: 2,
        },
        grid: { left: 50, right: 50, top: 34, bottom: 26 },
        xAxis: {
          type: "category",
          data: temps.map((t) => `${t}°C`),
          axisLine: { lineStyle: { color: "#CBD5E1" } },
          axisLabel: { color: "#64748B", fontSize: 10, interval: 1 },
        },
        yAxis: [
          {
            type: "value",
            name: "PUE",
            min: 1.0,
            nameTextStyle: { color: "#0284C7", fontSize: 10 },
            splitLine: { lineStyle: { color: "#E2E8F0" } },
            axisLabel: { color: "#64748B", fontSize: 10 },
          },
          {
            type: "value",
            name: "MW",
            nameTextStyle: { color: "#0F2E4D", fontSize: 10 },
            splitLine: { show: false },
            axisLabel: { color: "#0F2E4D", fontSize: 10 },
          },
        ],
        series: [
          {
            name: "动态 PUE(T)",
            type: "line",
            smooth: true,
            symbolSize: 4,
            data: pueArr,
            itemStyle: { color: "#0284C7" },
            lineStyle: { width: 2.4, color: "#0284C7" },
            markArea: {
              silent: true,
              data: [
                [
                  { xAxis: "0°C", itemStyle: { color: "rgba(16,185,129,0.10)" }, label: { show: true, position: "insideTop", formatter: "自然冷", color: "#0D9468", fontSize: 10 } },
                  { xAxis: tFreeLabel },
                ],
                [
                  { xAxis: tFreeLabel, itemStyle: { color: "rgba(245,158,11,0.10)" }, label: { show: true, position: "insideTop", formatter: "混合制冷", color: "#D97706", fontSize: 10 } },
                  { xAxis: tChillLabel },
                ],
                [
                  { xAxis: tChillLabel, itemStyle: { color: "rgba(239,68,68,0.10)" }, label: { show: true, position: "insideTop", formatter: "机械冷水机", color: "#DC2626", fontSize: 10 } },
                  { xAxis: "44°C" },
                ],
              ],
            },
          },
          {
            name: "IT 峰值总功耗 (MW)",
            type: "line",
            yAxisIndex: 1,
            smooth: true,
            symbol: "none",
            lineStyle: { width: 2, type: "dashed", color: "#0F2E4D" },
            itemStyle: { color: "#0F2E4D" },
            data: facPeakArr,
          },
        ],
      };
    }

    // Standard C&I / Island 3-Tier (+ Flex) Peak Share vs VOLL chart
    const [s1, s2, s3] = loads.tier_shares;
    const sumS = Math.max(s1 + s2 + s3, 1e-6);
    const cats = flags.enable_flex_load
      ? ["T1 核心保电", "T2 重要负荷", "T3 可切负荷", "Flex 柔荷"]
      : ["T1 核心保电", "T2 重要负荷", "T3 可切负荷"];
    const kwVals = [
      Math.round((loads.synthetic_peak_kw * s1) / sumS),
      Math.round((loads.synthetic_peak_kw * s2) / sumS),
      Math.round((loads.synthetic_peak_kw * s3) / sumS),
    ];
    const vollVals = [loads.voll_per_kwh.tier1, loads.voll_per_kwh.tier2, loads.voll_per_kwh.tier3];
    if (flags.enable_flex_load) {
      kwVals.push(Math.round(loads.flex_load.p_max_kw));
      vollVals.push(0);
    }

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["峰值配额 (kW)", `失电价值 VOLL (${currency}/kWh)`],
        textStyle: { color: "#475569", fontSize: 10.5 },
        top: 2,
      },
      grid: { left: 54, right: 50, top: 34, bottom: 26 },
      xAxis: {
        type: "category",
        data: cats,
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#475569", fontSize: 10.5 },
      },
      yAxis: [
        {
          type: "value",
          name: "kW",
          nameTextStyle: { color: "#1565A8", fontSize: 10 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B", fontSize: 10 },
        },
        {
          type: "value",
          name: `${currency}/kWh`,
          nameTextStyle: { color: "#DC2626", fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: "#DC2626", fontSize: 10 },
        },
      ],
      series: [
        {
          name: "峰值配额 (kW)",
          type: "bar",
          barWidth: 34,
          data: kwVals,
          itemStyle: { color: "#1565A8", borderRadius: [4, 4, 0, 0] },
        },
        {
          name: `失电价值 VOLL (${currency}/kWh)`,
          type: "line",
          yAxisIndex: 1,
          symbolSize: 8,
          data: vollVals,
          itemStyle: { color: "#DC2626" },
          lineStyle: { width: 2.2, color: "#DC2626" },
        },
      ],
    };
  }, [loads, flags.enable_aidc_physics, flags.enable_flex_load, aidc, currency]);

  const pueAt35 =
    aidc.pue_base +
    aidc.a1_free_slope * Math.max(0, 35 - aidc.t_free_c) +
    aidc.a2_chiller_quad * Math.pow(Math.max(0, 35 - aidc.t_chiller_c), 2);

  return (
    <div className="rounded-xl border border-sky-200 bg-[#F5FAFF] p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-sky-950">
          {flags.enable_aidc_physics
            ? "AIDC 环境温度-动态 PUE(T) 与制冷能耗耦合曲线"
            : "四级关键负荷峰值配额与失电惩罚 VOLL 结构"}
        </span>
        {flags.enable_aidc_physics && (
          <div className="flex flex-wrap gap-2 font-mono text-[10.5px]">
            <span className="px-2 py-0.5 rounded bg-white border border-sky-200 text-[#1565A8]">
              35°C PUE = {pueAt35.toFixed(3)}
            </span>
            <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
              35°C 园区峰值 {((aidc.it_peak_kw * pueAt35) / 1000).toFixed(1)} MW
            </span>
          </div>
        )}
      </div>
      <div className="rounded-lg border border-sky-100 bg-white overflow-hidden">
        <EChartBox option={option} height={240} />
      </div>
    </div>
  );
};

export const WindPowerCurve: React.FC<{
  wind: NonNullable<ProjectConfig["assets_candidate"]["wind"]>;
}> = ({ wind }) => {
  const vIn = wind.cut_in_ms;
  const vRat = Math.max(vIn + 0.5, wind.rated_ms);
  const vOut = Math.max(vRat + 1, wind.cut_out_ms);
  const vHubMean = wind.mean_wind_ms * Math.pow(wind.hub_height_m / 50.0, 0.14);

  const option = useMemo(() => {
    const speeds = Array.from({ length: 31 }, (_, v) => v); // 0..30 m/s
    const powerKw = speeds.map((v) => {
      if (v < vIn || v > vOut) return 0;
      if (v >= vRat) return Math.round(wind.unit_rated_kw);
      const frac = (Math.pow(v, 3) - Math.pow(vIn, 3)) / Math.max(Math.pow(vRat, 3) - Math.pow(vIn, 3), 1e-6);
      return Math.round(wind.unit_rated_kw * Math.max(0, Math.min(1, frac)));
    });
    const kWb = 2.1;
    const cWb = Math.max(1, vHubMean) / 0.8856;
    const probPct = speeds.map((v) => {
      if (v === 0) return 0;
      const p = (kWb / cWb) * Math.pow(v / cWb, kWb - 1) * Math.exp(-Math.pow(v / cWb, kWb));
      return Number((p * 100).toFixed(2));
    });

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["单机功率曲线 (kW)", "威布尔风速分布频率 (%/m·s⁻¹)"],
        textStyle: { color: "#475569", fontSize: 10.5 },
        top: 2,
      },
      grid: { left: 54, right: 48, top: 34, bottom: 26 },
      xAxis: {
        type: "category",
        data: speeds.map((v) => `${v}m/s`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10, interval: 2 },
      },
      yAxis: [
        {
          type: "value",
          name: "kW",
          nameTextStyle: { color: "#0D9488", fontSize: 10 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B", fontSize: 10 },
        },
        {
          type: "value",
          name: "%",
          nameTextStyle: { color: "#1565A8", fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: "#1565A8", fontSize: 10 },
        },
      ],
      series: [
        {
          name: "单机功率曲线 (kW)",
          type: "line",
          smooth: false,
          symbol: "none",
          data: powerKw,
          lineStyle: { width: 2.5, color: "#0D9488" },
          itemStyle: { color: "#0D9488" },
          areaStyle: { color: "rgba(13,148,136,0.14)" },
        },
        {
          name: "威布尔风速分布频率 (%/m·s⁻¹)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbol: "none",
          lineStyle: { width: 1.8, type: "dashed", color: "#1565A8" },
          itemStyle: { color: "#1565A8" },
          data: probPct,
        },
      ],
    };
  }, [wind.unit_rated_kw, vIn, vRat, vOut, vHubMean]);

  return (
    <div className="rounded-xl border border-teal-200 bg-[#F2FBF9] p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-teal-950">IEC 三次方风机功率曲线与轮毂风速分布</span>
        <div className="flex flex-wrap gap-2 font-mono text-[10.5px]">
          <span className="px-2 py-0.5 rounded bg-white border border-teal-200 text-teal-800">
            轮毂均值 {vHubMean.toFixed(1)} m/s ({wind.hub_height_m}m)
          </span>
          <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
            切入/额定/切出 {vIn}/{vRat}/{vOut} m/s
          </span>
        </div>
      </div>
      <div className="rounded-lg border border-teal-100 bg-white overflow-hidden">
        <EChartBox option={option} height={240} />
      </div>
    </div>
  );
};
