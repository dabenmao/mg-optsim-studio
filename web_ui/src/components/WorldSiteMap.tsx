import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Compass, Crosshair, Layers, LocateFixed, Maximize2, ZoomIn, ZoomOut } from "lucide-react";

export interface MapPresetSite {
  id: string;
  name: string;
  lat: number;
  lon: number;
  tz: string;
}

interface WorldSiteMapProps {
  lat: number;
  lon: number;
  presets: MapPresetSite[];
  onSelectLocation: (lat: number, lon: number, tz?: string) => void;
}

type BasemapId = "standard" | "satellite" | "osm";

function normalizeLon(lng: number): number {
  const wrapped = ((((lng + 180) % 360) + 360) % 360) - 180;
  return wrapped === -180 && lng > 0 ? 180 : wrapped;
}

function clampLat(lat: number): number {
  return Math.max(-75, Math.min(75, lat));
}

function createBasemapLayer(id: BasemapId): L.Layer {
  if (id === "satellite") {
    return L.layerGroup([
      L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        {
          maxZoom: 18,
          attribution: "Tiles &copy; Esri &mdash; World Imagery",
        }
      ),
      L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
        {
          maxZoom: 18,
          opacity: 0.9,
        }
      ),
    ]);
  }
  if (id === "osm") {
    return L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    });
  }
  return L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      maxZoom: 18,
      attribution: "Tiles &copy; Esri &mdash; World Street Map",
    }
  );
}

const TARGET_ICON = L.divIcon({
  className: "mg-target-pin",
  iconSize: [28, 28],
  iconAnchor: [14, 14],
  html: `<svg width="28" height="28" viewBox="0 0 28 28" xmlns="http://www.w3.org/2000/svg">
    <circle cx="14" cy="14" r="12" fill="#0D9468" fill-opacity="0.18" stroke="#0D9468" stroke-width="2"/>
    <line x1="14" y1="0" x2="14" y2="8" stroke="#0D9468" stroke-width="1.6"/>
    <line x1="14" y1="20" x2="14" y2="28" stroke="#0D9468" stroke-width="1.6"/>
    <line x1="0" y1="14" x2="8" y2="14" stroke="#0D9468" stroke-width="1.6"/>
    <line x1="20" y1="14" x2="28" y2="14" stroke="#0D9468" stroke-width="1.6"/>
    <circle cx="14" cy="14" r="4.5" fill="#DC2626" stroke="#FFFFFF" stroke-width="2"/>
  </svg>`,
});

