# SPDX-License-Identifier: MIT
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import generate_profiles as gp  # noqa: E402
import partition_clients as pc  # noqa: E402


def _read(dir_: Path, name: str):
    return [json.loads(l) for l in (dir_ / name).read_text(encoding="utf-8").splitlines() if l]


class TestPartitionClients(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        profiles = gp.DatingProfileGenerator(preset="general_population", seed=9).generate_many(4000)
        cls.src = cls.root / "src.jsonl"
        cls.src.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in profiles), encoding="utf-8")
        cls.ids = {p["user_id"] for p in profiles}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def _run(self, name: str, **kw):
        out = self.root / name
        m = pc.partition(self.src, out, seed=kw.pop("seed", 1), **kw)
        return out, m

    def _assert_disjoint_cover(self, out: Path, m, with_test: bool = False) -> None:
        seen = []
        for c in m["clients"]:
            seen += [r["user_id"] for r in _read(out, c["file"])]
        if with_test:
            seen += [r["user_id"] for r in _read(out, "global_test.jsonl")]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), self.ids)

    def test_iid_disjoint_cover_and_balanced(self) -> None:
        out, m = self._run("iid", scheme="iid", clients=8)
        self._assert_disjoint_cover(out, m)
        self.assertLess(m["heterogeneity"]["weighted_mean_label_jsd_bits"], 0.01)
        self.assertLess(m["heterogeneity"]["size_gini"], 0.1)

    def test_group_clients_are_pure_unions_of_groups(self) -> None:
        out, m = self._run("group", scheme="group", key="hukou_location.province", clients=6, label="education")
        self._assert_disjoint_cover(out, m)
        owner = {}
        for c in m["clients"]:
            for r in _read(out, c["file"]):
                prov = r["hukou_location"]["province"]
                self.assertEqual(owner.setdefault(prov, c["id"]), c["id"], f"{prov} split across clients")
        self.assertEqual(len({c["id"] for c in m["clients"] if c["records"]}), 6)

    def test_group_by_city_tier_is_strongly_feature_skewed(self) -> None:
        _, m = self._run("tier", scheme="group", key="city_tier")
        self.assertGreater(m["heterogeneity"]["feature_skew_weighted_jsd_bits"]["city_tier"], 0.5)

    def test_group_rejects_more_clients_than_groups(self) -> None:
        with self.assertRaises(ValueError):
            self._run("bad", scheme="group", key="city_tier", clients=50)

    def test_dirichlet_alpha_controls_skew_monotonically(self) -> None:
        jsds = []
        for alpha in (0.1, 1.0, 100.0):
            out, m = self._run(f"dir{alpha}", scheme="dirichlet", label="education", clients=10, alpha=alpha)
            self._assert_disjoint_cover(out, m)
            jsds.append(m["heterogeneity"]["weighted_mean_label_jsd_bits"])
        self.assertGreater(jsds[0], jsds[1])
        self.assertGreater(jsds[1], jsds[2])

    def test_holdout_size_skew_and_determinism(self) -> None:
        out1, m1 = self._run("h1", scheme="dirichlet", label="marital_status", clients=5, alpha=0.5,
                             size_skew=0.8, holdout=0.1, seed=3)
        out2, m2 = self._run("h2", scheme="dirichlet", label="marital_status", clients=5, alpha=0.5,
                             size_skew=0.8, holdout=0.1, seed=3)
        self._assert_disjoint_cover(out1, m1, with_test=True)
        self.assertEqual(m1["records"]["global_test"], len(_read(out1, "global_test.jsonl")))
        self.assertAlmostEqual(m1["records"]["global_test"] / m1["records"]["total"], 0.1, delta=0.03)
        for a, b in zip(m1["clients"], m2["clients"]):
            self.assertEqual(a["sha256"], b["sha256"])
        self.assertEqual(m1["global_test_sha256"], m2["global_test_sha256"])
        _, m3 = self._run("h3", scheme="dirichlet", label="marital_status", clients=5, alpha=0.5,
                          size_skew=0.8, holdout=0.1, seed=4)
        self.assertNotEqual([c["sha256"] for c in m1["clients"]], [c["sha256"] for c in m3["clients"]])
        self.assertGreater(m1["heterogeneity"]["size_gini"], 0.1)

    def test_cli_errors(self) -> None:
        out = str(self.root / "cli")
        self.assertEqual(pc.main([str(self.src), "-o", out, "--scheme", "group"]), 2)  # missing --key
        self.assertEqual(pc.main([str(self.src), "-o", out, "--scheme", "iid"]), 2)  # missing --clients
        self.assertEqual(pc.main([str(self.src), "-o", out, "--scheme", "iid", "--clients", "4"]), 0)
        self.assertEqual(Counter(len(_read(Path(out), f"client_{i:03d}.jsonl")) > 0 for i in range(4)), Counter({True: 4}))


class TestRegionalEducationGradient(unittest.TestCase):
    def test_beijing_more_educated_than_national_and_national_mean_preserved(self) -> None:
        gen = gp.DatingProfileGenerator(preset="general_population", seed=21)
        profiles = gen.generate_many(15000)
        college = lambda r: r["education"] != "高中及以下"  # noqa: E731
        national = sum(map(college, profiles)) / len(profiles)
        bj = [p for p in profiles if p["current_location"]["province"] == "北京市"]
        henan = [p for p in profiles if p["current_location"]["province"] == "河南省"]
        self.assertGreater(sum(map(college, bj)) / len(bj), 1.8 * national)
        self.assertLess(sum(map(college, henan)) / len(henan), national)
        self.assertAlmostEqual(national, 0.195, delta=0.03)


if __name__ == "__main__":
    unittest.main()
