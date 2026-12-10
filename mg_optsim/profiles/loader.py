"""Time-series loader and deterministic 15min/1h synthetic profile generators."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd

from mg_optsim.profiles.aidc_load import compute_dynamic_pue, synthesize_aidc_profiles
from mg_optsim.profiles.outage import generate_outage_masks
from mg_optsim.schemas.config import DemandResponseConfig, EvChargingConfig, ProjectConfig, WindCandidateConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _calendar_arrays(n_steps: int, timestep_h: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    timestamps_h = np.arange(n_steps, dtype=np.float64) * timestep_h
    days = np.floor(timestamps_h / 24.0).astype(np.int32)
    days = np.clip(days, 0, 364)
    hours_of_day = np.floor(timestamps_h % 24.0).astype(np.int32)
    is_weekend = ((days % 7) >= 5)

    day_to_month = np.empty(365, dtype=np.int32)
    cur = 0
    for m_idx, d_cnt in enumerate(MONTH_DAYS, start=1):
        day_to_month[cur : cur + d_cnt] = m_idx
        cur += d_cnt
    months = day_to_month[days]
    return timestamps_h, months, days, hours_of_day, is_weekend


def _read_csv_series(path: str, n_steps: int) -> np.ndarray:
    df = pd.read_csv(path)
    col = df.columns[-1]
    arr = df[col].to_numpy(dtype=np.float64)
    if arr.shape[0] == n_steps:
        return arr
    # Linear interpolation/resampling to match n_steps
    x_old = np.linspace(0.0, 1.0, arr.shape[0])
    x_new = np.linspace(0.0, 1.0, n_steps)
    return np.interp(x_new, x_old, arr)


def _generate_pv_and_temp(
    n_steps: int,
    timestep_h: float,
    timestamps_h: np.ndarray,
    days: np.ndarray,
    months: np.ndarray,
    lat: float,
    annual_eq_hours_target: float,
    seed: int,
    xi: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Generate realistic normalized PV curve (p.u. of DC kWp) & ambient temp (C)."""
    rng = np.random.default_rng(seed + 17)
    # Daily weather Markov chain (clear vs cloudy)
    daily_clearness = np.zeros(365, dtype=np.float64)
    state = "clear"
    for d in range(365):
        m = int(months[min(n_steps - 1, int(d * 24.0 / timestep_h))])
        p_rain = 0.25 if m in (5, 6, 7, 8, 9) else 0.14
        if state == "clear":
            state = "cloudy" if rng.random() < p_rain else "clear"
        else:
            state = "clear" if rng.random() < 0.65 else "cloudy"
        daily_clearness[d] = rng.uniform(0.85, 1.02) if state == "clear" else rng.uniform(0.32, 0.65)

    # Southern vs Northern hemisphere seasonal phase
    phase_shift = 172.0 if lat >= 0 else 355.0
    hod_float = timestamps_h % 24.0
    solar_angle = np.pi * (hod_float - 6.0) / 12.0
    daylight = (hod_float >= 6.0) & (hod_float <= 18.0)
    raw_irrad = np.where(daylight, np.maximum(0.0, np.sin(solar_angle)), 0.0)
    season_factor = 1.0 + 0.18 * np.cos(2.0 * np.pi * (days - phase_shift) / 365.0)
    cloud_noise = np.clip(1.0 + rng.normal(0.0, 0.04, size=n_steps), 0.70, 1.08)

    pv_pu = raw_irrad * season_factor * daily_clearness[days] * cloud_noise
    # Suppress solar during long storm outages (>= 24h)
    # Detect long outages
    outage_mask = xi < 0.5
    if np.any(outage_mask):
        # Simple convolution window to find multi-hour storms
        win = int(round(24.0 / timestep_h))
        if win < n_steps:
            storm = np.convolve(outage_mask.astype(np.float64), np.ones(win), mode="same") >= (0.8 * win)
            pv_pu = np.where(storm, pv_pu * 0.22, pv_pu)

    # Normalize to target annual equivalent full-load hours
    current_eq_h = float(np.sum(pv_pu) * timestep_h)
    if current_eq_h > 1e-6:
        pv_pu = np.clip(pv_pu * (annual_eq_hours_target / current_eq_h), 0.0, 1.0)

    # Ambient temperature (C)
    temp_mean = 22.0 if abs(lat) < 25 else 18.0
    temp_amp_year = 6.0 if abs(lat) < 25 else 9.0
    temp_amb_c = (
        temp_mean
        + temp_amp_year * np.cos(2.0 * np.pi * (days - phase_shift) / 365.0)
        + 5.5 * np.sin(np.pi * (hod_float - 8.5) / 12.0)
        + rng.normal(0.0, 0.8, size=n_steps)
    )
    return pv_pu, temp_amb_c


