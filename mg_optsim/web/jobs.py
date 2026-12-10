"""Background job manager, pre-loaded scenario registry, and time-series slicer."""

from __future__ import annotations

import json
import math
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import numpy as np
import pandas as pd

from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
from mg_optsim.finance.base_case import run_base_case
from mg_optsim.finance.cashflow import BankableFinancialEvaluator
from mg_optsim.finance.monte_carlo import run_monte_carlo_risk
from mg_optsim.finance.multi_year_expansion import run_multi_year_expansion
from mg_optsim.finance.ost_surface import run_ost_surface
from mg_optsim.finance.sensitivity import run_two_factor_matrix
from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
from mg_optsim.profiles.loader import MONTH_DAYS, load_or_synthesize_timeseries
from mg_optsim.reporters.csv_exporter import export_dispatch_csvs
from mg_optsim.reporters.excel_builder import build_excel_workbook
from mg_optsim.reporters.proposal_builder import build_pdf_proposal, build_word_proposal
from mg_optsim.scenarios import (
    build_aidc_microgrid_config,
    build_island_gfm_config,
    build_overseas_ci_config,
)
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import InstalledCapacities, SimulationSummary

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
OUTPUTS_ROOT = PROJECT_ROOT / "outputs"
WEB_RUNS_ROOT = OUTPUTS_ROOT / "web_runs"
WEB_UPLOADS_ROOT = OUTPUTS_ROOT / "web_uploads"

