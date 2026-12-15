# SPDX-License-Identifier: MIT
import copy
import datetime as dt
import json
import statistics
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import dategen_rules as R  # noqa: E402
import generate_profiles as gp  # noqa: E402
import validate_dataset as vd  # noqa: E402


class TestDatingProfileGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = gp.DatingProfileGenerator(preset="urban_dating", seed=2020)
        cls.dicts = cls.gen.dicts
        cls.schema = vd.load_schema()

    def test_reproducibility_with_seed(self) -> None:
        g1 = gp.DatingProfileGenerator(preset="urban_dating", seed=12345, missing_rate=0.2)
        g2 = gp.DatingProfileGenerator(preset="urban_dating", seed=12345, missing_rate=0.2)
        self.assertEqual(g1.generate_many(30), g2.generate_many(30))

    def test_schema_ranges_and_all_logical_redlines(self) -> None:
        for preset in gp.VALID_PRESETS:
            gen = gp.DatingProfileGenerator(preset=preset, seed=42)
            profiles = gen.generate_many(1500)
            report = vd.audit_records(profiles, self.dicts, self.schema)
            self.assertTrue(report["passed"], f"Preset {preset} violations: {report['violations']}")
            self.assertEqual(report["total_violations"], 0)
            self.assertEqual(report["total_warnings"], 0, f"Preset {preset} warnings: {report['warnings']}")
            for p in profiles:
                self.assertEqual(p["current_location"]["country_code"], p["country"])
                self.assertEqual(2020 - dt.date.fromisoformat(p["birthday"]).year, p["age"])

    def test_2020_statistical_distributions_and_calibration(self) -> None:
        urban = gp.DatingProfileGenerator(preset="urban_dating", seed=2020).generate_many(3000)
        elite = gp.DatingProfileGenerator(preset="tier1_elite", seed=2020).generate_many(1500)
        general = gp.DatingProfileGenerator(preset="general_population", seed=2020).generate_many(5000)

        male_h = [p["height_cm"] for p in urban if p["gender"] == "男"]
        female_h = [p["height_cm"] for p in urban if p["gender"] == "女"]
        self.assertTrue(167.5 <= statistics.mean(male_h) <= 172.0)
        self.assertTrue(156.0 <= statistics.mean(female_h) <= 160.0)

        gen_report = vd.audit_records(general, self.dicts, self.schema)
        dm, eh = gen_report["demographics"], gen_report["economic_and_health"]
        # 2018 CATS: male 50.5%, female 2.1%
        self.assertTrue(44.0 <= eh["male_smoking_pct"] <= 57.0, eh["male_smoking_pct"])
        self.assertLess(eh["female_smoking_pct"], 4.5)
        # 7th Census: Han 91.11%, adult college+ ~19-20%, adult 65+ ~17.2%
        self.assertTrue(88.5 <= dm["han_pct"] <= 93.5)
        self.assertTrue(15.0 <= dm["college_plus_pct"] <= 24.0, dm["college_plus_pct"])
        self.assertTrue(14.5 <= dm["age_65plus_pct"] <= 20.0, dm["age_65plus_pct"])
        self.assertLess(sum(1 for p in general if p["industry"] == "互联网/IT") / len(general), 0.05)
        self.assertGreater(eh["healthy_pct_regular_exercise"], eh["healthy_pct_no_exercise"] + 10.0)

        # Age tail must decay monotonically (no uniform 75-100 bracket artefact)
        ages = Counter(p["age"] // 5 * 5 for p in general if p["age"] >= 75)
        self.assertGreater(ages[75], ages[85])
        self.assertGreater(ages[85], ages[95])

        # Cohort height effect & education gradient in smoking
        m_young = [p["height_cm"] for p in general if p["gender"] == "男" and p["age"] <= 35]
        m_old = [p["height_cm"] for p in general if p["gender"] == "男" and p["age"] >= 65]
        self.assertGreater(statistics.mean(m_young) - statistics.mean(m_old), 1.5)
        def smoke_rate(edus):
            xs = [p["smokes"] != "从不吸烟" for p in urban if p["gender"] == "男" and p["education"] in edus]
            return sum(xs) / len(xs)
        self.assertGreater(smoke_rate(("高中及以下",)), smoke_rate(("硕士", "博士")))

        self.assertGreater(statistics.median(p["annual_income"] for p in elite),
                           statistics.median(p["annual_income"] for p in general) * 1.8)

        urban_report = vd.audit_records(urban, self.dicts, self.schema)
        self.assertGreaterEqual(urban_report["diversity"]["unique_name_pct"], 90.0)
        self.assertGreaterEqual(urban_report["diversity"]["unique_hobbies_pct"], 98.0)

    def test_weight_vectors_normalized(self) -> None:
        self.assertAlmostEqual(sum(gp.MBTI_WEIGHTS.values()), 1.0, places=6)
        self.assertAlmostEqual(sum(gp.GENERAL_POP_INDUSTRY_WEIGHTS.values()), 1.0, places=6)
        self.assertAlmostEqual(sum(self.gen.province_weights), 1.0, places=9)

    def test_cn_only_flag(self) -> None:
        profiles = gp.DatingProfileGenerator(preset="urban_dating", seed=77, cn_only=True).generate_many(300)
        self.assertTrue(all(p["country"] == "CN" for p in profiles))
        self.assertTrue(all(p["current_location"]["tier_2020"] != "海外" for p in profiles))

    def test_married_profiles_have_no_partner_preference(self) -> None:
        profiles = gp.DatingProfileGenerator(preset="general_population", seed=3).generate_many(800)
        married = [p for p in profiles if p["marital_status"] == "已婚"]
        self.assertGreater(len(married), 100)
        self.assertTrue(all(p["partner_preference"] is None for p in married))

    def test_grouped_missing_rate_is_leakage_free(self) -> None:
        gen = gp.DatingProfileGenerator(preset="urban_dating", seed=7, missing_rate=0.3)
        profiles = gen.generate_many(1500)
        report = vd.audit_records(profiles, self.dicts, self.schema)
        self.assertTrue(report["passed"], f"Grouped missingness failed audit: {report['violations']}")
        mp = report["missingness_pct"]
        self.assertGreater(mp.get("mbti", 0.0), 15.0)
        self.assertEqual(mp.get("credit_score"), mp.get("credit_rating"))
        self.assertEqual(mp.get("height_cm"), mp.get("weight_kg"))
        self.assertNotIn("offspring", mp)  # required field is never masked
        for p in profiles:
            pp = p["partner_preference"]
            if pp is None:
                continue
            if p["deal_breakers"] is None:
                self.assertEqual(pp["forbidden"]["deal_breakers"], [])
            if p["distance_tolerance"] is None:
                self.assertEqual(pp["preferred"]["location_scope"], R.LOCATION_SCOPE_UNSPECIFIED)
            if p["family_view"] is None:
                self.assertEqual(pp["forbidden"]["family_view_conflict"], [])

    def test_streaming_sharding_split_manifest_and_validator_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            rc = gp.main(["-n", "30", "--preset", "urban_dating", "--format", "all", "--seed", "99", "-o", str(tmp)])
            self.assertEqual(rc, 0)
            for ext in ("json", "jsonl", "csv"):
                fp = tmp / f"profiles_2020_urban_dating.{ext}"
                self.assertTrue(fp.exists())
                self.assertEqual(vd.main([str(fp), "--quiet"]), 0)

            # Manifest with per-file SHA-256 and counts
            manifest = json.loads((tmp / "profiles_2020_urban_dating_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["config"]["seed"], 99)
            self.assertEqual(len(manifest["files"]), 3)
            self.assertTrue(all(f["records"] == 30 and len(f["sha256"]) == 64 for f in manifest["files"]))

            # Directory with all three formats + manifest must NOT triple count
            js_all = tmp / "all.json"
            self.assertEqual(vd.main([str(tmp), "--quiet", "--report-json", str(js_all)]), 0)
            self.assertEqual(json.loads(js_all.read_text(encoding="utf-8"))["total_records"], 30)

            split_dir = tmp / "sharded_split"
            rc2 = gp.main([
                "-n", "100", "--preset", "general_population", "--format", "jsonl", "--seed", "2020",
                "--cn-only", "--split", "0.8,0.1,0.1", "--shard-size", "35", "-o", str(split_dir),
            ])
            self.assertEqual(rc2, 0)
            self.assertEqual(len(sorted(split_dir.glob("*_train_part*.jsonl"))), 3)
            self.assertEqual(len(sorted(split_dir.glob("*_val_part*.jsonl"))), 1)
            self.assertEqual(len(sorted(split_dir.glob("*_test_part*.jsonl"))), 1)

            md_path, js_path = tmp / "audit.md", tmp / "audit.json"
            vrc2 = vd.main([str(split_dir), "--quiet", "--report-md", str(md_path), "--report-json", str(js_path)])
            self.assertEqual(vrc2, 0)
            audit_json = json.loads(js_path.read_text(encoding="utf-8"))
            self.assertEqual(audit_json["total_records"], 100)
            self.assertEqual(audit_json["total_violations"], 0)

    def test_json_schema_file_valid(self) -> None:
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        sample = self.gen.generate_one(1)
        self.assertEqual(set(sample.keys()), set(self.schema["properties"].keys()))
        self.assertEqual(vd.schema_errors(sample, self.schema), [])


class TestValidatorAdversarial(unittest.TestCase):
    """The validator must catch malformed data and never crash."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = gp.DatingProfileGenerator(preset="urban_dating", seed=11)
        cls.dicts = cls.gen.dicts
        cls.schema = vd.load_schema()
        cls.base = next(p for p in cls.gen.generate_many(50) if p["partner_preference"] is not None)

    def _audit(self, rec):
        return vd.audit_records([rec], self.dicts, self.schema)

    def test_clean_record_passes(self) -> None:
        self.assertTrue(self._audit(copy.deepcopy(self.base))["passed"])

    def test_malformed_record_is_caught(self) -> None:
        bad = copy.deepcopy(self.base)
        bad.update({
            "user_id": "INVALID_ID", "extra_unknown_key": 1, "mbti": "XXXX", "religion": "飞天意面神教",
            "drugs": "INVALID", "exercise": "INVALID", "values_priority": ["INVALID"],
            "languages": ["Klingon"], "diet": ["荤素均沾", "素食主义"], "credit_score": 900,
            "credit_rating": "有严重逾期/黑名单", "hukou_location": {"garbage": True}, "age": True,
        })
        bad["partner_preference"]["preferred"]["age_range"] = [10, 200]
        v = self._audit(bad)["violations"]
        self.assertFalse(self._audit(bad)["passed"])
        for expected in (
            "schema:user_id:does", "schema:$:unexpected", "schema:mbti:value", "schema:religion:value",
            "schema:drugs:value", "schema:exercise:value", "schema:values_priority:fewer",
            "schema:languages[]:value", "diet_primary_not_exactly_one", "credit_score_rating_inconsistent",
            "invalid_hukou_location", "schema:age:expected",
            "schema:partner_preference.preferred.age_range[]:below",
        ):
            self.assertTrue(any(k.startswith(expected) for k in v), f"{expected} not in {sorted(v)}")

    def test_short_ranges_do_not_crash(self) -> None:
        bad = copy.deepcopy(self.base)
        bad["partner_preference"]["preferred"]["age_range"] = []
        bad["partner_preference"]["preferred"]["height_range_cm"] = "oops"
        rep = self._audit(bad)
        self.assertFalse(rep["passed"])
        self.assertFalse(any(k.startswith("cross_field_check_error") for k in rep["violations"]))

    def test_cross_field_rules(self) -> None:
        cases = {
            "drinking_frequency_contradiction": {"drinks": "偶尔饮/社交饮", "alcohol_frequency": "从不"},
            "offspring_custody_contradiction": {"marital_status": "丧偶单身", "offspring": "有子女且对方抚养",
                                                "age": 40, "birthday": "1980-05-05"},
            "underage_education": {"age": 19, "birthday": "2001-03-03", "education": "大专"},
            "married_with_partner_preference": {"marital_status": "已婚", "age": 30, "birthday": "1990-01-01"},
            "leakage:deal_breakers": {"deal_breakers": None},
            "duplicate_user_id": None,
        }
        for rule, patch in cases.items():
            rec = copy.deepcopy(self.base)
            if rule == "duplicate_user_id":
                rep = vd.audit_records([rec, copy.deepcopy(rec)], self.dicts, self.schema)
            else:
                rec.update(patch)
                rep = self._audit(rec)
            self.assertIn(rule, rep["violations"], f"{rule}: {rep['violations']}")

    def test_empty_dataset_renders(self) -> None:
        rep = vd.audit_records([], self.dicts, self.schema)
        self.assertFalse(rep["passed"])
        md = vd.render_markdown_report(rep, "empty.json")
        self.assertIn("FAIL (empty dataset)", md)

    def test_validator_rejects_bool_as_int(self) -> None:
        self.assertFalse(R.is_int(True))
        self.assertTrue(R.is_int(5))


if __name__ == "__main__":
    unittest.main()
