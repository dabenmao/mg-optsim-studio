import math
import unittest
import numpy as np

from mg_optsim.profiles.loader import load_or_synthesize_timeseries
from mg_optsim.scenarios import build_overseas_ci_config
from mg_optsim.tariff import compute_annual_utility_bill, expand_tariff_series


class TestTariffAndKva(unittest.TestCase):
    def test_seasonal_tou_and_ratchet_billing(self):
        cfg = build_overseas_ci_config()
        cfg.project_meta.timestep_h = 1.0
        cfg.grid_reliability.outage_mode = "none"
        ts = load_or_synthesize_timeseries(cfg)
        exp = expand_tariff_series(ts, cfg.tariff)

        # Verify winter peak hour rate == 0.24 vs summer offpeak weekend == 0.05
        win_idx = np.where((ts.months == 7) & (~ts.is_weekend) & (ts.hours_of_day == 8))[0][0]
        sum_idx = np.where((ts.months == 1) & (ts.is_weekend) & (ts.hours_of_day == 2))[0][0]
        self.assertAlmostEqual(exp.tou_buy_rate[win_idx], 0.24, places=6)
        self.assertAlmostEqual(exp.tou_buy_rate[sum_idx], 0.05, places=6)

        # Artificial demand spike in Month 1 (4000 kW, PF=1.0 -> 4000 kVA) and low Month 2 (1000 kVA)
        p_imp = np.full(ts.n_steps, 1000.0)
        p_imp[ts.months == 1] = 4000.0
        p_exp = np.zeros(ts.n_steps)
        q_imp = np.zeros(ts.n_steps)

        bills, summary = compute_annual_utility_bill(ts, cfg.tariff, exp, p_imp, p_exp, q_imp, enable_kva_demand=True)
        # Month 2 billed demand should reflect 80% ratchet of Month 1 = 3200 kVA, adder = 2200 * 16.5
        self.assertAlmostEqual(bills[1].billed_demand_units, 3200.0, places=3)
        self.assertAlmostEqual(bills[1].ratchet_adder_cost, 2200.0 * 16.5, places=2)
        self.assertGreater(summary["total_net_bill"], 0.0)

    def test_l12_polygon_kva_accuracy(self):
        # Verify 12-gon calibrated approximation matches exact Euclidean norm within +/- 1.8%
        L = 12
        kappa = 0.5 * (1.0 + math.cos(math.pi / L))
        angles = np.linspace(0, 2 * math.pi, 360, endpoint=False)
        max_rel_err = 0.0
        for ang in angles:
            p = math.cos(ang)
            q = math.sin(ang)
            poly_s = max(p * math.cos(2 * math.pi * l / L) + q * math.sin(2 * math.pi * l / L) for l in range(L)) / kappa
            max_rel_err = max(max_rel_err, abs(poly_s - 1.0))
        self.assertLess(max_rel_err, 0.018)


if __name__ == "__main__":
    unittest.main()
