import csv
import datetime as dt
import json
import statistics
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import generate_profiles as gp  # noqa: E402
import validate_dataset as vd  # noqa: E402


class TestDatingProfileGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = gp.DatingProfileGenerator(preset="urban_dating", seed=2020)
        cls.dicts = cls.gen.dicts

    def test_reproducibility_with_seed(self) -> None:
        g1 = gp.DatingProfileGenerator(preset="urban_dating", seed=12345)
        g2 = gp.DatingProfileGenerator(preset="urban_dating", seed=12345)
        self.assertEqual(g1.generate_many(30), g2.generate_many(30))

    def test_schema_ranges_and_all_logical_redlines(self) -> None:
        for preset in gp.VALID_PRESETS:
            gen = gp.DatingProfileGenerator(preset=preset, seed=42)
            profiles = gen.generate_many(600)
            self.assertEqual(len(profiles), 600)

            report = vd.audit_records(profiles, self.dicts)
            self.assertTrue(
                report["passed"],
                f"Preset {preset} failed audit with violations: {report['violations']}",
            )
            self.assertEqual(report["total_violations"], 0)

            # Spot-check pets list contract and country-location consistency directly
            for p in profiles:
                self.assertIsInstance(p["pets"], list)
                self.assertGreaterEqual(len(p["pets"]), 1)
                self.assertTrue(set(p["pets"]).issubset(set(self.dicts["pets"])))
                self.assertEqual(p["current_location"]["country_code"], p["country"])
                if p["country"] != "CN":
                    self.assertEqual(p["current_location"]["tier_2020"], "海外")
                # Exact birthday-age match
                bday = dt.date.fromisoformat(p["birthday"])
                self.assertEqual(2020 - bday.year, p["age"])

    def test_2020_statistical_distributions_and_calibration(self) -> None:
        urban = gp.DatingProfileGenerator(preset="urban_dating", seed=2020).generate_many(2000)
        elite = gp.DatingProfileGenerator(preset="tier1_elite", seed=2020).generate_many(1000)
        general = gp.DatingProfileGenerator(preset="general_population", seed=2020).generate_many(2000)

        # Height anchors
        male_h = [p["height_cm"] for p in urban if p["gender"] == "男"]
        female_h = [p["height_cm"] for p in urban if p["gender"] == "女"]
        self.assertTrue(167.5 <= statistics.mean(male_h) <= 172.0)
        self.assertTrue(156.0 <= statistics.mean(female_h) <= 160.0)

        # Smoking gender disparity
        male_smoke = sum(1 for p in general if p["gender"] == "男" and p["smokes"] != "从不吸烟") / sum(
            1 for p in general if p["gender"] == "男"
        )
        female_smoke = sum(1 for p in general if p["gender"] == "女" and p["smokes"] != "从不吸烟") / sum(
            1 for p in general if p["gender"] == "女"
        )
        self.assertGreater(male_smoke, 0.35)
        self.assertLess(female_smoke, 0.10)

        # Income tier stratification
        elite_med_inc = statistics.median(p["annual_income"] for p in elite)
        gen_med_inc = statistics.median(p["annual_income"] for p in general)
        self.assertGreater(elite_med_inc, gen_med_inc * 1.8)

        # 2020 Census general_population calibration: Han ~91.1%, IT industry low (~1-4%)
        gen_report = vd.audit_records(general, self.dicts)
        self.assertTrue(88.5 <= gen_report["demographics"]["han_pct"] <= 93.5)
        it_pct = sum(1 for p in general if p["industry"] == "互联网/IT") / len(general)
        self.assertLess(it_pct, 0.05)

        # Health x Exercise protective effect
        eh = gen_report["economic_and_health"]
        self.assertGreater(eh["healthy_pct_regular_exercise"], eh["healthy_pct_no_exercise"] + 10.0)

        # Diversity targets at N=2000
        urban_report = vd.audit_records(urban, self.dicts)
        self.assertGreaterEqual(urban_report["diversity"]["unique_name_pct"], 96.5)
        self.assertGreaterEqual(urban_report["diversity"]["unique_hobbies_pct"], 98.0)

    def test_cn_only_flag(self) -> None:
        gen = gp.DatingProfileGenerator(preset="urban_dating", seed=77, cn_only=True)
        profiles = gen.generate_many(300)
        self.assertTrue(all(p["country"] == "CN" for p in profiles))
        self.assertTrue(all(p["current_location"]["tier_2020"] != "海外" for p in profiles))

    def test_grouped_missing_rate_preserves_required_and_pairs(self) -> None:
        gen = gp.DatingProfileGenerator(preset="urban_dating", seed=7, missing_rate=0.25)
        profiles = gen.generate_many(400)
        report = vd.audit_records(profiles, self.dicts)
        self.assertTrue(report["passed"], f"Grouped missingness failed audit: {report['violations']}")
        # Verify some optional nulls actually occurred
        self.assertGreater(report["missingness_pct"].get("mbti", 0.0), 10.0)
        self.assertGreater(report["missingness_pct"].get("credit_score", 0.0), 10.0)
        self.assertEqual(
            report["missingness_pct"].get("credit_score"),
            report["missingness_pct"].get("credit_rating"),
        )
        self.assertEqual(
            report["missingness_pct"].get("height_cm"),
            report["missingness_pct"].get("weight_kg"),
        )

    def test_streaming_sharding_split_and_validator_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            # 1. All formats in single streaming pass
            rc = gp.main(["-n", "30", "--preset", "urban_dating", "--format", "all", "--seed", "99", "-o", str(tmp)])
            self.assertEqual(rc, 0)
            for ext in ("json", "jsonl", "csv"):
                fp = tmp / f"profiles_2020_urban_dating.{ext}"
                self.assertTrue(fp.exists())
                # Validate each exported format with validate_dataset.py
                vrc = vd.main([str(fp)])
                self.assertEqual(vrc, 0)

            # 2. Sharded + train/val/test split export
            split_dir = tmp / "sharded_split"
            rc2 = gp.main([
                "-n", "100",
                "--preset", "general_population",
                "--format", "jsonl",
                "--seed", "2020",
                "--cn-only",
                "--split", "0.8,0.1,0.1",
                "--shard-size", "35",
                "-o", str(split_dir),
            ])
            self.assertEqual(rc2, 0)
            train_shards = sorted(split_dir.glob("*_train_part*.jsonl"))
            val_shards = sorted(split_dir.glob("*_val_part*.jsonl"))
            test_shards = sorted(split_dir.glob("*_test_part*.jsonl"))
            self.assertEqual(len(train_shards), 3)  # 80 = 35 + 35 + 10
            self.assertEqual(len(val_shards), 1)    # 10
            self.assertEqual(len(test_shards), 1)   # 10

            # Validate entire directory of shards and emit Data Card reports
            md_path = tmp / "audit.md"
            js_path = tmp / "audit.json"
            vrc2 = vd.main([str(split_dir), "--report-md", str(md_path), "--report-json", str(js_path)])
            self.assertEqual(vrc2, 0)
            self.assertTrue(md_path.exists() and js_path.exists())
            audit_json = json.loads(js_path.read_text(encoding="utf-8"))
            self.assertEqual(audit_json["total_records"], 100)
            self.assertEqual(audit_json["total_violations"], 0)

    def test_json_schema_file_valid(self) -> None:
        schema_path = ROOT_DIR / "schema" / "profile.schema.json"
        self.assertTrue(schema_path.exists())
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        sample = self.gen.generate_one(1)
        self.assertEqual(set(sample.keys()), set(schema["properties"].keys()))


if __name__ == "__main__":
    unittest.main()
