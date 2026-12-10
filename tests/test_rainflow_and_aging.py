import unittest
import numpy as np

from mg_optsim.aging import evaluate_multi_year_degradation, extract_turning_points, rainflow_count
from mg_optsim.schemas.config import BessCandidateConfig


class TestRainflowAndAging(unittest.TestCase):
    def test_rainflow_analytical_sequence(self):
        # Classic ASTM E1049 example: 0 -> 1 -> 0.2 -> 0.8 -> 0.1 -> 0.9 -> 0
        seq = np.array([0.0, 0.5, 1.0, 0.2, 0.8, 0.1, 0.9, 0.0])
        tp = extract_turning_points(seq)
        self.assertEqual(tp, [0.0, 1.0, 0.2, 0.8, 0.1, 0.9, 0.0])

        cycles = rainflow_count(seq)
        # Inner cycle [0.2, 0.8] (DoD 0.6, full=1.0), plus [0.1, 0.9] or [0.0, 1.0]
        total_eq_cycles = sum(dod * w for dod, _, w in cycles)
        # Total up-and-down excursion = (1.0 + 0.8 + 0.6 + 0.7 + 0.8 + 0.9) / 2 = 2.4 full cycles
        self.assertAlmostEqual(total_eq_cycles, 2.4, places=6)

    def test_multi_year_degradation_and_augmentation(self):
        # 8760 steps of daily 0.30 <-> 0.90 cycling (DoD=0.60, ~365 cycles/yr)
        t = np.arange(8760)
        soc = 0.60 + 0.30 * np.sin(2.0 * np.pi * t / 24.0)
        temp = np.full(8760, 26.0)
        p_ch = np.full(8760, 500.0)
        p_dis = np.full(8760, 500.0)
        bess_cfg = BessCandidateConfig(eol_soh_threshold=0.80)

        traj = evaluate_multi_year_degradation(soc, temp, p_ch, p_dis, 2000.0, 1.0, 20, bess_cfg)
        self.assertEqual(len(traj), 20)
        self.assertLess(traj[0].soh_end, 1.0)
        self.assertGreater(traj[0].eq_full_cycles, 200.0)
        aug_years = [r.year for r in traj if r.augmented_this_year]
        self.assertTrue(len(aug_years) >= 1, "Expected LFP augmentation within 20 years under daily cycling")


if __name__ == "__main__":
    unittest.main()
