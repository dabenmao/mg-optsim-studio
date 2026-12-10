"""Real solar & ambient temperature resource fetcher (PVGIS v5.2 / NASA POWER + physical fallback)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import httpx
import numpy as np
import pandas as pd

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE_DIR = PROJECT_ROOT / "outputs" / "weather_cache"
DEFAULT_UPLOADS_DIR = PROJECT_ROOT / "outputs" / "web_uploads"


def _default_geometry(
    lat: float, tilt_deg: Optional[float], azimuth_deg: Optional[float]
) -> Tuple[float, float]:
    t_deg = (
        round(min(max(abs(lat) * 0.85, 8.0), 45.0), 1)
        if tilt_deg is None
        else round(float(tilt_deg), 1)
    )
    a_deg = (180.0 if lat < 0 else 0.0) if azimuth_deg is None else round(float(azimuth_deg), 1)
    return t_deg, a_deg


def _solar_elevation_cos(lat: float, doy: np.ndarray, hod: np.ndarray) -> np.ndarray:
    """Compute cosine of solar zenith angle (= sin of solar altitude) for day-of-year & local hour."""
    lat_r = math.radians(lat)
    decl = np.radians(23.44 * np.sin(2.0 * math.pi * (doy - 81.0) / 365.0))
    hour_angle = np.radians(15.0 * (hod - 12.0))
    cos_zenith = np.sin(lat_r) * np.sin(decl) + np.cos(lat_r) * np.cos(decl) * np.cos(hour_angle)
    return np.maximum(0.0, cos_zenith)


def _poa_and_pv_from_ghi(
    ghi_wm2: np.ndarray,
    temp_c: np.ndarray,
    lat: float,
    tilt_deg: float,
    azimuth_deg: float,
    tracking_mode: Literal["fixed", "single_axis"],
    system_loss_pct: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Transpose GHI (W/m2) to POA irradiance and PV per-unit output (8760 steps)."""
    hours = np.arange(8760, dtype=np.float64)
    doy = np.floor(hours / 24.0) + 1.0
    hod = hours % 24.0

    sin_alt = _solar_elevation_cos(lat, doy, hod)
    daylight = sin_alt > 0.02

    # Transposition gain from horizontal to tilted/tracking plane
    opt_tilt = min(max(abs(lat) * 0.85, 8.0), 45.0)
    az_opt = 180.0 if lat < 0 else 0.0
    az_diff = math.radians(azimuth_deg - az_opt)
    tilt_eff = max(0.0, 1.0 + 0.14 * math.cos(az_diff) * (1.0 - abs(tilt_deg - opt_tilt) / 55.0))

    if tracking_mode == "single_axis":
        # Single-axis tracker boosts morning/afternoon shoulders smoothly
        shoulder = 1.0 + 0.24 * np.sqrt(np.maximum(0.0, 1.0 - sin_alt ** 2))
        trans_factor = np.where(daylight, np.clip(1.08 * shoulder, 0.9, 1.45), 0.0)
    else:
        # Winter tilt gain vs summer flatten
        season_tilt = 1.0 + 0.16 * (tilt_deg / 35.0) * (1.0 - 0.55 * sin_alt)
        trans_factor = np.where(daylight, np.clip(tilt_eff * season_tilt, 0.80, 1.38), 0.0)

    poa_wm2 = np.clip(np.where(daylight, ghi_wm2 * trans_factor, 0.0), 0.0, 1300.0)

    # NOCT thermal model + system losses
    t_cell = temp_c + ((45.0 - 20.0) / 800.0) * poa_wm2
    temp_derate = np.clip(1.0 - 0.0038 * (t_cell - 25.0), 0.72, 1.08)
    sys_eff = max(0.5, 1.0 - system_loss_pct / 100.0)
    pv_pu = np.clip((poa_wm2 / 1000.0) * temp_derate * sys_eff, 0.0, 1.0)
    return pv_pu, poa_wm2


