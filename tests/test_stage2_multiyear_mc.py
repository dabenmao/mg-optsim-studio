"""Stage 2 tests: Multi-Year Rolling Capacity Expansion & Monte Carlo Risk Analysis."""

from __future__ import annotations

import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from mg_optsim.finance.monte_carlo import run_monte_carlo_risk
from mg_optsim.finance.multi_year_expansion import run_multi_year_expansion
from mg_optsim.scenarios import build_overseas_ci_config
from mg_optsim.schemas.outputs import InstalledCapacities
from mg_optsim.web.server import app


class TestStage2MultiYearAndMonteCarlo(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_multi_year_expansion_monotonic_and_benchmark(self):
        cfg = build_overseas_ci_config()
        res = run_multi_year_expansion(
            cfg,
            load_growth_pct=5.0,
            pv_capex_decline_pct=3.5,
            bess_capex_decline_pct=4.5,
            milestones=[1, 6, 11, 16],
        )
        self.assertEqual(res["milestones"], [1, 6, 11, 16])
        self.assertEqual(len(res["phases"]), 4)
        self.assertEqual(len(res["yearly_schedule"]), cfg.project_meta.project_years)
        self.assertTrue(all(p["success"] for p in res["phases"]))

        # Cumulative capacities must stay non-negative and phased NPC positive & finite
        self.assertGreater(res["kpis"]["phased_npc"], 0.0)
        self.assertGreater(res["kpis"]["single_shot_npc"], 0.0)
        self.assertGreater(res["phases"][-1]["peak_load_kw"], res["phases"][0]["peak_load_kw"])
        for i in range(1, len(res["phases"])):
            self.assertGreaterEqual(res["phases"][i]["added_pv_kwp"], 0.0)
            self.assertGreaterEqual(res["phases"][i]["added_bess_kwh"], 0.0)

    def test_monte_carlo_risk_percentiles_tornado_and_fan(self):
        cfg = build_overseas_ci_config()
        caps = InstalledCapacities(
            pv_dc_kwp=2800.0,
            pv_ac_kwac=2400.0,
            bess_energy_kwh=3200.0,
            bess_pcs_kw=1600.0,
            diesel_units_kw=[1200.0],
            diesel_total_kw=1200.0,
        )
        mc = run_monte_carlo_risk(
            cfg,
            caps,
            n_trials=12,
            pv_sigma_pct=6.0,
            load_sigma_pct=8.0,
            tariff_sigma_pct=10.0,
            fuel_sigma_pct=15.0,
            capex_sigma_pct=8.0,
            outage_sigma_pct=20.0,
            seed=123,
        )
        self.assertEqual(mc["n_trials"], 12)
        for metric in ("npv_wacc", "lcoe_per_kwh", "annual_shed_kwh"):
            s = mc["summary"][metric]
            self.assertLessEqual(s["p10"], s["p50"])
            self.assertLessEqual(s["p50"], s["p90"])
        bk = mc["bankability"]
        self.assertGreaterEqual(bk["prob_npv_positive_pct"], 0.0)
        self.assertLessEqual(bk["prob_npv_positive_pct"], 100.0)
        self.assertLessEqual(bk["npv_cvar_95"], bk["npv_var_95"] + 1e-6)
        self.assertEqual(len(mc["tornado"]), 6)
        self.assertEqual(len(mc["cashflow_fan"]["years"]), cfg.project_meta.project_years + 1)

    def test_stage2_web_api_endpoints(self):
        my_cache = Path(r"e:\Antigravity\homer\outputs\overseas_ci\multi_year_expansion.json")
        mc_cache = Path(r"e:\Antigravity\homer\outputs\overseas_ci\monte_carlo_risk.json")
        try:
            r_my = self.client.post(
                "/api/jobs/preset_overseas_ci/multi-year",
                json={
                    "load_growth_pct": 4.0,
                    "pv_capex_decline_pct": 3.0,
                    "bess_capex_decline_pct": 4.0,
                    "milestones": [1, 6, 11],
                },
            )
            self.assertEqual(r_my.status_code, 200)
            my_data = r_my.json()
            self.assertEqual(len(my_data["phases"]), 3)
            self.assertIn("capex_deferral_savings", my_data["kpis"])

            r_mc = self.client.post(
                "/api/jobs/preset_overseas_ci/monte-carlo",
                json={"n_trials": 10, "seed": 7},
            )
            self.assertEqual(r_mc.status_code, 200)
            mc_data = r_mc.json()
            self.assertEqual(mc_data["n_trials"], 10)
            self.assertEqual(len(mc_data["tornado"]), 6)
            self.assertGreater(len(mc_data["histograms"]["npv"]["centers"]), 0)
        finally:
            my_cache.unlink(missing_ok=True)
            mc_cache.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
