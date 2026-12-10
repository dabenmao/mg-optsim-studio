import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  CloudSun,
  Compass,
  Crosshair,
  FileUp,
  Globe,
  Loader2,
  MapPin,
  Maximize2,
  RotateCcw,
  Thermometer,
  Zap,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api } from "../api/client";
import { EChartBox } from "../components/EChartBox";
import type { ProfilePreviewResponse, ProjectConfig, WeatherFetchResponse } from "../types/mg";

interface SiteResourceStudioProps {
  config: ProjectConfig;
  onChange: (next: ProjectConfig) => void;
  onNotify: (msg: string) => void;
}

const SITE_PRESETS = [
  { id: "manila", name: "菲律宾马尼拉", lat: 14.599, lon: 120.984, tz: "Asia/Manila" },
  { id: "bangkok", name: "泰国曼谷", lat: 13.756, lon: 100.502, tz: "Asia/Bangkok" },
  { id: "kl", name: "马来吉隆坡", lat: 3.139, lon: 101.687, tz: "Asia/Kuala_Lumpur" },
  { id: "jakarta", name: "印尼雅加达", lat: -6.209, lon: 106.846, tz: "Asia/Jakarta" },
  { id: "hcmc", name: "越南胡志明", lat: 10.823, lon: 106.63, tz: "Asia/Ho_Chi_Minh" },
  { id: "tokyo", name: "日本东京", lat: 35.676, lon: 139.65, tz: "Asia/Tokyo" },
  { id: "yangon", name: "缅甸仰光", lat: 16.841, lon: 96.174, tz: "Asia/Yangon" },
  { id: "phnompenh", name: "柬埔寨金边", lat: 11.556, lon: 104.928, tz: "Asia/Phnom_Penh" },
  { id: "hainan", name: "海南海岛", lat: 19.2, lon: 110.48, tz: "Asia/Shanghai" },
  { id: "shanghai", name: "上海智算", lat: 31.23, lon: 121.47, tz: "Asia/Shanghai" },
];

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

// Accurate Equirectangular Continent & Island Polygons projected onto 720x360 canvas:
// x = (lon + 180) * 2, y = (90 - lat) * 2
const WORLD_CONTINENT_POLYGONS: number[][][] = [
  // North America
  [
    [-168, 66], [-140, 70], [-95, 72], [-78, 63], [-55, 52], [-66, 44], [-80, 26],
    [-88, 21], [-84, 10], [-78, 8], [-92, 14], [-105, 20], [-115, 31], [-125, 42], [-136, 57], [-162, 56],
  ],
  // South America
  [
    [-78, 9], [-62, 10], [-48, 0], [-35, -6], [-39, -18], [-53, -34], [-67, -54],
    [-74, -52], [-72, -35], [-70, -18], [-81, -5],
  ],
  // Europe
  [
    [-9, 36], [-9, 43], [-2, 44], [2, 51], [8, 54], [6, 61], [18, 70], [32, 70],
    [55, 68], [60, 52], [42, 43], [28, 41], [18, 40], [12, 44], [3, 42], [-5, 36],
  ],
  // UK & Ireland
  [[-6, 50], [-5, 58], [-1, 58], [1.5, 52], [0, 50.5]],
  // Africa
  [
    [-17, 15], [-6, 35], [10, 37], [25, 32], [33, 30], [43, 12], [51, 11], [41, -2],
    [40, -15], [34, -26], [20, -35], [15, -26], [12, -12], [9, 4], [-8, 5], [-16, 11],
  ],
  // Madagascar
  [[44, -25], [47, -25], [50, -12], [47, -14], [44, -20]],
  // Eurasia Mainland + Indochina & Malay Peninsula
  [
    [28, 41], [42, 42], [56, 52], [65, 68], [105, 74], [145, 70], [172, 65],
    [160, 55], [142, 46], [135, 44], [129, 35], [126, 38], [122, 40], [121, 31],
    [116, 22], [109, 20], [109, 12], [105, 9], [100, 13], [102, 5], [104, 1.3],
    [100, 6], [98, 12], [96, 16], [94, 16], [92, 21], [88, 22], [78, 8], [72, 20],
    [66, 24], [56, 25], [48, 29], [36, 34],
  ],
  // Hainan & Taiwan
  [[108.6, 19.8], [110.9, 20.1], [110.4, 18.2], [108.7, 18.5]],
  [[120.1, 22.0], [121.9, 25.1], [121.5, 22.5], [120.4, 21.9]],
  // Japan Archipelago (Kyushu, Shikoku, Honshu, Hokkaido)
  [[129.6, 31.3], [131.2, 31.4], [131.6, 33.6], [129.9, 33.4]],
  [[132.2, 33.0], [134.7, 33.8], [134.4, 34.4], [132.3, 33.9]],
  [[131.0, 34.0], [135.5, 34.3], [137.0, 34.6], [140.8, 35.7], [141.5, 41.2], [139.8, 41.0], [136.5, 36.8], [133.2, 35.4]],
  [[139.9, 41.4], [145.6, 43.4], [142.0, 45.5], [140.1, 42.6]],
  // Philippines (Luzon, Visayas/Cebu, Palawan, Mindanao)
  [[119.8, 18.5], [122.4, 18.2], [122.5, 14.0], [123.9, 13.0], [122.6, 12.6], [120.2, 13.8]],
  [[117.1, 8.4], [119.6, 11.2], [119.9, 10.6], [117.4, 8.1]],
  [[122.2, 11.8], [124.2, 11.4], [124.0, 9.5], [123.2, 9.2], [122.0, 10.6]],
  [[124.4, 12.5], [125.6, 12.2], [125.3, 10.1], [124.3, 10.4]],
  [[121.9, 9.6], [126.4, 9.2], [125.8, 5.7], [122.0, 6.8]],
  // Indonesia Archipelago (Sumatra, Java, Bali/Lombok, Borneo, Sulawesi, Halmahera, Papua West)
  [[95.3, 5.6], [99.6, 3.3], [104.2, -1.0], [105.9, -5.8], [103.5, -5.8], [97.4, 1.5]],
  [[105.3, -6.1], [114.4, -7.8], [114.4, -8.7], [106.0, -7.2]],
  [[114.6, -8.2], [118.9, -8.4], [118.8, -8.9], [114.7, -8.8]],
  [[109.0, 1.5], [117.5, 6.9], [118.9, 5.2], [118.0, 1.2], [116.0, -3.9], [110.4, -3.3]],
  [[118.8, 1.2], [125.2, 1.6], [123.0, -0.5], [122.9, -4.6], [119.3, -5.5], [119.8, -1.2]],
  [[127.4, 1.8], [128.7, 1.5], [128.4, -0.8], [127.3, 0.2]],
  [[132.0, -1.6], [141.0, -2.5], [141.0, -8.6], [135.0, -4.5]],
  // Australia & New Zealand
  [
    [114, -22], [129, -14], [142, -11], [153, -27], [149, -38], [137, -35], [124, -34], [115, -34],
  ],
  [[167, -46], [178, -37], [175, -35], [166, -45]],
  // Greenland
  [
    [-52, 60], [-42, 82], [-20, 81], [-22, 70], [-44, 60],
  ],
];

