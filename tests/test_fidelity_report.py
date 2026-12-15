# SPDX-License-Identifier: MIT
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import fidelity_report as fr  # noqa: E402
import generate_profiles as gp  # noqa: E402


def _accumulate(profiles):
    acc = fr.Accumulator()
    for p in profiles:
        acc.add(p)
    return acc


class TestStatisticsPrimitives(unittest.TestCase):
    def test_jsd_identical_and_disjoint(self) -> None:
        self.assertAlmostEqual(fr.jsd_bits({"a": 3, "b": 1}, {"a": 6, "b": 2}), 0.0, places=12)
        self.assertAlmostEqual(fr.jsd_bits({"a": 1}, {"b": 1}), 1.0, places=12)

    def test_tau_b_perfect_and_inverse(self) -> None:
        self.assertAlmostEqual(fr.tau_b({(0, 0): 5, (1, 1): 5, (2, 2): 5}), 1.0, places=9)
        self.assertAlmostEqual(fr.tau_b({(0, 2): 5, (1, 1): 5, (2, 0): 5}), -1.0, places=9)

    def test_cramers_v_independent_vs_dependent(self) -> None:
        dep = {("a", "x"): 50, ("b", "y"): 50}
        indep = {("a", "x"): 25, ("a", "y"): 25, ("b", "x"): 25, ("b", "y"): 25}
        self.assertGreater(fr.cramers_v(dep), 0.95)
        self.assertLess(fr.cramers_v(indep), 0.05)

    def test_pearson(self) -> None:
        pr = fr.Pearson()
        for x in range(10):
            pr.add(float(x), 2.0 * x + 1.0)
        self.assertAlmostEqual(pr.r(), 1.0, places=9)


class TestCalibrationOnGeneralPopulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.targets = json.loads(fr.DEFAULT_TARGETS.read_text(encoding="utf-8"))
        gen = gp.DatingProfileGenerator(preset="general_population", seed=2020)
        cls.profiles = gen.generate_many(12000)
        cls.acc = _accumulate(cls.profiles)

    def test_every_check_has_a_registered_metric(self) -> None:
        reference_ids = {"jsd_age_bracket", "jsd_province", "jsd_ethnicity", "jsd_industry"}
        for chk in self.targets["checks"]:
            if "ratio_of" in chk:
                self.assertTrue(all(m in fr.METRICS for m in chk["ratio_of"]), chk["id"])
            else:
                self.assertTrue(chk["id"] in fr.METRICS or chk["id"] in reference_ids, chk["id"])
            self.assertIn(chk["severity"], ("fail", "warn"))
        for chk in self.targets["structure_checks"]:
            self.assertIn(chk["id"], fr.STRUCTURE)

    def test_general_population_passes_all_fail_severity_checks(self) -> None:
        results = fr.evaluate_checks(self.acc, self.targets, "general_population")
        failures = [(r["id"], r["observed"]) for r in results if r["status"] == "FAIL"]
        self.assertEqual(failures, [])
        self.assertFalse([r for r in results if r["status"] == "NO_DATA"])
        structure = fr.evaluate_structure(self.acc, self.targets, "general_population")
        self.assertEqual([(s["id"], s["observed"]) for s in structure if s["status"] != "PASS"], [])

    def test_checks_detect_a_broken_distribution(self) -> None:
        # Flat BMI and non-aged Mandarin (the pre-2.1 behaviour) must be flagged.
        broken = [dict(p) for p in self.profiles]
        for p in broken:
            p["weight_kg"] = int(round(22.0 * (p["height_cm"] / 100.0) ** 2))
            p["languages"] = ["普通话"]
        results = {r["id"]: r for r in fr.evaluate_checks(_accumulate(broken), self.targets, "general_population")}
        self.assertEqual(results["weight_f_adult"]["status"], "FAIL")
        self.assertEqual(results["obese_pct"]["status"], "FAIL")
        self.assertEqual(results["mandarin_pct"]["status"], "FAIL")

    def test_gender_pay_gap_and_cohort_only_child_are_present(self) -> None:
        results = {r["id"]: r for r in fr.evaluate_checks(self.acc, self.targets, "general_population")}
        ratio = results["income_ratio_f_over_m"]["observed"]
        self.assertTrue(0.70 < ratio < 0.88, ratio)
        self.assertEqual(results["income_ratio_f_over_m"]["status"], "PASS")
        self.assertLess(results["only_child_pre1980_pct"]["observed"], 8.0)
        self.assertEqual(results["only_child_pre1980_pct"]["status"], "PASS")

    def test_urban_presets_have_no_national_marginal_checks(self) -> None:
        results = fr.evaluate_checks(self.acc, self.targets, "urban_dating")
        self.assertEqual(results, [])


class TestReferenceComparison(unittest.TestCase):
    def test_same_generator_different_seed_matches_but_broken_data_does_not(self) -> None:
        th = json.loads(fr.DEFAULT_TARGETS.read_text(encoding="utf-8"))["reference_thresholds"]
        a = _accumulate(gp.DatingProfileGenerator(preset="general_population", seed=1).generate_many(6000))
        b = _accumulate(gp.DatingProfileGenerator(preset="general_population", seed=2).generate_many(6000))
        same = fr.compare_with_reference(a, b, th)
        self.assertTrue(same["passed"], same)
        self.assertTrue(all(v["sign_agrees"] for v in same["directional"].values()))

        shuffled = []
        for p in gp.DatingProfileGenerator(preset="urban_dating", seed=3).generate_many(6000):
            shuffled.append(p)
        diff = fr.compare_with_reference(a, _accumulate(shuffled), th)
        self.assertFalse(diff["passed"])

    def test_cli_exit_codes_and_preset_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "gp.jsonl"
            self.assertEqual(
                gp.main(["-n", "3000", "--preset", "general_population", "--format", "jsonl",
                         "--seed", "5", "-o", str(out)]), 0)
            self.assertEqual(fr.detect_preset(out, [out]), "general_population")
            rep = Path(td) / "r.json"
            code = fr.main([str(out), "--quiet", "--report-json", str(rep)])
            data = json.loads(rep.read_text(encoding="utf-8"))
            self.assertEqual(data["n"], 3000)
            self.assertEqual(code, 0 if data["passed"] else 1)
            self.assertEqual(fr.main([str(Path(td) / "missing.jsonl"), "--preset", "urban_dating", "--quiet"]), 2)
            self.assertFalse(math.isnan(data["association_matrix"]["education"]["income_band"]))


if __name__ == "__main__":
    unittest.main()
