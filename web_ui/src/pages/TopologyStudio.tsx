import React, { useEffect, useRef, useState } from "react";
import {
  BatteryCharging,
  BookOpen,
  Check,
  ChevronDown,
  Cpu,
  DollarSign,
  Droplets,
  Factory,
  Flame,
  Fuel,
  Globe,
  Plus,
  Search,
  Settings,
  ShieldAlert,
  Sun,
  Trash2,
  Wind,
  X,
  Zap,
} from "lucide-react";
import { api } from "../api/client";
import {
  BessAgingCurve,
  DieselWillansCurve,
  LoadCharacteristicCurve,
  PvCharacteristicCurve,
  WindPowerCurve,
} from "../components/ComponentCurves";
import { HomerSchematic, type SchematicNodeKey } from "../components/HomerSchematic";
import type { LibraryCatalogResponse, ProjectConfig } from "../types/mg";

interface TopologyStudioProps {
  config: ProjectConfig;
  onChange: (next: ProjectConfig) => void;
  onOpenSite?: () => void;
}

const DEFAULT_WIND = {
  allow_sizing: false,
  unit_rated_kw: 2000.0,
  min_units: 0,
  max_units: 0,
  fixed_units: null,
  hub_height_m: 90.0,
  cut_in_ms: 3.0,
  rated_ms: 11.5,
  cut_out_ms: 25.0,
  mean_wind_ms: 6.8,
  capex_per_kw: 1150.0,
  om_pct_capex: 0.025,
  is_grid_forming_wind: false,
  wind_profile_path: null,
};

const DEFAULT_EV = {
  enabled: false,
  num_chargers: 10,
  charger_power_kw: 120.0,
  daily_sessions_per_charger: 4.5,
  avg_session_kwh: 45.0,
  peak_arrival_hour: 18,
  smart_v1g_enabled: false,
  service_fee_per_kwh: 0.1,
};

const DEFAULT_DR = {
  enabled: false,
  events_per_year: 12,
  event_duration_h: 3.0,
  max_curtail_kw: 500.0,
  incentive_per_kwh: 0.85,
  capacity_payment_per_kw_yr: 35.0,
};

const DEFAULT_THERMAL = {
  enabled: false,
  thermal_load_peak_kwth: 800.0,
  chp_allow_sizing: true,
  chp_p_min_kw: 0.0,
  chp_p_max_kw: 1500.0,
  chp_capex_per_kw: 1150.0,
  chp_om_per_kwh: 0.015,
  chp_om_fix_per_kw_yr: 18.0,
  chp_elec_eff: 0.36,
  chp_heat_recovery_ratio: 1.25,
  chp_fuel_price_per_kwh_th: 0.045,
  chp_emission_kg_per_kwh_th: 0.2,
  boiler_efficiency: 0.88,
  boiler_fuel_price_per_kwh_th: 0.045,
  tes_allow_sizing: true,
  tes_e_max_kwhth: 6000.0,
  tes_capex_per_kwhth: 35.0,
  tes_eta: 0.92,
  tes_loss_per_h: 0.002,
};

const DEFAULT_HYDROGEN = {
  enabled: false,
  h2_demand_kg_per_day: 0.0,
  h2_sale_price_per_kg: 5.5,
  electrolyzer_allow_sizing: true,
  electrolyzer_p_max_kw: 2000.0,
  electrolyzer_capex_per_kw: 850.0,
  electrolyzer_kwh_per_kg: 52.0,
  h2_tank_max_kg: 1000.0,
  h2_tank_capex_per_kg: 480.0,
  fuel_cell_allow_sizing: true,
  fuel_cell_p_max_kw: 1000.0,
  fuel_cell_capex_per_kw: 1200.0,
  fuel_cell_kwh_per_kg: 18.0,
  fuel_cell_heat_recovery_ratio: 0.55,
  om_pct_capex: 0.025,
};

