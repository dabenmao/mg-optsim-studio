import React, { useEffect, useMemo, useState } from "react";
import { BookOpen, CalendarClock, CloudLightning, Plus, Trash2, Upload } from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "../components/EChartBox";
import type { LibraryTariffItem, ProjectConfig } from "../types/mg";

interface TariffOutageBuilderProps {
  config: ProjectConfig;
  onChange: (next: ProjectConfig) => void;
}

type BrushTier = "peak" | "std" | "offpeak";

export const TariffOutageBuilder: React.FC<TariffOutageBuilderProps> = ({ config, onChange }) => {
  const [brush, setBrush] = useState<BrushTier>("peak");
  const [dayType, setDayType] = useState<"weekday" | "weekend">("weekday");
  const [previewSeason, setPreviewSeason] = useState<string>(config.tariff.seasons[0]?.name || "");
  const [painting, setPainting] = useState(false);
  const [uploadStats, setUploadStats] = useState<Record<string, string>>({});
  const [tariffLib, setTariffLib] = useState<LibraryTariffItem[]>([]);
  const [activeTariffId, setActiveTariffId] = useState<string>("");

  useEffect(() => {
    api
      .getLibrary()
      .then((res) => setTariffLib(res.tariffs || []))
      .catch(() => {});
  }, []);

  const applyTariffPreset = (item: LibraryTariffItem) => {
    setActiveTariffId(item.id);
    patch((d) => {
      const prevImp = d.tariff.grid_import_limit_kw;
      d.tariff = JSON.parse(JSON.stringify(item.tariff));
      // Preserve current substation import limit if higher than template default 5000 (e.g., Island 30MW or AIDC 35MW)
      if (prevImp > 5000) d.tariff.grid_import_limit_kw = prevImp;
      d.project_meta.currency = item.currency;
      d.scenario_flags.enable_kva_demand = item.enable_kva_demand;
    });
    const firstSeason = item.tariff.seasons?.[0]?.name;
    if (firstSeason) setPreviewSeason(firstSeason);
  };

  const patch = (fn: (draft: ProjectConfig) => void) => {
    const next: ProjectConfig = JSON.parse(JSON.stringify(config));
    fn(next);
    onChange(next);
  };

  const monthSeasonMap = (m: number): string => {
    for (const s of config.tariff.seasons) {
      if (s.months.includes(m)) return s.name;
    }
    return config.tariff.seasons[0]?.name || "AllYear";
  };

  const getHourTier = (m: number, h: number): BrushTier => {
    const sName = monthSeasonMap(m);
    const hr = config.tariff.tou_energy_rates[sName]?.[dayType];
    if (!hr) return "offpeak";
    if (hr.peak_hours.includes(h)) return "peak";
    if (hr.std_hours && hr.std_hours.includes(h)) return "std";
    return "offpeak";
  };

  const getHourRate = (m: number, h: number): number => {
    const sName = monthSeasonMap(m);
    const hr = config.tariff.tou_energy_rates[sName]?.[dayType];
    if (!hr) return 0;
    const t = getHourTier(m, h);
    return t === "peak" ? hr.peak : t === "std" ? hr.std : hr.offpeak;
  };

  const paintCell = (m: number, h: number) => {
    const sName = monthSeasonMap(m);
    setPreviewSeason(sName);
    patch((d) => {
      const hr = d.tariff.tou_energy_rates[sName]?.[dayType];
      if (!hr) return;
      const pk = new Set(hr.peak_hours);
      const st = new Set(hr.std_hours ?? []);
      pk.delete(h);
      st.delete(h);
      if (brush === "peak") pk.add(h);
      if (brush === "std") st.add(h);
      hr.peak_hours = Array.from(pk).sort((a, b) => a - b);
      hr.std_hours = Array.from(st).sort((a, b) => a - b);
    });
  };

  const activeSeasonName = config.tariff.tou_energy_rates[previewSeason]
    ? previewSeason
    : config.tariff.seasons[0]?.name || Object.keys(config.tariff.tou_energy_rates)[0];

  const stepCurveOption = useMemo(() => {
    const seasonObj = config.tariff.tou_energy_rates[activeSeasonName];
    if (!seasonObj) return {};
    const hours = Array.from({ length: 24 }, (_, h) => `${h}:00`);
    const calcArr = (dt: "weekday" | "weekend") => {
      const hr = seasonObj[dt];
      return Array.from({ length: 24 }, (_, h) => {
        if (hr.peak_hours.includes(h)) return hr.peak;
        if (hr.std_hours && hr.std_hours.includes(h)) return hr.std;
        return hr.offpeak;
      });
    };
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: { data: ["工作日电价", "周末电价"], textStyle: { color: "#475569", fontSize: 11 } },
      grid: { left: 45, right: 16, top: 34, bottom: 26 },
      xAxis: { type: "category", data: hours, axisLabel: { color: "#64748B", fontSize: 10 }, axisLine: { lineStyle: { color: "#CBD5E1" } } },
      yAxis: {
        type: "value",
        name: `${config.project_meta.currency}/kWh`,
        nameTextStyle: { color: "#64748B", fontSize: 10 },
        splitLine: { lineStyle: { color: "#E2E8F0" } },
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      series: [
        { name: "工作日电价", type: "line", step: "end", data: calcArr("weekday"), lineStyle: { width: 2.5, color: "#DC2626" }, itemStyle: { color: "#DC2626" }, areaStyle: { color: "rgba(220,38,38,0.08)" } },
        { name: "周末电价", type: "line", step: "end", data: calcArr("weekend"), lineStyle: { width: 2, color: "#2563EB", type: "dashed" }, itemStyle: { color: "#2563EB" } },
      ],
    };
  }, [config.tariff.tou_energy_rates, activeSeasonName, config.project_meta.currency]);

  const handleUpload = async (kind: "load_t1" | "load_t2" | "load_t3c" | "pv" | "temp", file?: File) => {
    if (!file) return;
    try {
      const res = await api.uploadProfile(kind, file);
      patch((d) => {
        if (kind === "load_t1") d.loads.tier1_critical_profile_path = res.path;
        if (kind === "load_t2") d.loads.tier2_important_profile_path = res.path;
        if (kind === "load_t3c") d.loads.tier3_curtailable_profile_path = res.path;
        if (kind === "pv") d.loads.pv_profile_path = res.path;
        if (kind === "temp") d.loads.temp_profile_path = res.path;
      });
      setUploadStats((prev) => ({
        ...prev,
        [kind]: `${res.filename} (${res.n_rows}行 · 峰值 ${res.max})`,
      }));
    } catch (e: any) {
      setUploadStats((prev) => ({ ...prev, [kind]: `失败: ${e.message}` }));
    }
  };

  return (
    <div className="space-y-4" onMouseUp={() => setPainting(false)}>
      {/* Global Multi-Country Utility Tariff Library */}
      {tariffLib.length > 0 && (
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-3.5 shadow-sm space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold text-[#0F2E4D] flex items-center gap-1.5">
              <BookOpen className="w-4 h-4 text-[#1565A8]" />
              全球多国标准电价模板库 (Utility Tariff Library · 一键导入分时电价与需量棘轮规则)
            </span>
            <span className="text-[11px] text-slate-500">支持南非 Eskom、中国广东大工业、加州 PG&E、德国、越南 EVN、沙特 SEC、澳洲 NSW</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-2">
            {tariffLib.map((item) => {
              const active = activeTariffId === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`tariff-preset-${item.id}`}
                  onClick={() => applyTariffPreset(item)}
                  className={`text-left rounded-lg border p-2 transition ${
                    active
                      ? "bg-[#EFF6FF] border-[#1565A8] ring-1 ring-[#1565A8]/30"
                      : "bg-[#FAFBFD] border-slate-200 hover:border-sky-300 hover:bg-sky-50/40"
                  }`}
                >
                  <div className="text-[10.5px] font-bold text-[#1565A8]">{item.country}</div>
                  <div className="text-[11px] font-semibold text-slate-900 truncate mt-0.5" title={item.name}>
                    {item.name}
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5 line-clamp-2" title={item.summary}>
                    {item.summary}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Top Card: HOMER Grid 12x24 Matrix + Live Step Curve Preview */}
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 className="text-sm font-bold text-[#0F2E4D] flex items-center gap-2">
              <CalendarClock className="w-4 h-4 text-[#1565A8]" />
              分时电价刷涂矩阵 (12月 × 24h TOU Schedule)
            </h2>
            <p className="text-[11px] text-slate-500 mt-0.5">
              选择尖峰/平段/低谷画笔后，按住鼠标左键拖拽涂抹矩阵（右侧实时预览 24 小时阶梯电价曲线）
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="flex bg-[#F1F5F9] rounded-lg p-0.5 border border-slate-200">
              <button
                onClick={() => setDayType("weekday")}
                className={`px-3 py-1 rounded-md font-medium transition ${dayType === "weekday" ? "bg-[#1565A8] text-white shadow-sm" : "text-slate-600"}`}
              >
                工作日
              </button>
              <button
                onClick={() => setDayType("weekend")}
                className={`px-3 py-1 rounded-md font-medium transition ${dayType === "weekend" ? "bg-[#1565A8] text-white shadow-sm" : "text-slate-600"}`}
              >
                周末/节假日
              </button>
            </div>
            <div className="flex bg-[#F1F5F9] rounded-lg p-0.5 border border-slate-200 gap-1">
              <button
                onClick={() => setBrush("peak")}
                className={`px-2.5 py-1 rounded-md font-semibold transition ${
                  brush === "peak" ? "bg-rose-600 text-white shadow-sm" : "bg-rose-50 text-rose-700 border border-rose-200"
                }`}
              >
                尖峰 Peak
              </button>
              <button
                onClick={() => setBrush("std")}
                className={`px-2.5 py-1 rounded-md font-semibold transition ${
                  brush === "std" ? "bg-amber-500 text-white shadow-sm" : "bg-amber-50 text-amber-800 border border-amber-200"
                }`}
              >
                平段 Std
              </button>
              <button
                onClick={() => setBrush("offpeak")}
                className={`px-2.5 py-1 rounded-md font-semibold transition ${
                  brush === "offpeak" ? "bg-emerald-600 text-white shadow-sm" : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                }`}
              >
                低谷 Off-Peak
              </button>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-12 gap-4 items-start">
          {/* 12x24 Matrix */}
          <div className="col-span-12 xl:col-span-8 overflow-x-auto select-none">
            <table className="w-full border-collapse text-[11px] font-mono tabular-nums">
              <thead>
                <tr className="border-b border-slate-200">
                  <th className="text-left text-slate-600 py-1 pr-2 w-24">月份 / 季节</th>
                  {Array.from({ length: 24 }, (_, h) => (
                    <th key={h} className="text-center text-slate-500 py-1 min-w-[24px] font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 12 }, (_, idx) => {
                  const m = idx + 1;
                  const sName = monthSeasonMap(m);
                  return (
                    <tr key={m}>
                      <td
                        onClick={() => setPreviewSeason(sName)}
                        className="text-slate-700 font-semibold pr-2 py-0.5 whitespace-nowrap cursor-pointer hover:text-[#1565A8]"
                      >
                        {m}月 <span className="text-[10px] font-normal text-slate-400">({sName.slice(0, 6)})</span>
                      </td>
                      {Array.from({ length: 24 }, (_, h) => {
                        const tier = getHourTier(m, h);
                        const rate = getHourRate(m, h);
                        const cellCls =
                          tier === "peak"
                            ? "bg-rose-100 hover:bg-rose-200 text-rose-900 font-semibold"
                            : tier === "std"
                            ? "bg-amber-100 hover:bg-amber-200 text-amber-900"
                            : "bg-emerald-100 hover:bg-emerald-200 text-emerald-900";
                        return (
                          <td
                            key={h}
                            onMouseDown={() => {
                              setPainting(true);
                              paintCell(m, h);
                            }}
                            onMouseEnter={() => {
                              if (painting) paintCell(m, h);
                            }}
                            title={`${m}月 ${h}:00 · ${tier} (${rate})`}
                            className={`border border-white text-center py-1 cursor-crosshair transition-colors ${cellCls}`}
                          >
                            {rate.toFixed(2).replace(/^0/, "")}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Live 24h Step Curve & Season Price Inputs */}
          <div className="col-span-12 xl:col-span-4 space-y-3">
            <div className="rounded-xl border border-slate-200 bg-[#FAFBFD] p-2.5">
              <div className="flex items-center justify-between px-1 mb-1 text-xs">
                <span className="font-bold text-[#0F2E4D]">24h 阶梯电价曲线预览</span>
                <select
                  value={activeSeasonName}
                  onChange={(e) => setPreviewSeason(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] text-slate-700"
                >
                  {config.tariff.seasons.map((s) => (
                    <option key={s.name} value={s.name}>{s.name}</option>
                  ))}
                </select>
              </div>
              <EChartBox option={stepCurveOption} height={190} />
            </div>

            {config.tariff.seasons.map((s) => {
              const hr = config.tariff.tou_energy_rates[s.name]?.[dayType];
              if (!hr) return null;
              return (
                <div key={s.name} className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 text-xs">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="font-semibold text-slate-800">{s.name} ({dayType === "weekday" ? "工作日" : "周末"})</span>
                    <span className="text-[10px] text-slate-500 font-mono">月: {s.months.join(",")}</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {(["peak", "std", "offpeak"] as const).map((k) => (
                      <div key={k}>
                        <label className="block text-[10px] text-slate-500 uppercase mb-0.5">{k}</label>
                        <input
                          type="number"
                          step={0.01}
                          value={hr[k]}
                          onChange={(e) => {
                            const v = Number(e.target.value);
                            patch((d) => { d.tariff.tou_energy_rates[s.name][dayType][k] = v; });
                          }}
                          className="w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900 tabular-nums"
                        />
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Bottom Row: Demand & Ratchet + Outage Reliability & CSV Upload */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3 text-xs">
          <h3 className="text-sm font-bold text-[#0F2E4D]">需量电费、跨月棘轮与防逆流条款</h3>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-slate-600 font-medium mb-1">需量计量单位</label>
              <select
                value={config.tariff.billing_demand_unit}
                onChange={(e) =>
                  patch((d) => {
                    const u = e.target.value as "kW" | "kVA";
                    d.tariff.billing_demand_unit = u;
                    d.scenario_flags.enable_kva_demand = u === "kVA";
                  })
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              >
                <option value="kVA">kVA (视在功率)</option>
                <option value="kW">kW (有功功率)</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">棘轮比例 (0~1)</label>
              <input
                type="number"
                step={0.05}
                value={config.tariff.ratchet_ratio}
                onChange={(e) => patch((d) => { d.tariff.ratchet_ratio = Number(e.target.value); })}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-slate-900"
              />
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">合同最低需量</label>
              <input
                type="number"
                value={config.tariff.contract_min_demand_kva}
                onChange={(e) => patch((d) => { d.tariff.contract_min_demand_kva = Number(e.target.value); })}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-slate-900"
              />
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between font-semibold text-slate-700">
              <span>多层需量计费窗口</span>
              <button
                onClick={() =>
                  patch((d) => {
                    d.tariff.demand_charges.push({
                      window_id: `w${d.tariff.demand_charges.length}_tou`,
                      rate_per_unit_month: 5.0,
                      active_hours: [18, 19, 20],
                    });
                  })
                }
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#1565A8] text-white hover:bg-[#10528A]"
              >
                <Plus className="w-3 h-3" /> 新增窗口
              </button>
            </div>
            {config.tariff.demand_charges.map((dw, idx) => (
              <div key={idx} className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={dw.window_id}
                    onChange={(e) => patch((d) => { d.tariff.demand_charges[idx].window_id = e.target.value; })}
                    className="w-32 rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
                  />
                  <input
                    type="number"
                    step={0.5}
                    value={dw.rate_per_unit_month}
                    onChange={(e) => patch((d) => { d.tariff.demand_charges[idx].rate_per_unit_month = Number(e.target.value); })}
                    className="w-24 rounded border border-slate-300 bg-white px-2 py-1 font-mono text-amber-700 font-semibold"
                  />
                  <span className="text-slate-500">
                    {config.project_meta.currency}/{config.tariff.billing_demand_unit}·月
                  </span>
                  {idx > 0 && (
                    <button
                      onClick={() => patch((d) => { d.tariff.demand_charges.splice(idx, 1); })}
                      className="ml-auto text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
                {dw.active_hours !== "all" && (
                  <div className="flex flex-wrap gap-1">
                    {Array.from({ length: 24 }, (_, h) => {
                      const active = Array.isArray(dw.active_hours) && dw.active_hours.includes(h);
                      return (
                        <button
                          key={h}
                          onClick={() =>
                            patch((d) => {
                              const arr = d.tariff.demand_charges[idx].active_hours;
                              if (!Array.isArray(arr)) return;
                              const set = new Set(arr);
                              if (set.has(h)) set.delete(h);
                              else set.add(h);
                              d.tariff.demand_charges[idx].active_hours = Array.from(set).sort((a, b) => a - b);
                            })
                          }
                          className={`w-6 h-5 rounded text-[10px] font-mono ${
                            active ? "bg-rose-600 text-white" : "bg-white border border-slate-200 text-slate-500"
                          }`}
                        >
                          {h}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* 净计量结转 (Net Metering) 与阶梯累进电价 (Tiered Blocks) */}
          <div className="mt-4 pt-3 border-t border-slate-200 space-y-2.5 text-xs">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-[#0F2E4D]">净计量结转 (Net Metering) 与阶梯累进电价 (Tiered Blocks)</div>
              <button
                type="button"
                onClick={() =>
                  patch((d) => {
                    d.tariff.tiered_energy_blocks = [
                      { up_to_kwh: 15000, multiplier: 1.0 },
                      { up_to_kwh: 40000, multiplier: 1.2 },
                      { up_to_kwh: 1000000000, multiplier: 1.45 },
                    ];
                  })
                }
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-sky-50 text-[#1565A8] border border-sky-200 hover:bg-sky-100 text-[11px]"
              >
                <Plus className="w-3 h-3" /> 载入3档阶梯示例
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              <div>
                <label className="text-[11px] text-slate-500">净计量结转模式 (NEM)</label>
                <select
                  value={config.tariff.net_metering_mode || "none"}
                  onChange={(e) =>
                    patch((d) => {
                      d.tariff.net_metering_mode = e.target.value as "none" | "monthly_rollover" | "annual_rollover";
                    })
                  }
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                >
                  <option value="none">关闭 (即时上网结算)</option>
                  <option value="monthly_rollover">月度额度结转 (Monthly Rollover)</option>
                  <option value="annual_rollover">年度额度结转 (Annual True-Up)</option>
                </select>
              </div>
              <div>
                <label className="text-[11px] text-slate-500">NEM 抵扣系数 (0~1)</label>
                <input
                  type="number"
                  step={0.05}
                  min={0}
                  max={1}
                  disabled={(config.tariff.net_metering_mode || "none") === "none"}
                  value={config.tariff.nem_credit_ratio ?? 1.0}
                  onChange={(e) =>
                    patch((d) => {
                      d.tariff.nem_credit_ratio = Number(e.target.value);
                    })
                  }
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900 disabled:bg-slate-100 disabled:text-slate-400"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-500">年末余量清算价 ({config.project_meta.currency}/kWh)</label>
                <input
                  type="number"
                  step={0.005}
                  min={0}
                  disabled={(config.tariff.net_metering_mode || "none") !== "annual_rollover"}
                  value={config.tariff.nem_annual_trueup_rate_per_kwh ?? 0.03}
                  onChange={(e) =>
                    patch((d) => {
                      d.tariff.nem_annual_trueup_rate_per_kwh = Number(e.target.value);
                    })
                  }
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900 disabled:bg-slate-100 disabled:text-slate-400"
                />
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] text-slate-600 font-medium">
                  月度用电阶梯倍率 ({(config.tariff.tiered_energy_blocks || []).length} 档; 留空表示单一阶梯 1.0×)
                </span>
                <button
                  type="button"
                  onClick={() =>
                    patch((d) => {
                      const prev = d.tariff.tiered_energy_blocks ? [...d.tariff.tiered_energy_blocks] : [];
                      const lastUp = prev.length > 0 ? prev[prev.length - 1].up_to_kwh : 0;
                      prev.push({
                        up_to_kwh: lastUp >= 100000000 ? lastUp * 2 : lastUp + 25000,
                        multiplier: Number((1.0 + prev.length * 0.2).toFixed(2)),
                      });
                      d.tariff.tiered_energy_blocks = prev;
                    })
                  }
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-slate-300 text-slate-700 hover:bg-slate-100 text-[11px]"
                >
                  <Plus className="w-3 h-3" /> 新增阶梯
                </button>
              </div>
              {(config.tariff.tiered_energy_blocks || []).map((blk, bIdx) => (
                <div key={bIdx} className="grid grid-cols-12 gap-2 items-center">
                  <div className="col-span-2 text-[11px] font-mono text-slate-500">第 {bIdx + 1} 档</div>
                  <div className="col-span-5">
                    <div className="flex items-center gap-1">
                      <span className="text-[10px] text-slate-500 whitespace-nowrap">月上限(kWh)</span>
                      <input
                        type="number"
                        step={1000}
                        min={1}
                        value={blk.up_to_kwh}
                        onChange={(e) =>
                          patch((d) => {
                            if (!d.tariff.tiered_energy_blocks) return;
                            d.tariff.tiered_energy_blocks[bIdx].up_to_kwh = Number(e.target.value);
                          })
                        }
                        className="w-full rounded border border-slate-300 bg-white px-2 py-0.5 font-mono text-slate-900"
                      />
                    </div>
                  </div>
                  <div className="col-span-4">
                    <div className="flex items-center gap-1">
                      <span className="text-[10px] text-slate-500 whitespace-nowrap">倍率(×)</span>
                      <input
                        type="number"
                        step={0.05}
                        min={1.0}
                        value={blk.multiplier}
                        onChange={(e) =>
                          patch((d) => {
                            if (!d.tariff.tiered_energy_blocks) return;
                            d.tariff.tiered_energy_blocks[bIdx].multiplier = Number(e.target.value);
                          })
                        }
                        className="w-full rounded border border-slate-300 bg-white px-2 py-0.5 font-mono text-slate-900"
                      />
                    </div>
                  </div>
                  <div className="col-span-1 text-right">
                    <button
                      type="button"
                      onClick={() =>
                        patch((d) => {
                          if (!d.tariff.tiered_energy_blocks) return;
                          d.tariff.tiered_energy_blocks.splice(bIdx, 1);
                          if (d.tariff.tiered_energy_blocks.length === 0) d.tariff.tiered_energy_blocks = null;
                        })
                      }
                      className="text-slate-400 hover:text-rose-600"
                      title="删除该阶梯"
                    >
                      <Trash2 className="w-3.5 h-3.5 inline" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Outage Reliability & CSV Upload */}
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm space-y-3 text-xs">
          <h3 className="text-sm font-bold text-[#0F2E4D] flex items-center gap-2">
            <CloudLightning className="w-4 h-4 text-amber-500" />
            停电可靠性建模与自定义 CSV 曲线上传
          </h3>
          <div className="grid grid-cols-3 gap-2.5">
            <div>
              <label className="block text-slate-600 font-medium mb-1">停电特征模式</label>
              <select
                value={config.grid_reliability.outage_mode}
                onChange={(e) => patch((d) => { d.grid_reliability.outage_mode = e.target.value as any; })}
                className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-slate-900"
              >
                <option value="none">永不停电</option>
                <option value="scheduled">计划/台风停电</option>
                <option value="stochastic">随机故障停电</option>
                <option value="stochastic_plus_scheduled">随机 + 计划叠加</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">SAIFI (次/年)</label>
              <input
                type="number"
                value={config.grid_reliability.saifi_events_per_year}
                onChange={(e) => patch((d) => { d.grid_reliability.saifi_events_per_year = Number(e.target.value); })}
                className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900"
              />
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">SAIDI 均值 (h)</label>
              <input
                type="number"
                step={0.5}
                value={config.grid_reliability.saidi_mean_hours_per_event}
                onChange={(e) => patch((d) => { d.grid_reliability.saidi_mean_hours_per_event = Number(e.target.value); })}
                className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-slate-900"
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 max-h-36 overflow-y-auto space-y-1.5">
            <div className="flex items-center justify-between font-semibold text-slate-700">
              <span>计划/台风停电列表 ({config.grid_reliability.scheduled_outages.length} 个)</span>
              <button
                onClick={() =>
                  patch((d) => {
                    d.grid_reliability.scheduled_outages.push({
                      start_hour: 4680,
                      duration_hours: 24,
                      warned: true,
                      label: "Custom_Outage",
                    });
                  })
                }
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500 text-white hover:bg-amber-600"
              >
                <Plus className="w-3 h-3" /> 添加
              </button>
            </div>
            {config.grid_reliability.scheduled_outages.map((ev, i) => (
              <div key={i} className="flex items-center gap-2 text-[11px] bg-white border border-slate-200 px-2 py-1 rounded">
                <span className="font-medium text-slate-800 truncate w-32">{ev.label}</span>
                <span className="font-mono text-slate-500">H{ev.start_hour} ({ev.duration_hours}h)</span>
                <span className={`px-1.5 rounded text-[10px] font-medium ${ev.warned ? "bg-sky-100 text-sky-700" : "bg-rose-100 text-rose-700"}`}>
                  {ev.warned ? "有预警" : "突发"}
                </span>
                <button
                  onClick={() => patch((d) => { d.grid_reliability.scheduled_outages.splice(i, 1); })}
                  className="ml-auto text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-3 gap-2 pt-1">
            {(
              [
                ["load_t1", "上传 T1 负荷 CSV"],
                ["load_t2", "上传 T2 负荷 CSV"],
                ["pv", "上传光伏标幺 CSV"],
              ] as const
            ).map(([k, lbl]) => (
              <label
                key={k}
                className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-[#FAFBFD] p-2 cursor-pointer hover:border-[#1565A8] hover:bg-sky-50/40 transition text-center"
              >
                <Upload className="w-3.5 h-3.5 text-[#1565A8] mb-1" />
                <span className="text-[11px] font-medium text-slate-700">{lbl}</span>
                {uploadStats[k] && <span className="text-[10px] text-[#0D9468] mt-0.5 truncate max-w-full">{uploadStats[k]}</span>}
                <input type="file" accept=".csv" className="hidden" onChange={(e) => handleUpload(k, e.target.files?.[0])} />
              </label>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
