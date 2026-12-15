#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
Build a reproducible, hash-pinned DateGen release (pure standard library).

One command generates the national-sample dataset (`general_population`), validates it, runs the
fidelity report, and writes `SHA256SUMS` plus a `RELEASE.json` describing exactly how it was made.
The build **fails** if validation reports violations or any fail-severity fidelity check fails, and it
**refuses to run on a dirty git tree** (the recorded commit would not describe the code that produced
the data) unless `--allow-dirty` is given, in which case the release is marked `"draft": true`.

    python3 scripts/build_release.py --version 1.0.0            # official: clean tree required
    python3 scripts/build_release.py --version 1.0.0-rc1 --count 20000 --allow-dirty -o /tmp/rc

Output layout (default `releases/<version>/`; data files are git-ignored, everything else may be committed):
    data/profiles_2020_general_population_partNNNN.jsonl   sharded data
    data/profiles_2020_general_population_manifest.json    generator manifest (config, per-file sha256)
    reports/audit.md, reports/fidelity.md, reports/fidelity.json
    LICENSE (CC BY-NC-SA 4.0 data licence), SHA256SUMS, RELEASE.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fidelity_report as FR  # noqa: E402
import generate_profiles as GP  # noqa: E402
import validate_dataset as VD  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
PRESET = "general_population"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_state(base: Path) -> Dict[str, Any]:
    def run(*args: str) -> str:
        return subprocess.run(["git", "-C", str(base), *args], capture_output=True, text=True,
                              timeout=20, check=True).stdout.strip()
    try:
        return {"commit": run("rev-parse", "HEAD"), "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
                "dirty": bool(run("status", "--porcelain"))}
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "branch": None, "dirty": None}


def build(version: str, count: int, seed: int, shard_size: int, out_dir: Path, allow_dirty: bool) -> Dict[str, Any]:
    git = git_state(BASE_DIR)
    if git["dirty"] is None:
        raise RuntimeError("not inside a git repository: cannot record provenance")
    if git["dirty"] and not allow_dirty:
        raise RuntimeError("git working tree is dirty: commit your changes first (or pass --allow-dirty for a draft)")
    if out_dir.exists() and any(out_dir.iterdir()):
        raise RuntimeError(f"{out_dir} already exists and is not empty; refusing to overwrite a release")
    data_dir, rep_dir = out_dir / "data", out_dir / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)

    rc = GP.main(["-n", str(count), "--preset", PRESET, "--format", "jsonl", "--seed", str(seed),
                  "--shard-size", str(shard_size), "-o", str(data_dir)])
    if rc != 0:
        raise RuntimeError("generator failed")

    files = VD.collect_input_files(data_dir)
    dicts = VD.load_dicts(BASE_DIR / "dicts")
    schema = VD.load_schema()

    def records():
        for fp in files:
            yield from VD.iter_records_from_file(fp)

    audit = VD.audit_records(records(), dicts, schema)
    (rep_dir / "audit.md").write_text(VD.render_markdown_report(audit, source_label=f"release {version}"), encoding="utf-8")

    acc = FR.Accumulator()
    for rec in records():
        acc.add(rec)
    targets = json.loads(FR.DEFAULT_TARGETS.read_text(encoding="utf-8"))
    calibration = FR.evaluate_checks(acc, targets, PRESET)
    structure = FR.evaluate_structure(acc, targets, PRESET)
    fid = {"source": f"release {version}", "n": acc.n, "preset": PRESET, "calibration": calibration,
           "structure": structure, "association_matrix": FR.association_matrix(acc),
           "passed": all(c["status"] != "FAIL" for c in calibration) and all(s["status"] != "FAIL" for s in structure)}
    (rep_dir / "fidelity.md").write_text(FR.render_markdown(fid), encoding="utf-8")
    (rep_dir / "fidelity.json").write_text(json.dumps(fid, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not audit["passed"]:
        raise RuntimeError(f"validation failed: {audit['total_violations']} violation(s); see {rep_dir / 'audit.md'}")
    if not fid["passed"]:
        bad = [c["id"] for c in calibration if c["status"] == "FAIL"] + [s["id"] for s in structure if s["status"] == "FAIL"]
        raise RuntimeError(f"fidelity checks failed: {bad}")

    # The data licence travels with the data: ship it inside the release directory.
    (out_dir / "LICENSE").write_text((BASE_DIR / "LICENSE-DATA").read_text(encoding="utf-8"), encoding="utf-8")
    artefacts: List[Path] = sorted(p for p in out_dir.rglob("*") if p.is_file())
    sums = {str(p.relative_to(out_dir)): _sha256(p) for p in artefacts}
    (out_dir / "SHA256SUMS").write_text("".join(f"{h}  {name}\n" for name, h in sums.items()), encoding="utf-8")
    gen_manifest = json.loads(next(data_dir.glob("*_manifest.json")).read_text(encoding="utf-8"))
    release = {
        "dataset": "DateGen_For_Dating_Profile", "release_version": version, "draft": bool(git["dirty"]),
        "built_at_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "git": git, "generator_version": gen_manifest.get("generator_version"), "baseline_year": GP.BASELINE_YEAR,
        "license": {"data": "CC-BY-NC-SA-4.0", "code": "MIT"},
        "preset": PRESET, "records": acc.n, "seed": seed, "shard_size": shard_size,
        "python_version": platform.python_version(),
        "audit": {"passed": audit["passed"], "violations": audit["total_violations"], "warnings": audit["total_warnings"]},
        "fidelity": {"passed": fid["passed"],
                     "warn_checks": [c["id"] for c in calibration if c["status"] == "WARN"],
                     "n_calibration_checks": len(calibration), "n_structure_checks": len(structure)},
        "sha256": sums,
        "scope_notice": "Synthetic data. Marginals of general_population are calibrated to 2020 mainland-China statistics; "
                        "joint distributions are NOT validated against real microdata. See docs/DATASET_CARD.md.",
    }
    (out_dir / "RELEASE.json").write_text(json.dumps(release, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return release


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build a hash-pinned DateGen release.")
    ap.add_argument("--version", required=True, help="Release version label, e.g. 1.0.0")
    ap.add_argument("--count", type=int, default=100_000)
    ap.add_argument("--seed", type=int, default=20201101)
    ap.add_argument("--shard-size", type=int, default=25_000)
    ap.add_argument("-o", "--output", default=None, help="Output directory (default: releases/<version>)")
    ap.add_argument("--allow-dirty", action="store_true", help="Build a DRAFT from an uncommitted tree")
    args = ap.parse_args(argv)
    out = Path(args.output) if args.output else BASE_DIR / "releases" / args.version
    try:
        rel = build(args.version, args.count, args.seed, args.shard_size, out, args.allow_dirty)
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"release build failed: {exc}", file=sys.stderr)
        return 1
    print(f"release {rel['release_version']} ({'DRAFT' if rel['draft'] else 'official'}): {rel['records']:,} records, "
          f"audit violations {rel['audit']['violations']}, fidelity {'PASS' if rel['fidelity']['passed'] else 'FAIL'} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
