"""Peak-preserving and outage-preserving representative block aggregator for Layer 1 MILP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import numpy as np

from mg_optsim.schemas.outputs import AlignedTimeSeries


@dataclass
class AggregatedBlock:
    block_id: int
    month: int
    orig_indices: np.ndarray
    weight: float
    is_outage_block: bool
    pre_alert: bool


@dataclass
class AggregatedProblemData:
    mode: str
    timestep_h: float
    n_steps: int
    blocks: List[AggregatedBlock]
    orig_indices: np.ndarray
    step_weights: np.ndarray
    months: np.ndarray
    hours_of_day: np.ndarray
    is_weekend: np.ndarray
    pv_pu: np.ndarray
    load_t1: np.ndarray
    load_t2: np.ndarray
    load_t3c: np.ndarray
    q_load_kvar: np.ndarray
    grid_available: np.ndarray
    outage_alert: np.ndarray
    # Block boundaries inside concatenated array [0 .. n_steps-1]
    block_starts: List[int]
    block_ends: List[int]
    block_is_outage: List[bool]
    block_pre_alert: List[bool]
    block_day_groups: List[List[np.ndarray]]  # per-block list of 1-day step index arrays for flex load
    wind_pu: np.ndarray = None  # type: ignore[assignment]
    load_thermal_kwth: np.ndarray = None  # type: ignore[assignment]


def build_aggregated_blocks(ts: AlignedTimeSeries, mode: str = "aggregated_fast") -> AggregatedProblemData:
    """
    Construct either:
      - 'full_year_exact': single contiguous block covering full N_T steps with weight 1.0
      - 'aggregated_fast': per-month outage blocks + peak demand day + typical weekday + typical weekend
        preserving exact monthly day count and peak demand peaks.
    """
    steps_per_day = int(round(24.0 / ts.timestep_h))

    if mode == "full_year_exact":
        idx = np.arange(ts.n_steps, dtype=np.int32)
        blk = AggregatedBlock(
            block_id=0,
            month=0,
            orig_indices=idx,
            weight=1.0,
            is_outage_block=False,
            pre_alert=False,
        )
        day_groups = [idx[d * steps_per_day : (d + 1) * steps_per_day] for d in range(365)]
        return AggregatedProblemData(
            mode=mode,
            timestep_h=ts.timestep_h,
            n_steps=ts.n_steps,
            blocks=[blk],
            orig_indices=idx,
            step_weights=np.ones(ts.n_steps, dtype=np.float64),
            months=ts.months,
            hours_of_day=ts.hours_of_day,
            is_weekend=ts.is_weekend,
            pv_pu=ts.pv_pu,
            load_t1=ts.load_t1,
            load_t2=ts.load_t2,
            load_t3c=ts.load_t3c,
            q_load_kvar=ts.q_load_kvar,
            grid_available=ts.grid_available,
            outage_alert=ts.outage_alert,
            block_starts=[0],
            block_ends=[ts.n_steps - 1],
            block_is_outage=[False],
            block_pre_alert=[False],
            block_day_groups=[day_groups],
            wind_pu=ts.wind_pu if ts.wind_pu.size == ts.n_steps else np.zeros(ts.n_steps, dtype=np.float64),
        )

    # Aggregated fast mode: organize days by month (days 0..364)
    day_months = np.array([ts.months[d * steps_per_day] for d in range(365)], dtype=np.int32)
    day_weekend = np.array([ts.is_weekend[d * steps_per_day] for d in range(365)], dtype=bool)
    day_has_outage = np.array(
        [np.any(ts.grid_available[d * steps_per_day : (d + 1) * steps_per_day] < 0.5) for d in range(365)],
        dtype=bool,
    )
    day_outage_hours = np.array(
        [np.sum(1.0 - ts.grid_available[d * steps_per_day : (d + 1) * steps_per_day]) * ts.timestep_h for d in range(365)],
        dtype=np.float64,
    )
    total_load = ts.load_total
    day_peak_load = np.array(
        [np.max(total_load[d * steps_per_day : (d + 1) * steps_per_day]) for d in range(365)],
        dtype=np.float64,
    )
    day_mean_load = np.array(
        [np.mean(total_load[d * steps_per_day : (d + 1) * steps_per_day]) for d in range(365)],
        dtype=np.float64,
    )
    day_mean_pv = np.array(
        [np.mean(ts.pv_pu[d * steps_per_day : (d + 1) * steps_per_day]) for d in range(365)],
        dtype=np.float64,
    )

    # Group contiguous outage day sequences so multi-day typhoon outages stay intact
    blocks: List[AggregatedBlock] = []
    used_days = np.zeros(365, dtype=bool)
    blk_id = 0

    for m in range(1, 13):
        m_days = np.where(day_months == m)[0]
        n_m_days = len(m_days)
        weight_used = 0.0

        # 1. Include worst contiguous outage runs:
        #    - For 1h resolution: keep up to 2 runs per month
        #    - For 15min high-res: keep multi-day runs (>=2d) or 1 worst outage day per quarter (months 1,4,7,10)
        #      scaling weight so annual outage energy/hours stay represented without bloating 15min MIP size.
        outage_days_m = [int(d) for d in m_days if day_has_outage[d]]
        runs: List[List[int]] = []
        for d in outage_days_m:
            if runs and d == runs[-1][-1] + 1:
                runs[-1].append(d)
            else:
                runs.append([d])

        keep_outage_this_m = bool(runs) and (
            steps_per_day <= 24
            or any(sum(day_outage_hours[d] for d in r) >= 24.0 for r in runs)
            or (m in (1, 4, 7, 10))
        )
        if keep_outage_this_m:
            runs.sort(key=lambda r: sum(day_outage_hours[d] for d in r), reverse=True)
            selected_runs = [r for r in runs if sum(day_outage_hours[d] for d in r) >= 24.0]
            if not selected_runs:
                selected_runs = [runs[0]]
            elif len(selected_runs) > 2:
                selected_runs = selected_runs[:2]

            total_out_h_m = sum(day_outage_hours[d] for d in outage_days_m)
            sel_out_h_m = sum(day_outage_hours[d] for r in selected_runs for d in r)
            out_scale = total_out_h_m / max(sel_out_h_m, 1e-6)
            for idx_r, r in enumerate(selected_runs):
                for d in r:
                    used_days[d] = True
                is_storm = sum(day_outage_hours[d] for d in r) >= 24.0
                w = 1.0 if is_storm else min(float(n_m_days - len(r)), max(1.0, out_scale if idx_r == 0 else 1.0))
                max_allow = max(1.0, float(n_m_days) - weight_used - 2.0)
                w = min(w, max_allow)
                if is_storm:
                    w = 1.0
                st_idx = r[0] * steps_per_day
                ed_idx = (r[-1] + 1) * steps_per_day
                pre_alert = bool(np.any(ts.outage_alert[max(0, st_idx - steps_per_day) : ed_idx] > 0.5))
                blocks.append(
                    AggregatedBlock(
                        block_id=blk_id,
                        month=m,
                        orig_indices=np.arange(st_idx, ed_idx, dtype=np.int32),
                        weight=w,
                        is_outage_block=True,
                        pre_alert=pre_alert,
                    )
                )
                blk_id += 1
                weight_used += w * len(r)

        # 2. Peak-load day in month m (preserving exact monthly peak demand)
        avail_m = [int(d) for d in m_days if not used_days[d]]
        if avail_m and weight_used < n_m_days - 1e-6:
            peak_d = max(avail_m, key=lambda d: day_peak_load[d])
            used_days[peak_d] = True
            w_peak = min(1.0, float(n_m_days) - weight_used)
            st_idx = peak_d * steps_per_day
            blocks.append(
                AggregatedBlock(
                    block_id=blk_id,
                    month=m,
                    orig_indices=np.arange(st_idx, st_idx + steps_per_day, dtype=np.int32),
                    weight=w_peak,
                    is_outage_block=False,
                    pre_alert=False,
                )
            )
            blk_id += 1
            weight_used += w_peak

        # 3. Remaining weight split across typical weekday and typical weekend
        rem_days = [int(d) for d in m_days if not used_days[d]]
        rem_weight = max(0.0, float(n_m_days) - weight_used)
        if rem_days and rem_weight > 1e-6:
            wkdays = [d for d in rem_days if not day_weekend[d]] or rem_days
            wkends = [d for d in rem_days if day_weekend[d]] or rem_days

            n_wkd_orig = sum(1 for d in m_days if not day_weekend[d] and not used_days[d])
            n_wke_orig = sum(1 for d in m_days if day_weekend[d] and not used_days[d])
            denom = max(n_wkd_orig + n_wke_orig, 1)
            w_wkd = rem_weight * (n_wkd_orig / denom) if n_wkd_orig > 0 else 0.0
            w_wke = rem_weight - w_wkd

            if w_wkd > 1e-6:
                mean_l = float(np.mean([day_mean_load[d] for d in wkdays]))
                mean_p = float(np.mean([day_mean_pv[d] for d in wkdays]))
                rep_wkd = min(
                    wkdays,
                    key=lambda d: ((day_mean_load[d] - mean_l) / max(mean_l, 1.0)) ** 2
                    + ((day_mean_pv[d] - mean_p) / max(mean_p, 0.1)) ** 2,
                )
                st_idx = rep_wkd * steps_per_day
                blocks.append(
                    AggregatedBlock(
                        block_id=blk_id,
                        month=m,
                        orig_indices=np.arange(st_idx, st_idx + steps_per_day, dtype=np.int32),
                        weight=w_wkd,
                        is_outage_block=False,
                        pre_alert=False,
                    )
                )
                blk_id += 1

            if w_wke > 1e-6:
                mean_l = float(np.mean([day_mean_load[d] for d in wkends]))
                mean_p = float(np.mean([day_mean_pv[d] for d in wkends]))
                rep_wke = min(
                    wkends,
                    key=lambda d: ((day_mean_load[d] - mean_l) / max(mean_l, 1.0)) ** 2
                    + ((day_mean_pv[d] - mean_p) / max(mean_p, 0.1)) ** 2,
                )
                st_idx = rep_wke * steps_per_day
                blocks.append(
                    AggregatedBlock(
                        block_id=blk_id,
                        month=m,
                        orig_indices=np.arange(st_idx, st_idx + steps_per_day, dtype=np.int32),
                        weight=w_wke,
                        is_outage_block=False,
                        pre_alert=False,
                    )
                )
                blk_id += 1

    # Concatenate blocks
    orig_list = []
    weights_list = []
    block_starts: List[int] = []
    block_ends: List[int] = []
    block_is_outage: List[bool] = []
    block_pre_alert: List[bool] = []
    block_day_groups: List[List[np.ndarray]] = []

    cursor = 0
    for blk in blocks:
        n_b = len(blk.orig_indices)
        orig_list.append(blk.orig_indices)
        weights_list.append(np.full(n_b, blk.weight, dtype=np.float64))
        block_starts.append(cursor)
        block_ends.append(cursor + n_b - 1)
        block_is_outage.append(blk.is_outage_block)
        block_pre_alert.append(blk.pre_alert)

        n_days_blk = max(1, n_b // steps_per_day)
        d_groups = []
        for dd in range(n_days_blk):
            s_i = cursor + dd * steps_per_day
            e_i = min(cursor + n_b, s_i + steps_per_day)
            d_groups.append(np.arange(s_i, e_i, dtype=np.int32))
        block_day_groups.append(d_groups)
        cursor += n_b

    all_orig = np.concatenate(orig_list)
    all_weights = np.concatenate(weights_list)

    return AggregatedProblemData(
        mode=mode,
        timestep_h=ts.timestep_h,
        n_steps=int(all_orig.shape[0]),
        blocks=blocks,
        orig_indices=all_orig,
        step_weights=all_weights,
        months=ts.months[all_orig],
        hours_of_day=ts.hours_of_day[all_orig],
        is_weekend=ts.is_weekend[all_orig],
        pv_pu=ts.pv_pu[all_orig],
        load_t1=ts.load_t1[all_orig],
        load_t2=ts.load_t2[all_orig],
        load_t3c=ts.load_t3c[all_orig],
        q_load_kvar=ts.q_load_kvar[all_orig],
        grid_available=ts.grid_available[all_orig],
        outage_alert=ts.outage_alert[all_orig],
        block_starts=block_starts,
        block_ends=block_ends,
        block_is_outage=block_is_outage,
        block_pre_alert=block_pre_alert,
        block_day_groups=block_day_groups,
        wind_pu=(
            ts.wind_pu[all_orig]
            if ts.wind_pu.size == ts.n_steps
            else np.zeros(int(all_orig.shape[0]), dtype=np.float64)
        ),
        load_thermal_kwth=(
            ts.load_thermal_kwth[all_orig]
            if ts.load_thermal_kwth.size == ts.n_steps
            else np.zeros(int(all_orig.shape[0]), dtype=np.float64)
        ),
    )
