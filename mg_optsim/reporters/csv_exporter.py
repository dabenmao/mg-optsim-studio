"""CSV exporters for full time-series dispatch and worst outage window slice."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from mg_optsim.schemas.outputs import AlignedTimeSeries, EmsSimulationResult


def export_dispatch_csvs(
    ts: AlignedTimeSeries,
    ems: EmsSimulationResult,
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """Export full-year dispatch_timeseries.csv and worst outage_slice.csv."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    e_cap = max(ems.capacities.bess_energy_kwh, 1e-6)
    wind_raw = (
        np.round(ts.wind_pu * ems.capacities.wind_kw, 3)
        if (ts.wind_pu.size == ts.n_steps and ems.capacities.wind_kw > 0.0)
        else np.zeros(ts.n_steps, dtype=np.float64)
    )
    wind_used = np.round(ems.p_wind_used, 3) if ems.p_wind_used.size == ts.n_steps else np.zeros(ts.n_steps)
    wind_curt = np.round(ems.p_wind_curt, 3) if ems.p_wind_curt.size == ts.n_steps else np.zeros(ts.n_steps)
    dr_curt = np.round(ems.p_dr_curt, 3) if ems.p_dr_curt.size == ts.n_steps else np.zeros(ts.n_steps)
    df = pd.DataFrame(
        {
            "step": np.arange(ts.n_steps),
            "hour_h": ts.timestamps_h,
            "month": ts.months,
            "day": ts.days + 1,
            "hour_of_day": ts.hours_of_day,
            "grid_available_xi": ts.grid_available,
            "outage_alert_psi": ts.outage_alert,
            "fsm_state": ems.fsm_state,
            "load_t1_kw": np.round(ts.load_t1, 3),
            "load_t2_kw": np.round(ts.load_t2, 3),
            "load_t3c_kw": np.round(ts.load_t3c, 3),
            "flex_load_kw": np.round(ems.p_flex, 3),
            "dr_curt_kw": dr_curt,
            "pue": np.round(ts.pue_series, 4),
            "pv_raw_kw": np.round(ts.pv_pu * ems.capacities.pv_dc_kwp, 3),
            "pv_used_kw": np.round(ems.p_pv_used, 3),
            "pv_curt_kw": np.round(ems.p_pv_curt, 3),
            "wind_raw_kw": wind_raw,
            "wind_used_kw": wind_used,
            "wind_curt_kw": wind_curt,
            "bess_ch_kw": np.round(ems.p_ch, 3),
            "bess_dis_kw": np.round(ems.p_dis, 3),
            "bess_soc_pct": np.round(100.0 * ems.e_soc / e_cap, 3) if ems.capacities.bess_energy_kwh > 0 else 0.0,
            "diesel_total_kw": np.round(ems.p_dg_total, 3),
            "fuel_l": np.round(ems.fuel_l, 4),
            "grid_imp_kw": np.round(ems.p_imp, 3),
            "grid_exp_kw": np.round(ems.p_exp, 3),
            "q_imp_kvar": np.round(ems.q_imp, 3),
            "q_pcs_kvar": np.round(ems.q_pcs, 3),
            "shed_t1_kw": np.round(ems.p_shed_t1, 3),
            "shed_t2_kw": np.round(ems.p_shed_t2, 3),
            "shed_t3_kw": np.round(ems.p_shed_t3, 3),
            "chp_elec_kw": np.round(ems.p_chp, 3) if ems.p_chp.size == ts.n_steps else 0.0,
            "chp_heat_kwth": np.round(ems.q_chp_th, 3) if ems.q_chp_th.size == ts.n_steps else 0.0,
            "boiler_heat_kwth": np.round(ems.q_boiler_th, 3) if ems.q_boiler_th.size == ts.n_steps else 0.0,
            "tes_soc_pct": np.round(ems.tes_soc_pct, 2) if ems.tes_soc_pct.size == ts.n_steps else 0.0,
            "elz_kw": np.round(ems.p_elz, 3) if ems.p_elz.size == ts.n_steps else 0.0,
            "fc_kw": np.round(ems.p_fc, 3) if ems.p_fc.size == ts.n_steps else 0.0,
            "h2_soc_pct": np.round(ems.h2_soc_pct, 2) if ems.h2_soc_pct.size == ts.n_steps else 0.0,
        }
    )

    full_path = out / "dispatch_timeseries.csv"
    df.to_csv(full_path, index=False, encoding="utf-8-sig")

    # Export worst/longest outage slice (+12h pre-buffer and +12h post-buffer)
    buf = int(round(12.0 / ts.timestep_h))
    if ts.outage_events:
        worst_ev = max(ts.outage_events, key=lambda e: e["duration_h"])
        st = max(0, worst_ev["start_step"] - buf)
        ed = min(ts.n_steps, worst_ev["end_step"] + buf)
    else:
        # Fallback: peak load day
        peak_step = int(np.argmax(ts.load_total))
        st = max(0, peak_step - buf)
        ed = min(ts.n_steps, peak_step + buf)

    slice_path = out / "outage_slice.csv"
    df.iloc[st:ed].to_csv(slice_path, index=False, encoding="utf-8-sig")
    return full_path, slice_path
