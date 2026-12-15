# SPDX-License-Identifier: MIT
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import build_release as br  # noqa: E402


class TestBuildRelease(unittest.TestCase):
    def test_draft_build_is_complete_and_hash_pinned(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "rel"
            self.assertEqual(br.main(["--version", "t", "--count", "1500", "--shard-size", "1000",
                                      "-o", str(out), "--allow-dirty"]), 0)
            rel = json.loads((out / "RELEASE.json").read_text(encoding="utf-8"))
            self.assertEqual(rel["records"], 1500)
            self.assertEqual(rel["audit"]["violations"], 0)
            self.assertTrue(rel["fidelity"]["passed"])
            sums = dict(line.split("  ", 1)[::-1] for line in (out / "SHA256SUMS").read_text().splitlines())
            for name, digest in sums.items():
                self.assertEqual(br._sha256(out / name), digest)
            self.assertIn("data/profiles_2020_general_population_part0002.jsonl", sums)
            self.assertIn("LICENSE", sums)
            self.assertIn("Attribution-NonCommercial-ShareAlike", (out / "LICENSE").read_text(encoding="utf-8"))
            self.assertEqual(rel["license"], {"data": "CC-BY-NC-SA-4.0", "code": "MIT"})
            # an existing, non-empty release directory must never be overwritten
            self.assertEqual(br.main(["--version", "t", "--count", "1500", "-o", str(out), "--allow-dirty"]), 1)

    def test_dirty_tree_is_rejected_for_official_builds(self) -> None:
        original = br.git_state
        br.git_state = lambda base: {"commit": "x", "branch": "main", "dirty": True}  # type: ignore[assignment]
        try:
            with tempfile.TemporaryDirectory() as td:
                self.assertEqual(br.main(["--version", "t", "--count", "100", "-o", str(Path(td) / "r")]), 1)
        finally:
            br.git_state = original  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main()
