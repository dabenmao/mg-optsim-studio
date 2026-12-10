import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from mg_optsim.web.server import app


class TestWebApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_and_templates(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        rt = self.client.get("/api/templates")
        self.assertEqual(rt.status_code, 200)
        templates = rt.json()
        self.assertEqual(len(templates), 3)
        ids = {t["id"] for t in templates}
        self.assertEqual(ids, {"overseas_ci", "island_gfm", "aidc_microgrid"})

        # Validate template config
        rv = self.client.post("/api/config/validate", json=templates[0]["config"])
        self.assertEqual(rv.status_code, 200)
        self.assertTrue(rv.json()["valid"])

    def test_preloaded_jobs_and_fixed_backtest_flow(self):
        rj = self.client.get("/api/jobs")
        self.assertEqual(rj.status_code, 200)
        jobs = rj.json()
        self.assertTrue(len(jobs) >= 3, "Expected 3 preloaded CLI scenario jobs")

        # Test timeseries readback on preloaded island_gfm
        rts = self.client.get("/api/jobs/preset_island_gfm/timeseries?slice=outage")
        self.assertEqual(rts.status_code, 200)
        ts_data = rts.json()
        self.assertIn("bess_soc_pct", ts_data)
        self.assertGreater(ts_data["points"], 10)

        # Submit fast fixed_backtest job on island_gfm
        templates = {t["id"]: t["config"] for t in self.client.get("/api/templates").json()}
        island_cfg = templates["island_gfm"]
        payload = {
            "config": island_cfg,
            "scheme_label": "API_Test_Island_Fixed",
            "run_mode": "fixed_backtest",
            "fixed_capacities": {
                "pv_dc_kwp": 40000.0,
                "pv_ac_kwac": 33333.0,
                "bess_energy_kwh": 50000.0,
                "bess_pcs_kw": 20000.0,
                "diesel_units_kw": [2000.0] * 7,
                "diesel_total_kw": 14000.0,
            },
            "run_sensitivity": False,
            "export_excel": True,
        }
        r_run = self.client.post("/api/jobs/run", json=payload)
        self.assertEqual(r_run.status_code, 200)
        jid = r_run.json()["job_id"]

        # Poll until completed
        status = "queued"
        detail = None
        for _ in range(60):
            gd = self.client.get(f"/api/jobs/{jid}")
            self.assertEqual(gd.status_code, 200)
            detail = gd.json()
            status = detail["status"]
            if status in ("completed", "failed"):
                break
            time.sleep(0.25)

        self.assertEqual(status, "completed", msg=f"Job failed: {detail.get('error') if detail else None}")
        self.assertIsNotNone(detail["summary"])

        # Export Excel & verify PK zip header
        rex = self.client.get(f"/api/jobs/{jid}/export/excel")
        self.assertEqual(rex.status_code, 200)
        self.assertTrue(rex.content[:2] == b"PK")

        # Clean up test job from registry
        rd = self.client.delete(f"/api/jobs/{jid}")
        self.assertEqual(rd.status_code, 200)

    def test_profile_preview_and_job_dmap(self):
        templates = {t["id"]: t["config"] for t in self.client.get("/api/templates").json()}

        # Overseas C&I preview
        rp_ci = self.client.post("/api/profiles/preview", json=templates["overseas_ci"])
        self.assertEqual(rp_ci.status_code, 200)
        d_ci = rp_ci.json()
        self.assertEqual(len(d_ci["dmap"]["load_kw"]), 8760)
        self.assertEqual(len(d_ci["monthly"]), 12)
        self.assertEqual(len(d_ci["diurnal"]["weekday_total"]), 24)

        # AIDC preview -> PUE mean > 1.18
        rp_aidc = self.client.post("/api/profiles/preview", json=templates["aidc_microgrid"])
        self.assertEqual(rp_aidc.status_code, 200)
        self.assertGreater(rp_aidc.json()["kpis"]["pue_mean"], 1.18)

        # Job operational DMap (soc & diesel)
        r_soc = self.client.get("/api/jobs/preset_island_gfm/dmap?metric=soc")
        self.assertEqual(r_soc.status_code, 200)
        soc_data = r_soc.json()
        self.assertEqual(len(soc_data["points"]), 8760)
        self.assertEqual(len(soc_data["monthly_production"]), 12)
        self.assertLessEqual(soc_data["max_val"], 100.01)

        r_dg = self.client.get("/api/jobs/preset_island_gfm/dmap?metric=diesel")
        self.assertEqual(r_dg.status_code, 200)
        self.assertEqual(len(r_dg.json()["points"]), 8760)

    def test_weather_fetch_fallback_and_schema(self):
        test_lat, test_lon = -12.345, 67.891
        slug = f"{test_lat:.3f}_{test_lon:.3f}_t10.5_a180.0_fixed_l14.0"
        cache_file = Path(r"e:\Antigravity\homer\outputs\weather_cache") / f"w_{slug}.json"
        pv_file = Path(r"e:\Antigravity\homer\outputs\web_uploads") / f"weather_pv_{slug}.csv"
        temp_file = Path(r"e:\Antigravity\homer\outputs\web_uploads") / f"weather_temp_{slug}.csv"
        wind_file = Path(r"e:\Antigravity\homer\outputs\web_uploads") / f"weather_wind_ms_{slug}.csv"
        for p in (cache_file, pv_file, temp_file, wind_file):
            p.unlink(missing_ok=True)

        try:
            with patch("mg_optsim.profiles.solar_api.httpx.Client", side_effect=httpx.ConnectError("offline")):
                rw = self.client.post(
                    "/api/resources/fetch-weather",
                    json={
                        "lat": test_lat,
                        "lon": test_lon,
                        "tracking_mode": "fixed",
                        "force_refresh": True,
                    },
                )
            self.assertEqual(rw.status_code, 200)
            wd = rw.json()
            self.assertIn("Fallback", wd["source"])
            self.assertEqual(len(wd["monthly"]), 12)
            self.assertEqual(len(wd["pv_dmap"]), 8760)
            self.assertEqual(len(wd["wind_dmap"]), 8760)
            self.assertGreater(wd["annual_eq_hours"], 500.0)
            self.assertGreater(wd["wind_mean_50m_ms"], 1.0)
            self.assertTrue(Path(wd["pv_csv_path"]).exists())
            self.assertTrue(Path(wd["temp_csv_path"]).exists())
            self.assertTrue(Path(wd["wind_csv_path"]).exists())
        finally:
            for p in (cache_file, pv_file, temp_file, wind_file):
                p.unlink(missing_ok=True)

    def test_library_catalog(self):
        from mg_optsim.schemas.config import TariffConfig

        r = self.client.get("/api/library")
        self.assertEqual(r.status_code, 200)
        cat = r.json()
        self.assertGreaterEqual(len(cat["bess"]), 24)
        bess_by_id = {b["id"]: b for b in cat["bess"]}
        expected_sunwoda = {
            "sunwoda_noahx_5015_2500": (5015.0, 2500.0),
            "sunwoda_noahx_5015_1250": (5015.0, 1250.0),
            "sunwoda_noahx_6260_1575": (6260.0, 1575.0),
            "sunwoda_noahx_6260_3150": (6260.0, 3150.0),
            "sunwoda_oasis_261_125": (261.0, 125.0),
        }
        for sid, (ekwh, pkw) in expected_sunwoda.items():
            self.assertIn(sid, bess_by_id)
            self.assertEqual(bess_by_id[sid]["specs"]["discrete_module_kwh"], ekwh)
            self.assertEqual(bess_by_id[sid]["specs"]["discrete_module_pcs_kw"], pkw)
            self.assertTrue(len(bess_by_id[sid].get("certifications", [])) >= 2)
        self.assertGreaterEqual(len(cat["diesel"]), 5)
        self.assertGreaterEqual(len(cat["pv"]), 3)
        self.assertGreaterEqual(len(cat["wind"]), 3)
        self.assertEqual(len(cat["tariffs"]), 47)

        country_codes = {item["country_code"] for item in cat["tariffs"]}
        self.assertEqual(country_codes, {"PH", "TH", "MY", "ID", "VN", "JP", "MM", "KH"})

        # Ensure every country has both industrial & commercial classes and every template validates against TariffConfig
        for cc in country_codes:
            classes = {item["customer_class"] for item in cat["tariffs"] if item["country_code"] == cc}
            self.assertEqual(classes, {"industrial", "commercial"}, msg=f"Missing C/I coverage for {cc}")

        for item in cat["tariffs"]:
            TariffConfig.model_validate(item["tariff"])
            self.assertIn(item["voltage_level"], ("HV", "MV", "LV"))
            self.assertTrue(item["local_rate_summary"])
            self.assertTrue(item["source_note"])

        # Test filterable /api/tariffs query endpoint
        r_vn = self.client.get("/api/tariffs?country_code=VN&customer_class=industrial&voltage_level=HV")
        self.assertEqual(r_vn.status_code, 200)
        vn_items = r_vn.json()["items"]
        self.assertEqual([it["id"] for it in vn_items], ["vn_evn_ind_110kv"])

        r_my = self.client.get("/api/tariffs?country_code=MY")
        self.assertEqual(r_my.status_code, 200)
        self.assertEqual(r_my.json()["total"], 9)

        r_q = self.client.get("/api/tariffs?q=Meralco")
        self.assertEqual(r_q.status_code, 200)
        self.assertEqual(r_q.json()["total"], 4)

        # Test custom tariff POST & DELETE persistence
        custom_payload = {
            **cat["tariffs"][0],
            "id": "custom_unittest_sg",
            "country_code": "SG",
            "country": "新加坡 Singapore",
            "region": "SP Group",
            "name": "UnitTest SG MV Tariff",
        }
        r_post = self.client.post("/api/tariffs/custom", json=custom_payload)
        self.assertEqual(r_post.status_code, 200)
        self.assertEqual(r_post.json()["id"], "custom_unittest_sg")

        r_del = self.client.delete("/api/tariffs/custom/custom_unittest_sg")
        self.assertEqual(r_del.status_code, 200)
        self.assertTrue(r_del.json()["deleted"])

    def test_discrete_bess_wind_ev_dr_pipeline(self):
        from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
        from mg_optsim.finance.base_case import run_base_case
        from mg_optsim.finance.cashflow import BankableFinancialEvaluator
        from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
        from mg_optsim.profiles.loader import load_or_synthesize_timeseries
        from mg_optsim.scenarios import build_overseas_ci_config

        cfg = build_overseas_ci_config()
        cfg.project_meta.timestep_h = 1.0
        cfg.assets_candidate.bess.discrete_module_kwh = 500.0
        cfg.assets_candidate.bess.discrete_module_pcs_kw = 250.0
        cfg.assets_candidate.bess.e_max_kwh = 8000.0
        cfg.assets_candidate.wind.allow_sizing = True
        cfg.assets_candidate.wind.max_units = 2
        cfg.assets_candidate.wind.unit_rated_kw = 500.0
        cfg.loads.ev_charging.enabled = True
        cfg.loads.demand_response.enabled = True

        ts = load_or_synthesize_timeseries(cfg)
        milp_res = HiGHSMicrogridOptimizer().solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.02, time_limit_s=20.0)
        self.assertTrue(milp_res.success)
        self.assertLess(milp_res.capacities.bess_energy_kwh % 500.0, 1e-6)
        self.assertIn(milp_res.capacities.wind_units, (0, 1, 2))
        self.assertLess(milp_res.max_power_balance_residual, 1e-6)

        ems_res = FiveStateEmsSimulator().simulate(cfg, ts, milp_res.capacities, multi_year_aging=False)
        base_res = run_base_case(cfg, ts, milp_res.capacities)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems_res, base_res, milp_result=milp_res)

        self.assertGreater(ems_res.ev_load_kwh, 0.0)
        self.assertGreater(ems_res.annual_dr_revenue, 0.0)
        self.assertGreater(fin.y1_dr_revenue, 0.0)
        self.assertLess(ems_res.max_power_balance_residual, 1e-6)

    def test_ost_surface_and_bilingual_proposals(self):
        r_ost = self.client.post(
            "/api/jobs/preset_island_gfm/ost",
            json={"x_param": "fuel_price_per_l", "y_param": "bess_capex_per_kwh", "grid_size": 3},
        )
        self.assertEqual(r_ost.status_code, 200)
        ost = r_ost.json()
        self.assertEqual(len(ost["cells"]), 3)
        self.assertEqual(len(ost["cells"][0]), 3)
        self.assertGreaterEqual(len(ost["architectures"]), 1)
        self.assertTrue(all(c["success"] for row in ost["cells"] for c in row))

        r_docx = self.client.get("/api/jobs/preset_overseas_ci/proposal?format=docx&lang=zh")
        self.assertEqual(r_docx.status_code, 200)
        self.assertTrue(r_docx.content[:2] == b"PK")
        self.assertGreater(len(r_docx.content), 15000)

        r_pdf = self.client.get("/api/jobs/preset_overseas_ci/proposal?format=pdf&lang=en")
        self.assertEqual(r_pdf.status_code, 200)
        self.assertTrue(r_pdf.content[:4] == b"%PDF")
        self.assertGreater(len(r_pdf.content), 15000)

        # Clean up generated proposal/ost artifacts from baseline output directories
        for p in (
            Path(r"e:\Antigravity\homer\outputs\island_gfm\ost_surface.json"),
            Path(r"e:\Antigravity\homer\outputs\overseas_ci\proposal_zh.docx"),
            Path(r"e:\Antigravity\homer\outputs\overseas_ci\proposal_en.pdf"),
        ):
            p.unlink(missing_ok=True)

    def test_stage1_nem_tiered_ppa_itc_carbon_and_plotter(self):
        from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
        from mg_optsim.finance.base_case import run_base_case
        from mg_optsim.finance.cashflow import BankableFinancialEvaluator
        from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
        from mg_optsim.profiles.loader import load_or_synthesize_timeseries
        from mg_optsim.scenarios import build_overseas_ci_config
        from mg_optsim.schemas.config import TieredBlockDef
        from mg_optsim.schemas.outputs import InstalledCapacities
        from mg_optsim.tariff.billing import compute_annual_utility_bill
        from mg_optsim.tariff.builder import expand_tariff_series

        cfg = build_overseas_ci_config()
        cfg.project_meta.timestep_h = 1.0
        cfg.tariff.grid_export_limit_kw = 800.0
        cfg.tariff.export_feedin_rate_per_kwh = 0.02
        ts = load_or_synthesize_timeseries(cfg)
        exp_tariff = expand_tariff_series(ts, cfg.tariff)
        caps = InstalledCapacities(
            pv_dc_kwp=2200.0,
            pv_ac_kwac=2000.0,
            bess_energy_kwh=2000.0,
            bess_pcs_kw=1000.0,
            diesel_units_kw=[800.0],
            diesel_total_kw=800.0,
        )
        ems_res = FiveStateEmsSimulator().simulate(cfg, ts, caps, multi_year_aging=False)

        # 1) Net Metering annual rollover reduces net bill compared to 'none'
        cfg.tariff.net_metering_mode = "none"
        _, sum_none = compute_annual_utility_bill(
            ts, cfg.tariff, exp_tariff, ems_res.p_imp, ems_res.p_exp, ems_res.q_imp,
        )
        cfg.tariff.net_metering_mode = "annual_rollover"
        cfg.tariff.nem_credit_ratio = 1.0
        _, sum_nem = compute_annual_utility_bill(
            ts, cfg.tariff, exp_tariff, ems_res.p_imp, ems_res.p_exp, ems_res.q_imp,
        )
        if ems_res.p_exp.sum() > 0:
            self.assertGreater(sum_nem["nem_credit_kwh_total"], 0.0)
            self.assertLessEqual(sum_nem["total_net_bill"], sum_none["total_net_bill"])

        # 2) Tiered energy blocks strictly increase bill when above tier 1 threshold
        cfg.tariff.net_metering_mode = "none"
        cfg.tariff.tiered_energy_blocks = [
            TieredBlockDef(up_to_kwh=50000.0, multiplier=1.0),
            TieredBlockDef(up_to_kwh=1e9, multiplier=1.35),
        ]
        _, sum_tiered = compute_annual_utility_bill(
            ts, cfg.tariff, exp_tariff, ems_res.p_imp, ems_res.p_exp, ems_res.q_imp,
        )
        self.assertGreater(sum_tiered["total_net_bill"], sum_none["total_net_bill"])

        # 2b) MILP builds and solves cleanly with both tiered blocks + annual NEM enabled
        cfg.tariff.net_metering_mode = "annual_rollover"
        milp_res = HiGHSMicrogridOptimizer().solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.03, time_limit_s=15.0)
        self.assertTrue(milp_res.success)
        self.assertLess(milp_res.max_power_balance_residual, 1e-6)

        # 3) ITC + Carbon/REC + PPA Target-IRR back-solver
        cfg.tariff.tiered_energy_blocks = None
        cfg.tariff.net_metering_mode = "none"
        cfg.finance.business_model = "ppa"
        cfg.finance.ppa_target_irr_pct = 10.0
        cfg.finance.itc_credit_pct = 0.25
        cfg.finance.carbon_price_per_ton = 50.0
        cfg.finance.rec_price_per_mwh = 8.0
        base_res = run_base_case(cfg, ts, caps)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems_res, base_res)
        self.assertGreater(fin.itc_credit_amount, 0.0)
        self.assertGreater(fin.y1_carbon_rec_revenue, 0.0)
        self.assertIsNotNone(fin.solved_ppa_rate_per_kwh)
        self.assertGreater(fin.solved_ppa_rate_per_kwh, 0.01)

        # 4) Plotter range slice + extended channels + CSV export endpoint
        r_rng = self.client.get("/api/jobs/preset_overseas_ci/timeseries?slice=range&start_day=10&end_day=15")
        self.assertEqual(r_rng.status_code, 200)
        rng = r_rng.json()
        self.assertEqual(rng["slice_mode"], "range")
        self.assertGreater(len(rng["hour_h"]), 0)
        self.assertEqual(len(rng["tou_rate"]), len(rng["hour_h"]))
        self.assertEqual(len(rng["load_t1_kw"]), len(rng["hour_h"]))
        self.assertEqual(len(rng["q_imp_kvar"]), len(rng["hour_h"]))

        r_csv = self.client.get("/api/jobs/preset_overseas_ci/timeseries/export?start_day=10&end_day=15")
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("text/csv", r_csv.headers.get("content-type", ""))
        lines = [ln for ln in r_csv.text.splitlines() if ln.strip()]
        self.assertGreater(len(lines), 100)
        self.assertIn("tou_rate", lines[0])
        self.assertIn("load_t1_kw", lines[0])


    def test_multi_container_bess_and_aging_coupling(self):
        from mg_optsim.aging.degradation import evaluate_multi_year_degradation
        from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
        from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
        from mg_optsim.profiles.loader import load_or_synthesize_timeseries
        from mg_optsim.scenarios import build_overseas_ci_config
        from mg_optsim.schemas.config import DiscreteBessModuleConfig

        cfg = build_overseas_ci_config()
        cfg.project_meta.timestep_h = 1.0
        cfg.assets_candidate.bess.e_max_kwh = 15000.0
        cfg.assets_candidate.bess.p_max_kw = 7500.0
        cfg.assets_candidate.bess.discrete_module_kwh = 0.0
        cfg.assets_candidate.bess.discrete_module_pcs_kw = 0.0
        cfg.assets_candidate.bess.discrete_modules = [
            DiscreteBessModuleConfig(
                id="sunwoda_noahx_5015_2500",
                name="Sunwoda 5015/2.5MW",
                module_kwh=5015.0,
                module_pcs_kw=2500.0,
            ),
            DiscreteBessModuleConfig(
                id="sunwoda_oasis_261_125",
                name="Sunwoda 261/125kW",
                module_kwh=261.0,
                module_pcs_kw=125.0,
            ),
        ]
        ts = load_or_synthesize_timeseries(cfg)
        milp_res = HiGHSMicrogridOptimizer().solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.02, time_limit_s=20.0)
        self.assertTrue(milp_res.success)
        self.assertLess(milp_res.max_power_balance_residual, 1e-6)
        breakdown = milp_res.capacities.bess_module_breakdown or []
        self.assertEqual(
            round(sum(m["count"] * m["module_kwh"] for m in breakdown), 2),
            round(milp_res.capacities.bess_energy_kwh, 2),
        )
        self.assertEqual(
            round(sum(m["count"] * m["module_pcs_kw"] for m in breakdown), 2),
            round(milp_res.capacities.bess_pcs_kw, 2),
        )

        # Verify cycle_fade_alpha coupling directly changes multi-year rainflow aging
        ems_res = FiveStateEmsSimulator().simulate(cfg, ts, milp_res.capacities, multi_year_aging=False)
        e_nom = max(milp_res.capacities.bess_energy_kwh, 1000.0)
        soc_pu = ems_res.e_soc / e_nom
        b_fast = cfg.assets_candidate.bess.model_copy(deep=True)
        b_slow = cfg.assets_candidate.bess.model_copy(deep=True)
        b_slow.cycle_fade_alpha = 2.9e-5
        b_fast.cycle_fade_alpha = 1.16e-4
        deg_slow = evaluate_multi_year_degradation(
            soc_pu,
            ts.temp_amb_c,
            ems_res.p_ch,
            ems_res.p_dis,
            e_nom,
            ts.timestep_h,
            5,
            b_slow,
        )
        deg_fast = evaluate_multi_year_degradation(
            soc_pu,
            ts.temp_amb_c,
            ems_res.p_ch,
            ems_res.p_dis,
            e_nom,
            ts.timestep_h,
            5,
            b_fast,
        )
        self.assertGreater(deg_fast[0].cycle_fade_pct, deg_slow[0].cycle_fade_pct)


if __name__ == "__main__":
    unittest.main()
