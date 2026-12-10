"""Outage mask (xi_t) and pre-outage alert mask (psi_t) generator."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np

from mg_optsim.schemas.config import GridReliabilityConfig


def generate_outage_masks(
    n_steps: int,
    timestep_h: float,
    rel_cfg: GridReliabilityConfig,
) -> Tuple[np.ndarray, np.ndarray, List[Dict[str, Any]]]:
    """
    Generate grid availability mask xi_t (1=grid up, 0=outage) and
    pre-outage warning mask psi_t (1=advance notice window before warned outage).
    """
    xi = np.ones(n_steps, dtype=np.float64)
    psi = np.zeros(n_steps, dtype=np.float64)
    events: List[Dict[str, Any]] = []

    if rel_cfg.outage_mode == "none":
        return xi, psi, events

    steps_per_hour = int(round(1.0 / timestep_h))
    notice_steps = int(round(rel_cfg.advance_notice_hours * steps_per_hour))
    rng = np.random.default_rng(rel_cfg.random_seed)

    # 1. Scheduled outages
    if rel_cfg.outage_mode in ("scheduled", "stochastic_plus_scheduled"):
        for idx, ev in enumerate(rel_cfg.scheduled_outages, start=1):
            st = int(round(ev.start_hour * steps_per_hour))
            dur = max(1, int(round(ev.duration_hours * steps_per_hour)))
            ed = min(n_steps, st + dur)
            if st < n_steps:
                xi[st:ed] = 0.0
                if ev.warned and notice_steps > 0:
                    w_st = max(0, st - notice_steps)
                    psi[w_st:st] = 1.0
                events.append(
                    {
                        "event_id": len(events) + 1,
                        "type": "scheduled",
                        "start_step": st,
                        "end_step": ed,
                        "duration_h": (ed - st) * timestep_h,
                        "warned": bool(ev.warned),
                        "label": ev.label or f"Scheduled_{idx}",
                    }
                )

    # 2. Stochastic SAIFI/SAIDI outages
    if (
        rel_cfg.outage_mode in ("stochastic", "stochastic_plus_scheduled")
        and rel_cfg.saifi_events_per_year > 0.0
        and rel_cfg.saidi_mean_hours_per_event > 0.0
    ):
        n_stoch = int(round(rel_cfg.saifi_events_per_year))
        # Divide year into n_stoch windows with jitter to avoid unrealistic clustering
        if n_stoch > 0:
            window_len = max(1, n_steps // n_stoch)
            mean_h = rel_cfg.saidi_mean_hours_per_event
            sigma = 0.45
            mu = math.log(max(mean_h, timestep_h)) - 0.5 * sigma * sigma

            for k in range(n_stoch):
                win_start = k * window_len
                win_end = min(n_steps - 1, (k + 1) * window_len)
                if win_end <= win_start:
                    continue
                st = int(rng.integers(win_start, win_end))
                dur_h = float(rng.lognormal(mean=mu, sigma=sigma))
                dur_steps = max(1, int(round(dur_h * steps_per_hour)))
                ed = min(n_steps, st + dur_steps)
                # Avoid overlapping directly into an already scheduled outage block
                if np.any(xi[st:ed] == 0.0):
                    continue
                xi[st:ed] = 0.0
                # Stochastic faults: if advance_notice_hours > 0 and duration >= 2h, half are warned (load-shedding schedule)
                warned = bool(notice_steps > 0 and dur_h >= 2.0 and (k % 2 == 0))
                if warned:
                    w_st = max(0, st - notice_steps)
                    psi[w_st:st] = 1.0
                events.append(
                    {
                        "event_id": len(events) + 1,
                        "type": "stochastic",
                        "start_step": st,
                        "end_step": ed,
                        "duration_h": (ed - st) * timestep_h,
                        "warned": warned,
                        "label": f"Random_Outage_{k+1}",
                    }
                )

    # Ensure psi is 0 wherever grid is already down (xi == 0)
    psi = np.where(xi > 0.5, psi, 0.0)
    events.sort(key=lambda e: e["start_step"])
    return xi, psi, events
