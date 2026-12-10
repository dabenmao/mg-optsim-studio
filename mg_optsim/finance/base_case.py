"""Apples-to-apples Base Case simulation builder for incremental cashflow evaluation."""

from __future__ import annotations

from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import AlignedTimeSeries, EmsSimulationResult, InstalledCapacities


def run_base_case(
    config: ProjectConfig,
    ts: AlignedTimeSeries,
    proposed_caps: InstalledCapacities | None = None,
) -> EmsSimulationResult:
    """
    Simulate identical-load Base Case (0 PV, 0 BESS).
    Uses configured base_case_diesel_units_kw (or same diesel fleet if outage backup exists,
    or empty fleet if none) so incremental savings isolate microgrid PV+BESS(+DG delta) value.
    """
    if config.finance.base_case_diesel_units_kw is not None:
        base_dg = list(config.finance.base_case_diesel_units_kw)
    elif proposed_caps is not None and config.grid_reliability.outage_mode != "none":
        # Default: same backup diesel rating as baseline thermal backup
        base_dg = list(proposed_caps.diesel_units_kw)
    else:
        base_dg = []

    base_caps = InstalledCapacities(
        pv_dc_kwp=0.0,
        pv_ac_kwac=0.0,
        bess_energy_kwh=0.0,
        bess_pcs_kw=0.0,
        diesel_units_kw=base_dg,
        diesel_total_kw=sum(base_dg),
    )

    sim = FiveStateEmsSimulator()
    return sim.simulate(config, ts, base_caps, multi_year_aging=False, is_base_case=True)
