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


class TestDatingProfileGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = gp.DatingProfileGenerator(preset="urban_dating", seed=2020)
        cls.dicts = cls.gen.dicts

    def test_reproducibility_with_seed(self) -> None:
        g1 = gp.DatingProfileGenerator(preset="urban_dating", seed=12345)
        g2 = gp.DatingProfileGenerator(preset="urban_dating", seed=12345)
        self.assertEqual(g1.generate_many(20), g2.generate_many(20))

    def test_schema_ranges_and_cross_field_consistency(self) -> None:
        for preset in gp.VALID_PRESETS:
            gen = gp.DatingProfileGenerator(preset=preset, seed=42)
            profiles = gen.generate_many(200)
            self.assertEqual(len(profiles), 200)

            for p in profiles:
                # Name & basic required fields
                self.assertGreaterEqual(len(p["name"]), 2)
                self.assertLessEqual(len(p["name"]), 50)
                self.assertIn(p["gender"], self.dicts["gender"])
                self.assertIn(p["sexual_orientation"], self.dicts["sexual_orientation"])
                self.assertGreaterEqual(p["age"], 18)
                self.assertLessEqual(p["age"], 100)

                bday = dt.date.fromisoformat(p["birthday"])
                self.assertGreaterEqual(bday, dt.date(1920, 1, 1))
                self.assertLessEqual(bday, dt.date(2002, 12, 31))
                self.assertEqual(2020 - bday.year, p["age"])

                valid_countries = {x["code"] for x in self.dicts["countries"]["countries"]}
                self.assertIn(p["country"], valid_countries)
                self.assertIn(p["race_ethnicity"], self.dicts["race_ethnicity"]["chinese_ethnic_groups"])
                self.assertTrue(set(p["languages"]).issubset(set(self.dicts["languages"])))

                # Socioeconomic
                self.assertIn(p["education"], self.dicts["education"])
                self.assertIn(p["industry"], self.dicts["industries"])
                self.assertGreaterEqual(p["annual_income"], 0)
                self.assertIn(p["income_bracket"], self.dicts["income_brackets"])
                self.assertEqual(gp._income_to_bracket(p["annual_income"]), p["income_bracket"])
                self.assertIn(p["marital_status"], self.dicts["marital_status"])
                self.assertIn(p["offspring"], self.dicts["offspring"])
                self.assertGreaterEqual(p["credit_score"], 350)
                self.assertLessEqual(p["credit_score"], 950)
                self.assertIn(p["credit_rating"], self.dicts["credit_rating"])

                fb = p["family_background"]
                self.assertIn(fb["sibling_status"], self.dicts["family_background"]["sibling_status"])
                self.assertIn(fb["parents_social_security"], self.dicts["family_background"]["parents_social_security"])
                self.assertIn(fb["parents_relationship"], self.dicts["family_background"]["parents_relationship"])

                # Physical & health
                self.assertTrue(100 <= p["height_cm"] <= 250)
                self.assertTrue(30 <= p["weight_kg"] <= 200)
                b, w, h = p["measurements_cm"]
                self.assertTrue(60 <= b <= 130 and 45 <= w <= 120 and 70 <= h <= 130)
                self.assertIn(p["health_status"], self.dicts["health_status"])

                # Habits & strict drinking consistency
                self.assertIn(p["smokes"], self.dicts["smokes"])
                self.assertIn(p["drinks"], self.dicts["drinks"])
                self.assertIn(p["alcohol_frequency"], self.dicts["alcohol_frequency"])
                if p["drinks"] == "从不饮酒":
                    self.assertEqual(p["alcohol_frequency"], "从不")
                self.assertIn(p["drugs"], self.dicts["drugs"])
                self.assertTrue(set(p["diet"]).issubset(set(self.dicts["diet"])))
                self.assertIn(p["exercise"], self.dicts["exercise"])
                self.assertIn(p["travel_frequency"], self.dicts["travel_frequency"])
                self.assertIn(p["social_frequency"], self.dicts["social_frequency"])

                # Interests & psychology
                self.assertTrue(set(p["interest_tags"]).issubset(set(self.dicts["interest_tags"])))
                self.assertLessEqual(len(p["hobbies"]), 200)
                self.assertTrue(set(p["music_pref"]).issubset(set(self.dicts["music_pref"])))
                self.assertTrue(set(p["movie_pref"]).issubset(set(self.dicts["movie_pref"])))
                self.assertIn(p["pets"], self.dicts["pets"])
                self.assertIn(p["mbti"], self.dicts["mbti"])
                self.assertIn(p["attachment_style"], self.dicts["attachment_style"])
                self.assertEqual(set(p["values_priority"]), set(self.dicts["values_priority"]))
                self.assertEqual(len(p["values_priority"]), len(self.dicts["values_priority"]))
                self.assertIn(p["consumption_view"], self.dicts["consumption_view"])
                self.assertIn(p["family_view"], self.dicts["family_view"])
                self.assertIn(p["religion"], self.dicts["religion"])
                self.assertIn(p["political_views"], self.dicts["political_views"])

                # Relationship orientation
                self.assertTrue(set(p["emotional_needs"]).issubset(set(self.dicts["emotional_needs"])))
                rh = p["relationship_history"]
                self.assertTrue(0 <= rh["relationship_count"] <= 20)
                self.assertTrue(0 <= rh["longest_single_months"] <= 120)
                if p["marital_status"] != "未婚单身":
                    self.assertGreaterEqual(rh["relationship_count"], 1)
                self.assertTrue(set(p["deal_breakers"]).issubset(set(self.dicts["deal_breakers"])))
                self.assertIn(p["distance_tolerance"], self.dicts["distance_tolerance"])
                self.assertIn(p["willing_to_move"], self.dicts["willing_to_move"])
                self.assertIn("preferred", p["partner_preference"])
                self.assertIn("forbidden", p["partner_preference"])

    def test_2020_statistical_distributions(self) -> None:
        urban = gp.DatingProfileGenerator(preset="urban_dating", seed=2020).generate_many(1500)
        elite = gp.DatingProfileGenerator(preset="tier1_elite", seed=2020).generate_many(800)
        general = gp.DatingProfileGenerator(preset="general_population", seed=2020).generate_many(800)

        male_h = [p["height_cm"] for p in urban if p["gender"] == "男"]
        female_h = [p["height_cm"] for p in urban if p["gender"] == "女"]
        self.assertTrue(167.5 <= statistics.mean(male_h) <= 172.0)
        self.assertTrue(156.0 <= statistics.mean(female_h) <= 160.0)

        male_smoke = sum(1 for p in general if p["gender"] == "男" and p["smokes"] != "从不吸烟") / sum(
            1 for p in general if p["gender"] == "男"
        )
        female_smoke = sum(1 for p in general if p["gender"] == "女" and p["smokes"] != "从不吸烟") / sum(
            1 for p in general if p["gender"] == "女"
        )
        self.assertGreater(male_smoke, 0.35)
        self.assertLess(female_smoke, 0.10)

        elite_med_inc = statistics.median(p["annual_income"] for p in elite)
        gen_med_inc = statistics.median(p["annual_income"] for p in general)
        self.assertGreater(elite_med_inc, gen_med_inc * 1.5)

    def test_missing_rate_preserves_required_fields(self) -> None:
        gen = gp.DatingProfileGenerator(preset="urban_dating", seed=7, missing_rate=0.25)
        profiles = gen.generate_many(100)
        required_keys = [
            "user_id", "name", "gender", "sexual_orientation", "age", "birthday",
            "country", "hukou_location", "current_location", "education",
            "industry", "annual_income", "income_bracket", "marital_status",
        ]
        for p in profiles:
            for rk in required_keys:
                self.assertIsNotNone(p[rk])
        optional_nulls = sum(1 for p in profiles if p["mbti"] is None)
        self.assertGreater(optional_nulls, 5)

    def test_cli_export_all_formats_in_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            rc = gp.main(["-n", "25", "--preset", "urban_dating", "--format", "all", "--seed", "99", "-o", tmpdir])
            self.assertEqual(rc, 0)
            tmp = Path(tmpdir)
            json_path = tmp / "profiles_2020_urban_dating.json"
            jsonl_path = tmp / "profiles_2020_urban_dating.jsonl"
            csv_path = tmp / "profiles_2020_urban_dating.csv"

            self.assertTrue(json_path.exists() and jsonl_path.exists() and csv_path.exists())
            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(len(data), 25)
            lines = jsonl_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 25)
            with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 25)


if __name__ == "__main__":
    unittest.main()
