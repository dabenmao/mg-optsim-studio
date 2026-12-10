"""Stage 3 tests: Multi-Energy Hub (CHP + Thermal Load + TES + Electrolyzer + H2 Tank + Fuel Cell)."""

from __future__ import annotations

import unittest

from mg_optsim.ems_sim.state_machine import FiveStateEmsSimulator
from mg_optsim.finance.base_case import run_base_case
from mg_optsim.finance.cashflow import BankableFinancialEvaluator
from mg_optsim.milp_highs.solver import HiGHSMicrogridOptimizer
from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.scenarios import build_overseas_ci_config


class TestStage3MultiEnergyHub(unittest.TestCase):
    def test_chp_thermal_and_tes_milp_ems_finance(self):
        cfg = build_overseas_ci_config()
        cfg.project_meta.timestep_h = 1.0
        cfg.assets_candidate.thermal.enabled = True
        cfg.assets_candidate.thermal.thermal_load_peak_kwth = 1200.0
        cfg.assets_candidate.thermal.chp_p_max_kw = 1500.0
        cfg.assets_candidate.thermal.chp_fuel_price_per_kwh_th = 0.035
        cfg.assets_candidate.thermal.boiler_fuel_price_per_kwh_th = 0.055
        cfg.assets_candidate.thermal.tes_e_max_kwhth = 4000.0

        ts = load_or_synthesize_timeseries(cfg)
        self.assertEqual(ts.load_thermal_kwth.size, ts.n_steps)
        self.assertGreater(float(ts.load_thermal_kwth.max()), 1100.0)

        milp_res = HiGHSMicrogridOptimizer().solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.03, time_limit_s=20.0)
        self.assertTrue(milp_res.success)
        self.assertLess(milp_res.max_power_balance_residual, 1e-6)
        self.assertGreater(milp_res.capacities.chp_kw, 50.0)

        ems_res = FiveStateEmsSimulator().simulate(cfg, ts, milp_res.capacities, multi_year_aging=False)
        self.assertLess(ems_res.max_power_balance_residual, 1e-6)
        self.assertGreater(ems_res.chp_elec_kwh, 0.0)
        self.assertGreater(ems_res.chp_heat_kwhth, 0.0)
        self.assertGreater(ems_res.thermal_load_kwhth, 0.0)

        base_res = run_base_case(cfg, ts, milp_res.capacities)
        self.assertGreater(base_res.annual_gas_cost, 0.0)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems_res, base_res, milp_result=milp_res)
        self.assertGreater(fin.capex_breakdown["chp_tes"], 0.0)
        self.assertGreater(fin.base_y1_boiler_gas_cost, 0.0)

    def test_green_hydrogen_electrolyzer_tank_fuel_cell_pipeline(self):
        cfg = build_overseas_ci_config()
        cfg.project_meta.timestep_h = 1.0
        cfg.assets_candidate.hydrogen.enabled = True
        cfg.assets_candidate.hydrogen.h2_demand_kg_per_day = 180.0
        cfg.assets_candidate.hydrogen.h2_sale_price_per_kg = 9.0
        cfg.assets_candidate.hydrogen.electrolyzer_p_max_kw = 2000.0
        cfg.assets_candidate.hydrogen.h2_tank_max_kg = 600.0
        cfg.assets_candidate.hydrogen.fuel_cell_p_max_kw = 600.0

        ts = load_or_synthesize_timeseries(cfg)
        milp_res = HiGHSMicrogridOptimizer().solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.03, time_limit_s=20.0)
        self.assertTrue(milp_res.success)
        self.assertLess(milp_res.max_power_balance_residual, 1e-6)
        self.assertGreater(milp_res.capacities.electrolyzer_kw, 50.0)
        self.assertGreater(milp_res.annual_h2_sold_kg, 1000.0)

        # Ensure tank is sized >= 200 kg for EMS hydrogen loop test
        caps = milp_res.capacities.model_copy(
            update={
                "h2_tank_kg": max(200.0, milp_res.capacities.h2_tank_kg),
                "fuel_cell_kw": max(200.0, milp_res.capacities.fuel_cell_kw),
            }
        )
        ems_res = FiveStateEmsSimulator().simulate(cfg, ts, caps, multi_year_aging=False)
        self.assertLess(ems_res.max_power_balance_residual, 1e-6)
        self.assertGreater(ems_res.electrolyzer_kwh, 0.0)
        self.assertGreater(ems_res.h2_produced_kg, 0.0)
        self.assertGreater(ems_res.h2_sold_kg, 0.0)
        self.assertGreater(ems_res.annual_h2_revenue, 0.0)

        base_res = run_base_case(cfg, ts, caps)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems_res, base_res, milp_result=milp_res)
        self.assertGreater(fin.capex_breakdown["hydrogen_hub"], 0.0)
        self.assertGreater(fin.y1_h2_revenue, 0.0)


if __name__ == "__main__":
    unittest.main()
