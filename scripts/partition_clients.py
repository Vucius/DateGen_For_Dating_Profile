#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
Federated-learning client partitioner for DateGen datasets (pure Python 3 standard library).

Splits one generated dataset into K per-client JSONL files plus an optional global hold-out test
set, using standard FL heterogeneity schemes, and writes a manifest that quantifies how
non-IID the result is (per-client size, label histogram, Jensen-Shannon distance to the global
distribution). Fully deterministic for a given (data, scheme, seed).

Schemes
-------
iid         uniform random assignment (optionally with quantity skew, `--size-skew`)
group       natural, feature-skewed clients: one client per value of `--key`
            (e.g. hukou_location.province, current_location.tier_2020, age_band). With
            `--clients K` smaller than the number of groups, groups are bin-packed (largest first)
            onto the least-loaded client, so each client is a union of whole groups.
dirichlet   label-skewed clients (Hsu et al. 2019): for every class of `--label`, class
            proportions over clients are drawn from Dir(alpha); smaller alpha = more skew.

Usage
-----
    python3 scripts/partition_clients.py datasets/gp.jsonl -o datasets/fl --scheme group \
        --key hukou_location.province --clients 10 --label education --holdout 0.1 --seed 7
    python3 scripts/partition_clients.py datasets/gp.jsonl -o datasets/fl --scheme dirichlet \
        --label education --clients 20 --alpha 0.3 --size-skew 0.5
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fidelity_report as FR  # noqa: E402
import validate_dataset as VD  # noqa: E402

MAX_CLIENTS = 200  # stays below the default macOS/Linux open-file limit
MISSING = "__missing__"
SCHEMES = ("iid", "group", "dirichlet")
# Fields whose per-client skew is reported in the manifest (feature skew)
SKEW_REPORT_FIELDS = ("age_band", "gender", "education", "income_band", "marital_status", "city_tier", "health_status")


def get_value(record: Dict[str, Any], path: str) -> Any:
    """Dotted-path lookup ('current_location.province'), or a derived feature name
    (age_band, income_band, bmi_band, city_tier, has_child, ...). Returns MISSING if absent."""
    if path in FR.FEATURES:
        try:
            v = FR.FEATURES[path](record)
        except (KeyError, TypeError):
            v = None
    else:
        v = record
        for part in path.split("."):
            v = v.get(part) if isinstance(v, dict) else None
            if v is None:
                break
    if isinstance(v, (list, dict)):
        v = json.dumps(v, ensure_ascii=False, sort_keys=True)
    return MISSING if v is None else v


def jsd(counts_a: Dict[Any, float], counts_b: Dict[Any, float]) -> float:
    return FR.jsd_bits(counts_a, counts_b)


def pack_groups(group_sizes: Dict[Any, int], clients: int) -> Dict[Any, int]:
    """Largest-first greedy bin packing of groups onto `clients` clients."""
    load = [0] * clients
    mapping: Dict[Any, int] = {}
    for g, size in sorted(group_sizes.items(), key=lambda kv: (-kv[1], str(kv[0]))):
        k = min(range(clients), key=lambda i: (load[i], i))
        mapping[g] = k
        load[k] += size
    return mapping


class Assigner:
    """Assigns records to clients; deterministic for a fixed seed and record order."""

    def __init__(self, scheme: str, clients: int, seed: int, key: Optional[str], label: Optional[str],
                 alpha: float, size_skew: float, group_map: Optional[Dict[Any, int]] = None) -> None:
        self.scheme, self.K, self.key, self.label, self.alpha = scheme, clients, key, label, alpha
        self.rng = random.Random(seed * 7919 + 1)
        self.group_map = group_map or {}
        if size_skew > 0:
            w = [self.rng.lognormvariate(0.0, size_skew) for _ in range(clients)]
        else:
            w = [1.0] * clients
        total = sum(w)
        self.client_prior = [x / total for x in w]
        self.class_props: Dict[Any, List[float]] = {}

    def _dirichlet(self) -> List[float]:
        draws = [self.rng.gammavariate(max(self.alpha * self.K * p, 1e-3), 1.0) for p in self.client_prior]
        s = sum(draws)
        if s <= 0.0 or not math.isfinite(s):
            one_hot = [0.0] * self.K
            one_hot[self.rng.randrange(self.K)] = 1.0
            return one_hot
        return [d / s for d in draws]

    def assign(self, record: Dict[str, Any]) -> int:
        if self.scheme == "iid":
            return self.rng.choices(range(self.K), weights=self.client_prior, k=1)[0]
        if self.scheme == "group":
            return self.group_map[get_value(record, self.key)]
        cls = get_value(record, self.label)
        if cls not in self.class_props:
            self.class_props[cls] = self._dirichlet()
        return self.rng.choices(range(self.K), weights=self.class_props[cls], k=1)[0]


