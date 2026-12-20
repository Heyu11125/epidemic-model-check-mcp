"""Independent checks for archive scoring and fixed-model diagnostics."""
import csv
from pathlib import Path
from statistics import fmean
import tempfile
import unittest
from unittest.mock import patch

from audit import export
from forecast_audit import INTERVAL, POINT, _paired, interval_score, read_forecasts, score_forecasts, wis
from make_examples import compartment_sample, sample
from model_audit import _residuals, audit_model

ROOT = Path(__file__).resolve().parent
POINT_CSV = ",".join(POINT) + "\n"
BAND_CSV = ",".join(INTERVAL) + "\n"
CASE = "A,2025-01-01,2025-01-08,10,12"
FLU = (ROOT / "examples/flusight-us.csv").read_text(encoding="utf-8")


class TestForecastArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flu = score_forecasts(FLU, "FluSight-ensemble", "FluSight-baseline")

    def test_score_under_wide_and_missed_intervals(self):
        self.assertEqual(interval_score(10, 8, 12, 50), 4)
        self.assertEqual(interval_score(5, 8, 12, 50), 16)
        self.assertEqual(interval_score(15, 8, 12, 50), 16)
        row = dict.fromkeys(INTERVAL[3:], 8)
        row["observed"] = 11
        self.assertAlmostEqual(wis(row), 3)

    def test_wis_equals_quantile_loss_for_every_record(self):
        qs = (.025, .10, .25, .50, .75, .90, .975)
        fields = ["lo95", "lo80", "lo50", "median", "hi50", "hi80", "hi95"]
        for row in self.flu["records"]:
            y = row["observed"]
            ref = fmean(2 * (q - int(y < row[k])) * (y - row[k])
                        for q, k in zip(qs, fields, strict=True))
            self.assertAlmostEqual(ref, row["loss"], places=8)

    def test_sample_dates_and_coverage(self):
        r = self.flu
        self.assertEqual(r["n"], 81)
        self.assertEqual(len(r["records"]), 162)
        self.assertEqual([g["days"] for g in r["horizons"]], [7, 14, 21])
        for g, count in zip(r["horizons"], [21, 22, 20], strict=True):
            self.assertEqual(g["n"], 27)
            self.assertEqual(g["model"]["intervals"]["95"]["covered"], count)
            self.assertEqual(g["model"]["intervals"]["95"]["above_upper"], 27 - count)
            self.assertEqual(g["paired"]["wins"], 24)
            self.assertFalse(g["paired"]["delete_four"]["reversal"])
        self.assertAlmostEqual(r["horizons"][2]["paired"]["skill"], .3879481593)
        self.assertEqual(r["horizons"][2]["worst_target"], "2025-02-08")

    def test_point_only_and_zero_baseline_loss(self):
        single = score_forecasts(POINT_CSV + CASE, "A")
        g = single["horizons"][0]
        self.assertEqual(g["model"]["mae"], 2)
        self.assertEqual(g["model"]["bias"], 2)
        self.assertNotIn("intervals", g["model"])
        self.assertNotIn("paired", g)
        r = score_forecasts(POINT_CSV + CASE + "\nB,2025-01-01,2025-01-08,10,10", "A", "B")
        self.assertIsNone(r["horizons"][0]["paired"]["skill"])

    def test_boundary_counts_as_covered(self):
        r = score_forecasts(BAND_CSV + CASE + ",10,13,9,14,8,16", "A")
        self.assertEqual(r["horizons"][0]["model"]["intervals"]["50"]["covered"], 1)

    def test_duplicate_conflict_and_unpaired_rows(self):
        for suffix in [CASE, "B,2025-01-01,2025-01-08,11,15", "B,2025-01-02,2025-01-08,10,15"]:
            with self.subTest(value=suffix), self.assertRaises(ValueError):
                score_forecasts(POINT_CSV + CASE + "\n" + suffix, "A", "B")

    def test_bad_inputs(self):
        for data in ["", POINT_CSV, "day,active\n0,10", CASE, POINT_CSV + CASE + ",1",
                     POINT_CSV + CASE.replace("01-08", "01-01"), POINT_CSV + CASE.replace("01-08", "02-31"),
                     POINT_CSV + CASE.replace("12", "nan"), POINT_CSV + CASE.replace("10", "-1"),
                     POINT_CSV + CASE.replace("10", "10.5"), POINT_CSV + CASE.replace("A,", "=1,"),
                     BAND_CSV + CASE + ",11,14,9,13,8,15", BAND_CSV + CASE + ",12,10,8,15,7,20"]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                read_forecasts(data)

    def test_deletion_sensitivity(self):
        # One large error can dominate the mean.
        result = _paired([100] + [1] * 11, [2] * 12)
        self.assertLess(result["skill"], 0)
        self.assertEqual(result["delete_four"]["blocks"], 9)
        self.assertTrue(result["delete_four"]["reversal"])
        self.assertIsNone(_paired([1] * 11, [2] * 11)["delete_four"])

    def test_date_order_does_not_change_scores(self):
        header, *lines = FLU.splitlines()
        shuffled = "\n".join([header, *reversed(lines)])
        r = score_forecasts(shuffled, "FluSight-ensemble", "FluSight-baseline")
        self.assertEqual(r, self.flu)

    def test_archive_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            export(self.flu, out)
            with (out / "scores.csv").open(encoding="utf-8") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 6)
            html = (out / "report.html").read_text(encoding="utf-8")
            self.assertIn("20/27", html)
            self.assertIn("data:image/png;base64,", html)
            self.assertNotIn("<script", html)


class TestFixedModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.csv = "\n".join(compartment_sample("SEIR").splitlines()[:45])
        cls.early = audit_model(cls.csv, 10000, "SEIR")

    def test_alternative_rates_are_detected(self):
        profile = self.early["profile"]
        self.assertEqual(profile["comparable_rates"], ["gamma"])
        accepted = [p for p in profile["probes"] if p.get("comparable")]
        self.assertEqual(len(accepted), 2)
        self.assertAlmostEqual(max(p["max_path_gap"] for p in accepted), 97.23, delta=.02)
        for p in accepted:
            self.assertEqual(p["rates"][p["rate"]], p["trial"])
            self.assertLessEqual(p["train_rmse"], profile["train_rmse"] * 1.05)

    def test_holdout_does_not_change_fits_or_diagnostics(self):
        steady = audit_model(sample(False), 10000, "SIR")
        shift = audit_model(sample(True), 10000, "SIR")
        for key in ("fit", "profile", "rate_range", "train_residual", "windows", "by_lead", "validation"):
            self.assertEqual(steady[key], shift[key])
        self.assertEqual([p["predicted"] for p in steady["records"]], [p["predicted"] for p in shift["records"]])
        self.assertTrue(steady["test"]["beats_both"])
        self.assertFalse(shift["test"]["beats_both"])

    def test_baseline_uses_only_history(self):
        active = [int(v.split(",")[1]) for v in self.csv.splitlines()[1:]]
        for row in self.early["records"]:
            start = row["origin"] + 1
            self.assertEqual(row["weekly"], active[start - 7 + (row["lead"] - 1) % 7])
            self.assertEqual(row["last"], active[start - 1])
            self.assertEqual(row["day"], row["origin"] + row["lead"])

    def test_each_validation_block_sees_only_its_past(self):
        rows = self.csv.splitlines()
        for i in range(14, 24):
            rows[i+1] = f"{i},101"
        other = audit_model("\n".join(rows), 10000, "SEIR")
        self.assertEqual(other["windows"][0]["rates"], self.early["windows"][0]["rates"])
        self.assertNotEqual(other["windows"][0]["model"], self.early["windows"][0]["model"])

    def test_lead_metrics_exclude_final(self):
        for g in self.early["by_lead"]:
            same = [r for r in self.early["records"] if r["split"] == "validation" and r["lead"] == g["lead"]]
            self.assertEqual(g["n"], len(same))
            self.assertEqual(g["model"]["mae"], fmean(abs(r["error"]) for r in same))

    def test_short_fit_and_undefined_autocorrelation(self):
        acf = _residuals([1] * 14, [200] + [2] * 13)
        self.assertEqual(acf["bias"], 1)
        self.assertEqual(acf["longest_run"]["over"], 13)
        self.assertIsNone(acf["acf1"])
        self.assertIsNone(acf["acf7"])

    def test_fixed_sigma_not_probed(self):
        r = audit_model(self.csv, 10000, "SEIR", sigma=.25, initial_exposed=4)
        self.assertEqual(r["fit"]["rates"]["sigma"], .25)
        self.assertFalse(any(p["rate"] == "sigma" for p in r["profile"]["probes"]))
        self.assertNotIn("sigma", r["rate_range"])

    def test_bad_model_and_bad_data(self):
        for model, text in [("XYZ", self.csv), ("SEIR", self.csv.replace("active", "new")),
                            ("SEIR", "\n".join(self.csv.splitlines()[:-1]))]:
            with self.assertRaises(ValueError):
                audit_model(text, 10000, model)

    def test_never_silently_skip_failed_fold(self):
        with patch("model_audit.estimate", side_effect=ValueError("failed")):
            with self.assertRaisesRegex(ValueError, "No window was dropped"):
                audit_model(self.csv, 10000, "SEIR")

    def test_model_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            export(self.early, out)
            with (out / "profiles.csv").open(encoding="utf-8") as f:
                self.assertEqual(len(list(csv.DictReader(f))), len(self.early["profile"]["probes"]))
            self.assertIn("97.23", (out / "report.html").read_text(encoding="utf-8"))
