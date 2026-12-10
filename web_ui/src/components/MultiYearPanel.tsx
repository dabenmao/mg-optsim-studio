import React, { useEffect, useMemo, useState } from "react";
import { CalendarRange, Play } from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "./EChartBox";
import type { JobDetail, MultiYearExpansionResponse } from "../types/mg";

interface MultiYearPanelProps {
  job: JobDetail;
}

const MILESTONE_PRESETS: { label: string; years: number[] }[] = [
  { label: "4期滚动 (Y1 / Y6 / Y11 / Y16)", years: [1, 6, 11, 16] },
  { label: "3期扩容 (Y1 / Y6 / Y11)", years: [1, 6, 11] },
  { label: "2期建设 (Y1 / Y11)", years: [1, 11] },
];

export const MultiYearPanel: React.FC<MultiYearPanelProps> = ({ job }) => {
  const [loadGrowth, setLoadGrowth] = useState<number>(4.0);
  const [pvDecline, setPvDecline] = useState<number>(3.0);
  const [bessDecline, setBessDecline] = useState<number>(4.0);
  const [windDecline, setWindDecline] = useState<number>(2.0);
  const [presetIdx, setPresetIdx] = useState<number>(0);
  const [data, setData] = useState<MultiYearExpansionResponse | null>(job.multi_year ?? null);
  const [loading, setLoading] = useState<boolean>(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    setData(job.multi_year ?? null);
    setErrMsg(null);
  }, [job.job_id, job.multi_year]);

  const handleRun = async () => {
    setLoading(true);
    setErrMsg(null);
    try {
      const res = await api.computeMultiYear(job.job_id, {
        load_growth_pct: loadGrowth,
        pv_capex_decline_pct: pvDecline,
        bess_capex_decline_pct: bessDecline,
        wind_capex_decline_pct: windDecline,
        milestones: MILESTONE_PRESETS[presetIdx].years,
      });
      setData(res);
    } catch (e: any) {
      setErrMsg(e?.message || "多年扩容规划求解失败");
    } finally {
      setLoading(false);
    }
  };

  const curr = data?.currency || job.config?.project_meta?.currency || "USD";

  const capacityOption = useMemo(() => {
    if (!data) return {};
    const yrs = data.yearly_schedule.map((r) => `Y${r.year}`);
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { type: "scroll", top: 0, textStyle: { color: "#334155", fontSize: 11 } },
      grid: { left: 64, right: 64, top: 58, bottom: 32 },
      xAxis: { type: "category", data: yrs, axisLabel: { color: "#64748B", fontSize: 10 } },
      yAxis: [
        {
          type: "value",
          name: "累计装机 (kW / kWh)",
          nameTextStyle: { color: "#334155", fontSize: 11 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B" },
        },
        {
          type: "value",
          name: "年峰值负荷 (kW)",
          nameTextStyle: { color: "#DC2626", fontSize: 11 },
          splitLine: { show: false },
          axisLabel: { color: "#DC2626" },
        },
      ],
      series: [
        {
          name: "光伏累计 (kWp)",
          type: "bar",
          stack: "cap",
          data: data.yearly_schedule.map((r) => r.cum_pv_kwp),
          itemStyle: { color: "#D97706" },
        },
        {
          name: "风电累计 (kW)",
          type: "bar",
          stack: "cap",
          data: data.yearly_schedule.map((r) => r.cum_wind_kw),
          itemStyle: { color: "#0D9488" },
        },
        {
          name: "储能累计 (kWh)",
          type: "bar",
          stack: "cap",
          data: data.yearly_schedule.map((r) => r.cum_bess_kwh),
          itemStyle: { color: "#0D9468" },
        },
        {
          name: "柴发累计 (kW)",
          type: "bar",
          stack: "cap",
          data: data.yearly_schedule.map((r) => r.cum_dg_kw),
          itemStyle: { color: "#EA580C" },
        },
        {
          name: "峰值负荷轨迹 (kW)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 5,
          lineStyle: { width: 2.5, color: "#DC2626" },
          itemStyle: { color: "#DC2626" },
          data: data.yearly_schedule.map((r) => r.peak_load_kw),
        },
      ],
    };
  }, [data]);

  const capexOption = useMemo(() => {
    if (!data) return {};
    const yrs = data.yearly_schedule.map((r) => `Y${r.year}`);
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { color: "#334155", fontSize: 11 } },
      grid: { left: 74, right: 64, top: 44, bottom: 32 },
      xAxis: { type: "category", data: yrs, axisLabel: { color: "#64748B", fontSize: 10 } },
      yAxis: [
        {
          type: "value",
          name: `分期投资 (${curr})`,
          nameTextStyle: { color: "#334155", fontSize: 11 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B" },
        },
        {
          type: "value",
          name: `LCOE (${curr}/kWh)`,
          nameTextStyle: { color: "#1565A8", fontSize: 11 },
          splitLine: { show: false },
          axisLabel: { color: "#1565A8" },
        },
      ],
      series: [
        {
          name: "分期名义 CAPEX",
          type: "bar",
          data: data.yearly_schedule.map((r) => Math.round(r.capex_nominal)),
          itemStyle: { color: "#1565A8", borderRadius: [3, 3, 0, 0] },
        },
        {
          name: "折现 CAPEX (PV)",
          type: "bar",
          data: data.yearly_schedule.map((r) => Math.round(r.capex_discounted)),
          itemStyle: { color: "#38BDF8", borderRadius: [3, 3, 0, 0] },
        },
        {
          name: "阶段 LCOE",
          type: "line",
          yAxisIndex: 1,
          step: "end",
          lineStyle: { width: 2.2, color: "#0F2E4D" },
          itemStyle: { color: "#0F2E4D" },
          data: data.yearly_schedule.map((r) => r.lcoe_per_kwh),
        },
      ],
    };
  }, [data, curr]);

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CalendarRange className="w-4 h-4 text-[#1565A8]" />
            <div>
              <h3 className="text-sm font-bold text-[#0F2E4D]">多年期滚动分期扩容规划 (Multi-Year Rolling Expansion)</h3>
              <p className="text-[11px] text-slate-500">
                综合负荷年复合增长、光伏/储能老化衰减与学习曲线降本，通过多阶段 HiGHS MILP 量化分期延期投资净现值收益
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="run-multi-year-btn"
            onClick={handleRun}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#0D9468] text-white hover:bg-[#0B7D58] disabled:opacity-50 text-xs font-semibold shadow-sm"
          >
            <Play className="w-3.5 h-3.5" />
            {loading ? "多阶段 MILP 滚动寻优中..." : "运行多年滚动扩容寻优"}
          </button>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-2.5 text-xs bg-[#F8FAFC] p-3 rounded-lg border border-slate-200">
          <div>
            <label className="text-[11px] text-slate-500">负荷年增长率 (%/yr)</label>
            <input
              type="number"
              step={0.5}
              min={0}
              max={20}
              value={loadGrowth}
              onChange={(e) => setLoadGrowth(Number(e.target.value))}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="text-[11px] text-slate-500">光伏学习降本 (%/yr)</label>
            <input
              type="number"
              step={0.5}
              min={0}
              max={15}
              value={pvDecline}
              onChange={(e) => setPvDecline(Number(e.target.value))}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="text-[11px] text-slate-500">储能学习降本 (%/yr)</label>
            <input
              type="number"
              step={0.5}
              min={0}
              max={15}
              value={bessDecline}
              onChange={(e) => setBessDecline(Number(e.target.value))}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="text-[11px] text-slate-500">风电学习降本 (%/yr)</label>
            <input
              type="number"
              step={0.5}
              min={0}
              max={15}
              value={windDecline}
              onChange={(e) => setWindDecline(Number(e.target.value))}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
            />
          </div>
          <div>
            <label className="text-[11px] text-slate-500">投建里程碑节奏</label>
            <select
              value={presetIdx}
              onChange={(e) => setPresetIdx(Number(e.target.value))}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
            >
              {MILESTONE_PRESETS.map((p, idx) => (
                <option key={idx} value={idx}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        {errMsg && <div className="text-xs text-rose-600 font-medium">{errMsg}</div>}
      </div>

      {data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-[#1565A8] bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">分期滚动扩容全周期 NPC</div>
              <div className="text-lg font-bold font-mono text-[#0F2E4D] mt-1">
                {(data.kpis.phased_npc / 1e6).toFixed(2)} M {curr}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                折现 CAPEX {(data.kpis.total_phased_capex_discounted / 1e6).toFixed(2)} M · 耗时 {data.solve_total_s}s
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-slate-400 bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">首日一次性建满对比 NPC</div>
              <div className="text-lg font-bold font-mono text-slate-700 mt-1">
                {(data.kpis.single_shot_npc / 1e6).toFixed(2)} M {curr}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                首日超建 CAPEX {(data.kpis.day1_overbuild_capex / 1e6).toFixed(2)} M
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-[#0D9468] bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">分期延迟投资净节省 (NPC)</div>
              <div className={`text-lg font-bold font-mono mt-1 ${data.kpis.capex_deferral_savings >= 0 ? "text-[#0D9468]" : "text-rose-600"}`}>
                {data.kpis.capex_deferral_savings >= 0 ? "+" : ""}
                {(data.kpis.capex_deferral_savings / 1e6).toFixed(2)} M {curr}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                全周期降本 {data.kpis.capex_deferral_savings_pct.toFixed(1)}%
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-amber-500 bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">期末峰值负荷与累计容量</div>
              <div className="text-lg font-bold font-mono text-amber-700 mt-1">
                {(data.kpis.terminal_peak_load_kw / 1000).toFixed(2)} MW
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 font-mono">
                PV {(data.kpis.terminal_cum_pv_kwp / 1000).toFixed(2)}MWp · BESS {(data.kpis.terminal_cum_bess_kwh / 1000).toFixed(2)}MWh
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-6 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
              <h4 className="text-xs font-bold text-[#0F2E4D] mb-2">全生命周期累计在线容量与峰值负荷增长曲线</h4>
              <EChartBox option={capacityOption} height={320} />
            </div>
            <div className="lg:col-span-6 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
              <h4 className="text-xs font-bold text-[#0F2E4D] mb-2">分期投建资金流 (名义/折现 CAPEX) 与阶段 LCOE</h4>
              <EChartBox option={capexOption} height={320} />
            </div>
          </div>

          <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm overflow-x-auto">
            <h4 className="text-xs font-bold text-[#0F2E4D] mb-2">分期投建路线图明细表 (Phased Investment Schedule)</h4>
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="bg-[#F8FAFC] border-b border-slate-200 text-slate-600 text-left">
                  <th className="py-2 px-2.5">期次 / 年份</th>
                  <th className="py-2 px-2.5">峰值负荷</th>
                  <th className="py-2 px-2.5">本期新增 ΔPV</th>
                  <th className="py-2 px-2.5">本期新增 ΔBESS</th>
                  <th className="py-2 px-2.5">本期新增 ΔDG</th>
                  <th className="py-2 px-2.5">累计有效 PV / BESS</th>
                  <th className="py-2 px-2.5">本期名义 CAPEX</th>
                  <th className="py-2 px-2.5">年 OPEX</th>
                  <th className="py-2 px-2.5">LCOE / RE%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono">
                {data.phases.map((p) => (
                  <tr key={p.phase_index} className="hover:bg-sky-50/40">
                    <td className="py-2 px-2.5 font-sans font-semibold text-[#0F2E4D]">
                      第 {p.phase_index} 期 (Year {p.start_year})
                    </td>
                    <td className="py-2 px-2.5">{p.peak_load_kw.toLocaleString()} kW</td>
                    <td className="py-2 px-2.5 text-amber-700">+{p.added_pv_kwp.toLocaleString()} kWp</td>
                    <td className="py-2 px-2.5 text-[#0D9468]">+{p.added_bess_kwh.toLocaleString()} kWh</td>
                    <td className="py-2 px-2.5 text-orange-700">+{p.added_dg_kw.toLocaleString()} kW</td>
                    <td className="py-2 px-2.5 text-slate-700">
                      {p.cum_pv_kwp.toLocaleString()} / {p.cum_bess_kwh.toLocaleString()}
                    </td>
                    <td className="py-2 px-2.5 text-[#1565A8] font-semibold">
                      {Math.round(p.capex_nominal).toLocaleString()} {curr}
                    </td>
                    <td className="py-2 px-2.5">{Math.round(p.annual_opex_nominal).toLocaleString()}</td>
                    <td className="py-2 px-2.5">
                      {p.lcoe_per_kwh.toFixed(4)} · {p.renewable_frac_pct}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white py-12 text-center text-xs text-slate-500">
          设置负荷增长率与技术学习降本参数后，点击右上角“运行多年滚动扩容寻优”即可生成 20 年分期扩建方案与一次性建满对比分析。
        </div>
      )}
    </div>
  );
};
