import React, { useEffect, useMemo, useState } from "react";
import { Dices, Play } from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "./EChartBox";
import type { JobDetail, MonteCarloRiskResponse } from "../types/mg";

interface MonteCarloPanelProps {
  job: JobDetail;
}

export const MonteCarloPanel: React.FC<MonteCarloPanelProps> = ({ job }) => {
  const [nTrials, setNTrials] = useState<number>(30);
  const [pvSigma, setPvSigma] = useState<number>(6);
  const [loadSigma, setLoadSigma] = useState<number>(8);
  const [tariffSigma, setTariffSigma] = useState<number>(10);
  const [fuelSigma, setFuelSigma] = useState<number>(15);
  const [capexSigma, setCapexSigma] = useState<number>(8);
  const [outageSigma, setOutageSigma] = useState<number>(25);
  const [histMetric, setHistMetric] = useState<"npv" | "irr" | "lcoe">("npv");
  const [data, setData] = useState<MonteCarloRiskResponse | null>(job.monte_carlo ?? null);
  const [loading, setLoading] = useState<boolean>(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    setData(job.monte_carlo ?? null);
    setErrMsg(null);
  }, [job.job_id, job.monte_carlo]);

  const handleRun = async () => {
    setLoading(true);
    setErrMsg(null);
    try {
      const res = await api.computeMonteCarlo(job.job_id, {
        n_trials: nTrials,
        pv_sigma_pct: pvSigma,
        load_sigma_pct: loadSigma,
        tariff_sigma_pct: tariffSigma,
        fuel_sigma_pct: fuelSigma,
        capex_sigma_pct: capexSigma,
        outage_sigma_pct: outageSigma,
        seed: 42,
      });
      setData(res);
    } catch (e: any) {
      setErrMsg(e?.message || "蒙特卡洛风险模拟失败");
    } finally {
      setLoading(false);
    }
  };

  const curr = data?.currency || job.config?.project_meta?.currency || "USD";

  const histOption = useMemo(() => {
    if (!data) return {};
    const h = data.histograms[histMetric];
    const stat =
      histMetric === "npv"
        ? data.summary.npv_wacc
        : histMetric === "irr"
        ? data.summary.project_irr_posttax_pct
        : data.summary.lcoe_per_kwh;
    const xLabel =
      histMetric === "npv"
        ? `NPV (${curr})`
        : histMetric === "irr"
        ? "全投资税后 IRR (%)"
        : `LCOE (${curr}/kWh)`;

    const fmtCenter = (v: number) =>
      histMetric === "npv" ? `${(v / 1e6).toFixed(2)}M` : histMetric === "irr" ? `${v.toFixed(1)}%` : v.toFixed(3);

    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { color: "#334155", fontSize: 11 } },
      grid: { left: 56, right: 56, top: 44, bottom: 42 },
      xAxis: {
        type: "category",
        name: xLabel,
        nameLocation: "middle",
        nameGap: 26,
        data: h.centers.map(fmtCenter),
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      yAxis: [
        {
          type: "value",
          name: "样本频数",
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B" },
        },
        {
          type: "value",
          name: "累计概率 (%)",
          min: 0,
          max: 100,
          splitLine: { show: false },
          axisLabel: { color: "#0D9468" },
        },
      ],
      series: [
        {
          name: "概率分布直方图",
          type: "bar",
          data: h.counts,
          itemStyle: { color: "#1565A8", borderRadius: [3, 3, 0, 0] },
        },
        {
          name: `累计分布 CDF (P50=${stat.p50 !== null ? fmtCenter(stat.p50) : "-"})`,
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          lineStyle: { width: 2.3, color: "#0D9468" },
          itemStyle: { color: "#0D9468" },
          data: h.cdf_pct,
        },
      ],
    };
  }, [data, histMetric, curr]);

  const tornadoOption = useMemo(() => {
    if (!data) return {};
    const rows = [...data.tornado].reverse();
    return {
      backgroundColor: "#FFFFFF",
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (params: any[]) => {
          if (!params || !params.length) return "";
          const idx = params[0].dataIndex;
          const r = rows[idx];
          return [
            `<b>${r.label}</b> (±${r.sigma_pct}%)`,
            `相关系数 r: <b>${r.correlation}</b>`,
            `+1σ NPV 变动: <b>${r.plus_1sigma_npv_delta >= 0 ? "+" : ""}${Math.round(r.plus_1sigma_npv_delta).toLocaleString()} ${curr}</b>`,
            `-1σ NPV 变动: <b>${r.minus_1sigma_npv_delta >= 0 ? "+" : ""}${Math.round(r.minus_1sigma_npv_delta).toLocaleString()} ${curr}</b>`,
          ].join("<br/>");
        },
      },
      legend: { top: 0, textStyle: { color: "#334155", fontSize: 11 } },
      grid: { left: 112, right: 24, top: 38, bottom: 38 },
      xAxis: {
        type: "value",
        name: `±1σ NPV 变动 (${curr})`,
        nameLocation: "middle",
        nameGap: 24,
        axisLabel: {
          color: "#64748B",
          fontSize: 10,
          formatter: (v: number) => `${(v / 1e6).toFixed(1)}M`,
        },
        splitLine: { lineStyle: { color: "#E2E8F0" } },
      },
      yAxis: {
        type: "category",
        data: rows.map((r) => r.label),
        axisLabel: { color: "#334155", fontSize: 11 },
      },
      series: [
        {
          name: "+1σ 因子正向扰动",
          type: "bar",
          stack: "swing",
          data: rows.map((r) => Math.round(r.plus_1sigma_npv_delta)),
          itemStyle: { color: "#0D9468" },
        },
        {
          name: "-1σ 因子负向扰动",
          type: "bar",
          stack: "swing",
          data: rows.map((r) => Math.round(r.minus_1sigma_npv_delta)),
          itemStyle: { color: "#DC2626" },
        },
      ],
    };
  }, [data, curr]);

  const fanOption = useMemo(() => {
    if (!data) return {};
    const f = data.cashflow_fan;
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { color: "#334155", fontSize: 11 } },
      grid: { left: 72, right: 24, top: 38, bottom: 30 },
      xAxis: {
        type: "category",
        data: f.years.map((y) => `Y${y}`),
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      yAxis: {
        type: "value",
        name: `累计折现现金流 (${curr})`,
        nameTextStyle: { color: "#334155", fontSize: 11 },
        axisLabel: { color: "#64748B", formatter: (v: number) => `${(v / 1e6).toFixed(1)}M` },
        splitLine: { lineStyle: { color: "#E2E8F0" } },
      },
      series: [
        {
          name: "P90 乐观情景",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.8, type: "dashed", color: "#0D9468" },
          itemStyle: { color: "#0D9468" },
          data: f.p90,
        },
        {
          name: "P50 中位数基准",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 2.6, color: "#1565A8" },
          itemStyle: { color: "#1565A8" },
          data: f.p50,
          markLine: { silent: true, data: [{ yAxis: 0, lineStyle: { color: "#64748B", type: "dashed" } }] },
        },
        {
          name: "P10 保守下行情景",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.8, type: "dashed", color: "#DC2626" },
          itemStyle: { color: "#DC2626" },
          data: f.p10,
        },
      ],
    };
  }, [data, curr]);

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Dices className="w-4 h-4 text-[#1565A8]" />
            <div>
              <h3 className="text-sm font-bold text-[#0F2E4D]">蒙特卡洛概率风险评估 (Monte Carlo Bankability & VaR)</h3>
              <p className="text-[11px] text-slate-500">
                拉丁超立方分层抽样全物理 EMS 仿真 + 20 年现金流清算，输出 P10/P50/P90 分位、VaR(95%)、CVaR 及龙卷风归因图
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={nTrials}
              onChange={(e) => setNTrials(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value={20}>20 样本 (极速)</option>
              <option value={30}>30 样本 (标准)</option>
              <option value={50}>50 样本 (精细)</option>
              <option value={80}>80 样本 (高精度)</option>
            </select>
            <button
              type="button"
              data-testid="run-monte-carlo-btn"
              onClick={handleRun}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#1565A8] text-white hover:bg-[#10528A] disabled:opacity-50 text-xs font-semibold shadow-sm"
            >
              <Play className="w-3.5 h-3.5" />
              {loading ? "全物理蒙特卡洛抽样中..." : "运行蒙特卡洛风险模拟"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs bg-[#F8FAFC] p-3 rounded-lg border border-slate-200">
          {[
            ["光照波动 σ%", pvSigma, setPvSigma],
            ["负荷波动 σ%", loadSigma, setLoadSigma],
            ["电价波动 σ%", tariffSigma, setTariffSigma],
            ["燃油波动 σ%", fuelSigma, setFuelSigma],
            ["造价波动 σ%", capexSigma, setCapexSigma],
            ["停电频次 σ%", outageSigma, setOutageSigma],
          ].map(([lbl, val, setter]: any) => (
            <div key={lbl}>
              <label className="text-[11px] text-slate-500">{lbl}</label>
              <input
                type="number"
                min={0}
                max={60}
                step={1}
                value={val}
                onChange={(e) => setter(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
              />
            </div>
          ))}
        </div>
        {errMsg && <div className="text-xs text-rose-600 font-medium">{errMsg}</div>}
      </div>

      {data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-[#1565A8] bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">项目税后 IRR (P10 / P50 / P90)</div>
              <div className="text-lg font-bold font-mono text-[#0F2E4D] mt-1">
                {data.summary.project_irr_posttax_pct.p50 ?? "-"}%
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 font-mono">
                P10 {data.summary.project_irr_posttax_pct.p10 ?? "-"}% · P90 {data.summary.project_irr_posttax_pct.p90 ?? "-"}%
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-[#0D9468] bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">NPV &gt; 0 盈利胜率 &amp; VaR(95%)</div>
              <div className="text-lg font-bold font-mono text-[#0D9468] mt-1">
                {data.bankability.prob_npv_positive_pct}%
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 font-mono">
                VaR95 {(data.bankability.npv_var_95 / 1e6).toFixed(2)}M · CVaR {(data.bankability.npv_cvar_95 / 1e6).toFixed(2)}M
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-amber-500 bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">银行可贷概率 (DSCR ≥ 1.25)</div>
              <div className="text-lg font-bold font-mono text-amber-700 mt-1">
                {data.bankability.prob_dscr_bankable_pct}%
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 font-mono">
                IRR&gt;WACC({data.wacc_pct}%) 胜率 {data.bankability.prob_irr_above_wacc_pct}%
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE4EE] border-t-4 border-t-rose-500 bg-white p-3.5 shadow-sm">
              <div className="text-[11px] text-slate-500 font-medium">LCOE 中位数 &amp; P90 失电风险</div>
              <div className="text-lg font-bold font-mono text-rose-700 mt-1">
                {data.summary.lcoe_per_kwh.p50?.toFixed(4)} {curr}/kWh
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 font-mono">
                P90 切负荷 {Math.round(data.summary.annual_shed_kwh.p90 || 0).toLocaleString()} kWh · {data.solve_total_s}s
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-6 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-2">
              <div className="flex items-center justify-between text-xs">
                <h4 className="font-bold text-[#0F2E4D]">概率密度直方图与累计分布 (PDF / CDF)</h4>
                <div className="flex gap-1">
                  {(
                    [
                      ["npv", "NPV"],
                      ["irr", "IRR%"],
                      ["lcoe", "LCOE"],
                    ] as const
                  ).map(([k, lbl]) => (
                    <button
                      key={k}
                      type="button"
                      onClick={() => setHistMetric(k)}
                      className={`px-2 py-0.5 rounded font-medium ${
                        histMetric === k ? "bg-[#1565A8] text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>
              <EChartBox option={histOption} height={310} />
            </div>
            <div className="lg:col-span-6 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
              <h4 className="text-xs font-bold text-[#0F2E4D] mb-2">NPV 龙卷风风险归因图 (Tornado Sensitivity Drivers)</h4>
              <EChartBox option={tornadoOption} height={310} />
            </div>
          </div>

          <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
            <h4 className="text-xs font-bold text-[#0F2E4D] mb-2">
              20 年累计折现现金流置信扇形图 (P10 / P50 / P90 Cumulative Discounted Cashflow)
            </h4>
            <EChartBox option={fanOption} height={290} />
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white py-12 text-center text-xs text-slate-500">
          设定各风险因子波动率 σ% 后，点击右上角“运行蒙特卡洛风险模拟”即可生成 P10/P50/P90 分布、VaR/CVaR 与龙卷风归因分析。
        </div>
      )}
    </div>
  );
};