export const TopologyStudio: React.FC<TopologyStudioProps> = ({ config, onChange, onOpenSite }) => {
  const [selected, setSelected] = useState<SchematicNodeKey>("bess");
  const [lib, setLib] = useState<LibraryCatalogResponse | null>(null);
  const [bessDropOpen, setBessDropOpen] = useState(false);
  const [bessSearch, setBessSearch] = useState("");
  const [bessVendorFilter, setBessVendorFilter] = useState("ALL");
  const bessDropRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    api.getLibrary().then(setLib).catch(() => {});
  }, []);

  useEffect(() => {
    if (!bessDropOpen) return;
    const onDocDown = (e: MouseEvent) => {
      if (bessDropRef.current && !bessDropRef.current.contains(e.target as Node)) {
        setBessDropOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [bessDropOpen]);

  const flags = config.scenario_flags;
  const pv = config.assets_candidate.pv;
  const wind = config.assets_candidate.wind ?? DEFAULT_WIND;
  const bess = config.assets_candidate.bess;
  const dg = config.assets_candidate.diesel_pool;
  const thermal = config.assets_candidate.thermal ?? DEFAULT_THERMAL;
  const hydrogen = config.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN;
  const stab = config.assets_candidate.stability;
  const loads = config.loads;
  const ev = loads.ev_charging ?? DEFAULT_EV;
  const dr = loads.demand_response ?? DEFAULT_DR;
  const fin = config.finance;
  const soc = bess.soc_layers;
  const windActive = Boolean(wind.allow_sizing || wind.max_units > 0 || (wind.fixed_units ?? 0) > 0);

  const patch = (fn: (draft: ProjectConfig) => void) => {
    const next: ProjectConfig = JSON.parse(JSON.stringify(config));
    fn(next);
    onChange(next);
  };

  const treeItems: { id: SchematicNodeKey; label: string; sub: string; icon: any; badge?: string }[] = [
    {
      id: "grid",
      label: "市电与受电关口",
      sub: `≤${(config.tariff.grid_import_limit_kw / 1000).toFixed(1)} MW`,
      icon: Zap,
    },
    {
      id: "pv",
      label: "光伏阵列 (PV)",
      sub: `0~${(pv.p_dc_max_kwp / 1000).toFixed(1)} MWp`,
      icon: Sun,
    },
    {
      id: "wind",
      label: "风电机组 (Wind)",
      sub: windActive ? `0~${((wind.max_units * wind.unit_rated_kw) / 1000).toFixed(1)} MW` : "未启用",
      icon: Wind,
      badge: windActive ? "Active" : undefined,
    },
    {
      id: "bess",
      label: "储能与构网 PCS",
      sub: (bess.discrete_modules?.length ?? 0) > 1
        ? `${bess.discrete_modules!.length}种箱型混选`
        : (bess.discrete_module_kwh ?? 0) > 0
        ? `${((bess.discrete_module_kwh ?? 0) / 1000).toFixed(2)}MWh×N`
        : `≤${(bess.e_max_kwh / 1000).toFixed(1)} MWh`,
      icon: BatteryCharging,
      badge: flags.enable_4tier_soc ? "4-Tier" : undefined,
    },
    {
      id: "diesel",
      label: "柴发 / 燃机池",
      sub: `${dg.units_kw.length} 台机组`,
      icon: Fuel,
    },
    {
      id: "thermal",
      label: "热电联产 CHP & 储热",
      sub: thermal.enabled ? `热荷 ${thermal.thermal_load_peak_kwth} kWth` : "未启用",
      icon: Flame,
      badge: thermal.enabled ? "CHP" : undefined,
    },
    {
      id: "hydrogen",
      label: "绿氢制储发 (H2 Hub)",
      sub: hydrogen.enabled ? `电解 ≤${(hydrogen.electrolyzer_p_max_kw / 1000).toFixed(1)} MW` : "未启用",
      icon: Droplets,
      badge: hydrogen.enabled ? "H2" : undefined,
    },
    {
      id: "loads",
      label: "四级与 AIDC 负荷",
      sub: `${(loads.synthetic_peak_kw / 1000).toFixed(1)} MW 峰值`,
      icon: flags.enable_aidc_physics ? Cpu : Factory,
    },
    {
      id: "stability",
      label: "稳控与开关策略",
      sub: `STS ≤${config.grid_reliability.seamless_switch_target_ms}ms`,
      icon: ShieldAlert,
    },
    {
      id: "finance",
      label: "投融资与税务",
      sub: `${config.project_meta.project_years}Y · WACC ${(fin.wacc_real * 100).toFixed(1)}%`,
      icon: DollarSign,
    },
  ];

  return (
    <div className="grid grid-cols-12 gap-4 items-start">
      {/* Left Pane: HOMER Component Workflow Tree */}
      <div className="col-span-12 md:col-span-3 xl:col-span-2 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden">
        <div className="px-3.5 py-2.5 border-b border-[#DCE4EE] bg-[#F8FAFC] flex items-center gap-2 text-xs font-bold text-[#0F2E4D]">
          <Settings className="w-3.5 h-3.5 text-[#1565A8]" />
          <span>项目组件树 (Setup)</span>
        </div>
        <div className="p-2 space-y-1">
          {treeItems.map((it) => {
            const Icon = it.icon;
            const active = selected === it.id;
            return (
              <button
                key={it.id}
                onClick={() => setSelected(it.id)}
                className={`w-full text-left px-2.5 py-2 rounded-lg flex items-center gap-2.5 transition ${
                  active
                    ? "bg-[#EFF6FF] border border-[#BFDBFE] text-[#1565A8]"
                    : "border border-transparent text-slate-700 hover:bg-slate-50"
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${active ? "text-[#1565A8]" : "text-slate-400"}`} />
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-semibold truncate flex items-center justify-between gap-1">
                    <span>{it.label}</span>
                    {it.badge && (
                      <span className="text-[10px] px-1.5 py-0.2 rounded bg-emerald-100 text-emerald-700 font-medium">
                        {it.badge}
                      </span>
                    )}
                  </div>
                  <div className="text-[10.5px] text-slate-500 font-mono truncate">{it.sub}</div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Center Pane: Clean Engineering Form Property Editor */}
      <div className="col-span-12 md:col-span-9 xl:col-span-6 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-[#DCE4EE] bg-[#F8FAFC] flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-[#0F2E4D]">
              {treeItems.find((x) => x.id === selected)?.label}
            </h2>
            <p className="text-[11px] text-slate-500">所有修改实时同步右侧单线电气拓扑图与寻优边界</p>
          </div>
          <span className="text-[11px] font-mono px-2.5 py-1 rounded bg-slate-100 text-slate-600 border border-slate-200">
            {config.project_meta.scenario_template}
          </span>
        </div>

        <div className="p-4 space-y-4 text-xs">
          {selected === "grid" && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="市电受电变压器上限" unit="kW" val={config.tariff.grid_import_limit_kw} onChange={(v) => patch((d) => { d.tariff.grid_import_limit_kw = v; })} />
                <UnitField label="最大允许反送上网 (0=零逆流)" unit="kW" val={config.tariff.grid_export_limit_kw} onChange={(v) => patch((d) => { d.tariff.grid_export_limit_kw = v; })} />
                <UnitField label="上网结算电价" unit={`${config.project_meta.currency}/kWh`} step={0.005} val={config.tariff.export_feedin_rate_per_kwh} onChange={(v) => patch((d) => { d.tariff.export_feedin_rate_per_kwh = v; })} />
                <UnitField label="电网排放因子" unit="kg/kWh" step={0.01} val={config.tariff.grid_emission_factor_kg_per_kwh} onChange={(v) => patch((d) => { d.tariff.grid_emission_factor_kg_per_kwh = v; })} />
                <UnitField label="电价年上涨率" unit="p.u." step={0.005} val={config.tariff.grid_escalation_pct} onChange={(v) => patch((d) => { d.tariff.grid_escalation_pct = v; })} />
                <UnitField label="并转离 STS 切换要求" unit="ms" step={1} val={config.grid_reliability.seamless_switch_target_ms} onChange={(v) => patch((d) => { d.grid_reliability.seamless_switch_target_ms = v; })} />
              </div>
            </div>
          )}

          {selected === "pv" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg bg-[#FFFBEB] border border-amber-200">
                <div className="flex flex-wrap gap-4">
                  <label className="flex items-center gap-2 font-medium text-amber-900 cursor-pointer">
                    <input type="checkbox" checked={pv.allow_sizing} onChange={(e) => patch((d) => { d.assets_candidate.pv.allow_sizing = e.target.checked; })} className="accent-amber-600" />
                    允许 Layer 1 自动寻优光伏容量
                  </label>
                  <label className="flex items-center gap-2 font-medium text-amber-900 cursor-pointer">
                    <input type="checkbox" checked={pv.is_grid_forming_pv} onChange={(e) => patch((d) => { d.assets_candidate.pv.is_grid_forming_pv = e.target.checked; })} className="accent-amber-600" />
                    光伏逆变器自带构网能力 (GFM PV)
                  </label>
                </div>
                {onOpenSite && (
                  <button
                    type="button"
                    onClick={onOpenSite}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white border border-amber-300 hover:bg-amber-100 text-[11px] font-semibold text-amber-900 transition"
                  >
                    <Globe className="w-3 h-3" />
                    站点 ({config.project_meta.location.lat.toFixed(1)}°, {config.project_meta.location.lon.toFixed(1)}°) / 拉取真实气象 →
                  </button>
                )}
              </div>
              {lib?.pv && (
                <div className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#0F2E4D]">
                    <BookOpen className="w-3.5 h-3.5 text-[#1565A8]" />
                    <span>标准光伏组件库一键套用 (PV Library)</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {lib.pv.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() =>
                          patch((d) => {
                            Object.assign(d.assets_candidate.pv, item.specs);
                          })
                        }
                        className="px-2.5 py-1 rounded border border-amber-200 bg-white hover:bg-amber-50 text-[11px] text-slate-800 font-medium transition"
                        title={item.tag}
                      >
                        {item.name}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="直流最小装机" unit="kWp" val={pv.p_dc_min_kwp} onChange={(v) => patch((d) => { d.assets_candidate.pv.p_dc_min_kwp = v; })} />
                <UnitField label="直流装机寻优上限" unit="kWp" val={pv.p_dc_max_kwp} onChange={(v) => patch((d) => { d.assets_candidate.pv.p_dc_max_kwp = v; })} />
                <UnitField label="容配比下限 (DC/AC)" unit="ratio" step={0.05} val={pv.dc_ac_ratio_bounds[0]} onChange={(v) => patch((d) => { d.assets_candidate.pv.dc_ac_ratio_bounds[0] = v; })} />
                <UnitField label="容配比上限 (DC/AC)" unit="ratio" step={0.05} val={pv.dc_ac_ratio_bounds[1]} onChange={(v) => patch((d) => { d.assets_candidate.pv.dc_ac_ratio_bounds[1] = v; })} />
                <UnitField label="组件直流侧造价" unit={`${config.project_meta.currency}/kWp`} val={pv.capex_dc_per_kwp} onChange={(v) => patch((d) => { d.assets_candidate.pv.capex_dc_per_kwp = v; })} />
                <UnitField label="逆变器交流侧造价" unit={`${config.project_meta.currency}/kWac`} val={pv.capex_ac_per_kwac} onChange={(v) => patch((d) => { d.assets_candidate.pv.capex_ac_per_kwac = v; })} />
                <UnitField label="年等效满发小时数" unit="h/yr" val={pv.annual_eq_hours_target} onChange={(v) => patch((d) => { d.assets_candidate.pv.annual_eq_hours_target = v; })} />
                <UnitField label="光伏年运维费率" unit="p.u." step={0.001} val={pv.om_pct_capex} onChange={(v) => patch((d) => { d.assets_candidate.pv.om_pct_capex = v; })} />
              </div>
              <PvCharacteristicCurve pv={pv} lat={config.project_meta.location.lat} />
            </div>
          )}

          {selected === "wind" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg bg-teal-50 border border-teal-200">
                <div className="flex flex-wrap gap-4">
                  <label className="flex items-center gap-2 font-medium text-teal-950 cursor-pointer">
                    <input
                      type="checkbox"
                      data-testid="toggle-wind-enable"
                      checked={windActive}
                      onChange={(e) =>
                        patch((d) => {
                          const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND };
                          w.allow_sizing = e.target.checked;
                          w.max_units = e.target.checked ? Math.max(w.max_units, 3) : 0;
                          if (!e.target.checked) w.fixed_units = null;
                          d.assets_candidate.wind = w;
                        })
                      }
                      className="accent-teal-600"
                    />
                    启用风电接入与 Layer 1 整数台数寻优 (Wind)
                  </label>
                  <label className="flex items-center gap-2 font-medium text-teal-950 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={wind.is_grid_forming_wind}
                      onChange={(e) =>
                        patch((d) => {
                          const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND };
                          w.is_grid_forming_wind = e.target.checked;
                          d.assets_candidate.wind = w;
                        })
                      }
                      className="accent-teal-600"
                    />
                    双馈/直驱构网风机 (GFM Wind)
                  </label>
                </div>
                <span className="text-[11px] font-mono text-teal-700">
                  装机上限 {(wind.max_units * wind.unit_rated_kw / 1000).toFixed(1)} MW
                </span>
              </div>

              {lib?.wind && (
                <div className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#0F2E4D]">
                    <BookOpen className="w-3.5 h-3.5 text-[#0D9468]" />
                    <span>标准风电机型库 (Wind Library)</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {lib.wind.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() =>
                          patch((d) => {
                            const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND };
                            Object.assign(w, item.specs);
                            w.allow_sizing = true;
                            w.max_units = Math.max(w.max_units, 3);
                            d.assets_candidate.wind = w;
                          })
                        }
                        className="px-2.5 py-1 rounded border border-teal-200 bg-white hover:bg-teal-50 text-[11px] text-slate-800 font-medium transition"
                        title={item.tag}
                      >
                        {item.name}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="单台额定功率" unit="kW" val={wind.unit_rated_kw} onChange={(v) => patch((d) => { const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND }; w.unit_rated_kw = v; d.assets_candidate.wind = w; })} />
                <UnitField label="寻优台数上限 (整数)" unit="台" step={1} val={wind.max_units} onChange={(v) => patch((d) => { const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND }; w.max_units = Math.max(0, Math.round(v)); w.allow_sizing = w.max_units > 0; d.assets_candidate.wind = w; })} />
                <UnitField label="年平均参考风速 (50m)" unit="m/s" step={0.2} val={wind.mean_wind_ms} onChange={(v) => patch((d) => { const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND }; w.mean_wind_ms = v; d.assets_candidate.wind = w; })} />
                <UnitField label="轮毂高度" unit="m" step={5} val={wind.hub_height_m} onChange={(v) => patch((d) => { const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND }; w.hub_height_m = v; d.assets_candidate.wind = w; })} />
                <UnitField label="切入 / 额定风速 (in/rated)" unit="m/s" step={0.5} val={wind.rated_ms} onChange={(v) => patch((d) => { const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND }; w.rated_ms = v; d.assets_candidate.wind = w; })} />
                <UnitField label="风电单位造价" unit={`${config.project_meta.currency}/kW`} val={wind.capex_per_kw} onChange={(v) => patch((d) => { const w = d.assets_candidate.wind ?? { ...DEFAULT_WIND }; w.capex_per_kw = v; d.assets_candidate.wind = w; })} />
              </div>
              <WindPowerCurve wind={wind} />
            </div>
          )}

          {selected === "bess" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg bg-[#ECFDF5] border border-emerald-200">
                <label className="flex items-center gap-2 font-medium text-emerald-900 cursor-pointer">
                  <input type="checkbox" checked={bess.allow_sizing} onChange={(e) => patch((d) => { d.assets_candidate.bess.allow_sizing = e.target.checked; })} className="accent-emerald-600" />
                  允许 Layer 1 自动寻优储能能量与 PCS 功率
                </label>
                <span className="text-[11px] font-mono text-emerald-700">
                  RTE = {((bess.eta_ch * bess.eta_dis) * 100).toFixed(1)}%
                </span>
              </div>

              {lib?.bess && (() => {
                const selectedMods = bess.discrete_modules ?? [];
                const activeIds = new Set<string>(selectedMods.map((m) => m.id));
                if (activeIds.size === 0 && (bess.discrete_module_kwh ?? 0) > 0) {
                  const matched = lib.bess.find(
                    (it) =>
                      it.specs.discrete_module_kwh === bess.discrete_module_kwh &&
                      it.specs.discrete_module_pcs_kw === bess.discrete_module_pcs_kw
                  );
                  if (matched) activeIds.add(matched.id);
                }

                const vendorTabs = [
                  "ALL",
                  "欣旺达 Sunwoda",
                  "阳光电源 Sungrow",
                  "宁德时代 CATL",
                  "比亚迪 BYD",
                  "Tesla 特斯拉",
                  "华为数字能源 Huawei",
                  "Fluence",
                ];

                const filteredBess = lib.bess.filter((it) => {
                  if (bessVendorFilter === "OTHER") {
                    if (vendorTabs.slice(1).includes(it.vendor)) return false;
                  } else if (bessVendorFilter !== "ALL" && it.vendor !== bessVendorFilter) {
                    return false;
                  }
                  const q = bessSearch.trim().toLowerCase();
                  if (q) {
                    const hay = `${it.name} ${it.vendor} ${it.tag} ${(it.certifications ?? []).join(" ")}`.toLowerCase();
                    if (!hay.includes(q)) return false;
                  }
                  return true;
                });

                const syncSelectedModules = (nextIds: Set<string>) => {
                  const chosenItems = lib.bess.filter((it) => nextIds.has(it.id));
                  patch((d) => {
                    if (chosenItems.length === 0) {
                      d.assets_candidate.bess.discrete_modules = [];
                      d.assets_candidate.bess.discrete_module_kwh = 0;
                      d.assets_candidate.bess.discrete_module_pcs_kw = 0;
                      return;
                    }
                    d.assets_candidate.bess.discrete_modules = chosenItems.map((it) => ({
                      id: it.id,
                      name: it.name,
                      module_kwh: Number(it.specs.discrete_module_kwh),
                      module_pcs_kw: Number(it.specs.discrete_module_pcs_kw),
                    }));
                    if (chosenItems.length === 1) {
                      Object.assign(d.assets_candidate.bess, chosenItems[0].specs);
                    } else {
                      d.assets_candidate.bess.discrete_module_kwh = 0;
                      d.assets_candidate.bess.discrete_module_pcs_kw = 0;
                      const avg = (k: string, defVal: number) =>
                        chosenItems.reduce((s, it) => s + Number(it.specs[k] ?? defVal), 0) / chosenItems.length;
                      d.assets_candidate.bess.capex_energy_per_kwh = Number(avg("capex_energy_per_kwh", 140).toFixed(1));
                      d.assets_candidate.bess.capex_pcs_per_kw = Number(avg("capex_pcs_per_kw", 70).toFixed(1));
                      d.assets_candidate.bess.eta_ch = Number(avg("eta_ch", 0.945).toFixed(4));
                      d.assets_candidate.bess.eta_dis = Number(avg("eta_dis", 0.945).toFixed(4));
                      d.assets_candidate.bess.wear_cost_per_kwh = Number(avg("wear_cost_per_kwh", 0.015).toFixed(4));
                      d.assets_candidate.bess.cycle_fade_alpha = Number(avg("cycle_fade_alpha", 5.8e-5).toExponential(4));
                      const cMins = chosenItems.map((it) => Number(it.specs.c_rate_bounds?.[0] ?? 0.25));
                      const cMaxs = chosenItems.map((it) => Number(it.specs.c_rate_bounds?.[1] ?? 0.55));
                      d.assets_candidate.bess.c_rate_bounds = [Math.min(...cMins), Math.max(...cMaxs)];
                    }
                  });
                };

                const toggleBessModel = (id: string) => {
                  const next = new Set(activeIds);
                  if (next.has(id)) next.delete(id);
                  else next.add(id);
                  syncSelectedModules(next);
                };

                const chosenModels = lib.bess.filter((it) => activeIds.has(it.id));

                return (
                  <div ref={bessDropRef} className="relative rounded-lg border border-slate-200 bg-[#F8FAFC] p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="flex items-center gap-1.5 font-bold text-[#0F2E4D]">
                        <BookOpen className="w-3.5 h-3.5 text-[#0D9468]" />
                        标准商用储能集装箱库 (IEC 62619 / UL 9540 · 支持多箱型联合离散寻优)
                      </span>
                      <button
                        type="button"
                        data-testid="bess-library-clear"
                        onClick={() => syncSelectedModules(new Set())}
                        className="text-[10.5px] px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600 hover:bg-slate-100"
                      >
                        切回连续寻优
                      </button>
                    </div>

                    {/* Multi-Select Dropdown Trigger */}
                    <button
                      type="button"
                      data-testid="bess-library-dropdown-trigger"
                      onClick={() => setBessDropOpen((o) => !o)}
                      className="w-full flex items-center justify-between gap-2 rounded-lg border border-emerald-300 bg-white hover:border-emerald-500 px-3 py-2 text-left text-xs shadow-sm transition"
                    >
                      <span className="truncate font-medium text-slate-800">
                        {chosenModels.length === 0
                          ? `点击选择储能集装箱/一体柜组合 (已收录 ${lib.bess.length} 款 IEC/UL 认证产品，支持多选)...`
                          : chosenModels.length === 1
                          ? `已选 1 款: ${chosenModels[0].name}`
                          : `已多选 ${chosenModels.length} 款箱型联合离散寻优 (MILP 自动配比最优台数)`}
                      </span>
                      <span className="inline-flex items-center gap-1.5 shrink-0">
                        {chosenModels.length > 0 && (
                          <span className="px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-mono text-[10px] font-bold">
                            {chosenModels.length}
                          </span>
                        )}
                        <ChevronDown className={`w-4 h-4 text-slate-500 transition-transform ${bessDropOpen ? "rotate-180" : ""}`} />
                      </span>
                    </button>

                    {/* Selected Removable Chips */}
                    {chosenModels.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-0.5" data-testid="bess-selected-chips">
                        {chosenModels.map((it) => (
                          <span
                            key={it.id}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-600 text-white text-[10.5px] font-medium shadow-sm"
                          >
                            <span>{it.name}</span>
                            <button
                              type="button"
                              onClick={() => toggleBessModel(it.id)}
                              className="hover:text-emerald-200"
                              title="移除该箱型"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </span>
                        ))}
                      </div>
                    )}

                    {/* Dropdown Popover Panel */}
                    {bessDropOpen && (
                      <div
                        data-testid="bess-library-dropdown-panel"
                        className="absolute left-0 right-0 z-30 mt-1 rounded-xl border border-emerald-200 bg-white shadow-xl p-2.5 space-y-2"
                      >
                        <div className="relative">
                          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                          <input
                            type="text"
                            data-testid="bess-library-search"
                            value={bessSearch}
                            onChange={(e) => setBessSearch(e.target.value)}
                            placeholder="搜索 Sunwoda / 6260 / 5015 / Sungrow / CATL / UL 9540 / IEC 62619..."
                            className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-emerald-500"
                          />
                        </div>

                        <div className="flex flex-wrap gap-1 text-[10.5px]">
                          {vendorTabs.map((v) => (
                            <button
                              key={v}
                              type="button"
                              onClick={() => setBessVendorFilter(v)}
                              className={`px-2 py-0.5 rounded border font-medium transition ${
                                bessVendorFilter === v
                                  ? "bg-[#0D9468] border-[#0D9468] text-white"
                                  : "bg-[#F8FAFC] border-slate-200 text-slate-600 hover:bg-slate-100"
                              }`}
                            >
                              {v === "ALL" ? `全部(${lib.bess.length})` : v.split(" ")[0]}
                            </button>
                          ))}
                          <button
                            type="button"
                            onClick={() => setBessVendorFilter("OTHER")}
                            className={`px-2 py-0.5 rounded border font-medium transition ${
                              bessVendorFilter === "OTHER"
                                ? "bg-[#0D9468] border-[#0D9468] text-white"
                                : "bg-[#F8FAFC] border-slate-200 text-slate-600 hover:bg-slate-100"
                            }`}
                          >
                            其他IEC/UL
                          </button>
                        </div>

                        <div className="max-h-64 overflow-y-auto divide-y divide-slate-100 pr-1">
                          {filteredBess.map((item) => {
                            const checked = activeIds.has(item.id);
                            return (
                              <button
                                key={item.id}
                                type="button"
                                data-testid={`lib-bess-${item.id}`}
                                onClick={() => toggleBessModel(item.id)}
                                className={`w-full text-left px-2.5 py-2 flex items-start gap-2.5 rounded-lg transition ${
                                  checked ? "bg-emerald-50/80" : "hover:bg-slate-50"
                                }`}
                              >
                                <span
                                  className={`mt-0.5 w-4 h-4 rounded border flex items-center justify-center shrink-0 ${
                                    checked
                                      ? "bg-[#0D9468] border-[#0D9468] text-white"
                                      : "bg-white border-slate-300"
                                  }`}
                                >
                                  {checked && <Check className="w-3 h-3" />}
                                </span>
                                <div className="min-w-0 flex-1 space-y-0.5">
                                  <div className="flex flex-wrap items-center justify-between gap-1">
                                    <span className="text-xs font-semibold text-slate-900">{item.name}</span>
                                    <span className="text-[10.5px] font-mono text-emerald-700 font-semibold">
                                      ${item.specs.capex_energy_per_kwh}/kWh · ${item.specs.capex_pcs_per_kw}/kW
                                    </span>
                                  </div>
                                  <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-500">
                                    <span className="font-medium text-slate-700">{item.vendor}</span>
                                    <span>·</span>
                                    <span>{item.tag}</span>
                                    {(item.certifications ?? []).map((cert) => (
                                      <span
                                        key={cert}
                                        className="px-1.5 py-0 rounded bg-sky-50 text-[#1565A8] border border-sky-200 font-mono text-[9.5px]"
                                      >
                                        {cert}
                                      </span>
                                    ))}
                                  </div>
                                </div>
                              </button>
                            );
                          })}
                          {filteredBess.length === 0 && (
                            <div className="py-5 text-center text-xs text-slate-400">未找到匹配的储能型号</div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })()}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="电池仓容量上限" unit="kWh" val={bess.e_max_kwh} onChange={(v) => patch((d) => { d.assets_candidate.bess.e_max_kwh = v; })} />
                <UnitField label="PCS 变流器功率上限" unit="kW" val={bess.p_max_kw} onChange={(v) => patch((d) => { d.assets_candidate.bess.p_max_kw = v; })} />
                <UnitField label="电芯电池舱单价" unit={`${config.project_meta.currency}/kWh`} val={bess.capex_energy_per_kwh} onChange={(v) => patch((d) => { d.assets_candidate.bess.capex_energy_per_kwh = v; })} />
                <UnitField label="双向 PCS 单价" unit={`${config.project_meta.currency}/kW`} val={bess.capex_pcs_per_kw} onChange={(v) => patch((d) => { d.assets_candidate.bess.capex_pcs_per_kw = v; })} />
                <UnitField label="离散集装箱单舱容量 (0=连续)" unit="kWh/舱" val={bess.discrete_module_kwh ?? 0} onChange={(v) => patch((d) => { d.assets_candidate.bess.discrete_module_kwh = v; })} />
                <UnitField label="离散单舱配套 PCS (0=按C倍率)" unit="kW/舱" val={bess.discrete_module_pcs_kw ?? 0} onChange={(v) => patch((d) => { d.assets_candidate.bess.discrete_module_pcs_kw = v; })} />
              </div>

              {/* Visual 4-Tier SOC Spectrum Panel */}
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3.5 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#0F2E4D]">四层动态 SOC 分区调度带</span>
                  <span className="text-[11px] text-slate-500">0% ~ 100% 物理边界实时预览</span>
                </div>
                <div className="h-4 w-full rounded-full overflow-hidden flex border border-slate-300 bg-slate-100">
                  <div style={{ width: `${soc.min * 100}%` }} className="bg-rose-500" title="0~Min 黑启动硬件底线" />
                  <div style={{ width: `${Math.max(0, soc.backup - soc.min) * 100}%` }} className="bg-amber-400" title="Min~Backup 瞬态备电与冷启动衔接层" />
                  <div style={{ width: `${Math.max(0, soc.work_max - soc.backup) * 100}%` }} className="bg-emerald-500" title="Backup~WorkMax 日常削峰/消纳工作层" />
                  <div style={{ width: `${Math.max(0, 1 - soc.work_max) * 100}%` }} className="bg-sky-500" title="WorkMax~100% 再生制动顶部吸收缓冲窗" />
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <UnitField label="Min 底线" unit="p.u." step={0.01} val={soc.min} onChange={(v) => patch((d) => { d.assets_candidate.bess.soc_layers.min = v; })} />
                  <UnitField label="Backup 备电锁" unit="p.u." step={0.01} val={soc.backup} onChange={(v) => patch((d) => { d.assets_candidate.bess.soc_layers.backup = v; })} />
                  <UnitField label="Alert 预警满充" unit="p.u." step={0.01} val={soc.alert} onChange={(v) => patch((d) => { d.assets_candidate.bess.soc_layers.alert = v; })} />
                  <UnitField label="WorkMax 顶窗" unit="p.u." step={0.01} val={soc.work_max} onChange={(v) => patch((d) => { d.assets_candidate.bess.soc_layers.work_max = v; })} />
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                <UnitField label="PCS 短时过载倍数" unit="×" step={0.1} val={bess.pcs_overload_ratio} onChange={(v) => patch((d) => { d.assets_candidate.bess.pcs_overload_ratio = v; })} />
                <UnitField label="退运换芯 SOH 阈值" unit="p.u." step={0.01} val={bess.eol_soh_threshold} onChange={(v) => patch((d) => { d.assets_candidate.bess.eol_soh_threshold = v; })} />
                <UnitField label="吞吐磨损成本" unit={`${config.project_meta.currency}/kWh`} step={0.002} val={bess.wear_cost_per_kwh} onChange={(v) => patch((d) => { d.assets_candidate.bess.wear_cost_per_kwh = v; })} />
              </div>
              <BessAgingCurve
                bess={bess}
                onPatchBess={(mutator) => patch((d) => mutator(d.assets_candidate.bess))}
              />
            </div>
          )}

          {selected === "diesel" && (
            <div className="space-y-4">
              {lib?.diesel && (
                <div className="rounded-lg border border-slate-200 bg-[#F8FAFC] p-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#0F2E4D]">
                    <BookOpen className="w-3.5 h-3.5 text-orange-600" />
                    <span>标准柴发 / 燃气内燃机库 (Genset Library)</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {lib.diesel.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() =>
                          patch((d) => {
                            const sp = item.specs;
                            d.assets_candidate.diesel_pool.units_kw = [...sp.default_pool];
                            d.assets_candidate.diesel_pool.capex_per_kw = sp.capex_per_kw;
                            d.assets_candidate.diesel_pool.min_load_ratio = sp.min_load_ratio;
                            d.assets_candidate.diesel_pool.fuel_intercept_l_per_h_kw = sp.fuel_intercept_l_per_h_kw;
                            d.assets_candidate.diesel_pool.fuel_slope_l_per_kwh = sp.fuel_slope_l_per_kwh;
                            d.assets_candidate.diesel_pool.om_var_per_h_kw = sp.om_var_per_h_kw;
                          })
                        }
                        className="px-2.5 py-1 rounded border border-orange-200 bg-white hover:bg-orange-50 text-[11px] text-slate-800 font-medium transition"
                        title={item.tag}
                      >
                        {item.name}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="rounded-xl border border-orange-200 bg-[#FFF7ED] p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-orange-900">候选柴发 / 燃气内燃机机组池</span>
                  <button
                    onClick={() => patch((d) => { d.assets_candidate.diesel_pool.units_kw.push(1500); })}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-orange-600 text-white hover:bg-orange-700 font-medium"
                  >
                    <Plus className="w-3 h-3" /> 添加一台
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {dg.units_kw.map((u, i) => (
                    <div key={i} className="flex items-center gap-1.5 bg-white border border-orange-300 rounded-lg px-2.5 py-1 shadow-sm">
                      <span className="text-[11px] text-slate-400">#{i + 1}</span>
                      <input
                        type="number"
                        value={u}
                        onChange={(e) => {
                          const val = Number(e.target.value) || 0;
                          patch((d) => { d.assets_candidate.diesel_pool.units_kw[i] = val; });
                        }}
                        className="w-20 font-mono text-slate-900 focus:outline-none tabular-nums"
                      />
                      <span className="text-slate-400">kW</span>
                      <button
                        onClick={() => patch((d) => { d.assets_candidate.diesel_pool.units_kw.splice(i, 1); })}
                        className="text-slate-400 hover:text-rose-600 ml-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="最小技术负载率 (防积碳湿堆)" unit="p.u." step={0.05} val={dg.min_load_ratio} onChange={(v) => patch((d) => { d.assets_candidate.diesel_pool.min_load_ratio = v; })} />
                <UnitField label="燃油含税单价" unit={`${config.project_meta.currency}/L`} step={0.05} val={dg.fuel_price_per_l} onChange={(v) => patch((d) => { d.assets_candidate.diesel_pool.fuel_price_per_l = v; })} />
                <UnitField label="空载油耗截距 F0" unit="L/h·kW" step={0.002} val={dg.fuel_intercept_l_per_h_kw} onChange={(v) => patch((d) => { d.assets_candidate.diesel_pool.fuel_intercept_l_per_h_kw = v; })} />
                <UnitField label="边际油耗斜率 F1" unit="L/kWh" step={0.005} val={dg.fuel_slope_l_per_kwh} onChange={(v) => patch((d) => { d.assets_candidate.diesel_pool.fuel_slope_l_per_kwh = v; })} />
                <div>
                  <label className="block text-slate-600 font-medium mb-1">EMS 柴发调度策略</label>
                  <select
                    value={config.ems_settings.dg_dispatch_mode}
                    onChange={(e) => patch((d) => { d.ems_settings.dg_dispatch_mode = e.target.value as any; })}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                  >
                    <option value="eco_cruise">Eco-Cruise (经济负载区智能编组)</option>
                    <option value="lf">LF (Load Following 负荷跟踪)</option>
                    <option value="cc">CC (Cycle Charging 循环充电)</option>
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <UnitField label="开机滞回 SOC" unit="p.u." step={0.02} val={config.ems_settings.dg_soc_on} onChange={(v) => patch((d) => { d.ems_settings.dg_soc_on = v; })} />
                  <UnitField label="停机滞回 SOC" unit="p.u." step={0.02} val={config.ems_settings.dg_soc_off} onChange={(v) => patch((d) => { d.ems_settings.dg_soc_off = v; })} />
                </div>
              </div>
              <DieselWillansCurve dg={dg} currency={config.project_meta.currency} />
            </div>
          )}

          {selected === "loads" && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="合成综合峰值负荷" unit="kW" val={loads.synthetic_peak_kw} onChange={(v) => patch((d) => { d.loads.synthetic_peak_kw = v; })} />
                <UnitField label="默认负荷功率因数 (cos φ)" unit="-" step={0.01} val={loads.default_power_factor} onChange={(v) => patch((d) => { d.loads.default_power_factor = v; })} />
              </div>

              {flags.enable_flex_load && (
                <div className="rounded-xl border border-purple-200 bg-purple-50/70 p-3 space-y-2.5">
                  <div className="font-bold text-purple-900">柔性可平移负荷 (海水淡化 / 蓄冷 / 批处理)</div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    <UnitField label="日必保总电量" unit="kWh/d" val={loads.flex_load.daily_energy_req_kwh} onChange={(v) => patch((d) => { d.loads.flex_load.daily_energy_req_kwh = v; })} />
                    <UnitField label="最小运行功率" unit="kW" val={loads.flex_load.p_min_kw} onChange={(v) => patch((d) => { d.loads.flex_load.p_min_kw = v; })} />
                    <UnitField label="最大运行功率" unit="kW" val={loads.flex_load.p_max_kw} onChange={(v) => patch((d) => { d.loads.flex_load.p_max_kw = v; })} />
                  </div>
                </div>
              )}

              {flags.enable_aidc_physics && (
                <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-3 space-y-2.5">
                  <div className="font-bold text-sky-900">AIDC 智算中心物理耦合参数</div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <UnitField label="IT 机柜基荷" unit="kW" val={loads.aidc_params.it_base_kw} onChange={(v) => patch((d) => { d.loads.aidc_params.it_base_kw = v; })} />
                    <UnitField label="IT 机柜脉冲峰值" unit="kW" val={loads.aidc_params.it_peak_kw} onChange={(v) => patch((d) => { d.loads.aidc_params.it_peak_kw = v; })} />
                    <UnitField label="基准 PUE0" unit="-" step={0.01} val={loads.aidc_params.pue_base} onChange={(v) => patch((d) => { d.loads.aidc_params.pue_base = v; })} />
                    <UnitField label="最小年度 CFE 绿电占比" unit="p.u." step={0.02} val={loads.aidc_params.min_cfe_ratio} onChange={(v) => patch((d) => { d.loads.aidc_params.min_cfe_ratio = v; })} />
                    <UnitField label="自然冷切换阈值 T_free" unit="°C" step={1} val={loads.aidc_params.t_free_c} onChange={(v) => patch((d) => { d.loads.aidc_params.t_free_c = v; })} />
                    <UnitField label="机械制冷阈值 T_chiller" unit="°C" step={1} val={loads.aidc_params.t_chiller_c} onChange={(v) => patch((d) => { d.loads.aidc_params.t_chiller_c = v; })} />
                    <UnitField label="混合冷却一次斜率 a1" unit="/°C" step={0.001} val={loads.aidc_params.a1_free_slope} onChange={(v) => patch((d) => { d.loads.aidc_params.a1_free_slope = v; })} />
                    <UnitField label="冷水机二次曲率 a2" unit="/°C²" step={0.0001} val={loads.aidc_params.a2_chiller_quad} onChange={(v) => patch((d) => { d.loads.aidc_params.a2_chiller_quad = v; })} />
                    <UnitField label="关口最大爬坡率" unit="kW/h" val={loads.aidc_params.max_grid_ramp_kw_per_h} onChange={(v) => patch((d) => { d.loads.aidc_params.max_grid_ramp_kw_per_h = v; })} />
                    <label className="flex items-center justify-between px-3 py-2 rounded-lg bg-white border border-sky-200 cursor-pointer mt-4">
                      <span className="font-medium text-sky-900">强制 N+1 冗余</span>
                      <input type="checkbox" checked={loads.aidc_params.n_plus_1_required} onChange={(e) => patch((d) => { d.loads.aidc_params.n_plus_1_required = e.target.checked; })} className="accent-sky-600" />
                    </label>
                  </div>
                </div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {/* EV DCFC Charging Card */}
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="flex items-center gap-2 font-bold text-emerald-950 cursor-pointer">
                      <input
                        type="checkbox"
                        data-testid="toggle-ev-charging"
                        checked={ev.enabled}
                        onChange={(e) =>
                          patch((d) => {
                            const x = d.loads.ev_charging ?? { ...DEFAULT_EV };
                            x.enabled = e.target.checked;
                            d.loads.ev_charging = x;
                          })
                        }
                        className="accent-emerald-600"
                      />
                      EV 直流快充站负荷 (DCFC)
                    </label>
                    {ev.enabled && (
                      <label className="flex items-center gap-1 text-[11px] text-emerald-800 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={ev.smart_v1g_enabled}
                          onChange={(e) =>
                            patch((d) => {
                              const x = d.loads.ev_charging ?? { ...DEFAULT_EV };
                              x.smart_v1g_enabled = e.target.checked;
                              d.loads.ev_charging = x;
                            })
                          }
                          className="accent-emerald-600"
                        />
                        V1G 光储引导
                      </label>
                    )}
                  </div>
                  {ev.enabled && (
                    <div className="grid grid-cols-2 gap-2">
                      <UnitField label="快充枪数量" unit="枪" step={1} val={ev.num_chargers} onChange={(v) => patch((d) => { const x = d.loads.ev_charging ?? { ...DEFAULT_EV }; x.num_chargers = Math.max(0, Math.round(v)); d.loads.ev_charging = x; })} />
                      <UnitField label="单枪功率" unit="kW" step={20} val={ev.charger_power_kw} onChange={(v) => patch((d) => { const x = d.loads.ev_charging ?? { ...DEFAULT_EV }; x.charger_power_kw = v; d.loads.ev_charging = x; })} />
                      <UnitField label="单枪日均车次" unit="次/d" step={0.5} val={ev.daily_sessions_per_charger} onChange={(v) => patch((d) => { const x = d.loads.ev_charging ?? { ...DEFAULT_EV }; x.daily_sessions_per_charger = v; d.loads.ev_charging = x; })} />
                      <UnitField label="车均充电量" unit="kWh" step={5} val={ev.avg_session_kwh} onChange={(v) => patch((d) => { const x = d.loads.ev_charging ?? { ...DEFAULT_EV }; x.avg_session_kwh = v; d.loads.ev_charging = x; })} />
                    </div>
                  )}
                </div>

                {/* Demand Response Card */}
                <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-3 space-y-2">
                  <label className="flex items-center gap-2 font-bold text-indigo-950 cursor-pointer">
                    <input
                      type="checkbox"
                      data-testid="toggle-dr"
                      checked={dr.enabled}
                      onChange={(e) =>
                        patch((d) => {
                          const x = d.loads.demand_response ?? { ...DEFAULT_DR };
                          x.enabled = e.target.checked;
                          d.loads.demand_response = x;
                        })
                      }
                      className="accent-indigo-600"
                    />
                    电网需求响应补贴 (Demand Response)
                  </label>
                  {dr.enabled && (
                    <div className="grid grid-cols-2 gap-2">
                      <UnitField label="年响应邀约次数" unit="次/yr" step={1} val={dr.events_per_year} onChange={(v) => patch((d) => { const x = d.loads.demand_response ?? { ...DEFAULT_DR }; x.events_per_year = Math.max(0, Math.round(v)); d.loads.demand_response = x; })} />
                      <UnitField label="最大可压降负荷" unit="kW" step={50} val={dr.max_curtail_kw} onChange={(v) => patch((d) => { const x = d.loads.demand_response ?? { ...DEFAULT_DR }; x.max_curtail_kw = v; d.loads.demand_response = x; })} />
                      <UnitField label="电量响应补贴" unit={`${config.project_meta.currency}/kWh`} step={0.05} val={dr.incentive_per_kwh} onChange={(v) => patch((d) => { const x = d.loads.demand_response ?? { ...DEFAULT_DR }; x.incentive_per_kwh = v; d.loads.demand_response = x; })} />
                      <UnitField label="容量备电补贴" unit={`${config.project_meta.currency}/kW·yr`} step={5} val={dr.capacity_payment_per_kw_yr} onChange={(v) => patch((d) => { const x = d.loads.demand_response ?? { ...DEFAULT_DR }; x.capacity_payment_per_kw_yr = v; d.loads.demand_response = x; })} />
                    </div>
                  )}
                </div>
              </div>

              <LoadCharacteristicCurve loads={loads} flags={flags} currency={config.project_meta.currency} />
            </div>
          )}

          {selected === "stability" && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <UnitField label="离网跟网比 α (GFM PCS)" unit="×" step={0.1} val={stab.gfl_gfm_alpha} onChange={(v) => patch((d) => { d.assets_candidate.stability.gfl_gfm_alpha = v; })} />
                <UnitField label="离网跟网比 β (在线柴发)" unit="×" step={0.1} val={stab.gfl_dg_beta} onChange={(v) => patch((d) => { d.assets_candidate.stability.gfl_dg_beta = v; })} />
                <UnitField label="孤岛负荷旋转备用率" unit="p.u." step={0.02} val={stab.res_load_pct} onChange={(v) => patch((d) => { d.assets_candidate.stability.res_load_pct = v; })} />
                <UnitField label="孤岛光伏旋转备用率" unit="p.u." step={0.05} val={stab.res_pv_pct} onChange={(v) => patch((d) => { d.assets_candidate.stability.res_pv_pct = v; })} />
              </div>
              <div className="border-t border-slate-200 pt-3">
                <div className="font-bold text-slate-700 mb-2">核心仿真与物理边界开关</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {[
                    { key: "enable_kva_demand", label: "kVA 视在需量线性化 (L=12)" },
                    { key: "enable_pcs_reactive_comp", label: "PCS 四象限无功功率因数补偿" },
                    { key: "enable_4tier_soc", label: "四层动态 SOC 分区控制" },
                    { key: "enable_gfm_ratio", label: "离网 GFL/GFM 构网稳定比" },
                    { key: "enable_seamless_check", label: "≤10~20ms 无缝并转离过载校核" },
                    { key: "enable_flex_load", label: "柔性可平移负荷日预算调度" },
                    { key: "enable_aidc_physics", label: "AIDC 动态 PUE / 爬坡 / N+1" },
                    { key: "enable_multi_year_aging", label: "20年雨流计数 + Arrhenius 老化" },
                  ].map((item) => {
                    const active = Boolean((flags as any)[item.key]);
                    return (
                      <label
                        key={item.key}
                        className={`flex items-center justify-between px-3 py-2 rounded-lg border cursor-pointer transition ${
                          active ? "bg-emerald-50 border-emerald-300 text-emerald-900" : "bg-slate-50 border-slate-200 text-slate-600"
                        }`}
                      >
                        <span className="font-medium">{item.label}</span>
                        <input
                          type="checkbox"
                          checked={active}
                          onChange={(e) => patch((d) => { (d.scenario_flags as any)[item.key] = e.target.checked; })}
                          className="accent-[#0D9468]"
                        />
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {selected === "thermal" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-orange-200 bg-orange-50/60 p-3">
                <label className="flex items-center gap-2 text-xs font-bold text-[#9A3412] cursor-pointer">
                  <input
                    type="checkbox"
                    data-testid="toggle-thermal-enabled"
                    checked={thermal.enabled}
                    onChange={(e) =>
                      patch((d) => {
                        d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), enabled: e.target.checked };
                      })
                    }
                  />
                  启用热母线耦合 (CHP 热电联产 + 燃气锅炉 + 储热罐 TES)
                </label>
                <button
                  type="button"
                  data-testid="preset-thermal-chp"
                  onClick={() =>
                    patch((d) => {
                      d.assets_candidate.thermal = {
                        ...DEFAULT_THERMAL,
                        enabled: true,
                        thermal_load_peak_kwth: 1200,
                        chp_p_max_kw: 1500,
                        chp_fuel_price_per_kwh_th: 0.038,
                        boiler_fuel_price_per_kwh_th: 0.052,
                        tes_e_max_kwhth: 5000,
                      };
                    })
                  }
                  className="px-2.5 py-1 rounded bg-orange-600 text-white hover:bg-orange-700 text-[11px] font-semibold"
                >
                  一键载入 1.2 MWth 工业蒸汽 CHP 方案
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField
                  label="工业/供暖峰值热负荷"
                  unit="kWth"
                  step={50}
                  val={thermal.thermal_load_peak_kwth}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), thermal_load_peak_kwth: v }; })}
                />
                <UnitField
                  label="CHP 额定电功率上限"
                  unit="kWe"
                  step={100}
                  val={thermal.chp_p_max_kw}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), chp_p_max_kw: v }; })}
                />
                <UnitField
                  label="CHP 发电效率 (LHV)"
                  unit="p.u."
                  step={0.01}
                  val={thermal.chp_elec_eff}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), chp_elec_eff: v }; })}
                />
                <UnitField
                  label="CHP 热电比 (余热回收)"
                  unit="kWth/kWe"
                  step={0.05}
                  val={thermal.chp_heat_recovery_ratio}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), chp_heat_recovery_ratio: v }; })}
                />
                <UnitField
                  label="天然气价格 (CHP / 锅炉)"
                  unit={`${config.project_meta.currency}/kWh_th`}
                  step={0.005}
                  val={thermal.chp_fuel_price_per_kwh_th}
                  onChange={(v) =>
                    patch((d) => {
                      d.assets_candidate.thermal = {
                        ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL),
                        chp_fuel_price_per_kwh_th: v,
                        boiler_fuel_price_per_kwh_th: v,
                      };
                    })
                  }
                />
                <UnitField
                  label="备用燃气锅炉效率"
                  unit="p.u."
                  step={0.01}
                  val={thermal.boiler_efficiency}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), boiler_efficiency: v }; })}
                />
                <UnitField
                  label="CHP 单位造价"
                  unit={`${config.project_meta.currency}/kWe`}
                  step={50}
                  val={thermal.chp_capex_per_kw}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), chp_capex_per_kw: v }; })}
                />
                <UnitField
                  label="储热罐 TES 容量上限"
                  unit="kWhth"
                  step={200}
                  val={thermal.tes_e_max_kwhth}
                  onChange={(v) => patch((d) => { d.assets_candidate.thermal = { ...(d.assets_candidate.thermal ?? DEFAULT_THERMAL), tes_e_max_kwhth: v }; })}
                />
              </div>
            </div>
          )}

          {selected === "hydrogen" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan-200 bg-cyan-50/60 p-3">
                <label className="flex items-center gap-2 text-xs font-bold text-[#0E7490] cursor-pointer">
                  <input
                    type="checkbox"
                    data-testid="toggle-hydrogen-enabled"
                    checked={hydrogen.enabled}
                    onChange={(e) =>
                      patch((d) => {
                        d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), enabled: e.target.checked };
                      })
                    }
                  />
                  启用绿氢闭环 (电解槽 Electrolyzer + 储氢罐 + PEM 燃料电池)
                </label>
                <button
                  type="button"
                  data-testid="preset-hydrogen-hub"
                  onClick={() =>
                    patch((d) => {
                      d.assets_candidate.hydrogen = {
                        ...DEFAULT_HYDROGEN,
                        enabled: true,
                        h2_demand_kg_per_day: 200,
                        h2_sale_price_per_kg: 7.5,
                        electrolyzer_p_max_kw: 2000,
                        h2_tank_max_kg: 800,
                        fuel_cell_p_max_kw: 600,
                      };
                    })
                  }
                  className="px-2.5 py-1 rounded bg-cyan-600 text-white hover:bg-cyan-700 text-[11px] font-semibold"
                >
                  一键载入 2 MW 绿氢制储发与外售闭环
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField
                  label="电解槽功率上限 (PEM/ALK)"
                  unit="kW"
                  step={100}
                  val={hydrogen.electrolyzer_p_max_kw}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), electrolyzer_p_max_kw: v }; })}
                />
                <UnitField
                  label="电解制氢电耗"
                  unit="kWh/kg H2"
                  step={1}
                  val={hydrogen.electrolyzer_kwh_per_kg}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), electrolyzer_kwh_per_kg: v }; })}
                />
                <UnitField
                  label="储氢罐容量上限"
                  unit="kg H2"
                  step={50}
                  val={hydrogen.h2_tank_max_kg}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), h2_tank_max_kg: v }; })}
                />
                <UnitField
                  label="燃料电池功率上限 (FC)"
                  unit="kW"
                  step={100}
                  val={hydrogen.fuel_cell_p_max_kw}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), fuel_cell_p_max_kw: v }; })}
                />
                <UnitField
                  label="燃料电池发电效率系数"
                  unit="kWh/kg H2"
                  step={0.5}
                  val={hydrogen.fuel_cell_kwh_per_kg}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), fuel_cell_kwh_per_kg: v }; })}
                />
                <UnitField
                  label="日外售绿氢需求上限"
                  unit="kg/day"
                  step={20}
                  val={hydrogen.h2_demand_kg_per_day}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), h2_demand_kg_per_day: v }; })}
                />
                <UnitField
                  label="外售绿氢结算单价"
                  unit={`${config.project_meta.currency}/kg`}
                  step={0.5}
                  val={hydrogen.h2_sale_price_per_kg}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), h2_sale_price_per_kg: v }; })}
                />
                <UnitField
                  label="电解槽单位造价"
                  unit={`${config.project_meta.currency}/kW`}
                  step={50}
                  val={hydrogen.electrolyzer_capex_per_kw}
                  onChange={(v) => patch((d) => { d.assets_candidate.hydrogen = { ...(d.assets_candidate.hydrogen ?? DEFAULT_HYDROGEN), electrolyzer_capex_per_kw: v }; })}
                />
              </div>
            </div>
          )}

          {selected === "finance" && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <UnitField label="基准折现率 WACC" unit="p.u." step={0.005} val={fin.wacc_real} onChange={(v) => patch((d) => { d.finance.wacc_real = v; })} />
                <UnitField label="项目融资贷款比例" unit="p.u." step={0.05} val={fin.debt_ratio} onChange={(v) => patch((d) => { d.finance.debt_ratio = v; })} />
                <UnitField label="贷款年利率" unit="p.u." step={0.005} val={fin.debt_interest_rate} onChange={(v) => patch((d) => { d.finance.debt_interest_rate = v; })} />
                <UnitField label="贷款年限" unit="年" step={1} val={fin.debt_tenor_years} onChange={(v) => patch((d) => { d.finance.debt_tenor_years = Math.round(v); })} />
                <UnitField label="企业所得税率" unit="p.u." step={0.01} val={fin.tax_rate} onChange={(v) => patch((d) => { d.finance.tax_rate = v; })} />
                <UnitField label="EPC 附加费用/预备费率" unit="p.u." step={0.01} val={fin.epc_other_overhead_pct} onChange={(v) => patch((d) => { d.finance.epc_other_overhead_pct = v; })} />
                <UnitField label="STS+MGCC 固定投资" unit={config.project_meta.currency} val={fin.sts_mgcc_fixed_capex} onChange={(v) => patch((d) => { d.finance.sts_mgcc_fixed_capex = v; })} />
                <div>
                  <label className="block text-slate-600 font-medium mb-1">折旧与税务优惠</label>
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={fin.depreciation_method}
                      onChange={(e) => patch((d) => { d.finance.depreciation_method = e.target.value as any; })}
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-slate-900"
                    >
                      <option value="macrs_5y">MACRS 5年</option>
                      <option value="straight_line">直线折旧</option>
                    </select>
                    <select
                      value={fin.tax_holiday_mode}
                      onChange={(e) => patch((d) => { d.finance.tax_holiday_mode = e.target.value as any; })}
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-slate-900"
                    >
                      <option value="none">常规税率</option>
                      <option value="china_3_3">三免三减半</option>
                    </select>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-[#DCE4EE] bg-[#F8FAFC] p-3 space-y-3">
                <div className="text-xs font-bold text-[#0F2E4D]">商业模式、PPA 测算与绿电财税激励 (ITC / Carbon / REC)</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-slate-600 font-medium mb-1">商业投资模式</label>
                    <select
                      value={fin.business_model || "self_owned"}
                      onChange={(e) => patch((d) => { d.finance.business_model = e.target.value as "self_owned" | "ppa" | "emc_shared"; })}
                      className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-slate-900"
                    >
                      <option value="self_owned">业主自投自持 (CapEx + 节省收益)</option>
                      <option value="ppa">第三方投资 PPA (Target IRR 反算电价)</option>
                      <option value="emc_shared">EMC 合同能源管理 (节电分成)</option>
                    </select>
                  </div>
                  {(fin.business_model || "self_owned") === "ppa" && (
                    <UnitField
                      label="PPA 目标资本金 IRR"
                      unit="%"
                      step={0.5}
                      val={fin.ppa_target_irr_pct ?? 10.0}
                      onChange={(v) => patch((d) => { d.finance.ppa_target_irr_pct = v; })}
                    />
                  )}
                  {(fin.business_model || "self_owned") === "emc_shared" && (
                    <UnitField
                      label="业主节电分成比例"
                      unit="%"
                      step={5}
                      val={fin.emc_host_share_pct ?? 20.0}
                      onChange={(v) => patch((d) => { d.finance.emc_host_share_pct = v; })}
                    />
                  )}
                  <UnitField
                    label="ITC 投资税收抵免比例"
                    unit="p.u."
                    step={0.05}
                    val={fin.itc_credit_pct ?? 0.0}
                    onChange={(v) => patch((d) => { d.finance.itc_credit_pct = v; })}
                  />
                  <UnitField
                    label="碳减排市场价格"
                    unit={`${config.project_meta.currency}/tCO2`}
                    step={5}
                    val={fin.carbon_price_per_ton ?? 0.0}
                    onChange={(v) => patch((d) => { d.finance.carbon_price_per_ton = v; })}
                  />
                  <UnitField
                    label="绿证 REC 交易价格"
                    unit={`${config.project_meta.currency}/MWh`}
                    step={1}
                    val={fin.rec_price_per_mwh ?? 0.0}
                    onChange={(v) => patch((d) => { d.finance.rec_price_per_mwh = v; })}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right Pane: Persistent HOMER Vector Electrical Schematic */}
      <div className="col-span-12 xl:col-span-4">
        <HomerSchematic
          config={config}
          selected={selected}
          onSelect={setSelected}
          onToggleCoupling={(mode) => patch((d) => { d.scenario_flags.coupling_topology = mode; })}
        />
      </div>
    </div>
  );
};

const UnitField: React.FC<{
  label: string;
  unit: string;
  val: number;
  step?: number;
  onChange: (v: number) => void;
}> = ({ label, unit, val, step = 1, onChange }) => (
  <div>
    <label className="block text-slate-600 font-medium mb-1">{label}</label>
    <div className="flex rounded-lg border border-slate-300 bg-white overflow-hidden focus-within:border-[#1565A8] focus-within:ring-2 focus-within:ring-sky-100">
      <input
        type="number"
        step={step}
        value={val}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full px-2.5 py-1.5 font-mono text-slate-900 tabular-nums focus:outline-none"
      />
      <span className="px-2 py-1.5 bg-[#F8FAFC] border-l border-slate-200 text-[11px] text-slate-500 font-mono whitespace-nowrap flex items-center">
        {unit}
      </span>
    </div>
  </div>
);