interface MapViewBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

const FULL_VB: MapViewBox = { x: 0, y: 0, w: 720, h: 360 };
// 5x focus on Southeast Asia + Japan (lon 85°E..157°E, lat -12°S..48°N) -> x: 530..674, y: 84..156
const APAC_VB: MapViewBox = { x: 530, y: 78, w: 144, h: 72 };

function clampViewBox(vb: MapViewBox): MapViewBox {
  const w = Math.max(72, Math.min(720, vb.w));
  const h = w / 2;
  const x = Math.max(0, Math.min(720 - w, vb.x));
  const y = Math.max(0, Math.min(360 - h, vb.y));
  return { x, y, w, h };
}

function lonLatToSvg(lon: number, lat: number): [number, number] {
  return [(lon + 180) * 2, (90 - lat) * 2];
}

function getSvgPoint(svg: SVGSVGElement, clientX: number, clientY: number): [number, number] | null {
  const ctm = svg.getScreenCTM();
  if (!ctm) return null;
  const pt = svg.createSVGPoint();
  pt.x = clientX;
  pt.y = clientY;
  const svgPt = pt.matrixTransform(ctm.inverse());
  return [Math.max(0, Math.min(720, svgPt.x)), Math.max(0, Math.min(360, svgPt.y))];
}

function getSvgLatLon(svg: SVGSVGElement, clientX: number, clientY: number): [number, number] | null {
  const pt = getSvgPoint(svg, clientX, clientY);
  if (!pt) return null;
  const [x, y] = pt;
  return [90 - y / 2, x / 2 - 180];
}