def _synthesize_wind_50m(lat: float, lon: float) -> np.ndarray:
    """Deterministic latitude-calibrated 8760h 50m wind speed (m/s)."""
    seed = abs(int(round(lat * 100.0))) * 73 + abs(int(round(lon * 100.0))) * 29 + 1903
    rng = np.random.default_rng(seed)
    hours = np.arange(8760, dtype=np.float64)
    doy = np.floor(hours / 24.0) + 1.0
    hod = hours % 24.0
    abs_lat = abs(lat)
    v_mean = 5.2 + 0.045 * min(abs_lat, 55.0)
    phi = math.exp(-1.0 / 6.0)
    sigma_eps = math.sqrt(1.0 - phi * phi)
    z = np.empty(8760, dtype=np.float64)
    cur = float(rng.normal(0.0, 1.0))
    eps = rng.normal(0.0, sigma_eps, size=8760)
    for t in range(8760):
        cur = phi * cur + eps[t]
        z[t] = cur
    u = 0.5 * (1.0 + np.vectorize(math.erf)(z / math.sqrt(2.0)))
    u = np.clip(u, 1e-4, 1.0 - 1e-4)
    k_wb = 2.1
    scale_c = v_mean / math.gamma(1.0 + 1.0 / k_wb)
    season_w = 1.0 + 0.12 * np.cos(2.0 * math.pi * (doy - 15.0) / 365.0)
    diurnal_w = 1.0 + 0.09 * np.cos(2.0 * math.pi * (hod - 15.0) / 24.0)
    return np.clip(scale_c * ((-np.log(1.0 - u)) ** (1.0 / k_wb)) * season_w * diurnal_w, 0.0, 35.0)