def _generate_ci_loads(
    n_steps: int,
    timestep_h: float,
    timestamps_h: np.ndarray,
    days: np.ndarray,
    is_weekend: np.ndarray,
    peak_kw: float,
    tier_shares: Tuple[float, float, float],
    seed: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed + 31)
    hod = timestamps_h % 24.0
    # Industrial factory profile: morning ramp 07:00, high plateau 08:00-18:00, evening shift 18:00-22:00
    base_shape = (
        0.38
        + 0.42 * np.exp(-0.5 * ((hod - 11.5) / 3.5) ** 2)
        + 0.34 * np.exp(-0.5 * ((hod - 18.5) / 2.2) ** 2)
    )
    wknd_factor = np.where(is_weekend, 0.58, 1.0)
    daily_mult = rng.uniform(0.88, 1.05, size=365)[days]
    step_noise = 1.0 + rng.normal(0.0, 0.035, size=n_steps)

    total = base_shape * wknd_factor * daily_mult * step_noise
    max_val = float(np.max(total))
    if max_val > 1e-6:
        total = total * (peak_kw / max_val)

    s1, s2, s3 = tier_shares
    s_sum = max(s1 + s2 + s3, 1e-6)
    return total * (s1 / s_sum), total * (s2 / s_sum), total * (s3 / s_sum)


