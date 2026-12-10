import json
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from mg_optsim.ems_sim import FiveStateEmsSimulator
from mg_optsim.finance import BankableFinancialEvaluator, run_base_case
from mg_optsim.profiles import load_or_synthesize_timeseries
from mg_optsim.reporters import build_excel_workbook, export_dispatch_csvs
from mg_optsim.scenarios import build_island_gfm_config
from mg_optsim.schemas.outputs import InstalledCapacities


class TestIslandRegressionBenchmark(unittest.TestCase):
    def test_island_s3_benchmark_and_excel_export(self):
        cfg = build_island_gfm_config(fixed_s3_benchmark=True)
        ts = load_or_synthesize_timeseries(cfg)
        caps = InstalledCapacities(
            pv_dc_kwp=40000.0,
            pv_ac_kwac=33333.3,
            bess_energy_kwh=50000.0,
            bess_pcs_kw=20000.0,
            diesel_units_kw=[2000.0] * 7,
            diesel_total_kw=14000.0,
        )
        ems = FiveStateEmsSimulator().simulate(cfg, ts, caps, multi_year_aging=True)
        base = run_base_case(cfg, ts, caps)
        fin = BankableFinancialEvaluator().evaluate(cfg, ems, base)

        # Verify against reference Island feasibility order of magnitude (~148-155 GWh load, ~55 GWh PV, 0 T1 shed)
        self.assertGreater(ems.load_total_kwh, 135_000_000.0)
        self.assertLess(ems.load_total_kwh, 165_000_000.0)
        self.assertGreater(ems.pv_used_kwh, 48_000_000.0)
        self.assertLess(ems.pv_curtail_pct, 5.0)
        self.assertAlmostEqual(ems.shed_t1_kwh, 0.0, places=3)
        self.assertEqual(ems.transient_audit.trip_events, 14)
        self.assertGreater(ems.transient_audit.pass_rate_pct, 80.0)
        self.assertGreater(fin.npv_wacc, 0.0)

        # Compare lightly if reference JSON exists in workspace
        ref_path = Path(r"E:\Antigravity\BESS\海岛光储柴微网_8760h可研模型\simulation_summary_8760h.json")
        if ref_path.exists():
            ref = json.loads(ref_path.read_text(encoding="utf-8"))["results"]["S3_OptA_Flex"]["energy_8760"]
            rel_diff_pv = abs(ems.pv_raw_kwh / 1000.0 - ref["pv_raw_mwh"]) / ref["pv_raw_mwh"]
            self.assertLess(rel_diff_pv, 0.05)

        # Verify CSV & Excel export
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            full_csv, slice_csv = export_dispatch_csvs(ts, ems, tmp_dir)
            self.assertTrue(full_csv.exists() and slice_csv.exists())

            xlsx_path = build_excel_workbook(cfg, ems, base, fin, None, None, tmp_dir / "model.xlsx")
            wb = load_workbook(xlsx_path, data_only=False)
            self.assertEqual(
                wb.sheetnames,
                ["Assumptions", "Monthly_Bill_Compare", "Cash_Flow_20Y", "Summary_Dashboard", "Sensitivity_Stress"],
            )
            # Verify live formulas exist in Cash_Flow_20Y and Monthly_Bill_Compare
            self.assertTrue(str(wb["Monthly_Bill_Compare"]["M4"].value).startswith("="))
            self.assertTrue(str(wb["Cash_Flow_20Y"]["E5"].value).startswith("="))


if __name__ == "__main__":
    unittest.main()
