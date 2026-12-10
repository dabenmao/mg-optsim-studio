import React, { useMemo, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  BatteryCharging,
  CheckCircle2,
  Clock,
  Fuel,
  Play,
  Sun,
  Trash2,
  Wind,
  Zap,
} from "lucide-react";
import { EChartBox } from "../components/EChartBox";
import type { InstalledCapacities, JobListItem, ProjectConfig } from "../types/mg";

interface OptimizerCompareProps {
  config: ProjectConfig;
  jobs: JobListItem[];
  activeJobId: string | null;
  onSelectJob: (jobId: string) => void;
  onDeleteJob: (jobId: string) => void;
  onRunJob: (payload: {
    scheme_label: string;
    run_mode: "optimize_milp" | "fixed_backtest";
    fixed_capacities?: InstalledCapacities;
    milp_mode: "aggregated_fast" | "full_year_exact";
    run_sensitivity: boolean;
    export_excel: boolean;
  }) => Promise<void>;
}

export const OptimizerCompare: React.FC<OptimizerCompareProps> = ({
  config,
  jobs,
  activeJobId,
  onSelectJob,
  onDeleteJob,
  onRunJob,
}) => {
  const [schemeLabel, setSchemeLabel] = useState(`${config.project_meta.scenario_template}_自定义方案`);
  const [runMode, setRunMode] = useState<"optimize_milp" | "fixed_backtest">("fixed_backtest");
  const [milpMode, setMilpMode] = useState<"aggregated_fast" | "full_year_exact">("aggregated_fast");
  const [runSens, setRunSens] = useState(true);
  const [exportExcel, setExportExcel] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [fixedPvDc, setFixedPvDc] = useState(config.assets_candidate.pv.p_dc_max_kwp * 0.75);
  const [fixedPvAc, setFixedPvAc] = useState(config.assets_candidate.pv.p_dc_max_kwp * 0.6);
  const [fixedBessE, setFixedBessE] = useState(config.assets_candidate.bess.e_max_kwh * 0.6);
  const [fixedBessP, setFixedBessP] = useState(config.assets_candidate.bess.p_max_kw * 0.6);
  const [fixedDgCount, setFixedDgCount] = useState(Math.min(2, config.assets_candidate.diesel_pool.units_kw.length));
  const [fixedWindUnits, setFixedWindUnits] = useState(config.assets_candidate.wind?.fixed_units ?? 0);

  const runningJobs = jobs.filter((j) => j.status === "queued" || j.status === "running");
  const completedJobs = jobs.filter((j) => j.status === "completed" && j.kpis);

  const handleTrigger = async () => {
    setSubmitting(true);
    try {
      const units = config.assets_candidate.diesel_pool.units_kw.slice(0, fixedDgCount);
      await onRunJob({
        scheme_label: schemeLabel,
        run_mode: runMode,
        milp_mode: milpMode,
        run_sensitivity: runSens,
        export_excel: exportExcel,
        fixed_capacities:
          runMode === "fixed_backtest"
            ? {
                pv_dc_kwp: fixedPvDc,
                pv_ac_kwac: fixedPvAc,
                bess_energy_kwh: fixedBessE,
                bess_pcs_kw: fixedBessP,
                diesel_units_kw: units,
                diesel_total_kw: units.reduce((a, b) => a + b, 0),
                wind_units: fixedWindUnits,
                wind_kw: fixedWindUnits * (config.assets_candidate.wind?.unit_rated_kw ?? 2000),
              }
            : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const compareChartOption = useMemo(() => {
    const names = completedJobs.map((j) => j.scheme_label.slice(0, 14));
    const projIrr = completedJobs.map((j) => j.kpis?.project_irr_posttax_pct ?? 0);
    const eqIrr = completedJobs.map((j) => j.kpis?.equity_irr_pct ?? 0);
    const lcoe = completedJobs.map((j) => Number(((j.kpis?.lcoe_per_kwh ?? 0) * 100).toFixed(2)));
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { data: ["项目 IRR (%)", "资本金 IRR (%)", "LCOE (美分/kWh)"], textStyle: { color: "#475569", fontSize: 11 } },
      grid: { left: 48, right: 20, top: 38, bottom: 45 },
      xAxis: { type: "category", data: names, axisLabel: { color: "#64748B", rotate: 12, fontSize: 10 }, axisLine: { lineStyle: { color: "#CBD5E1" } } },
      yAxis: { type: "value", splitLine: { lineStyle: { color: "#E2E8F0" } }, axisLabel: { color: "#64748B", fontSize: 10 } },
      series: [
        { name: "项目 IRR (%)", type: "bar", data: projIrr, itemStyle: { color: "#1565A8", borderRadius: [4, 4, 0, 0] } },
        { name: "资本金 IRR (%)", type: "bar", data: eqIrr, itemStyle: { color: "#0D9468", borderRadius: [4, 4, 0, 0] } },
        { name: "LCOE (美分/kWh)", type: "bar", data: lcoe, itemStyle: { color: "#D97706", borderRadius: [4, 4, 0, 0] } },
      ],
    };
  }, [completedJobs]);

  return (
    <div className="space-y-4">
      {/* Execution Console */}
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-sm font-bold text-[#0F2E4D]">双层优化与固定装机回测控制台 (Calculate & Compare)</h2>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Layer 1 使用 HiGHS MILP 全局定容；“固定装机快速回测”可在 1~4 秒内完成全真因果 EMS 与财务测算
            </p>
          </div>
          <div className="flex bg-[#F1F5F9] rounded-lg p-0.5 border border-slate-200 text-xs">
            <button
              onClick={() => setRunMode("optimize_milp")}
              className={`px-3 py-1.5 rounded-md font-semibold transition ${
                runMode === "optimize_milp" ? "bg-[#1565A8] text-white shadow-sm" : "text-slate-600"
              }`}
            >
              Layer 1 HiGHS MILP 全局寻优
            </button>
            <button
              onClick={() => setRunMode("fixed_backtest")}
              className={`px-3 py-1.5 rounded-md font-semibold transition ${
                runMode === "fixed_backtest" ? "bg-[#0D9468] text-white shadow-sm" : "text-slate-600"
              }`}
            >
              固定装机快速回测 (Layer 2+3)
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="block text-slate-600 font-medium mb-1">方案名称标签</label>
            <input
              value={schemeLabel}
              onChange={(e) => setSchemeLabel(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-slate-900"
            />
          </div>

          {runMode === "optimize_milp" ? (
            <div>
              <label className="block text-slate-600 font-medium mb-1">MILP 求解粒度</label>
              <select
                value={milpMode}
                onChange={(e) => setMilpMode(e.target.value as any)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-slate-900"
              >
                <option value="aggregated_fast">典型保峰聚合模式 (快, 5~40s)</option>
                <option value="full_year_exact">全年全量精确模式 (慢)</option>
              </select>
            </div>
          ) : (
            <div className="md:col-span-2 grid grid-cols-6 gap-2">
              <div>
                <label className="block text-slate-600 font-medium mb-1">PV DC(kWp)</label>
                <input type="number" value={fixedPvDc} onChange={(e) => setFixedPvDc(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900 tabular-nums" />
              </div>
              <div>
                <label className="block text-slate-600 font-medium mb-1">PV AC(kW)</label>
                <input type="number" value={fixedPvAc} onChange={(e) => setFixedPvAc(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900 tabular-nums" />
              </div>
              <div>
                <label className="block text-slate-600 font-medium mb-1">风电台数</label>
                <input type="number" min={0} max={20} value={fixedWindUnits} onChange={(e) => setFixedWindUnits(Math.max(0, Math.round(Number(e.target.value))))} className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900 tabular-nums" />
              </div>
              <div>
                <label className="block text-slate-600 font-medium mb-1">BESS(kWh)</label>
                <input type="number" value={fixedBessE} onChange={(e) => setFixedBessE(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900 tabular-nums" />
              </div>
              <div>
                <label className="block text-slate-600 font-medium mb-1">PCS(kW)</label>
                <input type="number" value={fixedBessP} onChange={(e) => setFixedBessP(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900 tabular-nums" />
              </div>
              <div>
                <label className="block text-slate-600 font-medium mb-1">柴发台数</label>
                <input type="number" min={0} max={config.assets_candidate.diesel_pool.units_kw.length} value={fixedDgCount} onChange={(e) => setFixedDgCount(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900 tabular-nums" />
              </div>
            </div>
          )}

          <div className="flex items-end gap-4 pb-2">
            <label className="flex items-center gap-1.5 text-slate-700 cursor-pointer font-medium">
              <input type="checkbox" checked={runSens} onChange={(e) => setRunSens(e.target.checked)} className="accent-[#1565A8]" />
              5×5 敏感性
            </label>
            <label className="flex items-center gap-1.5 text-slate-700 cursor-pointer font-medium">
              <input type="checkbox" checked={exportExcel} onChange={(e) => setExportExcel(e.target.checked)} className="accent-[#0D9468]" />
              生成 Excel
            </label>
          </div>

          <div className="flex items-end justify-end">
            <button
              disabled={submitting}
              onClick={handleTrigger}
              className="inline-flex items-center gap-2 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] px-5 py-2 text-xs font-semibold text-white shadow-sm disabled:opacity-50 transition"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              {submitting ? "提交中..." : runMode === "optimize_milp" ? "启动 MILP 寻优" : "执行快速回测"}
            </button>
          </div>
        </div>

        {runningJobs.length > 0 && (
          <div className="mt-4 space-y-2">
            {runningJobs.map((rj) => (
              <div key={rj.job_id} className="rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-semibold text-[#0F2E4D] flex items-center gap-2">
                    <Clock className="w-3.5 h-3.5 text-[#1565A8] animate-spin" />
                    {rj.scheme_label} — {rj.stage_message}
                  </span>
                  <span className="font-mono font-bold text-[#1565A8]">{rj.progress_pct}% ({rj.elapsed_s}s)</span>
                </div>
                <div className="h-2 w-full rounded-full bg-sky-100 overflow-hidden">
                  <div className="h-full bg-[#1565A8] transition-all duration-300" style={{ width: `${rj.progress_pct}%` }} />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* HOMER Optimization Results Table with Architecture Icon Strip + Comparison Chart */}
      <div className="grid grid-cols-12 gap-4">
        <div className="col-span-12 xl:col-span-8 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-[#DCE4EE] bg-[#F8FAFC] flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#0F2E4D] flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-[#0D9468]" />
              HOMER 优化方案排序表 (Optimization Results · {jobs.length} 方案)
            </h3>
            <span className="text-[11px] text-slate-500">含架构图标条与全生命周期金融核心指标</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left tabular-nums">
              <thead>
                <tr className="bg-[#F1F5F9] text-[10.5px] font-bold text-slate-600 border-b border-slate-200">
                  <th className="py-2 pl-4 pr-2">架构</th>
                  <th className="py-2 px-2">方案名称</th>
                  <th className="py-2 px-2">PV / BESS / DG 装机</th>
                  <th className="py-2 px-2">CAPEX</th>
                  <th className="py-2 px-2">LCOE</th>
                  <th className="py-2 px-2">项目 IRR</th>
                  <th className="py-2 px-2">Min DSCR</th>
                  <th className="py-2 px-2">切换率</th>
                  <th className="py-2 pr-4 pl-2 text-right">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.map((j, idx) => {
                  const isSel = j.job_id === activeJobId;
                  const k = j.kpis;
                  const caps = k?.capacities;
                  return (
                    <tr
                      key={j.job_id}
                      className={
                        isSel
                          ? "bg-[#EFF6FF] font-medium"
                          : idx % 2 === 1
                          ? "bg-[#FAFBFD] hover:bg-slate-100/70"
                          : "bg-white hover:bg-slate-100/70"
                      }
                    >
                      {/* HOMER Architecture Icon Strip */}
                      <td className="py-2.5 pl-4 pr-2 whitespace-nowrap">
                        <div className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-slate-200 bg-white">
                          <span title="市电电网"><Zap className="w-3.5 h-3.5 text-blue-600" /></span>
                          {caps && caps.pv_dc_kwp > 0 && <span title="光伏"><Sun className="w-3.5 h-3.5 text-amber-500" /></span>}
                          {caps && (caps.wind_kw ?? 0) > 0 && <span title="风电"><Wind className="w-3.5 h-3.5 text-teal-600" /></span>}
                          {caps && caps.bess_energy_kwh > 0 && <span title="储能"><BatteryCharging className="w-3.5 h-3.5 text-emerald-600" /></span>}
                          {caps && caps.diesel_total_kw > 0 && <span title="柴发"><Fuel className="w-3.5 h-3.5 text-orange-600" /></span>}
                        </div>
                      </td>
                      <td className="py-2.5 px-2">
                        <div className="font-semibold text-slate-900 flex items-center gap-1.5">
                          {j.status === "completed" && <CheckCircle2 className="w-3.5 h-3.5 text-[#0D9468] shrink-0" />}
                          {j.status === "failed" && <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />}
                          <span>{j.scheme_label}</span>
                        </div>
                        <div className="text-[10px] text-slate-500">
                          {j.scenario_template} · {j.elapsed_s}s
                        </div>
                      </td>
                      <td className="py-2.5 px-2 font-mono text-[11px] text-slate-700">
                        {caps ? (
                          <div>
                            <div>
                              {`${(caps.pv_dc_kwp / 1000).toFixed(1)}MW${(caps.wind_kw ?? 0) > 0 ? ` + ${(caps.wind_kw! / 1000).toFixed(1)}MW风` : ""} / ${(caps.bess_energy_kwh / 1000).toFixed(1)}MWh${caps.bess_modules ? `(${caps.bess_modules}舱)` : ""} / ${(caps.diesel_total_kw / 1000).toFixed(1)}MW`}
                            </div>
                            {caps.bess_module_breakdown && caps.bess_module_breakdown.length > 0 && (
                              <div className="text-[10px] text-emerald-700 truncate max-w-[260px]" title={caps.bess_module_breakdown.map((m) => `${m.count}×${m.name}`).join(" + ")}>
                                {caps.bess_module_breakdown.map((m) => `${m.count}×${(m.module_kwh / 1000).toFixed(2)}MWh/${(m.module_pcs_kw / 1000).toFixed(2)}MW`).join(" + ")}
                              </div>
                            )}
                          </div>
                        ) : (
                          j.stage_message
                        )}
                      </td>
                      <td className="py-2.5 px-2 font-mono text-slate-700">
                        {k ? `${(k.total_capex / 1e6).toFixed(2)}M` : "-"}
                      </td>
                      <td className="py-2.5 px-2 font-mono text-slate-700">
                        {k ? k.lcoe_per_kwh.toFixed(3) : "-"}
                      </td>
                      <td className="py-2.5 px-2 font-mono font-bold text-[#0D9468]">
                        {k?.project_irr_posttax_pct != null ? `${k.project_irr_posttax_pct.toFixed(2)}%` : "-"}
                      </td>
                      <td className="py-2.5 px-2 font-mono font-semibold text-[#1565A8]">
                        {k?.min_dscr != null ? `${k.min_dscr.toFixed(2)}x` : "-"}
                      </td>
                      <td className="py-2.5 px-2 font-mono text-amber-700">
                        {k ? `${k.pass_rate_pct.toFixed(0)}%` : "-"}
                      </td>
                      <td className="py-2.5 pr-4 pl-2 text-right whitespace-nowrap">
                        {j.status === "completed" && (
                          <button
                            onClick={() => onSelectJob(j.job_id)}
                            className={`px-2.5 py-1 rounded text-[11px] font-semibold mr-1 transition ${
                              isSel ? "bg-[#1565A8] text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                            }`}
                          >
                            {isSel ? "当前查看" : "查看详情"}
                          </button>
                        )}
                        {!j.preloaded && (
                          <button onClick={() => onDeleteJob(j.job_id)} className="text-slate-400 hover:text-rose-600 p-1">
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="col-span-12 xl:col-span-4 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
          <h3 className="text-sm font-bold text-[#0F2E4D] mb-2">经济指标横向对比</h3>
          <EChartBox option={compareChartOption} height={320} />
        </div>
      </div>
    </div>
  );
};
