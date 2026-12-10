import React, { useEffect, useMemo, useState } from "react";
import { BookOpen, CalendarClock, CloudLightning, Database, Plus, Search, Trash2, Upload } from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "../components/EChartBox";
import type { LibraryTariffItem, ProjectConfig, TariffConfig } from "../types/mg";

interface TariffOutageBuilderProps {
  config: ProjectConfig;
  onChange: (next: ProjectConfig) => void;
}

type BrushTier = "peak" | "std" | "offpeak";

const CUSTOM_TARIFF_KEY = "mg_optsim_custom_tariffs_v1";

export const TariffOutageBuilder: React.FC<TariffOutageBuilderProps> = ({ config, onChange }) => {
  const [brush, setBrush] = useState<BrushTier>("peak");
  const [dayType, setDayType] = useState<"weekday" | "weekend">("weekday");
  const [previewSeason, setPreviewSeason] = useState<string>(config.tariff.seasons[0]?.name || "");
  const [painting, setPainting] = useState(false);
  const [uploadStats, setUploadStats] = useState<Record<string, string>>({});
  const [tariffLib, setTariffLib] = useState<LibraryTariffItem[]>([]);
  const [customTariffs, setCustomTariffs] = useState<LibraryTariffItem[]>(() => {
    try {
      const raw = localStorage.getItem(CUSTOM_TARIFF_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });
  const [activeTariffId, setActiveTariffId] = useState<string>("");
  const [appliedBanner, setAppliedBanner] = useState<string>("");
  const [filterCountry, setFilterCountry] = useState<string>("ALL");
  const [filterClass, setFilterClass] = useState<"ALL" | "industrial" | "commercial">("ALL");
  const [filterVoltage, setFilterVoltage] = useState<"ALL" | "HV" | "MV" | "LV">("ALL");
  const [filterQuery, setFilterQuery] = useState<string>("");
  const [importMode, setImportMode] = useState<"USD" | "LOCAL">("USD");

  const [showCustomForm, setShowCustomForm] = useState(false);
  const [cCountry, setCCountry] = useState("新加坡 Singapore");
  const [cRegion, setCRegion] = useState("全国 SP Group");
  const [cClass, setCClass] = useState<"industrial" | "commercial">("industrial");
  const [cVoltage, setCVoltage] = useState<"HV" | "MV" | "LV">("MV");
  const [cVoltageDesc, setCVoltageDesc] = useState("22 kV");
  const [cName, setCName] = useState("SP Group 中压工商业自定义电价");
  const [cCurrency, setCCurrency] = useState("SGD");
  const [cTwoSeason, setCTwoSeason] = useState(false);
  const [cSummerMonths, setCSummerMonths] = useState("6,7,8,9");
  const [cWkPeak, setCWkPeak] = useState(0.26);
  const [cWkStd, setCWkStd] = useState(0.21);
  const [cWkOff, setCWkOff] = useState(0.16);
  const [cWePeak, setCWePeak] = useState(0.21);
  const [cWeStd, setCWeStd] = useState(0.18);
  const [cWeOff, setCWeOff] = useState(0.15);
  const [cDemandUnit, setCDemandUnit] = useState<"kW" | "kVA">("kW");
  const [cDemandRate, setCDemandRate] = useState(11.0);
  const [cExportLimit, setCExportLimit] = useState(0);
  const [cExportRate, setCExportRate] = useState(0);
  const [cEf, setCEf] = useState(0.41);

  useEffect(() => {
    api
      .getLibrary()
      .then((res) => setTariffLib(res.tariffs || []))
      .catch(() => {});
  }, []);

  const allTariffTemplates = useMemo(() => {
    const seen = new Set<string>();
    const merged: LibraryTariffItem[] = [];
    for (const item of [...tariffLib, ...customTariffs]) {
      if (!seen.has(item.id)) {
        seen.add(item.id);
        merged.push(item);
      }
    }
    return merged;
  }, [tariffLib, customTariffs]);

  const countryTabs = useMemo(() => {
    const counts = new Map<string, { code: string; label: string; count: number }>();
    let customCount = 0;
    for (const it of allTariffTemplates) {
      const isCust = it.is_builtin === false || it.id.startsWith("custom_");
      if (isCust) {
        customCount += 1;
        continue;
      }
      const code = it.country_code || it.country;
      const prev = counts.get(code);
      if (prev) prev.count += 1;
      else counts.set(code, { code, label: it.country.split(" ")[0], count: 1 });
    }
    const list = Array.from(counts.values());
    return { list, customCount, total: allTariffTemplates.length };
  }, [allTariffTemplates]);

  const filteredTariffs = useMemo(() => {
    const q = filterQuery.trim().toLowerCase();
    return allTariffTemplates.filter((it) => {
      const isCust = it.is_builtin === false || it.id.startsWith("custom_");
      if (filterCountry === "CUSTOM") {
        if (!isCust) return false;
      } else if (filterCountry !== "ALL") {
        const code = it.country_code || it.country;
        if (code !== filterCountry) return false;
      }
      if (filterClass !== "ALL" && (it.customer_class || "industrial") !== filterClass) return false;
      if (filterVoltage !== "ALL" && (it.voltage_level || "MV") !== filterVoltage) return false;
      if (q) {
        const hay = [
          it.country,
          it.country_code || "",
          it.region || "",
          it.utility || "",
          it.tariff_code || "",
          it.name,
          it.voltage_desc || "",
          it.local_rate_summary || "",
          it.summary,
          it.source_note || "",
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [allTariffTemplates, filterCountry, filterClass, filterVoltage, filterQuery]);

  const scaleTariffRates = (raw: TariffConfig, factor: number): TariffConfig => {
    const cloned: TariffConfig = JSON.parse(JSON.stringify(raw));
    if (Math.abs(factor - 1.0) < 1e-6) return cloned;
    for (const sKey of Object.keys(cloned.tou_energy_rates)) {
      const dayObj = cloned.tou_energy_rates[sKey];
      for (const dt of ["weekday", "weekend"] as const) {
        const hr = dayObj[dt];
        hr.peak = Number((hr.peak * factor).toFixed(4));
        hr.std = Number((hr.std * factor).toFixed(4));
        hr.offpeak = Number((hr.offpeak * factor).toFixed(4));
      }
    }
    cloned.demand_charges = cloned.demand_charges.map((dw) => ({
      ...dw,
      rate_per_unit_month: Number((dw.rate_per_unit_month * factor).toFixed(2)),
    }));
    cloned.export_feedin_rate_per_kwh = Number((cloned.export_feedin_rate_per_kwh * factor).toFixed(4));
    if (cloned.nem_annual_trueup_rate_per_kwh != null) {
      cloned.nem_annual_trueup_rate_per_kwh = Number((cloned.nem_annual_trueup_rate_per_kwh * factor).toFixed(4));
    }
    return cloned;
  };

  const applyTariffPreset = (item: LibraryTariffItem) => {
    setActiveTariffId(item.id);
    const useLocal =
      importMode === "LOCAL" &&
      Boolean(item.local_currency) &&
      item.local_currency !== "USD" &&
      Boolean(item.fx_local_per_usd) &&
      (item.fx_local_per_usd || 1) > 0;
    const fxFactor = useLocal ? item.fx_local_per_usd || 1 : 1;
    const appliedCurrency = useLocal ? item.local_currency || item.currency : item.currency;

    patch((d) => {
      const prevImp = d.tariff.grid_import_limit_kw;
      d.tariff = scaleTariffRates(item.tariff, fxFactor);
      // Preserve current substation import limit if higher than template default 5000 (e.g., Island 30MW or AIDC 35MW)
      if (prevImp > 5000) d.tariff.grid_import_limit_kw = prevImp;
      d.project_meta.currency = appliedCurrency;
      d.scenario_flags.enable_kva_demand = item.enable_kva_demand;
    });
    const firstSeason = item.tariff.seasons?.[0]?.name;
    if (firstSeason) setPreviewSeason(firstSeason);
    setAppliedBanner(
      `已套用【${item.country.split(" ")[0]} · ${item.utility || ""} ${item.tariff_code || item.name}】` +
        ` (${useLocal ? `原币种 ${appliedCurrency} 直导` : `USD 折算`}) — ${item.local_rate_summary || item.summary}`
    );
  };

  const buildCustomTariffItem = (): LibraryTariffItem => {
    const parsedSummer = cSummerMonths
      .split(/[,，\s]+/)
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n >= 1 && n <= 12);
    const summerMonths = parsedSummer.length > 0 ? Array.from(new Set(parsedSummer)) : [6, 7, 8, 9];
    const regularMonths = Array.from({ length: 12 }, (_, i) => i + 1).filter((m) => !summerMonths.includes(m));
    const useTwo = cTwoSeason && regularMonths.length > 0;

    const seasons = useTwo
      ? [
          { name: "Summer_Custom", months: summerMonths },
          { name: "Standard_Custom", months: regularMonths },
        ]
      : [{ name: "AllYear_Custom", months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] }];

    const makeSeasonRates = (mult: number) => ({
      weekday: {
        peak_hours: [9, 10, 11, 17, 18, 19, 20],
        std_hours: [7, 8, 12, 13, 14, 15, 16, 21],
        peak: Number((cWkPeak * mult).toFixed(4)),
        std: Number((cWkStd * mult).toFixed(4)),
        offpeak: Number((cWkOff * mult).toFixed(4)),
      },
      weekend: {
        peak_hours: [17, 18, 19],
        std_hours: [8, 9, 10, 11, 12, 13, 14, 15, 16, 20],
        peak: Number((cWePeak * mult).toFixed(4)),
        std: Number((cWeStd * mult).toFixed(4)),
        offpeak: Number((cWeOff * mult).toFixed(4)),
      },
    });

    const touRates: Record<string, any> = useTwo
      ? {
          Summer_Custom: makeSeasonRates(1.0),
          Standard_Custom: makeSeasonRates(0.9),
        }
      : { AllYear_Custom: makeSeasonRates(1.0) };

    const cur = (cCurrency || "USD").trim().toUpperCase();
    return {
      id: `custom_${Date.now()}`,
      country_code: "CUSTOM",
      country: cCountry.trim() || "自定义国家",
      region: cRegion.trim() || "自定义电网",
      utility: "Custom",
      tariff_code: `${cVoltage} Custom`,
      name: cName.trim() || "自定义工商业分时电价",
      customer_class: cClass,
      voltage_level: cVoltage,
      voltage_desc: cVoltageDesc.trim() || cVoltage,
      currency: cur,
      local_currency: cur,
      fx_local_per_usd: 1.0,
      local_rate_summary: `峰 ${cWkPeak} / 平 ${cWkStd} / 谷 ${cWkOff} ${cur}/kWh · 需量 ${cDemandRate}/${cDemandUnit}·月`,
      source_note: "用户手动新建自定义国家/电网模板",
      is_builtin: false,
      enable_kva_demand: cDemandUnit === "kVA",
      location_hint: { lat: config.project_meta.location.lat, lon: config.project_meta.location.lon, timezone: config.project_meta.location.timezone },
      summary: `峰 ${cWkPeak} / 平 ${cWkStd} / 谷 ${cWkOff} ${cur} · 需量 ${cDemandRate}/${cDemandUnit}·月`,
      tariff: {
        billing_demand_unit: cDemandUnit,
        grid_import_limit_kw: config.tariff.grid_import_limit_kw || 5000,
        grid_export_limit_kw: Math.max(0, cExportLimit),
        contract_min_demand_kva: config.tariff.contract_min_demand_kva || 0,
        ratchet_ratio: config.tariff.ratchet_ratio || 0,
        ratchet_lookback_months: config.tariff.ratchet_lookback_months || 0,
        seasons,
        tou_energy_rates: touRates,
        demand_charges:
          cDemandRate > 0 ? [{ window_id: "custom_demand", rate_per_unit_month: cDemandRate, active_hours: "all" }] : [],
        export_feedin_rate_per_kwh: Math.max(0, cExportRate),
        grid_escalation_pct: config.tariff.grid_escalation_pct,
        grid_emission_factor_kg_per_kwh: Math.max(0, cEf),
        tiered_energy_blocks: config.tariff.tiered_energy_blocks ?? null,
        net_metering_mode: config.tariff.net_metering_mode ?? "none",
        nem_credit_ratio: config.tariff.nem_credit_ratio ?? 1.0,
        nem_annual_trueup_rate_per_kwh: config.tariff.nem_annual_trueup_rate_per_kwh ?? 0.04,
      },
    };
  };

  const handleSaveCustomTariff = (saveToLib: boolean) => {
    const item = buildCustomTariffItem();
    if (saveToLib) {
      const next = [...customTariffs, item];
      setCustomTariffs(next);
      try {
        localStorage.setItem(CUSTOM_TARIFF_KEY, JSON.stringify(next));
      } catch {
        // ignore storage quota error
      }
      api
        .saveCustomTariff(item)
        .then((saved) => setTariffLib((prev) => [...prev.filter((x) => x.id !== saved.id), saved]))
        .catch(() => {});
    }
    applyTariffPreset(item);
    setShowCustomForm(false);
  };

  const handleDeleteCustomTariff = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const next = customTariffs.filter((x) => x.id !== id);
    setCustomTariffs(next);
    setTariffLib((prev) => prev.filter((x) => x.id !== id));
    try {
      localStorage.setItem(CUSTOM_TARIFF_KEY, JSON.stringify(next));
    } catch {
      // ignore
    }
    api.deleteCustomTariff(id).catch(() => {});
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
      {/* Global Multi-Country SQLite Utility Tariff Database */}
      {allTariffTemplates.length > 0 && (
        <div className="rounded-xl border border-[#DCE4EE] bg-white p-3.5 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div>
              <span className="font-bold text-[#0F2E4D] flex items-center gap-1.5">
                <Database className="w-4 h-4 text-[#1565A8]" />
                东南亚 / 日本分地区 · 分电压等级工商业电价数据库 (已收录 {countryTabs.total} 套官方费率)
              </span>
              <span className="text-[11px] text-slate-500">
                按国家、地区/电网公司、工业/商业分类、高压/中压/低压精准筛选；支持官方原币种与 USD 折算一键导入
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center rounded-lg border border-slate-200 bg-[#F1F5F9] p-0.5 text-[11px]">
                <span className="px-2 text-slate-500 font-medium">导入币种:</span>
                <button
                  type="button"
                  data-testid="import-mode-usd"
                  onClick={() => setImportMode("USD")}
                  className={`px-2 py-0.5 rounded-md font-semibold transition ${
                    importMode === "USD" ? "bg-[#1565A8] text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  USD 折算
                </button>
                <button
                  type="button"
                  data-testid="import-mode-local"
                  onClick={() => setImportMode("LOCAL")}
                  className={`px-2 py-0.5 rounded-md font-semibold transition ${
                    importMode === "LOCAL" ? "bg-[#1565A8] text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  原币种直导
                </button>
              </div>
              <button
                type="button"
                data-testid="toggle-custom-tariff-btn"
                onClick={() => setShowCustomForm((v) => !v)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] text-white text-[11px] font-semibold shadow-sm transition"
              >
                <Plus className="w-3.5 h-3.5" />
                {showCustomForm ? "收起自定义表单" : "手动设置其他国家电价"}
              </button>
            </div>
          </div>

          {showCustomForm && (
            <div
              data-testid="custom-tariff-composer"
              className="rounded-lg border border-sky-200 bg-[#F8FAFC] p-3 space-y-2.5 text-xs"
            >
              <div className="font-bold text-[#0F2E4D] flex items-center gap-1.5">
                <BookOpen className="w-3.5 h-3.5 text-[#1565A8]" />
                手动新建任意国家 / 地区 / 电压等级电价模板
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
                <div>
                  <label className="text-[10.5px] text-slate-500">国家 / 地区名</label>
                  <input
                    type="text"
                    value={cCountry}
                    onChange={(e) => setCCountry(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">供电区域/电网</label>
                  <input
                    type="text"
                    value={cRegion}
                    onChange={(e) => setCRegion(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  />
                </div>
                <div className="col-span-2">
                  <label className="text-[10.5px] text-slate-500">电价方案名称</label>
                  <input
                    type="text"
                    value={cName}
                    onChange={(e) => setCName(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">客户类型</label>
                  <select
                    value={cClass}
                    onChange={(e) => setCClass(e.target.value as "industrial" | "commercial")}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  >
                    <option value="industrial">工业 Industrial</option>
                    <option value="commercial">商业 Commercial</option>
                  </select>
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">电压等级</label>
                  <select
                    value={cVoltage}
                    onChange={(e) => setCVoltage(e.target.value as "HV" | "MV" | "LV")}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  >
                    <option value="HV">高压 HV</option>
                    <option value="MV">中压 MV</option>
                    <option value="LV">低压 LV</option>
                  </select>
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">具体电压描述</label>
                  <input
                    type="text"
                    value={cVoltageDesc}
                    onChange={(e) => setCVoltageDesc(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">货币代码</label>
                  <input
                    type="text"
                    list="mg-currency-list"
                    value={cCurrency}
                    onChange={(e) => setCCurrency(e.target.value)}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
                  />
                  <datalist id="mg-currency-list">
                    {["USD", "PHP", "THB", "MYR", "IDR", "VND", "JPY", "MMK", "KHR", "SGD", "CNY", "EUR", "AUD", "INR"].map(
                      (c) => (
                        <option key={c} value={c} />
                      )
                    )}
                  </datalist>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 lg:grid-cols-10 gap-2">
                <div>
                  <label className="text-[10.5px] text-slate-500">季节模式</label>
                  <select
                    value={cTwoSeason ? "two" : "one"}
                    onChange={(e) => setCTwoSeason(e.target.value === "two")}
                    className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                  >
                    <option value="one">全年单季</option>
                    <option value="two">双季(夏+常)</option>
                  </select>
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">{cTwoSeason ? "夏季月份" : "需量单位"}</label>
                  {cTwoSeason ? (
                    <input
                      type="text"
                      value={cSummerMonths}
                      onChange={(e) => setCSummerMonths(e.target.value)}
                      placeholder="6,7,8,9"
                      className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900"
                    />
                  ) : (
                    <select
                      value={cDemandUnit}
                      onChange={(e) => setCDemandUnit(e.target.value as "kW" | "kVA")}
                      className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-slate-900"
                    >
                      <option value="kW">kW</option>
                      <option value="kVA">kVA</option>
                    </select>
                  )}
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">工作日峰 ({cCurrency})</label>
                  <input type="number" step={0.005} value={cWkPeak} onChange={(e) => setCWkPeak(Number(e.target.value))} className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900" />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">工作日平段</label>
                  <input type="number" step={0.005} value={cWkStd} onChange={(e) => setCWkStd(Number(e.target.value))} className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900" />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">工作日低谷</label>
                  <input type="number" step={0.005} value={cWkOff} onChange={(e) => setCWkOff(Number(e.target.value))} className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900" />
                </div>
                <div className="col-span-2">
                  <label className="text-[10.5px] text-slate-500">周末 峰 / 平 / 谷</label>
                  <div className="mt-0.5 flex gap-1">
                    <input type="number" step={0.01} title="周末峰" value={cWePeak} onChange={(e) => setCWePeak(Number(e.target.value))} className="w-1/3 rounded border border-slate-300 bg-white px-1 py-1 font-mono text-slate-900" />
                    <input type="number" step={0.01} title="周末平" value={cWeStd} onChange={(e) => setCWeStd(Number(e.target.value))} className="w-1/3 rounded border border-slate-300 bg-white px-1 py-1 font-mono text-slate-900" />
                    <input type="number" step={0.01} title="周末谷" value={cWeOff} onChange={(e) => setCWeOff(Number(e.target.value))} className="w-1/3 rounded border border-slate-300 bg-white px-1 py-1 font-mono text-slate-900" />
                  </div>
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">需量 (/{cDemandUnit}·月)</label>
                  <input type="number" step={0.5} value={cDemandRate} onChange={(e) => setCDemandRate(Number(e.target.value))} className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900" />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">上网限值 (kW)</label>
                  <input type="number" step={100} value={cExportLimit} onChange={(e) => setCExportLimit(Number(e.target.value))} className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-slate-900" />
                </div>
                <div>
                  <label className="text-[10.5px] text-slate-500">上网电价 / 碳排</label>
                  <div className="mt-0.5 flex gap-1">
                    <input type="number" step={0.005} title="上网结算价" value={cExportRate} onChange={(e) => setCExportRate(Number(e.target.value))} className="w-1/2 rounded border border-slate-300 bg-white px-1 py-1 font-mono text-slate-900" />
                    <input type="number" step={0.02} title="电网碳排 kg/kWh" value={cEf} onChange={(e) => setCEf(Number(e.target.value))} className="w-1/2 rounded border border-slate-300 bg-white px-1 py-1 font-mono text-slate-900" />
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap justify-end gap-2 pt-1">
                <button
                  type="button"
                  data-testid="apply-custom-tariff-btn"
                  onClick={() => handleSaveCustomTariff(false)}
                  className="px-3 py-1 rounded-md border border-[#1565A8] text-[#1565A8] bg-white hover:bg-sky-50 font-semibold"
                >
                  仅应用到当前项目
                </button>
                <button
                  type="button"
                  data-testid="save-custom-tariff-btn"
                  onClick={() => handleSaveCustomTariff(true)}
                  className="px-3.5 py-1 rounded-md bg-[#1565A8] hover:bg-[#10528A] text-white font-semibold shadow-sm"
                >
                  保存并写入模板数据库
                </button>
              </div>
            </div>
          )}

          {/* Country Pill Tabs */}
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <button
              type="button"
              data-testid="filter-country-ALL"
              onClick={() => setFilterCountry("ALL")}
              className={`px-2.5 py-1 rounded-full border font-semibold transition ${
                filterCountry === "ALL"
                  ? "bg-[#1565A8] border-[#1565A8] text-white shadow-sm"
                  : "bg-[#F8FAFC] border-slate-200 text-slate-700 hover:bg-sky-50"
              }`}
            >
              全部 ({countryTabs.total})
            </button>
            {countryTabs.list.map((ct) => (
              <button
                key={ct.code}
                type="button"
                data-testid={`filter-country-${ct.code}`}
                onClick={() => setFilterCountry(ct.code)}
                className={`px-2.5 py-1 rounded-full border font-medium transition ${
                  filterCountry === ct.code
                    ? "bg-[#1565A8] border-[#1565A8] text-white shadow-sm"
                    : "bg-[#F8FAFC] border-slate-200 text-slate-700 hover:bg-sky-50"
                }`}
              >
                {ct.label} ({ct.count})
              </button>
            ))}
            {countryTabs.customCount > 0 && (
              <button
                type="button"
                data-testid="filter-country-CUSTOM"
                onClick={() => setFilterCountry("CUSTOM")}
                className={`px-2.5 py-1 rounded-full border font-medium transition ${
                  filterCountry === "CUSTOM"
                    ? "bg-[#0D9468] border-[#0D9468] text-white shadow-sm"
                    : "bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100"
                }`}
              >
                自定义 ({countryTabs.customCount})
              </button>
            )}
          </div>

          {/* Multi-Dimensional Filter Row */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] bg-[#F8FAFC] rounded-lg border border-slate-200 px-2.5 py-1.5">
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-1">
                <span className="text-slate-500 font-medium">客户类型:</span>
                {(
                  [
                    ["ALL", "全部"],
                    ["industrial", "工业 Industrial"],
                    ["commercial", "商业 Commercial"],
                  ] as const
                ).map(([val, lbl]) => (
                  <button
                    key={val}
                    type="button"
                    data-testid={`filter-class-${val}`}
                    onClick={() => setFilterClass(val)}
                    className={`px-2 py-0.5 rounded border font-medium transition ${
                      filterClass === val
                        ? "bg-[#0F2E4D] border-[#0F2E4D] text-white"
                        : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-1">
                <span className="text-slate-500 font-medium">电压等级:</span>
                {(
                  [
                    ["ALL", "全部"],
                    ["HV", "高压 HV"],
                    ["MV", "中压 MV"],
                    ["LV", "低压 LV"],
                  ] as const
                ).map(([val, lbl]) => (
                  <button
                    key={val}
                    type="button"
                    data-testid={`filter-voltage-${val}`}
                    onClick={() => setFilterVoltage(val)}
                    className={`px-2 py-0.5 rounded border font-medium transition ${
                      filterVoltage === val
                        ? "bg-[#0D9468] border-[#0D9468] text-white"
                        : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  data-testid="tariff-search-input"
                  value={filterQuery}
                  onChange={(e) => setFilterQuery(e.target.value)}
                  placeholder="搜索电网 / 地区 / 电压 / 代号..."
                  className="pl-7 pr-2 py-1 rounded border border-slate-300 bg-white text-[11px] w-48 sm:w-56 text-slate-800"
                />
              </div>
              <span className="text-[11px] font-mono text-slate-500">
                匹配 <b className="text-[#0F2E4D]">{filteredTariffs.length}</b> 项
              </span>
            </div>
          </div>

          {appliedBanner && (
            <div
              data-testid="applied-tariff-banner"
              className="rounded-lg border border-emerald-200 bg-emerald-50/80 px-3 py-1.5 text-[11px] text-emerald-900 font-medium"
            >
              {appliedBanner}
            </div>
          )}

          {/* Filtered Tariff Database Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5 max-h-[380px] overflow-y-auto pr-1">
            {filteredTariffs.map((item) => {
              const active = activeTariffId === item.id;
              const isCustom = item.is_builtin === false || item.id.startsWith("custom_");
              const cClass = item.customer_class || "industrial";
              const vLvl = item.voltage_level || "MV";
              const vBadgeCls =
                vLvl === "HV"
                  ? "bg-purple-50 text-purple-800 border-purple-200"
                  : vLvl === "MV"
                  ? "bg-teal-50 text-teal-800 border-teal-200"
                  : "bg-slate-100 text-slate-700 border-slate-300";
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`tariff-preset-${item.id}`}
                  onClick={() => applyTariffPreset(item)}
                  className={`relative text-left rounded-lg border p-2.5 transition flex flex-col justify-between gap-1 ${
                    active
                      ? "bg-[#EFF6FF] border-[#1565A8] ring-2 ring-[#1565A8]/25"
                      : isCustom
                      ? "bg-emerald-50/40 border-emerald-200 hover:border-emerald-400"
                      : "bg-[#FAFBFD] border-slate-200 hover:border-sky-300 hover:bg-sky-50/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 flex-wrap">
                    <span className="text-[10.5px] font-bold text-[#1565A8]">
                      {item.country.split(" ")[0]}
                      {item.region ? ` · ${item.region}` : ""}
                      {item.utility ? ` · ${item.utility}` : ""}
                    </span>
                    <div className="flex items-center gap-1">
                      <span
                        className={`text-[9.5px] px-1.5 py-0.5 rounded border font-semibold ${
                          cClass === "industrial"
                            ? "bg-sky-50 text-sky-800 border-sky-200"
                            : "bg-amber-50 text-amber-800 border-amber-200"
                        }`}
                      >
                        {cClass === "industrial" ? "工业" : "商业"}
                      </span>
                      <span className={`text-[9.5px] px-1.5 py-0.5 rounded border font-semibold font-mono ${vBadgeCls}`}>
                        {vLvl}
                      </span>
                      {isCustom && (
                        <span
                          onClick={(e) => handleDeleteCustomTariff(item.id, e)}
                          title="删除自定义模板"
                          className="text-slate-400 hover:text-rose-600 p-0.5"
                        >
                          <Trash2 className="w-3 h-3" />
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="text-[11.5px] font-semibold text-slate-900 leading-snug">
                    {item.name}
                    {item.voltage_desc ? (
                      <span className="ml-1.5 text-[10px] font-mono font-normal text-slate-500">
                        [{item.voltage_desc}]
                      </span>
                    ) : null}
                  </div>

                  {item.local_rate_summary && (
                    <div className="text-[10.5px] font-semibold text-[#0F2E4D] bg-white/90 border border-slate-200/80 rounded px-1.5 py-0.5 font-mono">
                      {item.local_rate_summary}
                    </div>
                  )}

                  <div className="text-[10px] text-slate-600">{item.summary}</div>

                  {item.source_note && (
                    <div className="text-[9.5px] text-slate-400 line-clamp-1" title={item.source_note}>
                      来源: {item.source_note}
                    </div>
                  )}
                </button>
              );
            })}
            {filteredTariffs.length === 0 && (
              <div className="col-span-full text-center py-6 text-xs text-slate-500">
                当前筛选条件下暂无匹配电价模板，请放宽条件或点击右上角「手动设置其他国家电价」
              </div>
            )}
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
            <div className="flex items-center gap-1 bg-[#F1F5F9] rounded-lg px-2 py-1 border border-slate-200">
              <span className="text-[11px] text-slate-500">币种</span>
              <input
                type="text"
                value={config.project_meta.currency}
                onChange={(e) =>
                  patch((d) => {
                    d.project_meta.currency = e.target.value.toUpperCase() || "USD";
                  })
                }
                className="w-12 bg-white rounded border border-slate-300 px-1 py-0.5 font-mono text-[11px] text-center text-slate-900"
              />
            </div>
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