export const WorldSiteMap: React.FC<WorldSiteMapProps> = ({
  lat,
  lon,
  presets,
  onSelectLocation,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.Marker | null>(null);
  const basemapLayerRef = useRef<L.Layer | null>(null);
  const onSelectRef = useRef(onSelectLocation);
  onSelectRef.current = onSelectLocation;

  const [basemap, setBasemap] = useState<BasemapId>("standard");
  const [zoom, setZoom] = useState<number>(4);
  const [hoverCoord, setHoverCoord] = useState<[number, number] | null>(null);

  // Initialize Leaflet map once
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const map = L.map(el, {
      center: [lat, lon],
      zoom: 4,
      minZoom: 2,
      maxZoom: 18,
      zoomControl: false,
      worldCopyJump: true,
      maxBounds: [
        [-85, -180],
        [85, 180],
      ],
      maxBoundsViscosity: 0.85,
    });

    const initialLayer = createBasemapLayer("standard");
    initialLayer.addTo(map);
    basemapLayerRef.current = initialLayer;

    const targetMarker = L.marker([lat, lon], {
      draggable: true,
      icon: TARGET_ICON,
      zIndexOffset: 1000,
    }).addTo(map);

    targetMarker.on("dragend", () => {
      const pos = targetMarker.getLatLng();
      onSelectRef.current(clampLat(pos.lat), normalizeLon(pos.lng));
    });

    presets.forEach((p) => {
      const dot = L.circleMarker([p.lat, p.lon], {
        radius: 5,
        color: "#1565A8",
        weight: 2,
        fillColor: "#FFFFFF",
        fillOpacity: 0.95,
      }).addTo(map);
      dot.bindTooltip(p.name, { direction: "top", offset: [0, -6] });
      dot.on("click", (e) => {
        L.DomEvent.stopPropagation(e);
        onSelectRef.current(p.lat, p.lon, p.tz);
      });
    });

    map.on("click", (e: L.LeafletMouseEvent) => {
      onSelectRef.current(clampLat(e.latlng.lat), normalizeLon(e.latlng.lng));
    });

    map.on("mousemove", (e: L.LeafletMouseEvent) => {
      setHoverCoord([
        Number(clampLat(e.latlng.lat).toFixed(3)),
        Number(normalizeLon(e.latlng.lng).toFixed(3)),
      ]);
    });

    map.on("mouseout", () => setHoverCoord(null));
    map.on("zoomend", () => setZoom(map.getZoom()));

    const ro = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
    });
    ro.observe(el);

    mapRef.current = map;
    markerRef.current = targetMarker;

    return () => {
      ro.disconnect();
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
      basemapLayerRef.current = null;
    };
  }, []);

  // Switch basemap layer cleanly
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (basemapLayerRef.current) {
      map.removeLayer(basemapLayerRef.current);
    }
    const nextLayer = createBasemapLayer(basemap);
    nextLayer.addTo(map);
    basemapLayerRef.current = nextLayer;
  }, [basemap]);

  // Keep target marker & viewport synced with external lat/lon changes (inputs, preset buttons)
  useEffect(() => {
    const map = mapRef.current;
    const marker = markerRef.current;
    if (!map || !marker) return;

    const current = marker.getLatLng();
    if (Math.abs(current.lat - lat) > 1e-4 || Math.abs(current.lng - lon) > 1e-4) {
      marker.setLatLng([lat, lon]);
      if (!map.getBounds().pad(-0.12).contains([lat, lon])) {
        map.panTo([lat, lon], { animate: true, duration: 0.35 });
      }
    }
  }, [lat, lon]);

  const handleZoomIn = () => {
    mapRef.current?.zoomIn();
  };

  const handleZoomOut = () => {
    mapRef.current?.zoomOut();
  };

  const handleFocusApac = () => {
    mapRef.current?.fitBounds(
      [
        [-11, 90],
        [46, 148],
      ],
      { padding: [16, 16] }
    );
  };

  const handleCenterPin = () => {
    const map = mapRef.current;
    if (!map) return;
    map.setView([lat, lon], Math.max(map.getZoom(), 10), { animate: true });
  };

  const handleResetGlobal = () => {
    mapRef.current?.setView([20, 105], 2, { animate: true });
  };

  return (
    <div className="col-span-12 xl:col-span-7 rounded-xl border border-[#DCE4EE] bg-white shadow-sm overflow-hidden flex flex-col">
      <div className="px-4 py-2 border-b border-[#DCE4EE] bg-[#F8FAFC] flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 font-bold text-[#0F2E4D]">
          <Crosshair className="w-4 h-4 text-[#1565A8]" />
          <span>全球标准地图交互选址 (WGS-84 · 点击落点 · 滚轮缩放 · 拖拽红点精调)</span>
        </div>
        <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
          {hoverCoord && (
            <span className="text-sky-700 bg-sky-50 px-2 py-0.5 rounded border border-sky-200">
              鼠标 {hoverCoord[0].toFixed(3)}°, {hoverCoord[1].toFixed(3)}°
            </span>
          )}
          <span className="text-slate-700 font-semibold">
            落点 {lat.toFixed(3)}°, {lon.toFixed(3)}°
          </span>
        </div>
      </div>

      {/* Zoom + Region + Basemap Layer Toolbar */}
      <div className="px-3 py-1.5 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            data-testid="map-zoom-in"
            onClick={handleZoomIn}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-[#F8FAFC] hover:bg-sky-50 text-slate-800 font-semibold transition"
          >
            <ZoomIn className="w-3.5 h-3.5 text-[#1565A8]" /> 放大
          </button>
          <button
            type="button"
            data-testid="map-zoom-out"
            onClick={handleZoomOut}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-[#F8FAFC] hover:bg-sky-50 text-slate-800 font-semibold transition"
          >
            <ZoomOut className="w-3.5 h-3.5 text-[#1565A8]" /> 缩小
          </button>
          <button
            type="button"
            data-testid="map-focus-apac"
            onClick={handleFocusApac}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold transition"
          >
            <Compass className="w-3.5 h-3.5" /> 聚焦东南亚/日本
          </button>
          <button
            type="button"
            data-testid="map-center-pin"
            onClick={handleCenterPin}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-sky-200 bg-sky-50 hover:bg-sky-100 text-[#1565A8] font-semibold transition"
            title="放大至园区街道级查看已选点位"
          >
            <LocateFixed className="w-3.5 h-3.5" /> 定位园区 (Z10+)
          </button>
          <button
            type="button"
            data-testid="map-zoom-reset"
            onClick={handleResetGlobal}
            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 font-medium transition"
          >
            <Maximize2 className="w-3 h-3" /> 全球全景
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <div className="inline-flex items-center rounded border border-slate-200 bg-[#F1F5F9] p-0.5">
            <Layers className="w-3 h-3 text-slate-500 mx-1" />
            {(
              [
                ["standard", "标准地图"],
                ["satellite", "高清卫星"],
                ["osm", "OSM街道"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                data-testid={`basemap-${id}`}
                onClick={() => setBasemap(id)}
                className={`px-2 py-0.5 rounded font-medium transition ${
                  basemap === id
                    ? "bg-[#1565A8] text-white shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <span
            data-testid="map-zoom-badge"
            className="font-mono font-bold px-2 py-0.5 rounded bg-[#EFF6FF] text-[#1565A8] border border-sky-200"
          >
            Z{zoom}
          </span>
        </div>
      </div>

      {/* Real Leaflet Interactive Map Canvas */}
      <div className="p-2.5 bg-[#F8FAFC] flex-1 flex flex-col">
        <div
          ref={containerRef}
          data-testid="world-map-canvas"
          className="h-[360px] xl:h-[395px] w-full rounded-lg border border-[#DCE4EE] overflow-hidden relative z-0"
        />
      </div>
    </div>
  );
};