def read_records(files: Sequence[Path]) -> Iterator[Dict[str, Any]]:
    for fp in files:
        yield from VD.iter_records_from_file(fp)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gini(sizes: Sequence[int]) -> float:
    xs = sorted(sizes)
    n, total = len(xs), sum(xs)
    if n == 0 or total == 0:
        return 0.0
    cum = sum((i + 1) * x for i, x in enumerate(xs))
    return (2 * cum) / (n * total) - (n + 1) / n


def partition(
    input_path: Path,
    out_dir: Path,
    scheme: str,
    clients: Optional[int] = None,
    seed: int = 0,
    key: Optional[str] = None,
    label: Optional[str] = None,
    alpha: float = 0.5,
    size_skew: float = 0.0,
    holdout: float = 0.0,
) -> Dict[str, Any]:
    if scheme not in SCHEMES:
        raise ValueError(f"unknown scheme {scheme!r}")
    if not 0.0 <= holdout < 1.0:
        raise ValueError("--holdout must be in [0, 1)")
    if scheme == "group" and not key:
        raise ValueError("--scheme group requires --key")
    if scheme == "dirichlet" and not label:
        raise ValueError("--scheme dirichlet requires --label")
    if alpha <= 0:
        raise ValueError("--alpha must be > 0")
    files = VD.collect_input_files(input_path)

    # Pass 1: split off the hold-out set deterministically and (for `group`) count groups.
    hold_rng = random.Random(seed * 104729 + 3)
    group_sizes: Counter = Counter()
    total = 0
    for rec in read_records(files):
        total += 1
        if holdout and hold_rng.random() < holdout:
            continue
        if scheme == "group":
            group_sizes[get_value(rec, key)] += 1
    if total == 0:
        raise ValueError("input contains no records")

    group_map: Optional[Dict[Any, int]] = None
    if scheme == "group":
        n_groups = len(group_sizes)
        k = clients or n_groups
        if k > n_groups:
            raise ValueError(f"--clients {k} exceeds the {n_groups} distinct values of {key!r}")
        group_map = pack_groups(dict(group_sizes), k)
        clients = k
    elif not clients or clients < 2:
        raise ValueError("--clients (>= 2) is required for this scheme")
    if clients > MAX_CLIENTS:
        raise ValueError(f"--clients must be <= {MAX_CLIENTS}")

    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in list(out_dir.glob("client_*.jsonl")) + list(out_dir.glob("global_test.jsonl")):
        stale.unlink()
    handles = [open(out_dir / f"client_{i:03d}.jsonl", "w", encoding="utf-8") for i in range(clients)]
    test_fh = open(out_dir / "global_test.jsonl", "w", encoding="utf-8") if holdout else None
    assigner = Assigner(scheme, clients, seed, key, label, alpha, size_skew, group_map)

    label_name = label or key or "education"
    sizes = [0] * clients
    label_hist: List[Counter] = [Counter() for _ in range(clients)]
    skew_hist: Dict[str, List[Counter]] = {f: [Counter() for _ in range(clients)] for f in SKEW_REPORT_FIELDS}
    global_label, global_skew = Counter(), {f: Counter() for f in SKEW_REPORT_FIELDS}
    hold_rng = random.Random(seed * 104729 + 3)  # identical stream to pass 1
    n_test = 0
    try:
        for rec in read_records(files):
            line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
            if holdout and hold_rng.random() < holdout:
                test_fh.write(line)  # type: ignore[union-attr]
                n_test += 1
                continue
            c = assigner.assign(rec)
            handles[c].write(line)
            sizes[c] += 1
            lv = get_value(rec, label_name)
            label_hist[c][lv] += 1
            global_label[lv] += 1
            for f in SKEW_REPORT_FIELDS:
                v = get_value(rec, f)
                skew_hist[f][c][v] += 1
                global_skew[f][v] += 1
    finally:
        for fh in handles:
            fh.close()
        if test_fh:
            test_fh.close()

    n_train = sum(sizes)
    label_jsd = [jsd(label_hist[i], global_label) if sizes[i] else None for i in range(clients)]
    valid = [(sizes[i], d) for i, d in enumerate(label_jsd) if d is not None]
    weighted_label_jsd = sum(s * d for s, d in valid) / sum(s for s, _ in valid) if valid else None
    feature_skew = {}
    for f in SKEW_REPORT_FIELDS:
        ds = [(sizes[i], jsd(skew_hist[f][i], global_skew[f])) for i in range(clients) if sizes[i]]
        feature_skew[f] = round(sum(s * d for s, d in ds) / sum(s for s, _ in ds), 5) if ds else None

    manifest = {
        "source": str(input_path.name),
        "source_files_sha256": {fp.name: _sha256(fp) for fp in files},
        "scheme": scheme,
        "seed": seed,
        "params": {"clients": clients, "key": key, "label": label_name, "alpha": alpha if scheme == "dirichlet" else None,
                   "size_skew": size_skew, "holdout": holdout},
        "records": {"total": total, "train_total": n_train, "global_test": n_test},
        "heterogeneity": {
            "label_field": label_name,
            "weighted_mean_label_jsd_bits": None if weighted_label_jsd is None else round(weighted_label_jsd, 5),
            "max_label_jsd_bits": None if not valid else round(max(d for _, d in valid), 5),
            "size_gini": round(gini(sizes), 4),
            "size_min": min(sizes), "size_max": max(sizes),
            "empty_clients": sum(1 for s in sizes if s == 0),
            "feature_skew_weighted_jsd_bits": feature_skew,
        },
        "clients": [
            {"id": i, "file": f"client_{i:03d}.jsonl", "records": sizes[i],
             "label_jsd_bits": None if label_jsd[i] is None else round(label_jsd[i], 5),
             "label_hist": dict(label_hist[i].most_common()),
             "groups": sorted(str(g) for g, c in (group_map or {}).items() if c == i) if group_map else None}
            for i in range(clients)
        ],
    }
    for ent in manifest["clients"]:
        ent["sha256"] = _sha256(out_dir / ent["file"])
    if holdout:
        manifest["global_test_sha256"] = _sha256(out_dir / "global_test.jsonl")
    (out_dir / "partition_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return manifest


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Partition a DateGen dataset into federated-learning clients.")
    ap.add_argument("input", help=".json/.jsonl/.csv file or directory of shards")
    ap.add_argument("-o", "--output", required=True, help="Output directory (client_*.jsonl + partition_manifest.json)")
    ap.add_argument("--scheme", choices=SCHEMES, default="group")
    ap.add_argument("--clients", type=int, default=None, help="Number of clients (group: default = one per group)")
    ap.add_argument("--key", default=None, help="group scheme: field path, e.g. hukou_location.province, city_tier, age_band")
    ap.add_argument("--label", default=None, help="Label field for dirichlet skew and label statistics (default: education)")
    ap.add_argument("--alpha", type=float, default=0.5, help="Dirichlet concentration (smaller = more skew)")
    ap.add_argument("--size-skew", type=float, default=0.0, help="Log-normal sigma of client sizes (0 = balanced)")
    ap.add_argument("--holdout", type=float, default=0.0, help="Fraction held out as an IID global test set")
    ap.add_argument("--seed", type=int, default=0)
    return ap.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        m = partition(Path(args.input), Path(args.output), args.scheme, args.clients, args.seed,
                      key=args.key, label=args.label, alpha=args.alpha, size_skew=args.size_skew, holdout=args.holdout)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    h = m["heterogeneity"]
    print(f"{m['scheme']}: {len(m['clients'])} clients, {m['records']['train_total']:,} train / "
          f"{m['records']['global_test']:,} global-test records -> {args.output}")
    print(f"label `{h['label_field']}`: weighted mean JSD {h['weighted_mean_label_jsd_bits']} bits "
          f"(max {h['max_label_jsd_bits']}); size gini {h['size_gini']}; "
          f"sizes {h['size_min']}..{h['size_max']}; empty clients {h['empty_clients']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