def _generate_island_loads(
    n_steps: int,
    timestep_h: float,
    timestamps_h: np.ndarray,
    days: np.ndarray,
    is_weekend: np.ndarray,
    peak_kw: float,
    flex_enabled: bool,
    seed: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Reproduces the 3-tier port/island industrial profile (reference: simulate_8760h.py)."""
    rng = np.random.default_rng(seed + 53)
    t1_shape = np.array([
        0.54, 0.52, 0.50, 0.50, 0.52, 0.58,
        0.66, 0.76, 0.84, 0.88, 0.90, 0.88,
        0.84, 0.86, 0.88, 0.87, 0.86, 0.90,
        0.96, 1.00, 0.95, 0.85, 0.70, 0.60,
    ])
    t2_shape = np.array([
        0.42, 0.40, 0.38, 0.38, 0.42, 0.48,
        0.60, 0.76, 0.88, 0.94, 0.96, 0.90,
        0.80, 0.88, 0.95, 0.96, 0.92, 0.94,
        1.00, 0.96, 0.86, 0.74, 0.58, 0.48,
    ])
    t3_rigid_shape = np.array([
        0.55, 0.55, 0.54, 0.54, 0.55, 0.58,
        0.62, 0.68, 0.72, 0.75, 0.76, 0.76,
        0.74, 0.74, 0.75, 0.76, 0.77, 0.79,
        0.82, 0.82, 0.76, 0.68, 0.60, 0.56,
    ])

    hod_idx = np.floor(timestamps_h % 24.0).astype(np.int32)
    daily_ship_berth = np.zeros(365, dtype=np.float64)
    for d in range(365):
        if is_weekend[int(d * 24 / timestep_h)] and rng.random() < 0.65:
            daily_ship_berth[d] = rng.uniform(0.52, 0.68)
        elif rng.random() < 0.32:
            daily_ship_berth[d] = rng.uniform(0.92, 1.08)
        else:
            daily_ship_berth[d] = rng.uniform(0.66, 0.84)

    scale = peak_kw / 30000.0
    season_k = 1.0 + 0.14 * np.sin(np.radians((days - 105.0) * 360.0 / 365.0))
    ship_k = daily_ship_berth[days]
    noise = 1.0 + rng.normal(0.0, 0.015, size=n_steps)
    l1 = np.minimum(10000.0, 8900.0 * season_k * (0.82 + 0.18 * ship_k) * t1_shape[hod_idx] * noise) * scale
    l2 = np.minimum(11000.0, 9800.0 * season_k * ship_k * t2_shape[hod_idx] * noise) * scale
    # If flex_load is enabled, the desalination flexible slice (~95 MWh/day) is handled by p_flex, leaving rigid T3c
    t3_mult = 2600.0 if flex_enabled else 7800.0
    l3c = np.minimum(9000.0, t3_mult * season_k * (0.80 + 0.20 * ship_k) * t3_rigid_shape[hod_idx] * noise) * scale
    return np.maximum(0.0, l1), np.maximum(0.0, l2), np.maximum(0.0, l3c)


def _read_csv_series_with_col(path: str, n_steps: int) -> Tuple[str, np.ndarray]:
    df = pd.read_csv(path)
    col = str(df.columns[-1])
    arr = df[col].to_numpy(dtype=np.float64)
    if arr.shape[0] != n_steps:
        x_old = np.linspace(0.0, 1.0, arr.shape[0])
        x_new = np.linspace(0.0, 1.0, n_steps)
        arr = np.interp(x_new, x_old, arr)
    return col, arr


def _map_wind_ms_to_pu(v_ms: np.ndarray, wind_cfg: WindCandidateConfig) -> np.ndarray:
    v_in = wind_cfg.cut_in_ms
    v_rat = max(v_in + 0.5, wind_cfg.rated_ms)
    v_out = max(v_rat + 1.0, wind_cfg.cut_out_ms)
    denom = max(v_rat ** 3 - v_in ** 3, 1e-6)
    p_pu = np.zeros(v_ms.shape[0], dtype=np.float64)
    ramp_mask = (v_ms >= v_in) & (v_ms < v_rat)
    rated_mask = (v_ms >= v_rat) & (v_ms <= v_out)
    p_pu[ramp_mask] = ((v_ms[ramp_mask] ** 3) - (v_in ** 3)) / denom
    p_pu[rated_mask] = 1.0
    return np.clip(p_pu, 0.0, 1.0)


def _synthesize_wind_50m_ms_series(
    n_steps: int,
    timestep_h: float,
    timestamps_h: np.ndarray,
    days: np.ndarray,
    mean_wind_ms: float,
    seed: int,
) -> np.ndarray:
    rng = np.random.default_rng(seed + 79)
    hod = timestamps_h % 24.0
    phi = math.exp(-timestep_h / 6.0)
    sigma_eps = math.sqrt(1.0 - phi * phi)
    z = np.empty(n_steps, dtype=np.float64)
    cur = float(rng.normal(0.0, 1.0))
    eps = rng.normal(0.0, sigma_eps, size=n_steps)
    for t in range(n_steps):
        cur = phi * cur + eps[t]
        z[t] = cur
    u = 0.5 * (1.0 + np.vectorize(math.erf)(z / math.sqrt(2.0)))
    u = np.clip(u, 1e-4, 1.0 - 1e-4)
    k_wb = 2.1
    scale_c = max(0.5, mean_wind_ms) / math.gamma(1.0 + 1.0 / k_wb)
    season_w = 1.0 + 0.12 * np.cos(2.0 * np.pi * (days - 15.0) / 365.0)
    diurnal_w = 1.0 + 0.10 * np.cos(2.0 * np.pi * (hod - 15.0) / 24.0)
    return np.clip(scale_c * ((-np.log(1.0 - u)) ** (1.0 / k_wb)) * season_w * diurnal_w, 0.0, 35.0)


def _generate_wind_pu(
    n_steps: int,
    timestep_h: float,
    timestamps_h: np.ndarray,
    days: np.ndarray,
    wind_cfg: WindCandidateConfig,
    seed: int,
    wind_50m_ms: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Generate or convert 50m wind speed CSV at hub height to IEC cubic power curve (p.u.)."""
    if wind_cfg.wind_profile_path and Path(wind_cfg.wind_profile_path).exists():
        col, arr = _read_csv_series_with_col(wind_cfg.wind_profile_path, n_steps)
        if ("ms" in col.lower()) or float(np.max(arr)) > 1.2:
            v_hub = np.maximum(0.0, arr) * ((wind_cfg.hub_height_m / 50.0) ** 0.14)
            return _map_wind_ms_to_pu(v_hub, wind_cfg)
        return np.clip(arr, 0.0, 1.0)

    v50 = (
        wind_50m_ms
        if wind_50m_ms is not None
        else _synthesize_wind_50m_ms_series(n_steps, timestep_h, timestamps_h, days, wind_cfg.mean_wind_ms, seed)
    )
    v_hub = v50 * ((wind_cfg.hub_height_m / 50.0) ** 0.14)
    return _map_wind_ms_to_pu(v_hub, wind_cfg)


def _generate_ev_load(
    n_steps: int,
    timestep_h: float,
    timestamps_h: np.ndarray,
    days: np.ndarray,
    is_weekend: np.ndarray,
    ev_cfg: EvChargingConfig,
    seed: int,
) -> np.ndarray:
    """Synthesize DCFC EV charging station load (with optional smart V1G solar/offpeak shifting)."""
    if not ev_cfg.enabled or ev_cfg.num_chargers <= 0 or ev_cfg.charger_power_kw <= 0.0:
        return np.zeros(n_steps, dtype=np.float64)

    rng = np.random.default_rng(seed + 97)
    hod = timestamps_h % 24.0
    peak_hr = float(ev_cfg.peak_arrival_hour)
    # Evening / arrival Gaussian + midday fleet top-up
    shape_base = (
        0.18
        + np.exp(-0.5 * ((hod - peak_hr) / 2.6) ** 2)
        + 0.45 * np.exp(-0.5 * ((hod - 13.0) / 2.5) ** 2)
    )
    if ev_cfg.smart_v1g_enabled:
        # V1G shifts ~35% of evening rush into solar midday (11-15h) & night valley (1-5h)
        shape_v1g = (
            0.25
            + 0.65 * np.exp(-0.5 * ((hod - peak_hr) / 2.6) ** 2)
            + 0.85 * np.exp(-0.5 * ((hod - 13.0) / 2.5) ** 2)
            + 0.55 * np.exp(-0.5 * ((hod - 3.0) / 2.0) ** 2)
        )
        shape = shape_v1g
    else:
        shape = shape_base

    wknd_mult = np.where(is_weekend, 1.12, 1.0)
    noise = np.clip(1.0 + rng.normal(0.0, 0.06, size=n_steps), 0.75, 1.30)
    raw = shape * wknd_mult * noise

    daily_target_kwh = (
        ev_cfg.num_chargers * ev_cfg.daily_sessions_per_charger * ev_cfg.avg_session_kwh
    )
    station_cap_kw = ev_cfg.num_chargers * ev_cfg.charger_power_kw
    steps_per_day = max(1, int(round(24.0 / timestep_h)))
    out = np.zeros(n_steps, dtype=np.float64)
    for d in range(365):
        s_i = d * steps_per_day
        e_i = min(n_steps, (d + 1) * steps_per_day)
        day_raw = raw[s_i:e_i]
        cur_kwh = float(np.sum(day_raw) * timestep_h)
        if cur_kwh > 1e-6 and daily_target_kwh > 0.0:
            scaled = day_raw * (daily_target_kwh / cur_kwh)
            out[s_i:e_i] = np.clip(scaled, 0.0, station_cap_kw)
    return out


def _generate_dr_events(
    n_steps: int,
    timestep_h: float,
    load_total: np.ndarray,
    grid_available: np.ndarray,
    dr_cfg: DemandResponseConfig,
) -> np.ndarray:
    """Mark top-K peak grid-connected days with DR call windows."""
    mask = np.zeros(n_steps, dtype=np.float64)
    if not dr_cfg.enabled or dr_cfg.events_per_year <= 0 or dr_cfg.max_curtail_kw <= 0.0:
        return mask

    steps_per_day = max(1, int(round(24.0 / timestep_h)))
    dur_steps = max(1, int(round(dr_cfg.event_duration_h / timestep_h)))
    day_scores = []
    for d in range(365):
        st = d * steps_per_day
        ed = min(n_steps, (d + 1) * steps_per_day)
        if np.all(grid_available[st:ed] > 0.5):
            day_scores.append((float(np.max(load_total[st:ed])), d))
    day_scores.sort(reverse=True)

    chosen_days: list[int] = []
    for _, d in day_scores:
        if all(abs(d - cd) >= 3 for cd in chosen_days):
            chosen_days.append(d)
            if len(chosen_days) >= dr_cfg.events_per_year:
                break

    half = dur_steps // 2
    for d in chosen_days:
        st = d * steps_per_day
        ed = min(n_steps, (d + 1) * steps_per_day)
        pk_local = int(np.argmax(load_total[st:ed]))
        w_st = max(st, st + pk_local - half)
        w_ed = min(ed, w_st + dur_steps)
        mask[w_st:w_ed] = 1.0
    return mask


def load_or_synthesize_timeseries(config: ProjectConfig) -> AlignedTimeSeries:
    """Build complete aligned annual time-series arrays from CSVs or scenario generators."""
    dt = config.project_meta.timestep_h
    n_steps = int(round(8760.0 / dt))
    timestamps_h, months, days, hours_of_day, is_weekend = _calendar_arrays(n_steps, dt)

    xi, psi, outage_events = generate_outage_masks(n_steps, dt, config.grid_reliability)

    seed = config.grid_reliability.random_seed
    if config.loads.pv_profile_path and Path(config.loads.pv_profile_path).exists():
        pv_pu = np.clip(_read_csv_series(config.loads.pv_profile_path, n_steps), 0.0, 1.0)
        _, temp_amb_c = _generate_pv_and_temp(
            n_steps, dt, timestamps_h, days, months,
            config.project_meta.location.lat,
            config.assets_candidate.pv.annual_eq_hours_target,
            seed, xi,
        )
    else:
        pv_pu, temp_amb_c = _generate_pv_and_temp(
            n_steps, dt, timestamps_h, days, months,
            config.project_meta.location.lat,
            config.assets_candidate.pv.annual_eq_hours_target,
            seed, xi,
        )

    if config.loads.temp_profile_path and Path(config.loads.temp_profile_path).exists():
        temp_amb_c = _read_csv_series(config.loads.temp_profile_path, n_steps)

    # Loads
    has_csv_loads = (
        config.loads.tier1_critical_profile_path
        and Path(config.loads.tier1_critical_profile_path).exists()
    )
    if has_csv_loads:
        l1 = _read_csv_series(config.loads.tier1_critical_profile_path, n_steps)
        l2 = (
            _read_csv_series(config.loads.tier2_important_profile_path, n_steps)
            if config.loads.tier2_important_profile_path and Path(config.loads.tier2_important_profile_path).exists()
            else np.zeros(n_steps)
        )
        l3c = (
            _read_csv_series(config.loads.tier3_curtailable_profile_path, n_steps)
            if config.loads.tier3_curtailable_profile_path and Path(config.loads.tier3_curtailable_profile_path).exists()
            else np.zeros(n_steps)
        )
        pue_series = (
            compute_dynamic_pue(temp_amb_c, config.loads.aidc_params)
            if config.scenario_flags.enable_aidc_physics
            else np.ones(n_steps, dtype=np.float64)
        )
    elif config.scenario_flags.enable_aidc_physics or config.project_meta.scenario_template == "aidc_microgrid":
        l1, l2, l3c, pue_series = synthesize_aidc_profiles(
            n_steps, dt, temp_amb_c, config.loads.aidc_params, seed=seed
        )
    elif config.project_meta.scenario_template == "island_gfm":
        l1, l2, l3c = _generate_island_loads(
            n_steps, dt, timestamps_h, days, is_weekend,
            config.loads.synthetic_peak_kw,
            config.scenario_flags.enable_flex_load,
            seed=seed,
        )
        pue_series = np.ones(n_steps, dtype=np.float64)
    else:
        l1, l2, l3c = _generate_ci_loads(
            n_steps, dt, timestamps_h, days, is_weekend,
            config.loads.synthetic_peak_kw,
            config.loads.tier_shares,
            seed=seed,
        )
        pue_series = np.ones(n_steps, dtype=np.float64)

    # Wind resource, EV DCFC charging load, and DR event mask
    wind_cfg = config.assets_candidate.wind
    if wind_cfg.wind_profile_path and Path(wind_cfg.wind_profile_path).exists():
        col, arr = _read_csv_series_with_col(wind_cfg.wind_profile_path, n_steps)
        if ("ms" in col.lower()) or float(np.max(arr)) > 1.2:
            wind_50m_ms = np.maximum(0.0, arr)
        else:
            wind_50m_ms = _synthesize_wind_50m_ms_series(
                n_steps, dt, timestamps_h, days, wind_cfg.mean_wind_ms, seed=seed
            )
    else:
        wind_50m_ms = _synthesize_wind_50m_ms_series(
            n_steps, dt, timestamps_h, days, wind_cfg.mean_wind_ms, seed=seed
        )

    if wind_cfg.allow_sizing or wind_cfg.max_units > 0 or (wind_cfg.fixed_units or 0) > 0 or wind_cfg.wind_profile_path:
        wind_pu = _generate_wind_pu(
            n_steps, dt, timestamps_h, days, wind_cfg, seed=seed, wind_50m_ms=wind_50m_ms
        )
    else:
        wind_pu = np.zeros(n_steps, dtype=np.float64)

    load_ev = _generate_ev_load(
        n_steps, dt, timestamps_h, days, is_weekend, config.loads.ev_charging, seed=seed
    )
    if np.any(load_ev > 1e-6):
        l3c = l3c + load_ev

    dr_mask = _generate_dr_events(
        n_steps, dt, l1 + l2 + l3c, xi, config.loads.demand_response
    )

    # Optional thermal load synthesis (isolated RNG seed so electric baseline never changes)
    th_cfg = config.assets_candidate.thermal
    if th_cfg.enabled and th_cfg.thermal_load_peak_kwth > 0.0:
        rng_th = np.random.default_rng(seed + 137)
        hod = timestamps_h % 24.0
        # Winter-higher seasonal + daytime industrial process heat profile
        seasonal = 0.72 + 0.28 * np.cos(2.0 * math.pi * (days - 15.0) / 365.0)
        diurnal = 0.52 + 0.36 * np.exp(-0.5 * ((hod - 11.5) / 5.5) ** 2) + 0.12 * np.exp(-0.5 * ((hod - 19.5) / 3.0) ** 2)
        wk_factor = np.where(is_weekend, 0.78, 1.0)
        noise = rng_th.normal(1.0, 0.035, size=n_steps)
        raw_th = seasonal * diurnal * wk_factor * np.clip(noise, 0.85, 1.15)
        raw_th = np.maximum(0.0, raw_th)
        load_thermal_kwth = raw_th / max(float(np.max(raw_th)), 1e-6) * th_cfg.thermal_load_peak_kwth
    else:
        load_thermal_kwth = np.zeros(n_steps, dtype=np.float64)

    pf = config.loads.default_power_factor
    tan_phi = math.tan(math.acos(min(max(pf, 0.1), 1.0)))
    q_load_kvar = (l1 + l2 + l3c) * tan_phi

    return AlignedTimeSeries(
        timestep_h=dt,
        timestamps_h=timestamps_h,
        months=months,
        days=days,
        hours_of_day=hours_of_day,
        is_weekend=is_weekend,
        pv_pu=pv_pu,
        load_t1=l1,
        load_t2=l2,
        load_t3c=l3c,
        q_load_kvar=q_load_kvar,
        temp_amb_c=temp_amb_c,
        grid_available=xi,
        outage_alert=psi,
        pue_series=pue_series,
        outage_events=outage_events,
        wind_pu=wind_pu,
        wind_50m_ms=wind_50m_ms,
        load_ev=load_ev,
        dr_event_mask=dr_mask,
        load_thermal_kwth=load_thermal_kwth,
    )
