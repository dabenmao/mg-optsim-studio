import React from "react";
import { CheckCircle2, AlertTriangle } from "lucide-react";
import type { ProjectConfig } from "../types/mg";

export type SchematicNodeKey =
  | "grid"
  | "pv"
  | "wind"
  | "bess"
  | "diesel"
  | "thermal"
  | "hydrogen"
  | "loads"
  | "finance"
  | "stability";

interface HomerSchematicProps {
  config: ProjectConfig;
  selected: SchematicNodeKey;
  onSelect: (key: SchematicNodeKey) => void;
  onToggleCoupling?: (mode: "ac_coupled" | "dc_coupled") => void;
}

export const HomerSchematic: React.FC<HomerSchematicProps> = ({
  config,
  selected,
  onSelect,
  onToggleCoupling,
}) => {
  const isDc = config.scenario_flags.coupling_topology === "dc_coupled";
  const pv = config.assets_candidate.pv;
  const wind = config.assets_candidate.wind;
  const bess = config.assets_candidate.bess;
  const dg = config.assets_candidate.diesel_pool;
  const soc = bess.soc_layers;
  const totalDgKw = dg.units_kw.reduce((a, b) => a + b, 0);
  const windActive = Boolean(wind && (wind.allow_sizing || wind.max_units > 0 || (wind.fixed_units ?? 0) > 0));
  const th = config.assets_candidate.thermal;
  const h2 = config.assets_candidate.hydrogen;
  const thermalActive = Boolean(th?.enabled);
  const h2Active = Boolean(h2?.enabled);
  const evActive = Boolean(config.loads.ev_charging?.enabled);
  const drActive = Boolean(config.loads.demand_response?.enabled);

  // Pre-flight readiness checks
  const socValid = 0 <= soc.min && soc.min < soc.backup && soc.backup <= soc.work_max && soc.work_max <= 1;
  const pvRatioValid = pv.dc_ac_ratio_bounds[0] <= pv.dc_ac_ratio_bounds[1];
  const hasSupply = pv.p_dc_max_kwp > 0 || bess.e_max_kwh > 0 || totalDgKw > 0 || config.tariff.grid_import_limit_kw > 0;

  const boxStroke = (k: SchematicNodeKey, activeColor: string) =>
    selected === k ? activeColor : "#CBD5E1";
  const boxFill = (k: SchematicNodeKey, activeBg: string) =>
    selected === k ? activeBg : "#FFFFFF";
  const boxStrokeW = (k: SchematicNodeKey) => (selected === k ? 2.2 : 1.2);

  return (
    <div className="rounded-xl border border-[#DCE4EE] bg-white shadow-sm flex flex-col overflow-hidden">
      {/* Schematic Header */}
      <div className="px-3.5 py-2.5 border-b border-[#DCE4EE] bg-[#F8FAFC] flex items-center justify-between gap-2">
        <div>
          <div className="text-xs font-bold text-[#0F2E4D] tracking-tight">系统电气单线拓扑图 (Schematic)</div>
          <div className="text-[11px] text-slate-500">点击任意图标直接编辑参数 · 双母线实时联动</div>
        </div>
        {onToggleCoupling && (
          <div className="relative z-10 flex rounded-md border border-[#DCE4EE] bg-white p-0.5 text-[11px] shrink-0">
            <button
              type="button"
              data-testid="btn-ac-coupled"
              onClick={() => onToggleCoupling("ac_coupled")}
              className={`px-2 py-0.5 rounded font-medium transition cursor-pointer ${
                !isDc ? "bg-[#1565A8] text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              AC耦合
            </button>
            <button
              type="button"
              data-testid="btn-dc-coupled"
              onClick={() => onToggleCoupling("dc_coupled")}
              className={`px-2 py-0.5 rounded font-medium transition cursor-pointer ${
                isDc ? "bg-[#0D9468] text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              DC耦合
            </button>
          </div>
        )}
      </div>

      {/* Crisp Vector SVG One-Line Diagram */}
      <div className="p-2 bg-gradient-to-b from-[#FAFBFD] to-white">
        <svg viewBox="0 0 440 430" className="w-full h-auto select-none">
          <defs>
            <pattern id="bpGrid" width="20" height="20" patternUnits="userSpaceOnUse">
              <circle cx="10" cy="10" r="0.7" fill="#CBD5E1" />
            </pattern>
          </defs>
          <rect x="0" y="0" width="440" height="430" fill="url(#bpGrid)" rx="8" pointerEvents="none" />

          {/* ==================== VERTICAL BUSBARS (HOMER Signature) ==================== */}
          <rect x="148" y="34" width="7" height="346" rx="3.5" fill="#1E3A5F" pointerEvents="none" />
          <text x="151.5" y="24" textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#1E3A5F">
            AC BUS
          </text>
          <text x="151.5" y="394" textAnchor="middle" fontSize="9" fill="#64748B">
            交流母线
          </text>

          <rect x="285" y="138" width="7" height="242" rx="3.5" fill="#0D9468" pointerEvents="none" />
          <text x="288.5" y="128" textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#0D9468">
            DC BUS
          </text>
          <text x="288.5" y="394" textAnchor="middle" fontSize="9" fill="#64748B">
            1500V直流
          </text>

          {/* ==================== FEEDER WIRES (Orthogonal Right-Angle) ==================== */}
          <line x1="108" y1="74" x2="148" y2="74" stroke="#2563EB" strokeWidth="2.2" pointerEvents="none" />
          <line x1="108" y1="74" x2="148" y2="74" stroke="#93C5FD" strokeWidth="1.5" className="flow-line" pointerEvents="none" />
          <rect x="114" y="54" width="30" height="14" rx="3" fill="#FFFBEB" stroke="#F59E0B" strokeWidth="1" pointerEvents="none" />
          <text x="129" y="64" textAnchor="middle" fontSize="8" fontWeight="700" fill="#B45309" pointerEvents="none">
            STS
          </text>

          <line x1="108" y1="196" x2="148" y2="196" stroke="#4F46E5" strokeWidth="2.2" pointerEvents="none" />
          <polygon points="108,196 114,192 114,200" fill="#4F46E5" pointerEvents="none" />

          <line x1="108" y1="316" x2="148" y2="316" stroke="#EA580C" strokeWidth="2.2" pointerEvents="none" />

          {/* PV Feeder: Dynamically switches between AC Bus (left) and DC Bus (right) */}
          {!isDc ? (
            <g pointerEvents="none">
              <polyline points="284,74 155,74" fill="none" stroke="#D97706" strokeWidth="2.2" />
              <line x1="284" y1="74" x2="155" y2="74" stroke="#FCD34D" strokeWidth="1.4" className="flow-line" />
              <rect x="195" y="64" width="52" height="18" rx="4" fill="#FFFBEB" stroke="#F59E0B" strokeWidth="1" />
              <text x="221" y="76" textAnchor="middle" fontSize="8.5" fontWeight="600" fill="#B45309">
                PV逆变器
              </text>
            </g>
          ) : (
            <g pointerEvents="none">
              <polyline points="355,112 355,172 292,172" fill="none" stroke="#D97706" strokeWidth="2.4" />
              <polyline points="355,112 355,172 292,172" fill="none" stroke="#FCD34D" strokeWidth="1.4" className="flow-line" />
              <rect x="303" y="163" width="44" height="17" rx="4" fill="#FFFBEB" stroke="#F59E0B" strokeWidth="1" />
              <text x="325" y="174.5" textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#B45309">
                MPPT
              </text>
            </g>
          )}

          {/* BESS -> DC Bus */}
          <line x1="292" y1="292" x2="328" y2="292" stroke="#059669" strokeWidth="2.2" pointerEvents="none" />

          {/* Wind -> AC Bus (Middle-Right Top-of-Bus Feeder) */}
          <polyline
            points="155,152 192,152"
            fill="none"
            stroke={windActive ? "#0D9488" : "#CBD5E1"}
            strokeWidth={windActive ? 2.2 : 1.5}
            strokeDasharray={windActive ? undefined : "4 3"}
            pointerEvents="none"
          />
          <g data-testid="schematic-wind" onClick={() => onSelect("wind")} className="cursor-pointer" pointerEvents="all">
            <rect
              x="192"
              y="120"
              width="80"
              height="68"
              rx="8"
              fill={boxFill("wind", "#F0FDFA")}
              stroke={selected === "wind" ? "#0D9488" : windActive ? "#14B8A6" : "#CBD5E1"}
              strokeWidth={selected === "wind" ? 2.2 : 1.2}
              strokeDasharray={!windActive && selected !== "wind" ? "4 3" : undefined}
            />
            <g transform="translate(222, 127)" stroke={windActive ? "#0D9488" : "#94A3B8"} strokeWidth="1.4" fill="none">
              <line x1="10" y1="11" x2="10" y2="24" />
              <line x1="6" y1="24" x2="14" y2="24" />
              <circle cx="10" cy="11" r="2" fill={windActive ? "#0D9488" : "#94A3B8"} />
              <line x1="10" y1="11" x2="10" y2="2" />
              <line x1="10" y1="11" x2="18" y2="16" />
              <line x1="10" y1="11" x2="2" y2="16" />
            </g>
            <text x="232" y="164" textAnchor="middle" fontSize="10" fontWeight="700" fill={windActive ? "#115E59" : "#64748B"}>
              风电机组
            </text>
            <text x="232" y="177" textAnchor="middle" fontSize="8.5" fontWeight="600" fill={windActive ? "#0D9488" : "#94A3B8"}>
              {windActive && wind ? `≤${((wind.max_units * wind.unit_rated_kw) / 1000).toFixed(1)} MW` : "未启用(点击配置)"}
            </text>
          </g>

          {/* Center Bidirectional Converter / PCS connecting AC Bus <-> DC Bus */}
          <line x1="155" y1="248" x2="196" y2="248" stroke="#1E3A5F" strokeWidth="2.4" pointerEvents="none" />
          <line x1="244" y1="248" x2="285" y2="248" stroke="#0D9468" strokeWidth="2.4" pointerEvents="none" />
          <g
            data-testid="schematic-pcs"
            onClick={() => onSelect("bess")}
            className="cursor-pointer"
            pointerEvents="all"
          >
            <rect
              x="196"
              y="224"
              width="48"
              height="48"
              rx="6"
              fill="#FFFFFF"
              stroke={selected === "bess" ? "#059669" : "#475569"}
              strokeWidth={selected === "bess" ? 2.2 : 1.5}
            />
            <line x1="196" y1="272" x2="244" y2="224" stroke="#64748B" strokeWidth="1.4" />
            <text x="208" y="241" textAnchor="middle" fontSize="11" fontWeight="700" fill="#1E3A5F">
              ~
            </text>
            <text x="232" y="263" textAnchor="middle" fontSize="11" fontWeight="700" fill="#0D9468">
              =
            </text>
            <text x="220" y="286" textAnchor="middle" fontSize="9.5" fontWeight="700" fill="#334155">
              双向 PCS
            </text>
            <text x="220" y="297" textAnchor="middle" fontSize="8.5" fill="#64748B">
              {config.scenario_flags.enable_pcs_reactive_comp ? "四象限构网" : "跟网"}
            </text>
          </g>

          {/* ==================== EQUIPMENT NODES ==================== */}

          {/* 1. UTILITY GRID (Top-Left) */}
          <g data-testid="schematic-grid" onClick={() => onSelect("grid")} className="cursor-pointer" pointerEvents="all">
            <rect
              x="14"
              y="34"
              width="94"
              height="82"
              rx="8"
              fill={boxFill("grid", "#EFF6FF")}
              stroke={boxStroke("grid", "#2563EB")}
              strokeWidth={boxStrokeW("grid")}
            />
            <g transform="translate(49, 41)" stroke="#2563EB" strokeWidth="1.4" fill="none">
              <line x1="12" y1="2" x2="5" y2="24" />
              <line x1="12" y1="2" x2="19" y2="24" />
              <line x1="3" y1="9" x2="21" y2="9" />
              <line x1="5" y1="16" x2="19" y2="16" />
              <line x1="4" y1="24" x2="20" y2="24" />
            </g>
            <text x="61" y="79" textAnchor="middle" fontSize="11" fontWeight="700" fill="#1E3A8A">
              市电电网
            </text>
            <text x="61" y="93" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#2563EB">
              限容 {(config.tariff.grid_import_limit_kw / 1000).toFixed(1)} MW
            </text>
            <text x="61" y="106" textAnchor="middle" fontSize="8.5" fill="#64748B">
              {config.tariff.grid_export_limit_kw <= 0 ? "零逆流" : `反送 ${(config.tariff.grid_export_limit_kw / 1000).toFixed(1)}MW`} · {config.tariff.billing_demand_unit}
            </text>
          </g>

          {/* 2. ELECTRIC LOADS (Middle-Left) */}
          <g data-testid="schematic-loads" onClick={() => onSelect("loads")} className="cursor-pointer" pointerEvents="all">
            <rect
              x="14"
              y="150"
              width="94"
              height="92"
              rx="8"
              fill={boxFill("loads", "#EEF2FF")}
              stroke={boxStroke("loads", "#4F46E5")}
              strokeWidth={boxStrokeW("loads")}
            />
            <g transform="translate(48, 158)" stroke="#4F46E5" strokeWidth="1.4" fill="none">
              <path d="M2 22V10l7 4V10l7 4V6h8v16H2z" />
              <line x1="19" y1="11" x2="21" y2="11" />
              <line x1="19" y1="15" x2="21" y2="15" />
            </g>
            <text x="61" y="196" textAnchor="middle" fontSize="11" fontWeight="700" fill="#312E81">
              四级负荷中心
            </text>
            <text x="61" y="210" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#4F46E5">
              峰值 {(config.loads.synthetic_peak_kw / 1000).toFixed(1)} MW
            </text>
            <text x="61" y="223" textAnchor="middle" fontSize="8.5" fill="#64748B">
              PF {config.loads.default_power_factor} · {config.scenario_flags.enable_aidc_physics ? "AIDC PUE" : "T1-T3分级"}
            </text>
            {(evActive || drActive) && (
              <text x="61" y="235" textAnchor="middle" fontSize="8" fontWeight="700" fill="#0D9468">
                {[evActive ? "EV快充" : "", drActive ? "DR响应" : ""].filter(Boolean).join(" · ")}
              </text>
            )}
            {!evActive && !drActive && config.scenario_flags.enable_flex_load && (
              <text x="61" y="235" textAnchor="middle" fontSize="8" fontWeight="600" fill="#7C3AED">
                柔荷 {(config.loads.flex_load.daily_energy_req_kwh / 1000).toFixed(0)} MWh/d
              </text>
            )}
          </g>

          {/* 3. DIESEL / GAS GENSET POOL (Bottom-Left) */}
          <g data-testid="schematic-diesel" onClick={() => onSelect("diesel")} className="cursor-pointer" pointerEvents="all">
            <rect
              x="14"
              y="272"
              width="94"
              height="88"
              rx="8"
              fill={boxFill("diesel", "#FFF7ED")}
              stroke={boxStroke("diesel", "#EA580C")}
              strokeWidth={boxStrokeW("diesel")}
            />
            <circle cx="61" cy="295" r="13" fill="#FFEDD5" stroke="#EA580C" strokeWidth="1.6" />
            <text x="61" y="299" textAnchor="middle" fontSize="11" fontWeight="800" fill="#C2410C">
              G~
            </text>
            <text x="61" y="323" textAnchor="middle" fontSize="11" fontWeight="700" fill="#9A3412">
              柴发/燃机池
            </text>
            <text x="61" y="337" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#EA580C">
              {dg.units_kw.length}台 · {(totalDgKw / 1000).toFixed(1)} MW
            </text>
            <text x="61" y="350" textAnchor="middle" fontSize="8.5" fill="#64748B">
              最低负载 {(dg.min_load_ratio * 100).toFixed(0)}%
            </text>
          </g>

          {/* 4. SOLAR PV ARRAY (Top-Right) */}
          <g data-testid="schematic-pv" onClick={() => onSelect("pv")} className="cursor-pointer" pointerEvents="all">
            <rect
              x="284"
              y="34"
              width="142"
              height="78"
              rx="8"
              fill={boxFill("pv", "#FFFBEB")}
              stroke={boxStroke("pv", "#D97706")}
              strokeWidth={boxStrokeW("pv")}
            />
            <g transform="translate(300, 44)" stroke="#D97706" strokeWidth="1.3" fill="#FEF3C7">
              <polygon points="4,18 14,4 38,4 28,18" />
              <line x1="9" y1="11" x2="33" y2="11" />
              <line x1="21" y1="4" x2="11" y2="18" />
              <line x1="29" y1="4" x2="19" y2="18" />
            </g>
            <text x="378" y="59" textAnchor="middle" fontSize="11" fontWeight="700" fill="#92400E">
              光伏阵列 PV
            </text>
            <text x="355" y="81" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#B45309">
              0 ~ {(pv.p_dc_max_kwp / 1000).toFixed(1)} MWp
            </text>
            <text x="355" y="96" textAnchor="middle" fontSize="8.5" fill="#64748B">
              {isDc ? "DC直流耦合" : "AC交流耦合"} · {pv.is_grid_forming_pv ? "GFM" : "GFL跟网"}
            </text>
          </g>

          {/* 5. 4-TIER BESS STORAGE (Bottom-Right) */}
          <g data-testid="schematic-bess" onClick={() => onSelect("bess")} className="cursor-pointer" pointerEvents="all">
            <rect
              x="328"
              y="224"
              width="98"
              height="136"
              rx="8"
              fill={boxFill("bess", "#ECFDF5")}
              stroke={boxStroke("bess", "#059669")}
              strokeWidth={boxStrokeW("bess")}
            />
            <g transform="translate(362, 234)">
              <rect x="6" y="0" width="18" height="3" rx="1" fill="#059669" />
              <rect x="0" y="3" width="30" height="22" rx="3" fill="#D1FAE5" stroke="#059669" strokeWidth="1.5" />
              <rect x="4" y="7" width="22" height="4" rx="1" fill="#38BDF8" />
              <rect x="4" y="13" width="22" height="5" rx="1" fill="#10B981" />
              <rect x="4" y="20" width="22" height="2.5" rx="0.5" fill="#EF4444" />
            </g>
            <text x="377" y="276" textAnchor="middle" fontSize="11" fontWeight="700" fill="#065F46">
              储能电池舱
            </text>
            <text x="377" y="291" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#059669">
              {(bess.discrete_modules?.length ?? 0) > 1
                ? `${bess.discrete_modules!.length}种舱型混选`
                : (bess.discrete_module_kwh ?? 0) > 0
                ? `${((bess.discrete_module_kwh ?? 0) / 1000).toFixed(2)}MWh×N舱`
                : `上限 ${(bess.e_max_kwh / 1000).toFixed(1)} MWh`}
            </text>
            <text x="377" y="304" textAnchor="middle" fontSize="9" fill="#475569">
              PCS {(bess.p_max_kw / 1000).toFixed(1)} MW
            </text>
            <rect x="338" y="315" width="78" height="7" rx="3.5" fill="#E2E8F0" />
            <rect x="338" y="315" width={78 * soc.min} height="7" rx="2" fill="#EF4444" />
            <rect x={338 + 78 * soc.min} y="315" width={Math.max(0, 78 * (soc.backup - soc.min))} height="7" fill="#F59E0B" />
            <rect x={338 + 78 * soc.backup} y="315" width={Math.max(0, 78 * (soc.work_max - soc.backup))} height="7" fill="#10B981" />
            <rect x={338 + 78 * soc.work_max} y="315" width={Math.max(0, 78 * (1 - soc.work_max))} height="7" rx="2" fill="#0284C7" />
            <text x="377" y="336" textAnchor="middle" fontSize="8" fill="#475569">
              {(soc.min * 100).toFixed(0)}/{(soc.backup * 100).toFixed(0)}/{(soc.work_max * 100).toFixed(0)}%
            </text>
            <text x="377" y="349" textAnchor="middle" fontSize="8" fill="#059669" fontWeight="600">
              {config.scenario_flags.enable_4tier_soc ? "四层动态 SOC" : "单层 SOC"}
            </text>
          </g>
        </svg>

        {/* Multi-Energy Hub Extension Strip (Thermal Bus + Hydrogen Bus) */}
        <div className="mt-2.5 grid grid-cols-2 gap-2 text-[11px]">
          <button
            type="button"
            data-testid="schematic-thermal"
            onClick={() => onSelect("thermal")}
            className={`text-left rounded-lg border px-2.5 py-2 transition ${
              selected === "thermal"
                ? "border-orange-500 bg-orange-50 ring-1 ring-orange-200"
                : thermalActive
                ? "border-orange-200 bg-orange-50/40 hover:bg-orange-50"
                : "border-dashed border-slate-300 bg-white hover:bg-slate-50"
            }`}
          >
            <div className="flex items-center justify-between font-bold text-[#9A3412]">
              <span>热母线 CHP &amp; 储热</span>
              <span className={`px-1.5 py-0.2 rounded text-[9.5px] ${thermalActive ? "bg-orange-600 text-white" : "bg-slate-100 text-slate-500"}`}>
                {thermalActive ? "ON" : "OFF"}
              </span>
            </div>
            <div className="text-[10px] text-slate-600 mt-0.5 font-mono">
              {thermalActive
                ? `热荷 ${th?.thermal_load_peak_kwth ?? 0}kWth · CHP ≤${th?.chp_p_max_kw ?? 0}kW`
                : "点击配置热电联产/锅炉/TES"}
            </div>
          </button>

          <button
            type="button"
            data-testid="schematic-hydrogen"
            onClick={() => onSelect("hydrogen")}
            className={`text-left rounded-lg border px-2.5 py-2 transition ${
              selected === "hydrogen"
                ? "border-cyan-600 bg-cyan-50 ring-1 ring-cyan-200"
                : h2Active
                ? "border-cyan-200 bg-cyan-50/40 hover:bg-cyan-50"
                : "border-dashed border-slate-300 bg-white hover:bg-slate-50"
            }`}
          >
            <div className="flex items-center justify-between font-bold text-[#0E7490]">
              <span>氢母线 绿氢 H2 Hub</span>
              <span className={`px-1.5 py-0.2 rounded text-[9.5px] ${h2Active ? "bg-cyan-600 text-white" : "bg-slate-100 text-slate-500"}`}>
                {h2Active ? "ON" : "OFF"}
              </span>
            </div>
            <div className="text-[10px] text-slate-600 mt-0.5 font-mono">
              {h2Active
                ? `电解 ≤${h2?.electrolyzer_p_max_kw ?? 0}kW · FC ≤${h2?.fuel_cell_p_max_kw ?? 0}kW`
                : "点击配置电解槽/储氢罐/燃料电池"}
            </div>
          </button>
        </div>
      </div>

      {/* HOMER-Style Pre-Flight Verification Bar */}
      <div className="px-3.5 py-2.5 border-t border-[#DCE4EE] bg-[#F8FAFC] space-y-1.5 text-[11px]">
        <div className="font-semibold text-slate-600 flex items-center justify-between">
          <span>模型预检状态 (Messages)</span>
          <span className={socValid && pvRatioValid && hasSupply ? "text-[#0D9468]" : "text-amber-600"}>
            {socValid && pvRatioValid && hasSupply ? "Ready to Calculate" : "需检查参数"}
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusPill ok={hasSupply} label="电源供给闭合" />
          <StatusPill ok={socValid} label="四层 SOC 合法" />
          <StatusPill ok={pvRatioValid} label="容配比上下限有效" />
        </div>
      </div>
    </div>
  );
};

const StatusPill: React.FC<{ ok: boolean; label: string }> = ({ ok, label }) => (
  <span
    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10.5px] font-medium ${
      ok
        ? "bg-emerald-50 border-emerald-200 text-emerald-700"
        : "bg-amber-50 border-amber-200 text-amber-700"
    }`}
  >
    {ok ? <CheckCircle2 className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
    {label}
  </span>
);
