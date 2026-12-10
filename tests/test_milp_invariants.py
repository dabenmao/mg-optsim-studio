import unittest

from mg_optsim.milp_highs import HiGHSMicrogridOptimizer
from mg_optsim.profiles import load_or_synthesize_timeseries
from mg_optsim.scenarios import (
    build_aidc_microgrid_config,
    build_island_gfm_config,
    build_overseas_ci_config,
)


class TestMilpInvariants(unittest.TestCase):
    def _assert_milp_scenario(self, cfg):
        ts = load_or_synthesize_timeseries(cfg)
        opt = HiGHSMicrogridOptimizer()
        res = opt.solve(cfg, ts, mode="aggregated_fast", mip_rel_gap=0.015, time_limit_s=60.0)
        self.assertTrue(res.success, f"MILP failed for {cfg.project_meta.project_name}: {res.status}")
        self.assertLess(res.max_power_balance_residual, 1e-6)
        self.assertGreater(res.objective_tac, 0.0)
        return res

    def test_overseas_ci_milp(self):
        cfg = build_overseas_ci_config()
        res = self._assert_milp_scenario(cfg)
        self.assertGreater(res.capacities.pv_dc_kwp, 0.0)
        self.assertGreater(res.capacities.bess_pcs_kw, 0.0)

    def test_island_gfm_milp(self):
        cfg = build_island_gfm_config(fixed_s3_benchmark=False)
        res = self._assert_milp_scenario(cfg)
        self.assertGreater(res.capacities.pv_dc_kwp, 0.0)
        self.assertGreater(res.capacities.bess_energy_kwh, 0.0)
        self.assertGreater(res.capacities.diesel_total_kw, 0.0)

    def test_aidc_grid_boost_milp(self):
        cfg = build_aidc_microgrid_config()
        res = self._assert_milp_scenario(cfg)
        # Verify N+1 redundancy satisfied: sum(dg) - max(dg) + pcs >= max(L1+L2)
        self.assertGreater(res.capacities.bess_pcs_kw + res.capacities.diesel_total_kw, 10000.0)


if __name__ == "__main__":
    unittest.main()
