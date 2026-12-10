"""Seamless <=10~20ms grid-to-island transition edge transient audit."""

from __future__ import annotations

from typing import Any, Dict, List

from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import InstalledCapacities, TransientSwitchAudit


class TransientAuditor:
    """Audits every grid-to-island transition edge (xi[t-1]=1 -> xi[t]=0)."""

    def __init__(self, config: ProjectConfig, caps: InstalledCapacities) -> None:
        self.config = config
        self.caps = caps
        self.bess_cfg = config.assets_candidate.bess
        self.dg_cfg = config.assets_candidate.diesel_pool
        self.events: List[Dict[str, Any]] = []
        self.min_ov_margin = float("inf")
        self.min_bridge_margin = float("inf")

    def audit_edge(
        self,
        step_t: int,
        hour_h: float,
        l1_kw: float,
        l2_kw: float,
        p_pv_pre_kw: float,
        e_soc_prev_kwh: float,
    ) -> bool:
        """
        Verify at transition instant:
          1. Instantaneous GFM PCS overload capacity >= critical load
          2. Stored energy above soc_min >= cold-start bridge energy
        """
        if self.config.grid_reliability.seamless_critical_scope == "tier1":
            p_crit = l1_kw
        else:
            p_crit = l1_kw + l2_kw

        pcs_cap = self.caps.bess_pcs_kw
        bess_e = self.caps.bess_energy_kwh
        eff_ov_cap = pcs_cap * self.bess_cfg.pcs_overload_ratio * self.bess_cfg.pcs_dyn_derate
        ov_margin = eff_ov_cap - p_crit

        avail_bridge = max(0.0, e_soc_prev_kwh - self.bess_cfg.soc_layers.min * bess_e) * self.bess_cfg.eta_dis
        req_bridge = self.dg_cfg.cold_start_bridge_h * p_crit
        bridge_margin = avail_bridge - req_bridge

        # Top headroom check for sudden export loss
        headroom_kwh = max(0.0, bess_e - e_soc_prev_kwh)
        passed = (ov_margin >= -1e-6) and (bridge_margin >= -1e-6)

        self.min_ov_margin = min(self.min_ov_margin, ov_margin)
        self.min_bridge_margin = min(self.min_bridge_margin, bridge_margin)

        self.events.append(
            {
                "step": step_t,
                "hour_h": round(hour_h, 2),
                "p_crit_kw": round(p_crit, 2),
                "eff_overload_cap_kw": round(eff_ov_cap, 2),
                "overload_margin_kw": round(ov_margin, 2),
                "bridge_margin_kwh": round(bridge_margin, 3),
                "top_headroom_kwh": round(headroom_kwh, 2),
                "p_pv_pre_kw": round(p_pv_pre_kw, 2),
                "passed": bool(passed),
            }
        )
        return passed

    def summary(self) -> TransientSwitchAudit:
        n = len(self.events)
        passed = sum(1 for e in self.events if e["passed"])
        failed = n - passed
        rate = (100.0 * passed / n) if n > 0 else 100.0
        return TransientSwitchAudit(
            trip_events=n,
            pass_count=passed,
            fail_count=failed,
            pass_rate_pct=round(rate, 2),
            min_overload_margin_kw=round(self.min_ov_margin if n > 0 else 0.0, 2),
            min_bridge_energy_margin_kwh=round(self.min_bridge_margin if n > 0 else 0.0, 3),
            events_detail=self.events,
        )