ARTIFACT_MAP = {
    "excel": ("financial_model.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "dispatch_csv": ("dispatch_timeseries.csv", "text/csv; charset=utf-8"),
    "outage_csv": ("outage_slice.csv", "text/csv; charset=utf-8"),
    "summary_json": ("simulation_summary.json", "application/json"),
    "config_json": ("project_config.json", "application/json"),
}


def sanitize_json(obj: Any) -> Any:
    """Recursively convert NaN/Inf floats to None so FastAPI JSON encoding never fails."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    return obj


@dataclass
class JobRecord:
    job_id: str
    scheme_label: str
    scenario_template: str
    status: Literal["queued", "running", "completed", "failed"]
    progress_pct: int
    stage_message: str
    created_at: str
    elapsed_s: float
    run_mode: Literal["optimize_milp", "fixed_backtest"]
    output_dir: Path
    config_dict: Dict[str, Any]
    summary_dict: Optional[Dict[str, Any]] = None
    sensitivity_dict: Optional[Dict[str, Any]] = None
    ost_dict: Optional[Dict[str, Any]] = None
    multi_year_dict: Optional[Dict[str, Any]] = None
    monte_carlo_dict: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    preloaded: bool = False


class JobManager:
    """Thread-pooled asynchronous job runner & pre-loaded outputs registry."""

    def __init__(self, outputs_root: Path = OUTPUTS_ROOT) -> None:
        self.outputs_root = outputs_root
        self.web_runs_root = outputs_root / "web_runs"
        self.web_uploads_root = outputs_root / "web_uploads"
        self.weather_cache_root = outputs_root / "weather_cache"
        self.web_runs_root.mkdir(parents=True, exist_ok=True)
        self.web_uploads_root.mkdir(parents=True, exist_ok=True)
        self.weather_cache_root.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._jobs: Dict[str, JobRecord] = {}
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._preload_existing()

    def _default_config_for_template(self, template: str) -> Dict[str, Any]:
        if template == "island_gfm":
            return build_island_gfm_config(False).model_dump()
        if template == "aidc_microgrid":
            return build_aidc_microgrid_config().model_dump()
        return build_overseas_ci_config().model_dump()

    def _preload_existing(self) -> None:
        preloaded_specs = [
            ("preset_overseas_ci", "海外弱电网工商业 (MILP最优)", "overseas_ci", self.outputs_root / "overseas_ci"),
            ("preset_island_gfm", "海岛构网型微网 (MILP最优)", "island_gfm", self.outputs_root / "island_gfm"),
            ("preset_aidc_microgrid", "AIDC智算动态增容 (MILP最优)", "aidc_microgrid", self.outputs_root / "aidc_microgrid"),
        ]
        for jid, label, tmpl, folder in preloaded_specs:
            sum_path = folder / "simulation_summary.json"
            if sum_path.exists():
                try:
                    summary = json.loads(sum_path.read_text(encoding="utf-8"))
                    cfg_path = folder / "project_config.json"
                    if cfg_path.exists():
                        cfg_dict = json.loads(cfg_path.read_text(encoding="utf-8"))
                    else:
                        cfg_dict = self._default_config_for_template(tmpl)
                    sens_path = folder / "sensitivity.json"
                    sens_dict = json.loads(sens_path.read_text(encoding="utf-8")) if sens_path.exists() else None
                    ost_path = folder / "ost_surface.json"
                    ost_dict = json.loads(ost_path.read_text(encoding="utf-8")) if ost_path.exists() else None
                    my_path = folder / "multi_year_expansion.json"
                    my_dict = json.loads(my_path.read_text(encoding="utf-8")) if my_path.exists() else None
                    mc_path = folder / "monte_carlo_risk.json"
                    mc_dict = json.loads(mc_path.read_text(encoding="utf-8")) if mc_path.exists() else None
                    rec = JobRecord(
                        job_id=jid,
                        scheme_label=label,
                        scenario_template=summary.get("scenario_template", tmpl),
                        status="completed",
                        progress_pct=100,
                        stage_message="已完成 (预置基准方案)",
                        created_at=datetime.fromtimestamp(sum_path.stat().st_mtime).isoformat(timespec="seconds"),
                        elapsed_s=float((summary.get("milp_result") or {}).get("solve_time_s", 0.0)),
                        run_mode="optimize_milp",
                        output_dir=folder,
                        config_dict=cfg_dict,
                        summary_dict=sanitize_json(summary),
                        sensitivity_dict=sanitize_json(sens_dict) if sens_dict else None,
                        ost_dict=sanitize_json(ost_dict) if ost_dict else None,
                        multi_year_dict=sanitize_json(my_dict) if my_dict else None,
                        monte_carlo_dict=sanitize_json(mc_dict) if mc_dict else None,
                        preloaded=True,
                    )
                    self._jobs[jid] = rec
                except Exception:
                    continue

        # Also reload any previously completed web_runs
        for folder in sorted(self.web_runs_root.iterdir()):
            if not folder.is_dir():
                continue
            sum_path = folder / "simulation_summary.json"
            cfg_path = folder / "project_config.json"
            if sum_path.exists() and cfg_path.exists():
                try:
                    summary = json.loads(sum_path.read_text(encoding="utf-8"))
                    cfg_dict = json.loads(cfg_path.read_text(encoding="utf-8"))
                    meta_path = folder / "job_meta.json"
                    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
                    sens_path = folder / "sensitivity.json"
                    sens_dict = json.loads(sens_path.read_text(encoding="utf-8")) if sens_path.exists() else None
                    ost_path = folder / "ost_surface.json"
                    ost_dict = json.loads(ost_path.read_text(encoding="utf-8")) if ost_path.exists() else None
                    my_path = folder / "multi_year_expansion.json"
                    my_dict = json.loads(my_path.read_text(encoding="utf-8")) if my_path.exists() else None
                    mc_path = folder / "monte_carlo_risk.json"
                    mc_dict = json.loads(mc_path.read_text(encoding="utf-8")) if mc_path.exists() else None
                    jid = folder.name
                    self._jobs[jid] = JobRecord(
                        job_id=jid,
                        scheme_label=meta.get("scheme_label", summary.get("project_name", jid)),
                        scenario_template=summary.get("scenario_template", "overseas_ci"),
                        status="completed",
                        progress_pct=100,
                        stage_message="已完成",
                        created_at=meta.get("created_at", datetime.now().isoformat(timespec="seconds")),
                        elapsed_s=float(meta.get("elapsed_s", 0.0)),
                        run_mode=meta.get("run_mode", "optimize_milp"),
                        output_dir=folder,
                        config_dict=cfg_dict,
                        summary_dict=sanitize_json(summary),
                        sensitivity_dict=sanitize_json(sens_dict) if sens_dict else None,
                        ost_dict=sanitize_json(ost_dict) if ost_dict else None,
                        multi_year_dict=sanitize_json(my_dict) if my_dict else None,
                        monte_carlo_dict=sanitize_json(mc_dict) if mc_dict else None,
                        preloaded=False,
                    )
                except Exception:
                    continue

    def _artifact_info(self, rec: JobRecord) -> Dict[str, Dict[str, Any]]:
        info: Dict[str, Dict[str, Any]] = {}
        for key, (fname, _) in ARTIFACT_MAP.items():
            p = rec.output_dir / fname
            if key == "config_json" and not p.exists() and rec.config_dict:
                info[key] = {"exists": True, "filename": fname, "size_bytes": len(json.dumps(rec.config_dict))}
            else:
                info[key] = {
                    "exists": p.exists(),
                    "filename": fname,
                    "size_bytes": p.stat().st_size if p.exists() else 0,
                }
        return info

    def list_jobs(self) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._jobs.values())
        items.sort(key=lambda r: (0 if r.preloaded else 1, r.created_at), reverse=True)
        out: List[Dict[str, Any]] = []
        for r in items:
            row: Dict[str, Any] = {
                "job_id": r.job_id,
                "scheme_label": r.scheme_label,
                "scenario_template": r.scenario_template,
                "status": r.status,
                "progress_pct": r.progress_pct,
                "stage_message": r.stage_message,
                "created_at": r.created_at,
                "elapsed_s": r.elapsed_s,
                "run_mode": r.run_mode,
                "preloaded": r.preloaded,
                "error": r.error,
                "artifacts": self._artifact_info(r),
            }
            if r.summary_dict:
                fin = r.summary_dict.get("financial_report") or {}
                ta = r.summary_dict.get("transient_audit") or {}
                row["kpis"] = {
                    "capacities": r.summary_dict.get("capacities"),
                    "total_capex": fin.get("total_capex"),
                    "lcoe_per_kwh": fin.get("lcoe_per_kwh"),
                    "project_irr_posttax_pct": fin.get("project_irr_posttax_pct"),
                    "equity_irr_pct": fin.get("equity_irr_pct"),
                    "npv_wacc": fin.get("npv_wacc"),
                    "min_dscr": fin.get("min_dscr"),
                    "pass_rate_pct": ta.get("pass_rate_pct"),
                    "foresight_gap": fin.get("foresight_gap"),
                    "currency": (r.config_dict.get("project_meta") or {}).get("currency", "USD"),
                    "timestep_h": r.summary_dict.get("timestep_h"),
                }
            out.append(row)
        return sanitize_json(out)

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            r = self._jobs.get(job_id)
        if not r:
            return None
        return sanitize_json(
            {
                "job_id": r.job_id,
                "scheme_label": r.scheme_label,
                "scenario_template": r.scenario_template,
                "status": r.status,
                "progress_pct": r.progress_pct,
                "stage_message": r.stage_message,
                "created_at": r.created_at,
                "elapsed_s": r.elapsed_s,
                "run_mode": r.run_mode,
                "preloaded": r.preloaded,
                "error": r.error,
                "config": r.config_dict,
                "summary": r.summary_dict,
                "sensitivity": r.sensitivity_dict,
                "ost": r.ost_dict,
                "multi_year": r.multi_year_dict,
                "monte_carlo": r.monte_carlo_dict,
                "artifacts": self._artifact_info(r),
            }
        )

    def delete_job(self, job_id: str) -> bool:
        with self._lock:
            rec = self._jobs.pop(job_id, None)
        if rec is None:
            return False
        if (not rec.preloaded) and rec.output_dir.exists():
            shutil.rmtree(rec.output_dir, ignore_errors=True)
        return True

    def get_record(self, job_id: str) -> Optional[JobRecord]:
        with self._lock:
            return self._jobs.get(job_id)

    def submit_job(
        self,
        config: ProjectConfig,
        scheme_label: str,
        run_mode: Literal["optimize_milp", "fixed_backtest"] = "optimize_milp",
        fixed_capacities: Optional[InstalledCapacities] = None,
        milp_mode: Literal["aggregated_fast", "full_year_exact"] = "aggregated_fast",
        mip_rel_gap: float = 0.015,
        run_sensitivity: bool = True,
        export_excel: bool = True,
    ) -> JobRecord:
        job_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        out_dir = self.web_runs_root / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        cfg_dict = config.model_dump()
        config.to_json_file(out_dir / "project_config.json")

        rec = JobRecord(
            job_id=job_id,
            scheme_label=scheme_label or config.project_meta.project_name,
            scenario_template=config.project_meta.scenario_template,
            status="queued",
            progress_pct=5,
            stage_message="任务已入队，等待执行...",
            created_at=datetime.now().isoformat(timespec="seconds"),
            elapsed_s=0.0,
            run_mode=run_mode,
            output_dir=out_dir,
            config_dict=cfg_dict,
        )
        with self._lock:
            self._jobs[job_id] = rec

        self._executor.submit(
            self._execute_job,
            rec,
            config,
            fixed_capacities,
            milp_mode,
            mip_rel_gap,
            run_sensitivity,
            export_excel,
        )
        return rec

    def _update_progress(self, rec: JobRecord, pct: int, msg: str, t_start: float) -> None:
        with self._lock:
            rec.progress_pct = pct
            rec.stage_message = msg
            rec.elapsed_s = round(time.perf_counter() - t_start, 2)

    def _execute_job(
        self,
        rec: JobRecord,
        config: ProjectConfig,
        fixed_capacities: Optional[InstalledCapacities],
        milp_mode: Literal["aggregated_fast", "full_year_exact"],
        mip_rel_gap: float,
        run_sensitivity: bool,
        export_excel: bool,
    ) -> None:
        t0 = time.perf_counter()
        with self._lock:
            rec.status = "running"

        try:
            self._update_progress(rec, 12, "正在生成/对齐全年气象、负荷与停电掩码时序...", t0)
            ts = load_or_synthesize_timeseries(config)

            milp_res = None
            if rec.run_mode == "optimize_milp":
                self._update_progress(rec, 25, "Layer 1: 正在运行 HiGHS MILP 全局容量联合寻优...", t0)
                milp_res = HiGHSMicrogridOptimizer().solve(
                    config, ts, mode=milp_mode, mip_rel_gap=mip_rel_gap, time_limit_s=90.0
                )
                if not milp_res.success:
                    raise RuntimeError(f"HiGHS MILP 未找到可行解: {milp_res.status}")
                caps = milp_res.capacities
            else:
                if fixed_capacities is None:
                    raise ValueError("fixed_backtest 模式必须提供 fixed_capacities")
                caps = fixed_capacities

            self._update_progress(rec, 58, "Layer 2: 正在执行因果 EMS 五态机全真回测与雨流老化...", t0)
            sim = FiveStateEmsSimulator()
            ems_res = sim.simulate(config, ts, caps, multi_year_aging=config.scenario_flags.enable_multi_year_aging)
            base_res = run_base_case(config, ts, caps)

            self._update_progress(rec, 75, "Layer 3: 正在测算 20 年财务现金流与先验偏差...", t0)
            fin_report = BankableFinancialEvaluator().evaluate(config, ems_res, base_res, milp_result=milp_res)

            sens_data = None
            if run_sensitivity:
                self._update_progress(rec, 84, "正在计算 5×5 双因素参数敏感性热力矩阵...", t0)
                bess_p = max(10.0, config.assets_candidate.bess.capex_energy_per_kwh)
                wacc_v = config.finance.wacc_real
                sens_data = run_two_factor_matrix(
                    config,
                    ts,
                    caps,
                    x_param="bess_capex_per_kwh",
                    x_vals=[round(bess_p * f, 1) for f in (0.75, 0.90, 1.0, 1.15, 1.30)],
                    y_param="wacc_real",
                    y_vals=[round(max(0.03, wacc_v + d), 4) for d in (-0.02, -0.01, 0.0, 0.01, 0.02)],
                )
                (rec.output_dir / "sensitivity.json").write_text(
                    json.dumps(sanitize_json(sens_data), indent=2), encoding="utf-8"
                )

            self._update_progress(rec, 92, "正在生成逐时 CSV 与投行三区 Excel 报表...", t0)
            export_dispatch_csvs(ts, ems_res, rec.output_dir)
            if export_excel:
                build_excel_workbook(
                    config,
                    ems_res,
                    base_res,
                    fin_report,
                    milp_res,
                    sens_data,
                    rec.output_dir / "financial_model.xlsx",
                )

            summary = SimulationSummary(
                project_name=config.project_meta.project_name,
                scenario_template=config.project_meta.scenario_template,
                timestep_h=config.project_meta.timestep_h,
                capacities=caps,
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
                    "wind_used_kwh": ems_res.wind_used_kwh,
                    "ev_load_kwh": ems_res.ev_load_kwh,
                    "dr_curt_kwh": ems_res.dr_curt_kwh,
                    "annual_dr_revenue": ems_res.annual_dr_revenue,
                    "chp_elec_kwh": ems_res.chp_elec_kwh,
                    "chp_heat_kwhth": ems_res.chp_heat_kwhth,
                    "boiler_heat_kwhth": ems_res.boiler_heat_kwhth,
                    "thermal_load_kwhth": ems_res.thermal_load_kwhth,
                    "annual_gas_cost": ems_res.annual_gas_cost,
                    "electrolyzer_kwh": ems_res.electrolyzer_kwh,
                    "h2_produced_kg": ems_res.h2_produced_kg,
                    "h2_sold_kg": ems_res.h2_sold_kg,
                    "fuel_cell_kwh": ems_res.fuel_cell_kwh,
                    "annual_h2_revenue": ems_res.annual_h2_revenue,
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
                    "milp_power_balance_res": milp_res.max_power_balance_residual if milp_res else 0.0,
                    "ems_power_balance_res": ems_res.max_power_balance_residual,
                    "ems_simul_ch_dis": ems_res.max_simul_ch_dis,
                    "ems_simul_imp_exp": ems_res.max_simul_imp_exp,
                    "ems_soc_violation": ems_res.max_soc_violation,
                    "ems_gfm_violation": ems_res.max_gfm_violation,
                    "ems_dg_min_load_violation": ems_res.max_dg_min_load_violation,
                    "ending_debt_balance": fin_report.ending_debt_balance,
                },
            )
            summary_clean = sanitize_json(summary.model_dump())
            (rec.output_dir / "simulation_summary.json").write_text(
                json.dumps(summary_clean, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            elapsed = round(time.perf_counter() - t0, 2)
            (rec.output_dir / "job_meta.json").write_text(
                json.dumps(
                    {
                        "scheme_label": rec.scheme_label,
                        "created_at": rec.created_at,
                        "elapsed_s": elapsed,
                        "run_mode": rec.run_mode,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            with self._lock:
                rec.summary_dict = summary_clean
                rec.sensitivity_dict = sanitize_json(sens_data) if sens_data else None
                rec.progress_pct = 100
                rec.stage_message = "仿真与财务评价完成"
                rec.elapsed_s = elapsed
                rec.status = "completed"

        except Exception as exc:
            with self._lock:
                rec.status = "failed"
                rec.error = str(exc)
                rec.stage_message = f"执行失败: {exc}"
                rec.elapsed_s = round(time.perf_counter() - t0, 2)

    def compute_custom_sensitivity(
        self,
        rec: JobRecord,
        x_param: str,
        y_param: str,
    ) -> Dict[str, Any]:
        """Compute an on-demand 5x5 sensitivity heatmap for a completed job."""
        if not rec.summary_dict:
            raise ValueError("Job has no completed summary yet")
        cfg = ProjectConfig.model_validate(rec.config_dict)
        caps = InstalledCapacities.model_validate(rec.summary_dict["capacities"])
        ts = load_or_synthesize_timeseries(cfg)

        param_defaults = {
            "bess_capex_per_kwh": cfg.assets_candidate.bess.capex_energy_per_kwh,
            "pv_capex_per_kwp": cfg.assets_candidate.pv.capex_dc_per_kwp,
            "fuel_price_per_l": cfg.assets_candidate.diesel_pool.fuel_price_per_l,
            "wacc_real": cfg.finance.wacc_real,
            "grid_escalation_pct": cfg.tariff.grid_escalation_pct,
        }

        def make_vals(p_name: str) -> List[float]:
            base_v = param_defaults[p_name]
            if p_name == "wacc_real":
                return [round(max(0.02, base_v + d), 4) for d in (-0.02, -0.01, 0.0, 0.01, 0.02)]
            if p_name == "grid_escalation_pct":
                return [round(max(0.0, base_v + d), 4) for d in (-0.02, -0.01, 0.0, 0.01, 0.02)]
            return [round(max(0.1, base_v * f), 2) for f in (0.75, 0.90, 1.0, 1.15, 1.30)]

        sens = run_two_factor_matrix(cfg, ts, caps, x_param, make_vals(x_param), y_param, make_vals(y_param))
        clean = sanitize_json(sens)
        with self._lock:
            rec.sensitivity_dict = clean
        if rec.output_dir.exists():
            (rec.output_dir / "sensitivity.json").write_text(json.dumps(clean, indent=2), encoding="utf-8")
        return clean

    def _compute_tou_rates_for_df(self, config_dict: Dict[str, Any], df: pd.DataFrame) -> np.ndarray:
        """Compute exact TOU buy rate ($/kWh) matching each DataFrame row's month/day/hour."""
        tariff = (config_dict or {}).get("tariff") or {}
        seasons = tariff.get("seasons") or []
        rates_map = tariff.get("tou_energy_rates") or {}
        if not seasons or not rates_map:
            return np.zeros(len(df), dtype=np.float64)

        m_to_s: Dict[int, str] = {}
        for s in seasons:
            for m in s.get("months", []):
                m_to_s[int(m)] = str(s["name"])
        default_s = str(seasons[0]["name"])

        months = df["month"].to_numpy(dtype=np.int32)
        days0 = (df["day"].to_numpy(dtype=np.int32) - 1) if "day" in df.columns else (
            np.floor(df["hour_h"].to_numpy(dtype=np.float64) / 24.0).astype(np.int32)
        )
        hod = (df["hour_of_day"].to_numpy(dtype=np.int32)) if "hour_of_day" in df.columns else (
            np.floor(df["hour_h"].to_numpy(dtype=np.float64) % 24.0).astype(np.int32)
        )
        is_wknd = (days0 % 7) >= 5
        out = np.zeros(len(df), dtype=np.float64)

        for m in range(1, 13):
            s_name = m_to_s.get(m, default_s)
            day_rates = rates_map.get(s_name)
            if not day_rates:
                continue
            m_mask = months == m
            for wk_flag, wk_key in ((False, "weekday"), (True, "weekend")):
                hr_cfg = day_rates.get(wk_key) or {}
                sub = m_mask & (is_wknd == wk_flag)
                if not np.any(sub):
                    continue
                pk_set = set(hr_cfg.get("peak_hours") or [])
                std_raw = hr_cfg.get("std_hours")
                std_set = set(std_raw) if std_raw is not None else (set(range(24)) - pk_set)
                is_pk = np.isin(hod, list(pk_set))
                is_st = np.isin(hod, list(std_set)) & (~is_pk)
                arr = np.where(is_pk, float(hr_cfg.get("peak", 0.0)), np.where(is_st, float(hr_cfg.get("std", 0.0)), float(hr_cfg.get("offpeak", 0.0))))
                out[sub] = arr[sub]
        return out

    def read_timeseries_slice(
        self,
        rec: JobRecord,
        slice_mode: Literal["outage", "peak_day", "month", "range", "full"] = "outage",
        month: int = 1,
        max_points: int = 960,
        start_day: int = 1,
        end_day: int = 7,
    ) -> Dict[str, Any]:
        """Load and optionally downsample dispatch CSV for smooth ECharts & Oscilloscope rendering."""
        if slice_mode == "outage":
            p_out = rec.output_dir / "outage_slice.csv"
            if p_out.exists():
                df = pd.read_csv(p_out)
            else:
                df = pd.read_csv(rec.output_dir / "dispatch_timeseries.csv").iloc[:192]
        else:
            df = pd.read_csv(rec.output_dir / "dispatch_timeseries.csv")
            if slice_mode == "month":
                df = df[df["month"] == int(month)].reset_index(drop=True)
            elif slice_mode == "range":
                lo_d = max(1, min(365, int(start_day)))
                hi_d = max(lo_d, min(365, int(end_day)))
                df = df[(df["day"] >= lo_d) & (df["day"] <= hi_d)].reset_index(drop=True)
            elif slice_mode == "peak_day":
                tot = df["load_t1_kw"] + df["load_t2_kw"] + df["load_t3c_kw"] + df["flex_load_kw"]
                pk_idx = int(tot.idxmax())
                # +/- 3.5 days window
                dt_h = float(df["hour_h"].iloc[1] - df["hour_h"].iloc[0]) if len(df) > 1 else 1.0
                half = int(round(84.0 / max(dt_h, 0.25)))
                st = max(0, pk_idx - half)
                ed = min(len(df), pk_idx + half)
                df = df.iloc[st:ed].reset_index(drop=True)

        # Attach optional/backward-compatible columns & TOU buy rate before bucket aggregation
        for opt_col, def_val in (
            ("wind_used_kw", 0.0),
            ("wind_curt_kw", 0.0),
            ("dr_curt_kw", 0.0),
            ("pue", 1.0),
            ("chp_elec_kw", 0.0),
            ("chp_heat_kwth", 0.0),
            ("boiler_heat_kwth", 0.0),
            ("tes_soc_pct", 0.0),
            ("elz_kw", 0.0),
            ("fc_kw", 0.0),
            ("h2_soc_pct", 0.0),
        ):
            if opt_col not in df.columns:
                df[opt_col] = def_val
        df["tou_rate"] = self._compute_tou_rates_for_df(rec.config_dict, df)

        total_rows = len(df)
        if total_rows > max_points and max_points > 0:
            stride = max(1, math.ceil(total_rows / max_points))
            grp = np.arange(total_rows) // stride
            df_g = df.groupby(grp, as_index=False).agg(
                {
                    "hour_h": "first",
                    "month": "first",
                    "grid_available_xi": "min",
                    "outage_alert_psi": "max",
                    "fsm_state": "max",
                    "load_t1_kw": "mean",
                    "load_t2_kw": "mean",
                    "load_t3c_kw": "mean",
                    "flex_load_kw": "mean",
                    "dr_curt_kw": "mean",
                    "pue": "mean",
                    "pv_raw_kw": "mean",
                    "pv_used_kw": "mean",
                    "pv_curt_kw": "mean",
                    "wind_used_kw": "mean",
                    "wind_curt_kw": "mean",
                    "bess_ch_kw": "mean",
                    "bess_dis_kw": "mean",
                    "bess_soc_pct": "mean",
                    "diesel_total_kw": "mean",
                    "grid_imp_kw": "mean",
                    "grid_exp_kw": "mean",
                    "q_imp_kvar": "mean",
                    "q_pcs_kvar": "mean",
                    "shed_t1_kw": "mean",
                    "shed_t2_kw": "mean",
                    "shed_t3_kw": "mean",
                    "chp_elec_kw": "mean",
                    "chp_heat_kwth": "mean",
                    "boiler_heat_kwth": "mean",
                    "tes_soc_pct": "mean",
                    "elz_kw": "mean",
                    "fc_kw": "mean",
                    "h2_soc_pct": "mean",
                    "tou_rate": "mean",
                }
            )
            df = df_g

        load_tot = df["load_t1_kw"] + df["load_t2_kw"] + df["load_t3c_kw"] + df["flex_load_kw"]
        shed_tot = df["shed_t1_kw"] + df["shed_t2_kw"] + df["shed_t3_kw"]
        return sanitize_json(
            {
                "slice_mode": slice_mode,
                "points": int(len(df)),
                "original_points": int(total_rows),
                "hour_h": np.round(df["hour_h"], 2).tolist(),
                "month": df["month"].astype(int).tolist(),
                "grid_available_xi": df["grid_available_xi"].tolist(),
                "fsm_state": df["fsm_state"].astype(int).tolist(),
                "load_total_kw": np.round(load_tot, 2).tolist(),
                "load_t1_kw": np.round(df["load_t1_kw"], 2).tolist(),
                "load_t2_kw": np.round(df["load_t2_kw"], 2).tolist(),
                "load_t3c_kw": np.round(df["load_t3c_kw"], 2).tolist(),
                "flex_load_kw": np.round(df["flex_load_kw"], 2).tolist(),
                "dr_curt_kw": np.round(df["dr_curt_kw"], 2).tolist(),
                "pue": np.round(df["pue"], 3).tolist(),
                "pv_used_kw": np.round(df["pv_used_kw"], 2).tolist(),
                "pv_curt_kw": np.round(df["pv_curt_kw"], 2).tolist(),
                "wind_used_kw": np.round(df["wind_used_kw"], 2).tolist(),
                "wind_curt_kw": np.round(df["wind_curt_kw"], 2).tolist(),
                "bess_ch_kw": np.round(df["bess_ch_kw"], 2).tolist(),
                "bess_dis_kw": np.round(df["bess_dis_kw"], 2).tolist(),
                "bess_soc_pct": np.round(df["bess_soc_pct"], 2).tolist(),
                "diesel_total_kw": np.round(df["diesel_total_kw"], 2).tolist(),
                "grid_imp_kw": np.round(df["grid_imp_kw"], 2).tolist(),
                "grid_exp_kw": np.round(df["grid_exp_kw"], 2).tolist(),
                "q_imp_kvar": np.round(df["q_imp_kvar"], 2).tolist(),
                "q_pcs_kvar": np.round(df["q_pcs_kvar"], 2).tolist(),
                "shed_total_kw": np.round(shed_tot, 2).tolist(),
                "chp_elec_kw": np.round(df["chp_elec_kw"], 2).tolist(),
                "chp_heat_kwth": np.round(df["chp_heat_kwth"], 2).tolist(),
                "boiler_heat_kwth": np.round(df["boiler_heat_kwth"], 2).tolist(),
                "tes_soc_pct": np.round(df["tes_soc_pct"], 2).tolist(),
                "elz_kw": np.round(df["elz_kw"], 2).tolist(),
                "fc_kw": np.round(df["fc_kw"], 2).tolist(),
                "h2_soc_pct": np.round(df["h2_soc_pct"], 2).tolist(),
                "tou_rate": np.round(df["tou_rate"], 4).tolist(),
            }
        )

    def export_timeseries_window_csv(self, rec: JobRecord, start_day: int = 1, end_day: int = 7) -> bytes:
        csv_path = rec.output_dir / "dispatch_timeseries.csv"
        if not csv_path.exists():
            raise FileNotFoundError(str(csv_path))
        df = pd.read_csv(csv_path)
        lo_d = max(1, min(365, int(start_day)))
        hi_d = max(lo_d, min(365, int(end_day)))
        sub = df[(df["day"] >= lo_d) & (df["day"] <= hi_d)].copy()
        sub["tou_rate"] = np.round(self._compute_tou_rates_for_df(rec.config_dict, sub), 4)
        return sub.to_csv(index=False).encode("utf-8-sig")

    def build_profile_preview(self, config: ProjectConfig) -> Dict[str, Any]:
        """Compute pre-simulation 365x24h DMap, monthly stats, and diurnal weekday/weekend curves."""
        ts = load_or_synthesize_timeseries(config)
        sph = max(1, int(round(1.0 / ts.timestep_h)))
        n_hourly_steps = 365 * 24 * sph

        t1_h = ts.load_t1[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
        t2_h = ts.load_t2[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
        t3_h = ts.load_t3c[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
        tot_h = t1_h + t2_h + t3_h
        pv_h = ts.pv_pu[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
        temp_h = ts.temp_amb_c[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
        pue_h = ts.pue_series[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
        wind_ms_h = (
            ts.wind_50m_ms[:n_hourly_steps].reshape(365, 24, sph).mean(axis=2)
            if ts.wind_50m_ms.size >= n_hourly_steps
            else np.zeros((365, 24), dtype=np.float64)
        )

        flex_daily_kwh = (
            float(config.loads.flex_load.daily_energy_req_kwh)
            if config.scenario_flags.enable_flex_load
            else 0.0
        )
        flex_annual_mwh = flex_daily_kwh * 365.0 / 1000.0
        rigid_annual_mwh = float(np.sum(ts.load_total) * ts.timestep_h / 1000.0)
        annual_load_mwh = rigid_annual_mwh + flex_annual_mwh
        peak_kw = float(np.max(tot_h))
        mean_kw = float(np.mean(tot_h)) + flex_daily_kwh / 24.0
        min_kw = float(np.min(tot_h))
        load_factor_pct = (mean_kw / max(peak_kw, 1e-6)) * 100.0
        pv_eq_h = float(np.sum(ts.pv_pu) * ts.timestep_h)
        outage_hours = float(np.sum(ts.grid_available < 0.5) * ts.timestep_h)

        day_to_month = np.empty(365, dtype=np.int32)
        cur = 0
        for m_idx, d_cnt in enumerate(MONTH_DAYS, start=1):
            day_to_month[cur : cur + d_cnt] = m_idx
            cur += d_cnt

        monthly: List[Dict[str, Any]] = []
        for m_idx, d_cnt in enumerate(MONTH_DAYS, start=1):
            mask = day_to_month == m_idx
            m_tot = tot_h[mask]
            m_pv = pv_h[mask]
            m_temp = temp_h[mask]
            m_pue = pue_h[mask]
            m_wind = wind_ms_h[mask]
            monthly.append(
                {
                    "month": m_idx,
                    "load_mwh": round(float(np.sum(m_tot) + flex_daily_kwh * d_cnt) / 1000.0, 2),
                    "load_peak_kw": round(float(np.max(m_tot)), 1),
                    "load_mean_kw": round(float(np.mean(m_tot)) + flex_daily_kwh / 24.0, 1),
                    "load_min_kw": round(float(np.min(m_tot)), 1),
                    "pv_eq_hours": round(float(np.sum(m_pv)), 1),
                    "temp_mean_c": round(float(np.mean(m_temp)), 1),
                    "pue_mean": round(float(np.mean(m_pue)), 3),
                    "wind_mean_ms": round(float(np.mean(m_wind)), 2),
                }
            )

        day_is_wknd = ts.is_weekend[:n_hourly_steps : 24 * sph]
        wkday_mask = ~day_is_wknd
        wknd_mask = day_is_wknd
        if not np.any(wknd_mask):
            wknd_mask = wkday_mask

        diurnal = {
            "hours": list(range(24)),
            "weekday_total": np.round(tot_h[wkday_mask].mean(axis=0), 2).tolist(),
            "weekday_t1": np.round(t1_h[wkday_mask].mean(axis=0), 2).tolist(),
            "weekday_t2": np.round(t2_h[wkday_mask].mean(axis=0), 2).tolist(),
            "weekday_t3": np.round(t3_h[wkday_mask].mean(axis=0), 2).tolist(),
            "weekend_total": np.round(tot_h[wknd_mask].mean(axis=0), 2).tolist(),
            "pv_pu_mean": np.round(pv_h.mean(axis=0), 3).tolist(),
        }

        dmap = {
            "load_kw": [[d, h, round(float(tot_h[d, h]), 1)] for d in range(365) for h in range(24)],
            "pv_pu": [[d, h, round(float(pv_h[d, h]), 3)] for d in range(365) for h in range(24)],
            "temp_c": [[d, h, round(float(temp_h[d, h]), 1)] for d in range(365) for h in range(24)],
            "wind_ms": [[d, h, round(float(wind_ms_h[d, h]), 2)] for d in range(365) for h in range(24)],
        }

        return sanitize_json(
            {
                "kpis": {
                    "annual_load_mwh": round(annual_load_mwh, 1),
                    "flex_annual_mwh": round(flex_annual_mwh, 1),
                    "peak_load_kw": round(peak_kw, 1),
                    "mean_load_kw": round(mean_kw, 1),
                    "min_load_kw": round(min_kw, 1),
                    "load_factor_pct": round(load_factor_pct, 1),
                    "pv_annual_eq_hours": round(pv_eq_h, 1),
                    "temp_mean_c": round(float(np.mean(temp_h)), 1),
                    "temp_min_c": round(float(np.min(temp_h)), 1),
                    "temp_max_c": round(float(np.max(temp_h)), 1),
                    "wind_mean_ms": round(float(np.mean(wind_ms_h)), 2),
                    "pue_mean": round(float(np.mean(pue_h)), 3),
                    "pue_max": round(float(np.max(pue_h)), 3),
                    "outage_events_count": len(ts.outage_events),
                    "outage_total_hours": round(outage_hours, 1),
                    "has_custom_pv_csv": bool(
                        config.loads.pv_profile_path and Path(config.loads.pv_profile_path).exists()
                    ),
                    "has_custom_temp_csv": bool(
                        config.loads.temp_profile_path and Path(config.loads.temp_profile_path).exists()
                    ),
                    "has_custom_load_csv": bool(
                        config.loads.tier1_critical_profile_path
                        and Path(config.loads.tier1_critical_profile_path).exists()
                    ),
                },
                "monthly": monthly,
                "diurnal": diurnal,
                "dmap": dmap,
            }
        )

    def read_job_dmap_and_monthly(
        self,
        rec: JobRecord,
        metric: Literal["soc", "pv_used", "pv_curt", "wind_used", "diesel", "grid_imp", "load", "shed"] = "soc",
    ) -> Dict[str, Any]:
        """Compute HOMER-style Monthly Electric Production & 365x24h Operational DMap from dispatch CSV."""
        csv_path = rec.output_dir / "dispatch_timeseries.csv"
        if not csv_path.exists():
            raise FileNotFoundError(str(csv_path))

        df = pd.read_csv(csv_path)
        dt_h = float(df["hour_h"].iloc[1] - df["hour_h"].iloc[0]) if len(df) > 1 else 1.0
        wind_series = df["wind_used_kw"] if "wind_used_kw" in df.columns else pd.Series(0.0, index=df.index)
        load_tot = df["load_t1_kw"] + df["load_t2_kw"] + df["load_t3c_kw"] + df["flex_load_kw"]
        shed_tot = df["shed_t1_kw"] + df["shed_t2_kw"] + df["shed_t3_kw"]

        monthly_production: List[Dict[str, Any]] = []
        for m_idx, d_cnt in enumerate(MONTH_DAYS, start=1):
            sub = df[df["month"] == m_idx]
            hours_in_m = d_cnt * 24.0
            pv_used_mwh = float(sub["pv_used_kw"].sum() * dt_h / 1000.0)
            pv_curt_mwh = float(sub["pv_curt_kw"].sum() * dt_h / 1000.0)
            wind_mwh = float(wind_series.loc[sub.index].sum() * dt_h / 1000.0)
            diesel_mwh = float(sub["diesel_total_kw"].sum() * dt_h / 1000.0)
            grid_imp_mwh = float(sub["grid_imp_kw"].sum() * dt_h / 1000.0)
            grid_exp_mwh = float(sub["grid_exp_kw"].sum() * dt_h / 1000.0)
            bess_dis_mwh = float(sub["bess_dis_kw"].sum() * dt_h / 1000.0)
            bess_ch_mwh = float(sub["bess_ch_kw"].sum() * dt_h / 1000.0)
            sub_load_mwh = float((load_tot.loc[sub.index].sum()) * dt_h / 1000.0)
            sub_shed_mwh = float((shed_tot.loc[sub.index].sum()) * dt_h / 1000.0)
            sup_total_mwh = pv_used_mwh + wind_mwh + diesel_mwh + grid_imp_mwh
            ren_frac = ((pv_used_mwh + wind_mwh) / max(sup_total_mwh, 1e-6)) * 100.0
            monthly_production.append(
                {
                    "month": m_idx,
                    "pv_used_mwh": round(pv_used_mwh, 2),
                    "pv_curt_mwh": round(pv_curt_mwh, 2),
                    "wind_mwh": round(wind_mwh, 2),
                    "diesel_mwh": round(diesel_mwh, 2),
                    "grid_imp_mwh": round(grid_imp_mwh, 2),
                    "grid_exp_mwh": round(grid_exp_mwh, 2),
                    "bess_dis_mwh": round(bess_dis_mwh, 2),
                    "bess_ch_mwh": round(bess_ch_mwh, 2),
                    "load_total_mwh": round(sub_load_mwh, 2),
                    "shed_mwh": round(sub_shed_mwh, 2),
                    "pv_used_avg_kw": round(pv_used_mwh * 1000.0 / hours_in_m, 1),
                    "pv_curt_avg_kw": round(pv_curt_mwh * 1000.0 / hours_in_m, 1),
                    "wind_avg_kw": round(wind_mwh * 1000.0 / hours_in_m, 1),
                    "diesel_avg_kw": round(diesel_mwh * 1000.0 / hours_in_m, 1),
                    "grid_imp_avg_kw": round(grid_imp_mwh * 1000.0 / hours_in_m, 1),
                    "load_avg_kw": round(sub_load_mwh * 1000.0 / hours_in_m, 1),
                    "renewable_frac_pct": round(ren_frac, 1),
                }
            )

        metric_map = {
            "soc": (df["bess_soc_pct"], "%", "储能 SOC"),
            "pv_used": (df["pv_used_kw"], "kW", "光伏利用出力"),
            "pv_curt": (df["pv_curt_kw"], "kW", "光伏弃光功率"),
            "wind_used": (wind_series, "kW", "风电利用出力"),
            "diesel": (df["diesel_total_kw"], "kW", "柴发总出力"),
            "grid_imp": (df["grid_imp_kw"], "kW", "市电购电功率"),
            "load": (load_tot, "kW", "总用电负荷"),
            "shed": (shed_tot, "kW", "切负荷/失电功率"),
        }
        series, unit, label = metric_map[metric]

        tmp = pd.DataFrame(
            {
                "day_idx": np.clip(df["day"].astype(int) - 1, 0, 364),
                "hour": np.clip(df["hour_of_day"].astype(int), 0, 23),
                "val": series.astype(float),
            }
        )
        grouped = tmp.groupby(["day_idx", "hour"], as_index=False)["val"].mean()
        points = [
            [int(r.day_idx), int(r.hour), round(float(r.val), 2)]
            for r in grouped.itertuples(index=False)
        ]

        vals_arr = grouped["val"].to_numpy(dtype=np.float64)
        return sanitize_json(
            {
                "metric": metric,
                "unit": unit,
                "label": label,
                "points": points,
                "min_val": round(float(np.min(vals_arr)) if vals_arr.size else 0.0, 2),
                "max_val": round(float(np.max(vals_arr)) if vals_arr.size else 0.0, 2),
                "mean_val": round(float(np.mean(vals_arr)) if vals_arr.size else 0.0, 2),
                "nonzero_hours": int(np.sum(vals_arr > 0.5)),
                "monthly_production": monthly_production,
            }
        )

    def compute_ost_surface(
        self,
        rec: JobRecord,
        x_param: str,
        y_param: str,
        grid_size: Literal[3, 4] = 3,
    ) -> Dict[str, Any]:
        """Compute true re-optimized 2D Optimal System Type (OST) surface for a job."""
        cfg = ProjectConfig.model_validate(rec.config_dict)
        ost = sanitize_json(run_ost_surface(cfg, x_param=x_param, y_param=y_param, grid_size=grid_size))
        with self._lock:
            rec.ost_dict = ost
        if rec.output_dir.exists():
            (rec.output_dir / "ost_surface.json").write_text(json.dumps(ost, indent=2), encoding="utf-8")
        return ost

    def compute_multi_year_expansion(
        self,
        rec: JobRecord,
        load_growth_pct: float = 4.0,
        pv_capex_decline_pct: float = 3.0,
        bess_capex_decline_pct: float = 4.0,
        wind_capex_decline_pct: float = 2.0,
        milestones: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Compute multi-year rolling phased capacity expansion vs single-shot Day-1 overbuild."""
        cfg = ProjectConfig.model_validate(rec.config_dict)
        res = sanitize_json(
            run_multi_year_expansion(
                cfg,
                load_growth_pct=load_growth_pct,
                pv_capex_decline_pct=pv_capex_decline_pct,
                bess_capex_decline_pct=bess_capex_decline_pct,
                wind_capex_decline_pct=wind_capex_decline_pct,
                milestones=milestones,
            )
        )
        with self._lock:
            rec.multi_year_dict = res
        if rec.output_dir.exists():
            (rec.output_dir / "multi_year_expansion.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        return res

    def compute_monte_carlo_risk(
        self,
        rec: JobRecord,
        n_trials: int = 30,
        pv_sigma_pct: float = 6.0,
        load_sigma_pct: float = 8.0,
        tariff_sigma_pct: float = 10.0,
        fuel_sigma_pct: float = 15.0,
        capex_sigma_pct: float = 8.0,
        outage_sigma_pct: float = 25.0,
        seed: int = 42,
    ) -> Dict[str, Any]:
        """Compute stratified Latin-Hypercube Monte Carlo risk distribution for a completed job."""
        if not rec.summary_dict:
            raise ValueError("Job has no completed summary yet")
        cfg = ProjectConfig.model_validate(rec.config_dict)
        caps = InstalledCapacities.model_validate(rec.summary_dict["capacities"])
        res = sanitize_json(
            run_monte_carlo_risk(
                cfg,
                caps,
                n_trials=n_trials,
                pv_sigma_pct=pv_sigma_pct,
                load_sigma_pct=load_sigma_pct,
                tariff_sigma_pct=tariff_sigma_pct,
                fuel_sigma_pct=fuel_sigma_pct,
                capex_sigma_pct=capex_sigma_pct,
                outage_sigma_pct=outage_sigma_pct,
                seed=seed,
            )
        )
        with self._lock:
            rec.monte_carlo_dict = res
        if rec.output_dir.exists():
            (rec.output_dir / "monte_carlo_risk.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        return res

    def generate_proposal_file(
        self,
        rec: JobRecord,
        fmt: Literal["docx", "pdf"] = "docx",
        lang: Literal["zh", "en"] = "zh",
    ) -> Path:
        """Generate or return bilingual Word/PDF commercial feasibility proposal for a completed job."""
        if not rec.summary_dict:
            raise ValueError("Job has no completed summary yet")
        dmap_info = self.read_job_dmap_and_monthly(rec, metric="soc")
        monthly_prod = dmap_info.get("monthly_production", [])
        out_path = rec.output_dir / f"proposal_{lang}.{fmt}"
        if fmt == "pdf":
            return build_pdf_proposal(rec.config_dict, rec.summary_dict, monthly_prod, out_path, lang=lang)
        return build_word_proposal(rec.config_dict, rec.summary_dict, monthly_prod, out_path, lang=lang)