def _fetch_pvgis(
    client: httpx.Client,
    lat: float,
    lon: float,
    tilt_deg: float,
    azimuth_deg: float,
    tracking_mode: Literal["fixed", "single_axis"],
    system_loss_pct: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    params: Dict[str, Any] = {
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "startyear": 2019,
        "endyear": 2019,
        "pvcalculation": 1,
        "peakpower": 1,
        "loss": round(system_loss_pct, 2),
        "outputformat": "json",
    }
    if tracking_mode == "single_axis":
        params["trackingtype"] = 2
    else:
        params["angle"] = tilt_deg
        params["aspect"] = azimuth_deg

    resp = client.get("https://re.jrc.ec.europa.eu/api/v5_2/seriescalc", params=params)
    resp.raise_for_status()
    payload = resp.json()
    hourly = payload.get("outputs", {}).get("hourly", [])
    if not hourly:
        raise ValueError("PVGIS returned empty hourly array")

    # Drop Feb 29 if leap year slipped in
    rows = [r for r in hourly if not str(r.get("time", "")).startswith("20190229")]
    if len(rows) > 8760:
        rows = rows[:8760]
    if len(rows) != 8760:
        raise ValueError(f"PVGIS hourly length {len(rows)} != 8760")

    pv_w = np.array([float(r.get("P", 0.0)) for r in rows], dtype=np.float64)
    poa = np.array([float(r.get("G(i)", 0.0)) for r in rows], dtype=np.float64)
    temp = np.array([float(r.get("T2m", 20.0)) for r in rows], dtype=np.float64)
    ws10 = np.array([float(r.get("WS10m", 4.5)) for r in rows], dtype=np.float64)

    # Align UTC timestamps to approximate local solar time
    tz_shift = int(round(lon / 15.0))
    if tz_shift != 0:
        pv_w = np.roll(pv_w, tz_shift)
        poa = np.roll(poa, tz_shift)
        temp = np.roll(temp, tz_shift)
        ws10 = np.roll(ws10, tz_shift)

    pv_pu = np.clip(pv_w / 1000.0, 0.0, 1.0)
    poa_wm2 = np.clip(poa, 0.0, 1300.0)
    # Extrapolate 10m wind speed to 50m hub reference using power-law shear alpha=0.14
    wind_50m_ms = np.clip(np.maximum(0.0, ws10) * ((50.0 / 10.0) ** 0.14), 0.0, 40.0)
    return pv_pu, poa_wm2, temp, wind_50m_ms


def _fetch_nasa_power(
    client: httpx.Client,
    lat: float,
    lon: float,
    tilt_deg: float,
    azimuth_deg: float,
    tracking_mode: Literal["fixed", "single_axis"],
    system_loss_pct: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    params = {
        "parameters": "ALLSKY_SFC_SW_DWN,T2M,WS50M",
        "community": "RE",
        "longitude": round(lon, 4),
        "latitude": round(lat, 4),
        "start": "20230101",
        "end": "20231231",
        "format": "JSON",
        "time-standard": "LST",
    }
    resp = client.get("https://power.larc.nasa.gov/api/temporal/hourly/point", params=params)
    resp.raise_for_status()
    data = resp.json()
    param_blk = data.get("properties", {}).get("parameter", {})
    ghi_dict = param_blk.get("ALLSKY_SFC_SW_DWN", {})
    t2m_dict = param_blk.get("T2M", {})
    ws50_dict = param_blk.get("WS50M", {})
    if not ghi_dict or not t2m_dict:
        raise ValueError("NASA POWER missing ALLSKY_SFC_SW_DWN or T2M")

    keys = sorted(k for k in ghi_dict.keys() if not str(k).startswith("20230229"))[:8760]
    if len(keys) != 8760:
        raise ValueError(f"NASA POWER hourly length {len(keys)} != 8760")

    ghi_raw = np.array([float(ghi_dict[k]) for k in keys], dtype=np.float64)
    t_raw = np.array([float(t2m_dict[k]) for k in keys], dtype=np.float64)
    w_raw = np.array([float(ws50_dict.get(k, 5.5)) for k in keys], dtype=np.float64)

    ghi = np.where(ghi_raw <= -900.0, 0.0, np.maximum(0.0, ghi_raw))
    valid_t = t_raw > -900.0
    if np.any(valid_t) and not np.all(valid_t):
        idx = np.arange(8760)
        t_raw = np.interp(idx, idx[valid_t], t_raw[valid_t])
    elif not np.any(valid_t):
        t_raw = np.full(8760, 20.0, dtype=np.float64)

    valid_w = w_raw > -900.0
    if np.any(valid_w) and not np.all(valid_w):
        idx = np.arange(8760)
        w_raw = np.interp(idx, idx[valid_w], w_raw[valid_w])
    elif not np.any(valid_w):
        w_raw = np.full(8760, 5.5, dtype=np.float64)
    wind_50m_ms = np.clip(w_raw, 0.0, 40.0)

    pv_pu, poa_wm2 = _poa_and_pv_from_ghi(
        ghi, t_raw, lat, tilt_deg, azimuth_deg, tracking_mode, system_loss_pct
    )
    return pv_pu, poa_wm2, t_raw, wind_50m_ms


def _synthesize_physical_weather(
    lat: float,
    lon: float,
    tilt_deg: float,
    azimuth_deg: float,
    tracking_mode: Literal["fixed", "single_axis"],
    system_loss_pct: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Deterministic ASHRAE/Hottel clear-sky + latitude climate synthesis for offline fallback."""
    seed = abs(int(round(lat * 100.0))) * 131 + abs(int(round(lon * 100.0))) * 17 + 2026
    rng = np.random.default_rng(seed)

    hours = np.arange(8760, dtype=np.float64)
    doy = np.floor(hours / 24.0) + 1.0
    hod = hours % 24.0
    sin_alt = _solar_elevation_cos(lat, doy, hod)

    # Clear-sky direct + diffuse horizontal irradiance
    abs_lat = abs(lat)
    clearness_base = 0.78 - 0.0045 * max(0.0, abs_lat - 15.0)
    # Desert subtropical belt (15..35 deg) tends clearer
    if 15.0 <= abs_lat <= 35.0:
        clearness_base += 0.05

    daily_kt = np.empty(365, dtype=np.float64)
    state_clear = True
    for d in range(365):
        if state_clear:
            state_clear = rng.random() > 0.17
        else:
            state_clear = rng.random() < 0.62
        daily_kt[d] = rng.uniform(0.84, 1.02) if state_clear else rng.uniform(0.30, 0.62)

    day_idx = np.clip((doy - 1.0).astype(np.int32), 0, 364)
    cloud_hourly = np.clip(1.0 + rng.normal(0.0, 0.04, size=8760), 0.65, 1.08)
    ghi_wm2 = np.where(
        sin_alt > 0.02,
        1180.0 * (sin_alt ** 1.15) * clearness_base * daily_kt[day_idx] * cloud_hourly,
        0.0,
    )

    # Hemisphere-aligned seasonal & diurnal temperature
    phase_shift = 195.0 if lat >= 0 else 15.0
    t_mean = 28.5 - 0.36 * abs_lat
    t_amp = 3.5 + 0.22 * abs_lat
    temp_c = (
        t_mean
        + t_amp * np.cos(2.0 * math.pi * (doy - phase_shift) / 365.0)
        + 5.2 * np.sin(math.pi * (hod - 9.0) / 12.0)
        + rng.normal(0.0, 0.9, size=8760)
    )

    pv_pu, poa_wm2 = _poa_and_pv_from_ghi(
        ghi_wm2, temp_c, lat, tilt_deg, azimuth_deg, tracking_mode, system_loss_pct
    )
    wind_50m_ms = _synthesize_wind_50m(lat, lon)
    return pv_pu, poa_wm2, temp_c, wind_50m_ms


def _write_weather_csvs(
    uploads_dir: Path,
    slug: str,
    pv_pu: np.ndarray,
    temp_c: np.ndarray,
    wind_50m_ms: np.ndarray,
) -> Tuple[str, str, str]:
    uploads_dir.mkdir(parents=True, exist_ok=True)
    pv_path = uploads_dir / f"weather_pv_{slug}.csv"
    temp_path = uploads_dir / f"weather_temp_{slug}.csv"
    wind_path = uploads_dir / f"weather_wind_ms_{slug}.csv"
    hours = np.arange(8760, dtype=np.int32)
    pd.DataFrame({"hour": hours, "pv_pu": np.round(pv_pu, 5)}).to_csv(pv_path, index=False)
    pd.DataFrame({"hour": hours, "temp_amb_c": np.round(temp_c, 2)}).to_csv(temp_path, index=False)
    pd.DataFrame({"hour": hours, "wind_50m_ms": np.round(wind_50m_ms, 2)}).to_csv(wind_path, index=False)
    return str(pv_path), str(temp_path), str(wind_path)


def _assemble_response(
    pv_pu: np.ndarray,
    poa_wm2: np.ndarray,
    temp_c: np.ndarray,
    wind_50m_ms: np.ndarray,
    source: str,
    cached: bool,
    fallback_reason: Optional[str],
    lat: float,
    lon: float,
    tilt_deg: float,
    azimuth_deg: float,
    tracking_mode: str,
    system_loss_pct: float,
    pv_csv_path: str,
    temp_csv_path: str,
    wind_csv_path: str,
) -> Dict[str, Any]:
    day_to_month = np.empty(365, dtype=np.int32)
    cur = 0
    for m_idx, d_cnt in enumerate(MONTH_DAYS, start=1):
        day_to_month[cur : cur + d_cnt] = m_idx
        cur += d_cnt

    pv_mat = pv_pu.reshape(365, 24)
    poa_mat = poa_wm2.reshape(365, 24)
    temp_mat = temp_c.reshape(365, 24)
    wind_mat = wind_50m_ms.reshape(365, 24)

    monthly: List[Dict[str, Any]] = []
    for m_idx, d_cnt in enumerate(MONTH_DAYS, start=1):
        mask = day_to_month == m_idx
        m_pv = pv_mat[mask]
        m_poa = poa_mat[mask]
        m_t = temp_mat[mask]
        m_w = wind_mat[mask]
        monthly.append(
            {
                "month": m_idx,
                "pv_eq_hours": round(float(np.sum(m_pv)), 1),
                "daily_poa_kwh_m2": round(float(np.sum(m_poa) / 1000.0 / d_cnt), 2),
                "temp_mean_c": round(float(np.mean(m_t)), 1),
                "temp_max_c": round(float(np.max(m_t)), 1),
                "temp_min_c": round(float(np.min(m_t)), 1),
                "wind_mean_50m_ms": round(float(np.mean(m_w)), 2),
            }
        )

    pv_dmap = [[d, h, round(float(pv_mat[d, h]), 3)] for d in range(365) for h in range(24)]
    temp_dmap = [[d, h, round(float(temp_mat[d, h]), 1)] for d in range(365) for h in range(24)]
    wind_dmap = [[d, h, round(float(wind_mat[d, h]), 2)] for d in range(365) for h in range(24)]

    annual_poa = float(np.sum(poa_wm2) / 1000.0)
    return {
        "source": source,
        "cached": cached,
        "fallback_reason": fallback_reason,
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "tilt_deg": tilt_deg,
        "azimuth_deg": azimuth_deg,
        "tracking_mode": tracking_mode,
        "system_loss_pct": system_loss_pct,
        "pv_csv_path": pv_csv_path,
        "temp_csv_path": temp_csv_path,
        "wind_csv_path": wind_csv_path,
        "annual_eq_hours": round(float(np.sum(pv_pu)), 1),
        "annual_poa_kwh_m2": round(annual_poa, 1),
        "avg_daily_poa_kwh_m2": round(annual_poa / 365.0, 2),
        "temp_mean_c": round(float(np.mean(temp_c)), 1),
        "temp_min_c": round(float(np.min(temp_c)), 1),
        "temp_max_c": round(float(np.max(temp_c)), 1),
        "wind_mean_50m_ms": round(float(np.mean(wind_50m_ms)), 2),
        "wind_max_50m_ms": round(float(np.max(wind_50m_ms)), 2),
        "monthly": monthly,
        "pv_dmap": pv_dmap,
        "temp_dmap": temp_dmap,
        "wind_dmap": wind_dmap,
    }


def fetch_weather_profile(
    lat: float,
    lon: float,
    tilt_deg: Optional[float] = None,
    azimuth_deg: Optional[float] = None,
    tracking_mode: Literal["fixed", "single_axis"] = "fixed",
    system_loss_pct: float = 14.0,
    cache_dir: Optional[Path] = None,
    uploads_dir: Optional[Path] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Fetch 8760h solar & ambient temperature time-series with 3-tier resilience:
      1) PVGIS v5.2 seriescalc
      2) NASA POWER hourly API
      3) Deterministic clear-sky + latitude climate synthesis fallback
    """
    t_deg, a_deg = _default_geometry(lat, tilt_deg, azimuth_deg)
    c_dir = Path(cache_dir) if cache_dir is not None else DEFAULT_CACHE_DIR
    u_dir = Path(uploads_dir) if uploads_dir is not None else DEFAULT_UPLOADS_DIR
    c_dir.mkdir(parents=True, exist_ok=True)
    u_dir.mkdir(parents=True, exist_ok=True)

    slug = f"{lat:.3f}_{lon:.3f}_t{t_deg:.1f}_a{a_deg:.1f}_{tracking_mode}_l{system_loss_pct:.1f}"
    cache_file = c_dir / f"w_{slug}.json"

    if cache_file.exists() and not force_refresh:
        try:
            raw = json.loads(cache_file.read_text(encoding="utf-8"))
            pv_arr = np.array(raw["pv_pu"], dtype=np.float64)
            poa_arr = np.array(raw["poa_wm2"], dtype=np.float64)
            t_arr = np.array(raw["temp_c"], dtype=np.float64)
            if "wind_50m_ms" in raw and len(raw["wind_50m_ms"]) == 8760:
                w_arr = np.array(raw["wind_50m_ms"], dtype=np.float64)
            else:
                w_arr = _synthesize_wind_50m(lat, lon)
                raw["wind_50m_ms"] = np.round(w_arr, 2).tolist()
                try:
                    cache_file.write_text(json.dumps(raw), encoding="utf-8")
                except Exception:
                    pass
            if pv_arr.size == 8760 and poa_arr.size == 8760 and t_arr.size == 8760:
                pv_csv, temp_csv, wind_csv = _write_weather_csvs(u_dir, slug, pv_arr, t_arr, w_arr)
                return _assemble_response(
                    pv_arr,
                    poa_arr,
                    t_arr,
                    w_arr,
                    source=str(raw.get("source", "Cached")),
                    cached=True,
                    fallback_reason=raw.get("fallback_reason"),
                    lat=lat,
                    lon=lon,
                    tilt_deg=t_deg,
                    azimuth_deg=a_deg,
                    tracking_mode=tracking_mode,
                    system_loss_pct=system_loss_pct,
                    pv_csv_path=pv_csv,
                    temp_csv_path=temp_csv,
                    wind_csv_path=wind_csv,
                )
        except Exception:
            pass

    errors: List[str] = []
    pv_pu: Optional[np.ndarray] = None
    poa_wm2: Optional[np.ndarray] = None
    temp_c: Optional[np.ndarray] = None
    wind_50m_ms: Optional[np.ndarray] = None
    source = ""
    fallback_reason: Optional[str] = None

    timeout = httpx.Timeout(connect=4.0, read=10.0, write=4.0, pool=4.0)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            try:
                pv_pu, poa_wm2, temp_c, wind_50m_ms = _fetch_pvgis(
                    client, lat, lon, t_deg, a_deg, tracking_mode, system_loss_pct
                )
                source = "PVGIS v5.2"
            except Exception as exc_pvgis:
                errors.append(f"PVGIS: {exc_pvgis}")
                try:
                    pv_pu, poa_wm2, temp_c, wind_50m_ms = _fetch_nasa_power(
                        client, lat, lon, t_deg, a_deg, tracking_mode, system_loss_pct
                    )
                    source = "NASA POWER"
                except Exception as exc_nasa:
                    errors.append(f"NASA POWER: {exc_nasa}")
    except Exception as exc_client:
        errors.append(f"HTTP Client: {exc_client}")

    if pv_pu is None or poa_wm2 is None or temp_c is None or wind_50m_ms is None:
        pv_pu, poa_wm2, temp_c, wind_50m_ms = _synthesize_physical_weather(
            lat, lon, t_deg, a_deg, tracking_mode, system_loss_pct
        )
        source = "Physical Clear-Sky (Offline Fallback)"
        fallback_reason = " | ".join(errors) if errors else "Offline mode"

    cache_payload = {
        "source": source,
        "fallback_reason": fallback_reason,
        "pv_pu": np.round(pv_pu, 5).tolist(),
        "poa_wm2": np.round(poa_wm2, 2).tolist(),
        "temp_c": np.round(temp_c, 2).tolist(),
        "wind_50m_ms": np.round(wind_50m_ms, 2).tolist(),
    }
    try:
        cache_file.write_text(json.dumps(cache_payload), encoding="utf-8")
    except Exception:
        pass

    pv_csv, temp_csv, wind_csv = _write_weather_csvs(u_dir, slug, pv_pu, temp_c, wind_50m_ms)
    return _assemble_response(
        pv_pu,
        poa_wm2,
        temp_c,
        wind_50m_ms,
        source=source,
        cached=False,
        fallback_reason=fallback_reason,
        lat=lat,
        lon=lon,
        tilt_deg=t_deg,
        azimuth_deg=a_deg,
        tracking_mode=tracking_mode,
        system_loss_pct=system_loss_pct,
        pv_csv_path=pv_csv,
        temp_csv_path=temp_csv,
        wind_csv_path=wind_csv,
    )
