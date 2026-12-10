"""FastAPI REST API router for MG-OptSim Studio."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError

from mg_optsim import __version__
from mg_optsim.library import (
    delete_custom_tariff,
    get_library_catalog,
    query_tariffs,
    save_custom_tariff,
)
from mg_optsim.profiles.solar_api import fetch_weather_profile
from mg_optsim.reporters.manual_builder import DEFAULT_MANUAL_PATH, build_user_manual_docx
from mg_optsim.scenarios import (
    build_aidc_microgrid_config,
    build_island_gfm_config,
    build_overseas_ci_config,
)
from mg_optsim.schemas.config import ProjectConfig
from mg_optsim.schemas.outputs import InstalledCapacities
from mg_optsim.web.jobs import ARTIFACT_MAP, JobManager, sanitize_json

router = APIRouter(prefix="/api")
job_manager = JobManager()


class RunJobRequest(BaseModel):
    config: Dict[str, Any]
    scheme_label: str = "自定义方案"
    run_mode: Literal["optimize_milp", "fixed_backtest"] = "optimize_milp"
    fixed_capacities: Optional[InstalledCapacities] = None
    milp_mode: Literal["aggregated_fast", "full_year_exact"] = "aggregated_fast"
    mip_rel_gap: float = 0.015
    run_sensitivity: bool = True
    export_excel: bool = True


class SensitivityRequest(BaseModel):
    x_param: Literal[
        "bess_capex_per_kwh", "pv_capex_per_kwp", "fuel_price_per_l", "wacc_real", "grid_escalation_pct"
    ] = "bess_capex_per_kwh"
    y_param: Literal[
        "bess_capex_per_kwh", "pv_capex_per_kwp", "fuel_price_per_l", "wacc_real", "grid_escalation_pct"
    ] = "wacc_real"


class FetchWeatherRequest(BaseModel):
    lat: float
    lon: float
    tilt_deg: Optional[float] = None
    azimuth_deg: Optional[float] = None
    tracking_mode: Literal["fixed", "single_axis"] = "fixed"
    system_loss_pct: float = 14.0
    force_refresh: bool = False


class OstRequest(BaseModel):
    x_param: Literal[
        "fuel_price_per_l", "bess_capex_per_kwh", "pv_capex_per_kwp", "grid_tariff_scale", "wind_capex_per_kw"
    ] = "fuel_price_per_l"
    y_param: Literal[
        "fuel_price_per_l", "bess_capex_per_kwh", "pv_capex_per_kwp", "grid_tariff_scale", "wind_capex_per_kw"
    ] = "bess_capex_per_kwh"
    grid_size: Literal[3, 4] = 3


class MultiYearRequest(BaseModel):
    load_growth_pct: float = Field(default=4.0, ge=0.0, le=20.0)
    pv_capex_decline_pct: float = Field(default=3.0, ge=0.0, le=15.0)
    bess_capex_decline_pct: float = Field(default=4.0, ge=0.0, le=15.0)
    wind_capex_decline_pct: float = Field(default=2.0, ge=0.0, le=15.0)
    milestones: Optional[List[int]] = None


class MonteCarloRequest(BaseModel):
    n_trials: int = Field(default=30, ge=10, le=120)
    pv_sigma_pct: float = Field(default=6.0, ge=0.0, le=35.0)
    load_sigma_pct: float = Field(default=8.0, ge=0.0, le=40.0)
    tariff_sigma_pct: float = Field(default=10.0, ge=0.0, le=50.0)
    fuel_sigma_pct: float = Field(default=15.0, ge=0.0, le=60.0)
    capex_sigma_pct: float = Field(default=8.0, ge=0.0, le=40.0)
    outage_sigma_pct: float = Field(default=25.0, ge=0.0, le=80.0)
    seed: int = 42


@router.get("/health")
def health_check() -> Dict[str, str]:
    return {
        "status": "ok",
        "version": __version__,
        "solver": "HiGHS (scipy.optimize.milp)",
    }


@router.get("/manual/docx")
def download_user_manual_docx():
    out_path = DEFAULT_MANUAL_PATH
    if not out_path.exists():
        build_user_manual_docx(out_path)
    return FileResponse(
        path=str(out_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename="MG-OptSim_Studio_用户使用手册.docx",
    )


@router.get("/library")
def get_library() -> Dict[str, Any]:
    return sanitize_json(get_library_catalog())


@router.get("/tariffs")
def list_tariffs(
    country_code: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    customer_class: Optional[Literal["industrial", "commercial"]] = Query(default=None),
    voltage_level: Optional[Literal["HV", "MV", "LV"]] = Query(default=None),
    q: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    return sanitize_json(
        query_tariffs(
            country_code=country_code,
            region=region,
            customer_class=customer_class,
            voltage_level=voltage_level,
            q=q,
        )
    )


@router.post("/tariffs/custom")
def create_custom_tariff(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        saved = save_custom_tariff(payload)
        return sanitize_json(saved)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"Missing required field: {exc}")


@router.delete("/tariffs/custom/{tariff_id}")
def remove_custom_tariff(tariff_id: str) -> Dict[str, Any]:
    ok = delete_custom_tariff(tariff_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Custom tariff not found or built-in")
    return {"deleted": True, "id": tariff_id}


@router.get("/templates")
def get_templates() -> List[Dict[str, Any]]:
    templates = [
        {
            "id": "overseas_ci",
            "name": "海外弱电网工商业微网 (5 MW)",
            "subtitle": "南非/东南亚园区 · kVA需量 + 80%跨月棘轮 + 零逆流 + 年45次随机停电",
            "highlights": ["15min高精度", "12边形kVA无功协同", "零逆流防倒灌", "双层先验纠偏"],
            "config": build_overseas_ci_config().model_dump(),
        },
        {
            "id": "island_gfm",
            "name": "海岛构网型微电网 (30 MW)",
            "subtitle": "港口工业微网 · 四层SOC(含10%再生顶窗) + ≤20ms无缝切换 + 72h超强台风",
            "highlights": ["四层动态SOC", "GFL/GFM稳定比", "海水淡化柔荷移峰", "多柴发最小负载率"],
            "config": build_island_gfm_config(False).model_dump(),
        },
        {
            "id": "aidc_microgrid",
            "name": "AIDC 智算中心微电网 (50 MW)",
            "subtitle": "35 MW受限市电动态增容 + 温度耦合PUE + GPU爬坡平抑 + N+1冗余 + Tier-IV快切",
            "highlights": ["动态增容Grid-Boost", "温度耦合PUE", "N+1线性冗余", "年度CFE绿电约束"],
            "config": build_aidc_microgrid_config().model_dump(),
        },
    ]
    return sanitize_json(templates)


@router.post("/config/validate")
def validate_config(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        cfg = ProjectConfig.model_validate(payload)
        return {"valid": True, "config": sanitize_json(cfg.model_dump())}
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())


@router.post("/resources/fetch-weather")
def fetch_weather(req: FetchWeatherRequest) -> Dict[str, Any]:
    res = fetch_weather_profile(
        lat=req.lat,
        lon=req.lon,
        tilt_deg=req.tilt_deg,
        azimuth_deg=req.azimuth_deg,
        tracking_mode=req.tracking_mode,
        system_loss_pct=req.system_loss_pct,
        cache_dir=job_manager.weather_cache_root,
        uploads_dir=job_manager.web_uploads_root,
        force_refresh=req.force_refresh,
    )
    return sanitize_json(res)


@router.post("/profiles/preview")
def preview_profiles(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        cfg = ProjectConfig.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())
    return job_manager.build_profile_preview(cfg)


@router.post("/uploads/profile")
async def upload_profile_csv(
    file: UploadFile = File(...),
    kind: Literal["load_t1", "load_t2", "load_t3c", "pv", "temp"] = Form(...),
) -> Dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    safe_name = f"{kind}_{uuid.uuid4().hex[:8]}_{Path(file.filename).name}"
    dest = job_manager.web_uploads_root / safe_name
    raw_bytes = await file.read()
    dest.write_bytes(raw_bytes)
    try:
        df = pd.read_csv(dest)
        vals = pd.to_numeric(df[df.columns[-1]], errors="coerce").dropna().to_numpy()
        if vals.size == 0:
            raise ValueError("最后一列未包含有效数值")
        return sanitize_json(
            {
                "kind": kind,
                "filename": file.filename,
                "path": str(dest),
                "n_rows": int(vals.size),
                "min": round(float(vals.min()), 3),
                "mean": round(float(vals.mean()), 3),
                "max": round(float(vals.max()), 3),
                "preview_24": [round(float(v), 3) for v in vals[:24]],
            }
        )
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"CSV 解析失败: {exc}")


@router.post("/jobs/run")
def run_job(req: RunJobRequest) -> Dict[str, Any]:
    try:
        cfg = ProjectConfig.model_validate(req.config)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    if req.run_mode == "fixed_backtest" and req.fixed_capacities is None:
        raise HTTPException(status_code=400, detail="固定装机回测模式必须提供 fixed_capacities")

    rec = job_manager.submit_job(
        config=cfg,
        scheme_label=req.scheme_label,
        run_mode=req.run_mode,
        fixed_capacities=req.fixed_capacities,
        milp_mode=req.milp_mode,
        mip_rel_gap=req.mip_rel_gap,
        run_sensitivity=req.run_sensitivity,
        export_excel=req.export_excel,
    )
    return {"job_id": rec.job_id, "status": rec.status, "scheme_label": rec.scheme_label}


@router.get("/jobs")
def list_jobs() -> List[Dict[str, Any]]:
    return job_manager.list_jobs()


@router.get("/jobs/{job_id}")
def get_job(job_id: str) -> Dict[str, Any]:
    data = job_manager.get_job(job_id)
    if not data:
        raise HTTPException(status_code=404, detail="Job not found")
    return data


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str) -> Dict[str, bool]:
    ok = job_manager.delete_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"deleted": True}


@router.get("/jobs/{job_id}/timeseries")
def get_job_timeseries(
    job_id: str,
    slice: Literal["outage", "peak_day", "month", "range", "full"] = Query(default="outage"),
    month: int = Query(default=1, ge=1, le=12),
    max_points: int = Query(default=960, ge=100, le=5000),
    start_day: int = Query(default=1, ge=1, le=365),
    end_day: int = Query(default=7, ge=1, le=365),
) -> Dict[str, Any]:
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    try:
        return job_manager.read_timeseries_slice(
            rec, slice_mode=slice, month=month, max_points=max_points, start_day=start_day, end_day=end_day
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Timeseries CSV missing: {exc}")


@router.get("/jobs/{job_id}/timeseries/export")
def export_job_timeseries_slice(
    job_id: str,
    start_day: int = Query(default=1, ge=1, le=365),
    end_day: int = Query(default=7, ge=1, le=365),
):
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    try:
        csv_bytes = job_manager.export_timeseries_window_csv(rec, start_day=start_day, end_day=end_day)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Timeseries CSV missing: {exc}")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{job_id}_day{start_day}_{end_day}.csv"'},
    )


@router.get("/jobs/{job_id}/dmap")
def get_job_dmap(
    job_id: str,
    metric: Literal["soc", "pv_used", "pv_curt", "wind_used", "diesel", "grid_imp", "load", "shed"] = Query(default="soc"),
) -> Dict[str, Any]:
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    try:
        return job_manager.read_job_dmap_and_monthly(rec, metric=metric)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Timeseries CSV missing: {exc}")


@router.post("/jobs/{job_id}/sensitivity")
def recompute_sensitivity(job_id: str, req: SensitivityRequest) -> Dict[str, Any]:
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    return job_manager.compute_custom_sensitivity(rec, req.x_param, req.y_param)


@router.post("/jobs/{job_id}/ost")
def compute_job_ost(job_id: str, req: OstRequest) -> Dict[str, Any]:
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    return job_manager.compute_ost_surface(rec, x_param=req.x_param, y_param=req.y_param, grid_size=req.grid_size)


@router.post("/jobs/{job_id}/multi-year")
def compute_job_multi_year(job_id: str, req: MultiYearRequest) -> Dict[str, Any]:
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    return job_manager.compute_multi_year_expansion(
        rec,
        load_growth_pct=req.load_growth_pct,
        pv_capex_decline_pct=req.pv_capex_decline_pct,
        bess_capex_decline_pct=req.bess_capex_decline_pct,
        wind_capex_decline_pct=req.wind_capex_decline_pct,
        milestones=req.milestones,
    )


@router.post("/jobs/{job_id}/monte-carlo")
def compute_job_monte_carlo(job_id: str, req: MonteCarloRequest) -> Dict[str, Any]:
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    return job_manager.compute_monte_carlo_risk(
        rec,
        n_trials=req.n_trials,
        pv_sigma_pct=req.pv_sigma_pct,
        load_sigma_pct=req.load_sigma_pct,
        tariff_sigma_pct=req.tariff_sigma_pct,
        fuel_sigma_pct=req.fuel_sigma_pct,
        capex_sigma_pct=req.capex_sigma_pct,
        outage_sigma_pct=req.outage_sigma_pct,
        seed=req.seed,
    )


@router.get("/jobs/{job_id}/proposal")
def export_proposal(
    job_id: str,
    format: Literal["docx", "pdf"] = Query(default="docx"),
    lang: Literal["zh", "en"] = Query(default="zh"),
):
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    if rec.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet")
    try:
        out_path = job_manager.generate_proposal_file(rec, fmt=format, lang=lang)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Missing dispatch data for proposal: {exc}")
    media_type = (
        "application/pdf"
        if format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(
        path=str(out_path),
        media_type=media_type,
        filename=f"{job_id}_feasibility_proposal_{lang}.{format}",
    )


@router.get("/jobs/{job_id}/export/{artifact}")
def export_artifact(job_id: str, artifact: str):
    if artifact not in ARTIFACT_MAP:
        raise HTTPException(status_code=400, detail=f"Invalid artifact key: {artifact}")
    rec = job_manager.get_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found")
    fname, media_type = ARTIFACT_MAP[artifact]
    fpath = rec.output_dir / fname

    if artifact == "config_json" and not fpath.exists():
        return JSONResponse(
            content=sanitize_json(rec.config_dict),
            headers={"Content-Disposition": f'attachment; filename="{job_id}_{fname}"'},
        )

    if not fpath.exists():
        raise HTTPException(status_code=404, detail=f"Artifact not generated yet: {fname}")

    return FileResponse(
        path=str(fpath),
        media_type=media_type,
        filename=f"{job_id}_{fname}",
    )
