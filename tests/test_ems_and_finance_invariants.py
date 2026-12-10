import unittest
from copy import deepcopy

from mg_optsim.ems_sim import FiveStateEmsSimulator
from mg_optsim.finance import BankableFinancialEvaluator, run_base_case
from mg_optsim.milp_highs import HiGHSMicrogridOptimizer
from mg_optsim.profiles import load_or_synthesize_timeseries
from mg_optsim.scenarios import (
    build_aidc_microgrid_config,
    build_island_gfm_config,
    build_overseas_ci_config,
)
from mg_optsim.schemas.outputs import InstalledCapacities


class TestEmsAndFinanceInvariants(unittest.TestCase):
    def _verify_full_pipeline(self, cfg):
        ts = load_or_synthesize_timeseries(cfg)
        milp_res = HiGHSMicrogridOptimizer().solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.015)
        self.assertTrue(milp_res.success)

        sim = FiveStateEmsSimulator()
        ems = sim.simulate(cfg, ts, milp_res.capacities, multi_year_aging=True)
        base = run_base_case(cfg, ts, milp_res.capacities)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems, base, milp_result=milp_res)

        # Invariant 1: Step-by-step AC bus power balance residual < 1e-6 kW
        self.assertLess(ems.max_power_balance_residual, 1e-6)
        # Invariant 2: Mutual exclusion (charge/discharge & import/export) + outage zero grid flow
        self.assertLess(ems.max_simul_ch_dis, 1e-8)
        self.assertLess(ems.max_simul_imp_exp, 1e-8)
        outage_mask = ts.grid_available < 0.5
        if outage_mask.any():
            self.assertAlmostEqual(float(ems.p_imp[outage_mask].max()), 0.0, places=7)
            self.assertAlmostEqual(float(ems.p_exp[outage_mask].max()), 0.0, places=7)
        # Invariant 3: SOC bounds, GFL/GFM ratio, Diesel min load ratio
        self.assertLess(ems.max_soc_violation, 1e-6)
        self.assertLess(ems.max_gfm_violation, 1e-6)
        self.assertLess(ems.max_dg_min_load_violation, 1e-6)
        # Invariant 4: Debt closure |ending_debt_balance| < 1e-4
        self.assertLess(abs(fin.ending_debt_balance), 1e-4)
        # Foresight gap audit populated
        self.assertIsNotNone(fin.foresight_gap)

    def test_all_three_scenarios_pipeline_invariants(self):
        for builder in (
            build_overseas_ci_config,
            lambda: build_island_gfm_config(fixed_s3_benchmark=False),
            build_aidc_microgrid_config,
        ):
            with self.subTest(scenario=builder.__name__):
                self._verify_full_pipeline(builder())

    def test_zero_capacity_identity(self):
        cfg = deepcopy(build_overseas_ci_config())
        cfg.project_meta.timestep_h = 1.0
        cfg.grid_reliability.outage_mode = "none"
        cfg.finance.base_case_diesel_units_kw = []
        ts = load_or_synthesize_timeseries(cfg)

        zero_caps = InstalledCapacities(
            pv_dc_kwp=0.0, pv_ac_kwac=0.0, bess_energy_kwh=0.0, bess_pcs_kw=0.0,
            diesel_units_kw=[], diesel_total_kw=0.0,
        )
        sim = FiveStateEmsSimulator()
        ems = sim.simulate(cfg, ts, zero_caps, multi_year_aging=False)
        base = run_base_case(cfg, ts, zero_caps)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems, base)
        self.assertLess(abs(fin.npv_wacc), 1e-4)
        self.assertAlmostEqual(fin.total_capex, 0.0, places=6)


if __name__ == "__main__":
    unittest.main()
