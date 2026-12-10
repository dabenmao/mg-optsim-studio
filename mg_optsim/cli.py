"""Command-line interface for MG-OptSim microgrid planning & simulation engine."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Literal

from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
from mg_optsim.finance.base_case import run_base_case
from mg_optsim.finance.cashflow import BankableFinancialEvaluator
from mg_optsim.finance.sensitivity import run_two_factor_matrix
from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.reporters.csv_exporter import export_dispatch_csvs
from mg_optsim.reporters.excel_builder import build_excel_workbook
from mg_optsim.scenarios import (
    build_aidc_microgrid_config,
    build_island_gfm_config,
    build_overseas_ci_config,
)
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import SimulationSummary


def run_pipeline(
    config: ProjectConfig,
    output_dir: Path,
    mode: Literal["aggregated_fast", "full_year_exact"] = "aggregated_fast",
    export_excel: bool = False,
    mip_rel_gap: float = 0.01,
) -> SimulationSummary:
    """Execute full Layer 1 (MILP) -> Layer 2 (Causal EMS + Aging) -> Layer 3 (Finance) pipeline."""
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = load_or_synthesize_timeseries(config)

    optimizer = HiGHSMicrogridOptimizer()
    milp_res = optimizer.solve(config, ts, mode=mode, mip_rel_gap=mip_rel_gap, time_limit_s=120.0)
    if not milp_res.success:
        raise RuntimeError(f"MILP failed for {config.project_meta.project_name}: {milp_res.status}")

    sim = FiveStateEmsSimulator()
    ems_res = sim.simulate(config, ts, milp_res.capacities, multi_year_aging=config.scenario_flags.enable_multi_year_aging)
    base_res = run_base_case(config, ts, milp_res.capacities)

    fin_eval = BankableFinancialEvaluator()
    fin_report = fin_eval.evaluate(config, ems_res, base_res, milp_result=milp_res)

    export_dispatch_csvs(ts, ems_res, output_dir)

    if export_excel:
        bess_p = config.assets_candidate.bess.capex_energy_per_kwh
        wacc_v = config.finance.wacc_real
        sens = run_two_factor_matrix(
            config,
            ts,
            milp_res.capacities,
            x_param="bess_capex_per_kwh",
            x_vals=[round(bess_p * f, 1) for f in (0.75, 0.90, 1.0, 1.15, 1.30)],
            y_param="wacc_real",
            y_vals=[round(max(0.03, wacc_v + d), 4) for d in (-0.02, -0.01, 0.0, 0.01, 0.02)],
        )
        build_excel_workbook(
            config,
            ems_res,
            base_res,
            fin_report,
            milp_res,
            sens,
            output_dir / "financial_model.xlsx",
        )

    summary = SimulationSummary(
        project_name=config.project_meta.project_name,
        scenario_template=config.project_meta.scenario_template,
        timestep_h=config.project_meta.timestep_h,
        capacities=milp_res.capacities,
        milp_result=milp_res,
        ems_kpis={
            "load_total_kwh": ems_res.load_total_kwh,
            "load_served_kwh": ems_res.load_served_kwh,
            "pv_used_kwh": ems_res.pv_used_kwh,
            "pv_curtail_pct": ems_res.pv_curtail_pct,
            "bess_eq_cycles": ems_res.bess_eq_cycles,
            "diesel_gen_kwh": ems_res.diesel_gen_kwh,
            "diesel_fuel_l": ems_res.diesel_fuel_l,
            "grid_imp_kwh": ems_res.grid_imp_kwh,
            "grid_exp_kwh": ems_res.grid_exp_kwh,
            "cfe_ratio": ems_res.cfe_ratio,
            "shed_t1_kwh": ems_res.shed_t1_kwh,
            "shed_t2_kwh": ems_res.shed_t2_kwh,
            "shed_t3_kwh": ems_res.shed_t3_kwh,
        },
        bill_summary_base=base_res.bill_summary,
        bill_summary_mg=ems_res.bill_summary,
        transient_audit=ems_res.transient_audit,
        aging_trajectory=ems_res.aging_trajectory,
        financial_report=fin_report,
        invariants={
            "milp_power_balance_res": milp_res.max_power_balance_residual,
            "ems_power_balance_res": ems_res.max_power_balance_residual,
            "ems_simul_ch_dis": ems_res.max_simul_ch_dis,
            "ems_simul_imp_exp": ems_res.max_simul_imp_exp,
            "ems_soc_violation": ems_res.max_soc_violation,
            "ems_gfm_violation": ems_res.max_gfm_violation,
            "ems_dg_min_load_violation": ems_res.max_dg_min_load_violation,
            "ending_debt_balance": fin_report.ending_debt_balance,
        },
    )

    (output_dir / "simulation_summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    return summary


def _print_summary_row(s: SimulationSummary) -> None:
    c = s.capacities
    f = s.financial_report
    fg = f.foresight_gap
    fg_str = f"{fg.demand_shave_realization_pct:.1f}% / gap {fg.foresight_gap_pct:.1f}%" if fg else "N/A"
    print(
        f"[{s.scenario_template}] {s.project_name} | "
        f"PV={c.pv_dc_kwp:,.0f}kWp BESS={c.bess_energy_kwh:,.0f}kWh/{c.bess_pcs_kw:,.0f}kW "
        f"DG={c.diesel_total_kw:,.0f}kW | "
        f"ProjIRR={f.project_irr_posttax_pct}% EqIRR={f.equity_irr_pct}% "
        f"MinDSCR={f.min_dscr} | SwitchPass={s.transient_audit.pass_rate_pct}% | "
        f"ShaveReal/Gap={fg_str} | MILP={s.milp_result.solve_time_s if s.milp_result else 0:.2f}s"
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="mg-optsim", description="MG-OptSim Microgrid Planning & EMS CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Run single JSON config")
    p_run.add_argument("--config", required=True, help="Path to ProjectConfig JSON")
    p_run.add_argument("--output", required=True, help="Output directory")
    p_run.add_argument("--mode", default="aggregated_fast", choices=["aggregated_fast", "full_year_exact"])
    p_run.add_argument("--excel", action="store_true", help="Export 3-zone Excel financial model")

    p_all = sub.add_parser("run-all", help="Run all 3 canonical scenarios")
    p_all.add_argument("--output", default="outputs", help="Root output directory")
    p_all.add_argument("--mode", default="aggregated_fast", choices=["aggregated_fast", "full_year_exact"])
    p_all.add_argument("--excel", action="store_true", help="Export 3-zone Excel financial models")

    args = parser.parse_args()
    if args.cmd == "run":
        cfg = ProjectConfig.from_json_file(args.config)
        summary = run_pipeline(cfg, Path(args.output), mode=args.mode, export_excel=args.excel)
        _print_summary_row(summary)
    elif args.cmd == "run-all":
        builders: Dict[str, ProjectConfig] = {
            "overseas_ci": build_overseas_ci_config(),
            "island_gfm": build_island_gfm_config(fixed_s3_benchmark=False),
            "aidc_microgrid": build_aidc_microgrid_config(),
        }
        out_root = Path(args.output)
        for key, cfg in builders.items():
            summary = run_pipeline(cfg, out_root / key, mode=args.mode, export_excel=args.excel)
            _print_summary_row(summary)


if __name__ == "__main__":
    main()