export const SiteResourceStudio: React.FC<SiteResourceStudioProps> = ({
  config,
  onChange,
  onNotify,
}) => {
  const loc = config.project_meta.location;
  const pvCfg = config.assets_candidate.pv;

  const [tiltDeg, setTiltDeg] = useState<number>(() =>
    Number(Math.min(Math.max(Math.abs(loc.lat) * 0.85, 8.0), 45.0).toFixed(1))
  );
  const [azimuthDeg, setAzimuthDeg] = useState<number>(() => (loc.lat < 0 ? 180 : 0));
  const [trackingMode, setTrackingMode] = useState<"fixed" | "single_axis">("fixed");
  const [systemLossPct, setSystemLossPct] = useState<number>(14);

  const [weatherInfo, setWeatherInfo] = useState<WeatherFetchResponse | null>(null);
  const [weatherLoading, setWeatherLoading] = useState(false);

  const [preview, setPreview] = useState<ProfilePreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [dmapType, setDmapType] = useState<"load_kw" | "pv_pu" | "temp_c" | "wind_ms">("load_kw");
  const [hoverCoord, setHoverCoord] = useState<[number, number] | null>(null);
  const [viewBox, setViewBox] = useState<MapViewBox>(FULL_VB);

  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragRef = useRef<{
    active: boolean;
    moved: boolean;
    startClientX: number;
    startClientY: number;
    startVb: MapViewBox;
  }>({ active: false, moved: false, startClientX: 0, startClientY: 0, startVb: FULL_VB });

  const pvUploadRef = useRef<HTMLInputElement | null>(null);
  const loadUploadRef = useRef<HTMLInputElement | null>(null);

  const mapZoom = 720 / viewBox.w;
  const invZ = 1 / mapZoom;

  const zoomAtPoint = (factor: number, cx?: number, cy?: number) => {
    setViewBox((prev) => {
      const targetW = Math.max(72, Math.min(720, prev.w / factor));
      const targetH = targetW / 2;
      const focusX = cx ?? prev.x + prev.w / 2;
      const focusY = cy ?? prev.y + prev.h / 2;
      const ratioX = (focusX - prev.x) / prev.w;
      const ratioY = (focusY - prev.y) / prev.h;
      return clampViewBox({
        x: focusX - ratioX * targetW,
        y: focusY - ratioY * targetH,
        w: targetW,
        h: targetH,
      });
    });
  };

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const pt = getSvgPoint(svg, e.clientX, e.clientY);
      const factor = e.deltaY < 0 ? 1.28 : 1 / 1.28;
      zoomAtPoint(factor, pt?.[0], pt?.[1]);
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, []);

  const patchConfig = (fn: (draft: ProjectConfig) => void) => {
    const next: ProjectConfig = JSON.parse(JSON.stringify(config));
    fn(next);
    onChange(next);
  };

  // Auto-update recommended tilt/azimuth defaults when latitude hemisphere flips
  const updateLocation = (lat: number, lon: number, tz?: string, centerIfZoomed = false) => {
    const clampedLat = Math.max(-75, Math.min(75, Number(lat.toFixed(3))));
    const clampedLon = Math.max(-180, Math.min(180, Number(lon.toFixed(3))));
    setTiltDeg(Number(Math.min(Math.max(Math.abs(clampedLat) * 0.85, 8.0), 45.0).toFixed(1)));
    setAzimuthDeg(clampedLat < 0 ? 180 : 0);
    patchConfig((d) => {
      d.project_meta.location.lat = clampedLat;
      d.project_meta.location.lon = clampedLon;
      if (tz) d.project_meta.location.timezone = tz;
    });
    if (centerIfZoomed) {
      const [sx, sy] = lonLatToSvg(clampedLon, clampedLat);
      setViewBox((prev) =>
        720 / prev.w > 1.05 ? clampViewBox({ x: sx - prev.w / 2, y: sy - prev.h / 2, w: prev.w, h: prev.h }) : prev
      );
    }
  };

  // Trigger profile preview whenever location/resource/load/outage settings change
  const previewKey = JSON.stringify({
    tmpl: config.project_meta.scenario_template,
    dt: config.project_meta.timestep_h,
    lat: loc.lat,
    lon: loc.lon,
    pv_path: config.loads.pv_profile_path,
    t_path: config.loads.temp_profile_path,
    l1_path: config.loads.tier1_critical_profile_path,
    peak: config.loads.synthetic_peak_kw,
    shares: config.loads.tier_shares,
    flex_en: config.scenario_flags.enable_flex_load,
    flex: config.loads.flex_load,
    aidc_en: config.scenario_flags.enable_aidc_physics,
    aidc: config.loads.aidc_params,
    eq_h: pvCfg.annual_eq_hours_target,
    outage: config.grid_reliability,
  });

  useEffect(() => {
    let alive = true;
    const timer = setTimeout(() => {
      setPreviewLoading(true);
      api
        .previewProfiles(config)
        .then((res) => {
          if (alive) setPreview(res);
        })
        .catch((err) => onNotify(`资源与负荷预分析失败: ${err.message}`))
        .finally(() => {
          if (alive) setPreviewLoading(false);
        });
    }, 250);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [previewKey]);

  const handleFetchWeather = async (forceRefresh = false) => {
    setWeatherLoading(true);
    try {
      const res = await api.fetchWeather({
        lat: loc.lat,
        lon: loc.lon,
        tilt_deg: tiltDeg,
        azimuth_deg: azimuthDeg,
        tracking_mode: trackingMode,
        system_loss_pct: systemLossPct,
        force_refresh: forceRefresh,
      });
      setWeatherInfo(res);
      patchConfig((d) => {
        d.loads.pv_profile_path = res.pv_csv_path;
        d.loads.temp_profile_path = res.temp_csv_path;
        d.assets_candidate.pv.annual_eq_hours_target = Math.round(res.annual_eq_hours);
        if (res.wind_csv_path) {
          d.assets_candidate.wind = d.assets_candidate.wind ?? {
            allow_sizing: false,
            unit_rated_kw: 2000,
            min_units: 0,
            max_units: 0,
            fixed_units: null,
            hub_height_m: 90,
            cut_in_ms: 3.0,
            rated_ms: 11.5,
            cut_out_ms: 25.0,
            mean_wind_ms: 6.8,
            capex_per_kw: 1150,
            om_pct_capex: 0.025,
            is_grid_forming_wind: false,
            wind_profile_path: null,
          };
          d.assets_candidate.wind.wind_profile_path = res.wind_csv_path;
          if (res.wind_mean_50m_ms != null) {
            d.assets_candidate.wind.mean_wind_ms = Number(res.wind_mean_50m_ms.toFixed(2));
          }
        }
      });
      onNotify(
        `已绑定 ${res.source} 8760h 光/风/温气象 · PV等效 ${res.annual_eq_hours}h · 50m均风 ${res.wind_mean_50m_ms ?? "-"} m/s`
      );
    } catch (e: any) {
      onNotify(`拉取气象失败: ${e.message}`);
    } finally {
      setWeatherLoading(false);
    }
  };

  const handleClearCustomWeather = () => {
    setWeatherInfo(null);
    patchConfig((d) => {
      d.loads.pv_profile_path = null;
      d.loads.temp_profile_path = null;
      if (d.assets_candidate.wind) d.assets_candidate.wind.wind_profile_path = null;
    });
    onNotify("已清除实测气象文件，恢复物理合成曲线");
  };

  const handleUploadCsv = async (kind: "load_t1" | "pv", file?: File) => {
    if (!file) return;
    try {
      const res = await api.uploadProfile(kind, file);
      patchConfig((d) => {
        if (kind === "pv") d.loads.pv_profile_path = res.path;
        else d.loads.tier1_critical_profile_path = res.path;
      });
      onNotify(`已上传 ${file.name} (${res.n_rows} 点)`);
    } catch (e: any) {
      onNotify(`CSV 上传失败: ${e.message}`);
    }
  };

  const handleMapMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    dragRef.current = {
      active: true,
      moved: false,
      startClientX: e.clientX,
      startClientY: e.clientY,
      startVb: viewBox,
    };
  };

  const handleMapMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const svg = e.currentTarget;
    if (dragRef.current.active) {
      const dxPx = e.clientX - dragRef.current.startClientX;
      const dyPx = e.clientY - dragRef.current.startClientY;
      if (Math.hypot(dxPx, dyPx) >= 4 && mapZoom > 1.01) {
        dragRef.current.moved = true;
        const rect = svg.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          const dxSvg = (dxPx / rect.width) * dragRef.current.startVb.w;
          const dySvg = (dyPx / rect.height) * dragRef.current.startVb.h;
          setViewBox(
            clampViewBox({
              x: dragRef.current.startVb.x - dxSvg,
              y: dragRef.current.startVb.y - dySvg,
              w: dragRef.current.startVb.w,
              h: dragRef.current.startVb.h,
            })
          );
        }
        return;
      }
    }
    const coord = getSvgLatLon(svg, e.clientX, e.clientY);
    if (coord) setHoverCoord([Number(coord[0].toFixed(2)), Number(coord[1].toFixed(2))]);
  };

  const handleMapMouseUp = (e: React.MouseEvent<SVGSVGElement>) => {
    const wasDrag = dragRef.current.moved;
    dragRef.current.active = false;
    dragRef.current.moved = false;
    if (wasDrag) return;
    const coord = getSvgLatLon(e.currentTarget, e.clientX, e.clientY);
    if (coord) updateLocation(coord[0], coord[1]);
  };

  const handleMapMouseLeave = () => {
    dragRef.current.active = false;
    dragRef.current.moved = false;
    setHoverCoord(null);
  };

  // DMap ECharts Heatmap Option
  const dmapOption = useMemo(() => {
    if (!preview) return {};
    const pts = preview.dmap[dmapType] || [];
    const vals = pts.map((p) => p[2]);
    const minV = vals.length ? Math.min(...vals) : 0;
    const maxV = vals.length ? Math.max(...vals) : 1;

    const palette =
      dmapType === "load_kw"
        ? ["#EFF6FF", "#93C5FD", "#3B82F6", "#1D4ED8", "#0F2E4D"]
        : dmapType === "pv_pu"
        ? ["#F8FAFC", "#FEF08A", "#FBBF24", "#EA580C", "#9A3412"]
        : dmapType === "wind_ms"
        ? ["#F0FDFA", "#99F6E4", "#2DD4BF", "#0D9488", "#115E59"]
        : ["#E0F2FE", "#BAE6FD", "#FDE68A", "#FB923C", "#DC2626"];

    const titleMap = {
      load_kw: "全年 365×24h 电力负荷数据地图 (kW)",
      pv_pu: "全年 365×24h 光伏单位出力数据地图 (p.u.)",
      temp_c: "全年 365×24h 环境温度数据地图 (°C)",
      wind_ms: "全年 365×24h 50m 高度参考风速数据地图 (m/s)",
    };

    return {
      backgroundColor: "#FFFFFF",
      animation: false,
      title: {
        text: titleMap[dmapType],
        left: 10,
        top: 6,
        textStyle: { fontSize: 12, fontWeight: "bold", color: "#0F2E4D" },
      },
      tooltip: {
        position: "top",
        formatter: (p: any) => {
          const [dIdx, hIdx, val] = p.value;
          const unit = dmapType === "load_kw" ? "kW" : dmapType === "pv_pu" ? "p.u." : dmapType === "wind_ms" ? "m/s" : "°C";
          return `第 ${dIdx + 1} 天 · ${String(hIdx).padStart(2, "0")}:00<br/><b>${val} ${unit}</b>`;
        },
      },
      grid: { left: 46, right: 78, top: 38, bottom: 28 },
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
        min: Number(minV.toFixed(2)),
        max: maxV <= minV ? minV + 1 : Number(maxV.toFixed(2)),
        calculable: true,
        orient: "vertical",
        right: 8,
        top: "center",
        itemHeight: 160,
        textStyle: { color: "#475569", fontSize: 10 },
        inRange: { color: palette },
      },
      series: [
        {
          type: "heatmap",
          data: pts,
          progressive: 0,
        },
      ],
    };
  }, [preview, dmapType]);

  // Monthly Peak/Mean Load + Solar PV Potential Chart
  const monthlyChartOption = useMemo(() => {
    if (!preview) return {};
    const mRows = preview.monthly;
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["月峰值负荷 (kW)", "月平均负荷 (kW)", "光伏月等效小时 (h)"],
        textStyle: { color: "#475569", fontSize: 11 },
      },
      grid: { left: 54, right: 48, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: mRows.map((r) => `${r.month}月`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      yAxis: [
        {
          type: "value",
          name: "kW",
          nameTextStyle: { color: "#64748B", fontSize: 10 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B", fontSize: 10 },
        },
        {
          type: "value",
          name: "PV h",
          nameTextStyle: { color: "#D97706", fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: "#D97706", fontSize: 10 },
        },
      ],
      series: [
        {
          name: "月峰值负荷 (kW)",
          type: "bar",
          data: mRows.map((r) => r.load_peak_kw),
          itemStyle: { color: "#93C5FD", borderRadius: [3, 3, 0, 0] },
        },
        {
          name: "月平均负荷 (kW)",
          type: "bar",
          data: mRows.map((r) => r.load_mean_kw),
          itemStyle: { color: "#1565A8", borderRadius: [3, 3, 0, 0] },
        },
        {
          name: "光伏月等效小时 (h)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 6,
          data: mRows.map((r) => r.pv_eq_hours),
          itemStyle: { color: "#F59E0B" },
          lineStyle: { width: 2.5, color: "#F59E0B" },
        },
      ],
    };
  }, [preview]);

  // Diurnal Weekday T1/T2/T3 Stacked vs Weekend Total + PV Mean
  const diurnalOption = useMemo(() => {
    if (!preview) return {};
    const d = preview.diurnal;
    return {
      backgroundColor: "#FFFFFF",
      tooltip: { trigger: "axis" },
      legend: {
        data: ["工作日 T1", "工作日 T2", "工作日 T3", "周末总负荷", "平均光伏(p.u.)"],
        textStyle: { color: "#475569", fontSize: 11 },
      },
      grid: { left: 54, right: 48, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: d.hours.map((h) => `${String(h).padStart(2, "0")}:00`),
        axisLine: { lineStyle: { color: "#CBD5E1" } },
        axisLabel: { color: "#64748B", fontSize: 10, interval: 2 },
      },
      yAxis: [
        {
          type: "value",
          name: "kW",
          nameTextStyle: { color: "#64748B", fontSize: 10 },
          splitLine: { lineStyle: { color: "#E2E8F0" } },
          axisLabel: { color: "#64748B", fontSize: 10 },
        },
        {
          type: "value",
          name: "p.u.",
          min: 0,
          max: 1,
          nameTextStyle: { color: "#D97706", fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: "#D97706", fontSize: 10 },
        },
      ],
      series: [
        {
          name: "工作日 T1",
          type: "line",
          stack: "wkday",
          symbol: "none",
          areaStyle: { opacity: 0.65 },
          data: d.weekday_t1,
          itemStyle: { color: "#1565A8" },
        },
        {
          name: "工作日 T2",
          type: "line",
          stack: "wkday",
          symbol: "none",
          areaStyle: { opacity: 0.55 },
          data: d.weekday_t2,
          itemStyle: { color: "#38BDF8" },
        },
        {
          name: "工作日 T3",
          type: "line",
          stack: "wkday",
          symbol: "none",
          areaStyle: { opacity: 0.45 },
          data: d.weekday_t3,
          itemStyle: { color: "#94A3B8" },
        },
        {
          name: "周末总负荷",
          type: "line",
          symbol: "none",
          lineStyle: { width: 2, type: "dashed", color: "#0F172A" },
          data: d.weekend_total,
          itemStyle: { color: "#0F172A" },
        },
        {
          name: "平均光伏(p.u.)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbol: "none",
          lineStyle: { width: 2, type: "dotted", color: "#F59E0B" },
          data: d.pv_pu_mean,
          itemStyle: { color: "#F59E0B" },
        },
      ],
    };
  }, [preview]);

  const [pinX, pinY] = lonLatToSvg(loc.lon, loc.lat);
  const k = preview?.kpis;
  const hasRealWeather = Boolean(config.loads.pv_profile_path);

  return (
    <div className="space-y-4">
      {/* Top 12-Col Site & Map Workspace */}
      <div className="grid grid-cols-12 gap-4 items-stretch">
        {/* Left 5 Cols: Site Coordinates & Satellite Weather Fetcher */}
        <div className="col-span-12 xl:col-span-5 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-2.5 border-b border-[#DCE4EE] bg-[#F8FAFC] flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold text-[#0F2E4D]">
              <Globe className="w-4 h-4 text-[#1565A8]" />
              <span>项目选址与全球卫星气象资源</span>
            </div>
            {weatherInfo ? (
              <span className="text-[10.5px] font-semibold px-2 py-0.5 rounded bg-emerald-50 text-[#0D9468] border border-emerald-200">
                {weatherInfo.source} {weatherInfo.cached ? "(缓存)" : ""}
              </span>
            ) : hasRealWeather ? (
              <span className="text-[10.5px] font-semibold px-2 py-0.5 rounded bg-sky-50 text-[#1565A8] border border-sky-200">
                已挂载实测 CSV
              </span>
            ) : (
              <span className="text-[10.5px] font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                物理合成气象
              </span>
            )}
          </div>

          <div className="p-4 space-y-3 text-xs flex-1">
            {/* Global Quick Presets */}
            <div>
              <div className="text-[11px] font-semibold text-slate-500 mb-1.5">典型工程站点快速定位</div>
              <div className="flex flex-wrap gap-1.5">
                {SITE_PRESETS.map((p) => {
                  const active =
                    Math.abs(loc.lat - p.lat) < 0.15 && Math.abs(loc.lon - p.lon) < 0.15;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      data-testid={`preset-site-${p.id}`}
                      onClick={() => updateLocation(p.lat, p.lon, p.tz, true)}
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md border text-[11px] font-medium transition ${
                        active
                          ? "bg-[#1565A8] border-[#1565A8] text-white shadow-sm"
                          : "bg-[#F8FAFC] border-slate-200 text-slate-700 hover:bg-sky-50"
                      }`}
                    >
                      <MapPin className="w-3 h-3" />
                      {p.name}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Coordinate Inputs */}
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">纬度 Lat (°)</label>
                <input
                  type="number"
                  step={0.01}
                  value={loc.lat}
                  onChange={(e) => updateLocation(Number(e.target.value) || 0, loc.lon)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono text-slate-900"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">经度 Lon (°)</label>
                <input
                  type="number"
                  step={0.01}
                  value={loc.lon}
                  onChange={(e) => updateLocation(loc.lat, Number(e.target.value) || 0)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono text-slate-900"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">时区 Timezone</label>
                <input
                  type="text"
                  value={loc.timezone}
                  onChange={(e) =>
                    patchConfig((d) => {
                      d.project_meta.location.timezone = e.target.value;
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono text-slate-900"
                />
              </div>
            </div>

            {/* Array Geometry */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">跟踪方式</label>
                <select
                  value={trackingMode}
                  onChange={(e) => setTrackingMode(e.target.value as "fixed" | "single_axis")}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-slate-900"
                >
                  <option value="fixed">固定倾角</option>
                  <option value="single_axis">单轴跟踪</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">倾角 Tilt (°)</label>
                <input
                  type="number"
                  step={0.5}
                  disabled={trackingMode === "single_axis"}
                  value={tiltDeg}
                  onChange={(e) => setTiltDeg(Number(e.target.value) || 0)}
                  className="w-full rounded-lg border border-slate-300 px-2 py-1.5 font-mono text-slate-900 disabled:bg-slate-100"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">方位 Azimuth (°)</label>
                <input
                  type="number"
                  step={5}
                  disabled={trackingMode === "single_axis"}
                  value={azimuthDeg}
                  onChange={(e) => setAzimuthDeg(Number(e.target.value) || 0)}
                  className="w-full rounded-lg border border-slate-300 px-2 py-1.5 font-mono text-slate-900 disabled:bg-slate-100"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">系统损耗 (%)</label>
                <input
                  type="number"
                  step={0.5}
                  value={systemLossPct}
                  onChange={(e) => setSystemLossPct(Number(e.target.value) || 14)}
                  className="w-full rounded-lg border border-slate-300 px-2 py-1.5 font-mono text-slate-900"
                />
              </div>
            </div>

            {/* Primary Action Buttons */}
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                type="button"
                data-testid="fetch-weather-btn"
                disabled={weatherLoading}
                onClick={() => handleFetchWeather(false)}
                className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] disabled:opacity-60 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition"
              >
                {weatherLoading ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <CloudSun className="w-3.5 h-3.5" />
                )}
                <span>{weatherLoading ? "正在请求卫星气象..." : "在线拉取真实气象 (PVGIS / NASA POWER)"}</span>
              </button>

              {(config.loads.pv_profile_path || config.loads.temp_profile_path) && (
                <button
                  type="button"
                  onClick={handleClearCustomWeather}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-2 text-[11px] font-medium text-slate-700"
                >
                  <RotateCcw className="w-3 h-3" />
                  清除实测气象(恢复合成)
                </button>
              )}
            </div>

            {/* Weather Fetch Summary or Fallback Notice */}
            {weatherInfo && (
              <div
                data-testid="weather-source-banner"
                className="rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-[11px] text-emerald-900 flex flex-wrap items-center justify-between gap-2"
              >
                <span>
                  源: <b>{weatherInfo.source}</b> · 年斜面辐照 <b>{weatherInfo.annual_poa_kwh_m2} kWh/m²</b>
                </span>
                <span className="font-mono">
                  日均 {weatherInfo.avg_daily_poa_kwh_m2} kWh/m²/d · 等效 {weatherInfo.annual_eq_hours} h · 50m均风 {weatherInfo.wind_mean_50m_ms ?? "-"} m/s
                </span>
              </div>
            )}

            {/* Quick Custom CSV Upload Strip */}
            <div className="pt-2 border-t border-slate-200 flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="text-slate-500">或直接导入现场 8760h / 35040点实测 CSV:</span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => loadUploadRef.current?.click()}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-[#F8FAFC] hover:bg-slate-100 text-slate-700 font-medium"
                >
                  <FileUp className="w-3 h-3 text-[#1565A8]" /> 上传 Load T1 CSV
                </button>
                <input
                  ref={loadUploadRef}
                  type="file"
                  accept=".csv"
                  className="hidden"
                  onChange={(e) => handleUploadCsv("load_t1", e.target.files?.[0])}
                />
                <button
                  type="button"
                  onClick={() => pvUploadRef.current?.click()}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-[#F8FAFC] hover:bg-slate-100 text-slate-700 font-medium"
                >
                  <FileUp className="w-3 h-3 text-amber-600" /> 上传 PV p.u. CSV
                </button>
                <input
                  ref={pvUploadRef}
                  type="file"
                  accept=".csv"
                  className="hidden"
                  onChange={(e) => handleUploadCsv("pv", e.target.files?.[0])}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Right 7 Cols: Interactive Zoomable Equirectangular World Coordinate Picker */}
        <div className="col-span-12 xl:col-span-7 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-2 border-b border-[#DCE4EE] bg-[#F8FAFC] flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 font-bold text-[#0F2E4D]">
              <Crosshair className="w-4 h-4 text-[#1565A8]" />
              <span>全球经纬度交互选址地图 (点击落点 · 滚轮缩放 · 拖拽平移)</span>
            </div>
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
              {hoverCoord && (
                <span className="text-sky-700 bg-sky-50 px-2 py-0.5 rounded border border-sky-200">
                  鼠标 {hoverCoord[0].toFixed(2)}°, {hoverCoord[1].toFixed(2)}°
                </span>
              )}
              <span className="text-slate-700 font-semibold">
                落点 {loc.lat.toFixed(3)}°, {loc.lon.toFixed(3)}°
              </span>
            </div>
          </div>

          {/* Map Zoom & Region Controls Toolbar */}
          <div className="px-3 py-1.5 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                data-testid="map-zoom-in"
                onClick={() => zoomAtPoint(1.5)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-[#F8FAFC] hover:bg-sky-50 text-slate-800 font-semibold transition"
              >
                <ZoomIn className="w-3.5 h-3.5 text-[#1565A8]" /> 放大
              </button>
              <button
                type="button"
                data-testid="map-zoom-out"
                onClick={() => zoomAtPoint(1 / 1.5)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-[#F8FAFC] hover:bg-sky-50 text-slate-800 font-semibold transition"
              >
                <ZoomOut className="w-3.5 h-3.5 text-[#1565A8]" /> 缩小
              </button>
              <button
                type="button"
                data-testid="map-focus-apac"
                onClick={() => setViewBox(APAC_VB)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold transition"
              >
                <Compass className="w-3.5 h-3.5" /> 聚焦东南亚/日本
              </button>
              <button
                type="button"
                data-testid="map-zoom-reset"
                onClick={() => setViewBox(FULL_VB)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 font-medium transition"
              >
                <Maximize2 className="w-3 h-3" /> 全球 1×
              </button>
            </div>
            <div className="flex items-center gap-2">
              <span
                data-testid="map-zoom-badge"
                className="font-mono font-bold px-2 py-0.5 rounded bg-[#EFF6FF] text-[#1565A8] border border-sky-200"
              >
                {mapZoom.toFixed(1)}×
              </span>
              <span className="text-slate-400 hidden sm:inline">
                {mapZoom > 1.05 ? "按住左键拖拽平移" : "放大后可精细点击岛屿/园区"}
              </span>
            </div>
          </div>

          <div className="p-3 bg-[#F8FAFC] flex-1 flex items-center justify-center">
            <svg
              ref={svgRef}
              data-testid="world-map-svg"
              viewBox={`${viewBox.x} ${viewBox.y} ${viewBox.w} ${viewBox.h}`}
              preserveAspectRatio="xMidYMid meet"
              onMouseDown={handleMapMouseDown}
              onMouseMove={handleMapMouseMove}
              onMouseUp={handleMapMouseUp}
              onMouseLeave={handleMapMouseLeave}
              className="aspect-[2/1] w-full max-w-[660px] h-auto rounded-lg border border-[#DCE4EE] bg-[#EEF5FC] cursor-crosshair select-none block"
            >
              <rect x={0} y={0} width={720} height={360} fill="#EEF5FC" />
              {/* Primary 30 deg Graticule */}
              {[-150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150].map((lon) => {
                const [x] = lonLatToSvg(lon, 0);
                return (
                  <line
                    key={`lon-${lon}`}
                    x1={x}
                    y1={0}
                    x2={x}
                    y2={360}
                    stroke="#D6E4F2"
                    strokeWidth={(lon === 0 ? 1.2 : 0.7) * invZ}
                  />
                );
              })}
              {[-60, -30, 0, 30, 60].map((lat) => {
                const [, y] = lonLatToSvg(0, lat);
                return (
                  <line
                    key={`lat-${lat}`}
                    x1={0}
                    y1={y}
                    x2={720}
                    y2={y}
                    stroke={lat === 0 ? "#93C5FD" : "#D6E4F2"}
                    strokeDasharray={lat === 0 ? `${5 * invZ} ${4 * invZ}` : undefined}
                    strokeWidth={(lat === 0 ? 1.2 : 0.7) * invZ}
                  />
                );
              })}
              {/* Fine 10 deg Graticule when zoomed >= 2.5x */}
              {mapZoom >= 2.5 && (
                <>
                  {Array.from({ length: 35 }, (_, i) => -170 + i * 10)
                    .filter((lon) => lon % 30 !== 0)
                    .map((lon) => {
                      const [x] = lonLatToSvg(lon, 0);
                      return (
                        <line
                          key={`flon-${lon}`}
                          x1={x}
                          y1={0}
                          x2={x}
                          y2={360}
                          stroke="#E2ECF7"
                          strokeWidth={0.45 * invZ}
                        />
                      );
                    })}
                  {Array.from({ length: 17 }, (_, i) => -80 + i * 10)
                    .filter((lat) => lat % 30 !== 0)
                    .map((lat) => {
                      const [, y] = lonLatToSvg(0, lat);
                      return (
                        <line
                          key={`flat-${lat}`}
                          x1={0}
                          y1={y}
                          x2={720}
                          y2={y}
                          stroke="#E2ECF7"
                          strokeWidth={0.45 * invZ}
                        />
                      );
                    })}
                </>
              )}
              {/* Tropics +/-23.5 deg */}
              {[-23.5, 23.5].map((lat) => {
                const [, y] = lonLatToSvg(0, lat);
                return (
                  <line
                    key={`tr-${lat}`}
                    x1={0}
                    y1={y}
                    x2={720}
                    y2={y}
                    stroke="#FDE68A"
                    strokeDasharray={`${3 * invZ} ${4 * invZ}`}
                    strokeWidth={1.0 * invZ}
                  />
                );
              })}

              {/* Continent Polygons */}
              {WORLD_CONTINENT_POLYGONS.map((poly, idx) => {
                const pts = poly
                  .map(([lon, lat]) => {
                    const [px, py] = lonLatToSvg(lon, lat);
                    return `${px},${py}`;
                  })
                  .join(" ");
                return (
                  <polygon
                    key={idx}
                    points={pts}
                    fill="#DCE7D8"
                    stroke="#9FB59B"
                    strokeWidth={1.0 * invZ}
                  />
                );
              })}

              {/* Preset Pins (scaled smoothly with 1/zoom) */}
              {SITE_PRESETS.map((p) => {
                const [px, py] = lonLatToSvg(p.lon, p.lat);
                const dxBase = p.id === "hcmc" || p.id === "bangkok" || p.id === "yangon" ? -34 : p.id === "kl" ? -28 : 5;
                const dyBase = p.id === "kl" || p.id === "jakarta" ? 8 : p.id === "phnompenh" ? -4 : 3;
                return (
                  <g key={p.id} style={{ pointerEvents: "none" }}>
                    <circle cx={px} cy={py} r={2.8 * invZ} fill="#1565A8" opacity={0.85} />
                    <text
                      x={px + dxBase * invZ}
                      y={py + dyBase * invZ}
                      fontSize={7.5 * invZ}
                      fill="#1E3A5F"
                      fontWeight={600}
                    >
                      {p.name}
                    </text>
                  </g>
                );
              })}

              {/* Hover Cursor Guide */}
              {hoverCoord && (() => {
                const [hx, hy] = lonLatToSvg(hoverCoord[1], hoverCoord[0]);
                return (
                  <g style={{ pointerEvents: "none" }}>
                    <line
                      x1={hx}
                      y1={0}
                      x2={hx}
                      y2={360}
                      stroke="#1565A8"
                      strokeOpacity={0.28}
                      strokeWidth={1.0 * invZ}
                      strokeDasharray={`${2 * invZ} ${3 * invZ}`}
                    />
                    <line
                      x1={0}
                      y1={hy}
                      x2={720}
                      y2={hy}
                      stroke="#1565A8"
                      strokeOpacity={0.28}
                      strokeWidth={1.0 * invZ}
                      strokeDasharray={`${2 * invZ} ${3 * invZ}`}
                    />
                  </g>
                );
              })()}

              {/* Active Target Crosshair */}
              <g style={{ pointerEvents: "none" }}>
                <line
                  x1={pinX}
                  y1={0}
                  x2={pinX}
                  y2={360}
                  stroke="#0D9468"
                  strokeOpacity={0.35}
                  strokeWidth={1.0 * invZ}
                  strokeDasharray={`${3 * invZ} ${3 * invZ}`}
                />
                <line
                  x1={0}
                  y1={pinY}
                  x2={720}
                  y2={pinY}
                  stroke="#0D9468"
                  strokeOpacity={0.35}
                  strokeWidth={1.0 * invZ}
                  strokeDasharray={`${3 * invZ} ${3 * invZ}`}
                />
                <circle
                  cx={pinX}
                  cy={pinY}
                  r={10 * invZ}
                  fill="#0D9468"
                  fillOpacity={0.18}
                  stroke="#0D9468"
                  strokeWidth={1.5 * invZ}
                />
                <circle cx={pinX} cy={pinY} r={4 * invZ} fill="#DC2626" stroke="#FFFFFF" strokeWidth={1.5 * invZ} />
              </g>
            </svg>
          </div>
        </div>
      </div>

      {/* 5-Card Resource & Load KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <ResourceKpiCard
          title="年总用电量 & 负荷率"
          value={k ? `${k.annual_load_mwh.toLocaleString()} MWh` : "-"}
          sub={k ? `负荷率 LF ${k.load_factor_pct}%${k.flex_annual_mwh > 0 ? ` (含柔荷 ${k.flex_annual_mwh} MWh)` : ""}` : "计算中..."}
          accent="text-[#1565A8]"
          border="border-t-[#1565A8]"
        />
        <ResourceKpiCard
          title="负荷峰值 / 均值"
          value={k ? `${k.peak_load_kw.toLocaleString()} kW` : "-"}
          sub={k ? `均值 ${k.mean_load_kw.toLocaleString()} kW · 谷值 ${k.min_load_kw.toLocaleString()} kW` : "-"}
          accent="text-[#0F2E4D]"
          border="border-t-slate-600"
        />
        <ResourceKpiCard
          title="光风资源 (PV / 50m风速)"
          value={k ? `${k.pv_annual_eq_hours.toLocaleString()}h · ${k.wind_mean_ms ?? "-"}m/s` : "-"}
          sub={weatherInfo ? `${weatherInfo.source}` : k?.has_custom_pv_csv ? "实测气象 CSV 已加载" : "物理合成光风曲线"}
          accent="text-amber-700"
          border="border-t-amber-500"
        />
        <ResourceKpiCard
          title={config.scenario_flags.enable_aidc_physics ? "气温区间 & 动态 PUE" : "场地环境温度范围"}
          value={k ? `${k.temp_mean_c}°C (${k.temp_min_c}~${k.temp_max_c}°C)` : "-"}
          sub={
            config.scenario_flags.enable_aidc_physics && k
              ? `动态 PUE 均值 ${k.pue_mean} · 峰值 ${k.pue_max}`
              : "用于热衰与电池日历老化"
          }
          accent="text-cyan-700"
          border="border-t-cyan-600"
          icon={<Thermometer className="w-3.5 h-3.5 text-cyan-600" />}
        />
        <ResourceKpiCard
          title="电网停电可靠性基线"
          value={k ? `${k.outage_events_count} 次/年` : "-"}
          sub={k ? `全年累计停电 ${k.outage_total_hours} h (${config.grid_reliability.outage_mode})` : "-"}
          accent="text-rose-700"
          border="border-t-rose-500"
          icon={<Zap className="w-3.5 h-3.5 text-rose-500" />}
        />
      </div>

      {/* Full-Year 365x24h HOMER Data Map (Pre-Simulation) */}
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2 text-xs">
          <div>
            <span className="font-bold text-[#0F2E4D]">仿真前全年 365×24h 资源与负荷数据地图 (HOMER DMap)</span>
            <span className="ml-2 text-[11px] text-slate-500">横轴 1~365 天 · 纵轴 00~23 时，一眼识别昼夜峰谷与季节性错配</span>
          </div>
          <div className="flex items-center gap-1.5">
            {(
              [
                ["load_kw", "总负荷 (kW)"],
                ["pv_pu", "光伏出力 (p.u.)"],
                ["wind_ms", "风速 (50m m/s)"],
                ["temp_c", "环境温度 (°C)"],
              ] as const
            ).map(([key, lbl]) => (
              <button
                key={key}
                type="button"
                data-testid={`preview-dmap-${key}`}
                onClick={() => setDmapType(key)}
                className={`px-3 py-1 rounded-md font-medium transition ${
                  dmapType === key
                    ? "bg-[#1565A8] text-white shadow-sm"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {lbl}
              </button>
            ))}
            {previewLoading && <span className="text-[#1565A8] font-medium ml-1">刷新中...</span>}
          </div>
        </div>
        <EChartBox option={dmapOption} height={300} />
      </div>

      {/* Bottom Split: Monthly Summary + Weekday vs Weekend Diurnal Curve */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-6 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-bold text-[#0F2E4D]">1~12 月负荷峰值/均值与光伏月度发电潜力</h3>
            <span className="text-[11px] text-slate-500">季节性供需剪刀差预判</span>
          </div>
          <EChartBox option={monthlyChartOption} height={290} />
        </div>
        <div className="lg:col-span-6 rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-bold text-[#0F2E4D]">工作日 vs 周末 24h 典型负荷日型曲线 (含分级负荷与光伏曲线)</h3>
            <span className="text-[11px] text-slate-500">日内削峰与微网调峰空间</span>
          </div>
          <EChartBox option={diurnalOption} height={290} />
        </div>
      </div>
    </div>
  );
};

const ResourceKpiCard: React.FC<{
  title: string;
  value: string;
  sub: string;
  border: string;
  accent: string;
  icon?: React.ReactNode;
}> = ({ title, value, sub, border, accent, icon }) => (
  <div className={`rounded-xl border border-[#DCE4EE] border-t-4 ${border} bg-white p-3.5 shadow-sm`}>
    <div className="flex items-center justify-between text-[11px] font-medium text-slate-500">
      <span>{title}</span>
      {icon}
    </div>
    <div className={`text-base font-bold font-mono tabular-nums mt-1 ${accent}`}>{value}</div>
    <div className="text-[11px] text-slate-500 mt-0.5 truncate" title={sub}>
      {sub}
    </div>
  </div>
);
