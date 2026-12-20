"""Exercise transitions, numerical fits, locked selection, diagnostics and CSV exports."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from compare import export
from compartments import RATES, check_states, simulate
from make_examples import compartment_sample, sample
from validation import BASE, choose, compare, errors, paths, windows


class TestCompartments(unittest.TestCase):
    def test_single_update(self):
        # S=70, E=10, I=10, R=10. Flows are 3.5, 2, 1, and 0.5.
        history = simulate(100, 10, 2, .5, .1, .2, .05, 10, 10)
        self.assertEqual([history[k][-1] for k in "SEIR"], [67, 11.5, 11, 10.5])

    def test_states_are_conserved(self):
        for name in RATES:
            for val in [0, .31, 1]:
                params = {k: val for k in RATES[name]}
                states = simulate(1000, 30, 180, exposed=14 if "E" in name else 0, removed=50, **params)
                checks = check_states(states, 1000)
                self.assertLess(checks["max_population_error"], 1e-8)
                self.assertGreaterEqual(checks["min_count"], 0)

    def test_zero_return_equals_simpler_model(self):
        for sigma in (None, .25):
            base = simulate(1500, 35, 60, .3, .12, sigma)
            self.assertEqual(base, simulate(1500, 35, 60, .3, .12, sigma, omega=0))

    def test_bad_states_are_detected(self):
        for values in [[1, 4, 8, -3], [1, 4, 9, 2], [float("nan"), 1, 2, 3]]:
            with self.assertRaises(ValueError):
                check_states(dict(zip("SEIR", [[x] for x in values], strict=True)), 10)

    def test_reference_fixtures(self):
        for model in RATES:
            path = Path(__file__).parent / "examples" / (model.lower() + ".csv")
            self.assertEqual(path.read_text(encoding="utf-8"), compartment_sample(model))

    def test_rate_recovery_without_added_noise(self):
        true_rates = {"beta": .38, "gamma": .13, "sigma": .25, "omega": .035}
        for name, keys in RATES.items():
            with self.subTest(model=name):
                r = compare(compartment_sample(name, noise=0), 10000, models=[name])
                fit = r["results"][name]
                self.assertEqual(set(fit["rates"]), set(keys))
                for k in keys:
                    self.assertAlmostEqual(fit["rates"][k], true_rates[k], delta=.001)
                self.assertLess(fit["test"]["rmse"], 1)
                self.assertEqual(fit["test_path"], paths(r, name)["I"][-10:])


class TestValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = compare(compartment_sample("SEIR"), 10000)

    def test_windows_and_score(self):
        self.assertEqual(windows(90, 10), [60, 70, 80])
        self.assertEqual(windows(40, 10), [20, 30])
        self.assertEqual(windows(34, 10), [14, 24])
        with self.assertRaises(ValueError):
            windows(33, 10)
        self.assertEqual(errors([1, 2], [2, 5]), {"rmse": 5 ** .5, "mae": 2})

    def test_same_holdout_for_everyone(self):
        report = self.example
        self.assertEqual(report["selected"], "SEIR")
        self.assertEqual(set(report["results"]), set(RATES) | {BASE})
        for name, row in report["results"].items():
            self.assertEqual(len(row["folds"]), 3)
            pooled = (sum(f["rmse"] ** 2 for f in row["folds"]) / 3) ** .5
            self.assertAlmostEqual(pooled, row["validation"]["rmse"])
            self.assertEqual(errors(report["observed"][-10:], row["test_path"]), row["test"])
        json.dumps(report, allow_nan=False)

    def test_baseline_resets_at_each_origin(self):
        r = self.example
        for j, window in enumerate(r["windows"]):
            c = window["start"]
            base = r["observed"][c - 1]
            expected = errors(r["observed"][c:c + 10], [base] * 10)
            self.assertEqual(r["results"][BASE]["folds"][j]["rmse"], expected["rmse"])

    def test_holdout_cannot_change_selection(self):
        a, b = compare(sample(False), 10000), compare(sample(True), 10000)
        for key in ("selected", "within_one_percent", "windows", "excluded"):
            self.assertEqual(a[key], b[key])
        for k in a["results"]:
            for field in ("validation", "folds", "rates", "test_path"):
                self.assertEqual(a["results"][k][field], b["results"][k][field])
        self.assertTrue(a["beat_baseline"])
        self.assertFalse(b["beat_baseline"])
        self.assertTrue(any("did not beat" in text for text in b["warnings"]))

    def test_selects_baseline(self):
        text = "day,active\n" + "".join(f"{d},{(5 + d % 2) if d < 35 else 20}\n" for d in range(100))
        r = compare(text, 10000)
        self.assertEqual(r["selected"], BASE)
        self.assertFalse(r["beat_baseline"])

    def test_parsimony_rule(self):
        rows = {"SIR": {"validation": {"rmse": 1.009}, "estimated": ["beta", "gamma"]},
                "SEIR": {"validation": {"rmse": 1}, "estimated": ["beta", "gamma", "sigma"]}}
        self.assertEqual(choose(rows)[0], "SIR")
        rows["SIR"]["validation"]["rmse"] = 1.011
        self.assertEqual(choose(rows)[0], "SEIR")

    def test_fixed_rates_and_initial_state(self):
        r = compare(compartment_sample("SEIRS"), 10000, models=["SEIRS"], sigma=.25, omega=.035,
                    initial_exposed=12, initial_removed=8)
        row = r["results"]["SEIRS"]
        self.assertEqual(row["fixed"], {"sigma": .25, "omega": .035})
        self.assertEqual(row["estimated"], ["beta", "gamma"])
        self.assertEqual([v[0] for v in paths(r, "SEIRS").values()], [9950, 12, 30, 8])

    def test_configuration_errors(self):
        for options in ({"models": []}, {"models": ["SIR", "SIR"]}, {"models": ["unknown"]},
                        {"sigma": 0}, {"omega": -1}, {"sigma": float("nan")}, {"holdout": True},
                        {"holdout": 40}, {"initial_exposed": -1}, {"initial_removed": 9990},
                        {"models": ["SIR"], "sigma": .3}, {"models": ["SIR"], "initial_exposed": 1}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                compare(compartment_sample("SEIR"), 10000, **options)

    def test_failed_fit_is_excluded(self):
        with patch("validation.estimate", side_effect=ValueError("failed to converge")):
            r = compare(compartment_sample("SEIR"), 10000)
        self.assertEqual(set(r["excluded"]), set(RATES))
        self.assertEqual(r["selected"], BASE)
        self.assertEqual(set(r["results"]), {BASE})

    def test_csv_and_png_outputs(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            export(self.example, dest)
            self.assertEqual(json.loads((dest / "report.json").read_text()), self.example)
            self.assertTrue((dest / "comparison.png").read_bytes().startswith(b"\x89PNG"))
            with (dest / "scores.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
                self.assertEqual([r["model"] for r in rows if r["selected"] == "True"], ["SEIR"])
            with (dest / "compartments.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
                self.assertEqual(len(rows), 400)
                self.assertEqual(sum(r["split"] == "test" for r in rows), 40)
                for row in rows:
                    self.assertAlmostEqual(sum(float(row[k]) for k in "SEIR"), 10000, places=6)


if __name__ == "__main__":
    unittest.main()
