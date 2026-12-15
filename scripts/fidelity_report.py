#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
DateGen fidelity report: quantitative statistical-fidelity audit of a generated dataset.

What it does (pure Python 3 standard library, single streaming pass, O(1) memory per record):

1. **Calibration checks** -- observed marginals vs. the machine-readable 2020 targets in
   `range_references/calibration_targets.json`. A check passes when
   |observed - target| <= tol + 3 * standard_error (so a pass cannot be a sampling accident, and a
   large-N run cannot fail on noise alone). Only the `general_population` preset is anchored to
   national statistics; the urban presets are selected populations and are reported, not judged.
2. **Distribution distances** -- Jensen-Shannon divergence (bits) of age bracket / province /
   ethnicity / industry against their census reference distributions.
3. **Structure checks** -- signs and minimum effect sizes of known-direction associations
   (education-income, age-BMI, smoking-education, ...). These test *internal* structural
   plausibility; they are not evidence of fidelity to real data.
4. **Association matrix** -- bias-corrected Cramer's V between 15 key features (JSON output).
5. **Reference comparison (optional, `--reference`)** -- when real / semi-real microdata that has
   been mapped to this project's field names is supplied (e.g. CGSS / CFPS after recoding), reports
   per-feature marginal JSD, association-matrix mean-absolute-difference and directional
   agreement. No such microdata ships with this repository (CGSS/CFPS require registration and a
   data-use agreement), so without `--reference` the report is *calibration* evidence only.

Exit code: 0 if every `fail`-severity check passes, 1 otherwise, 2 on usage/IO errors.

Usage:
    python3 scripts/fidelity_report.py datasets/profiles.jsonl --preset general_population \
        --report-md datasets/fidelity.md --report-json datasets/fidelity.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_profiles as GP  # noqa: E402
import validate_dataset as VD  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TARGETS = BASE_DIR / "range_references" / "calibration_targets.json"
MANIFEST_SUFFIX = "_manifest.json"

EDU_ORD = {k: i for i, k in enumerate(GP.EDUCATION_ORDER)}
EXERCISE_ORD = {"从不运动": 0, "偶尔运动(每周1次以下)": 1, "规律运动(每周1-3次)": 2, "运动达人(每周4次以上)": 3}
HEALTH_ORD = {"有重大疾病/残疾": 0, "亚健康/有轻微慢性病": 1, "健康": 2}
SMOKE_ORD = {"从不吸烟": 0, "偶尔吸/社交吸": 1, "经常吸烟": 2}
TIER_ORD = {"海外": 5, "五线": 0, "四线": 1, "三线": 2, "二线": 3, "新一线": 4, "一线": 5}  # higher = bigger city
INCOME_CUTS = (30_000, 60_000, 100_000, 200_000)
AGE_CUTS = (25, 30, 35, 45, 55, 65)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _band(value: float, cuts: Sequence[float]) -> int:
    for i, c in enumerate(cuts):
        if value < c:
            return i
    return len(cuts)


def bmi_of(r: Dict[str, Any]) -> Optional[float]:
    h, w = r.get("height_cm"), r.get("weight_kg")
    if isinstance(h, (int, float)) and isinstance(w, (int, float)) and h > 0:
        return w / (h / 100.0) ** 2
    return None


def jsd_bits(p: Dict[Any, float], q: Dict[Any, float]) -> float:
    """Jensen-Shannon divergence in bits (0..1) between two (unnormalised) count/weight dicts."""
    keys = set(p) | set(q)
    sp, sq = sum(p.values()), sum(q.values())
    if sp <= 0 or sq <= 0:
        return float("nan")
    total = 0.0
    for k in keys:
        a, b = p.get(k, 0.0) / sp, q.get(k, 0.0) / sq
        m = 0.5 * (a + b)
        if a > 0:
            total += 0.5 * a * math.log2(a / m)
        if b > 0:
            total += 0.5 * b * math.log2(b / m)
    return total


def tau_b(table: Dict[Tuple[int, int], int]) -> Optional[float]:
    """Kendall tau-b from an (x, y) -> count contingency table of ordinal codes."""
    n = sum(table.values())
    if n < 2:
        return None
    cells = list(table.items())
    conc = disc = 0
    for (x1, y1), c1 in cells:
        for (x2, y2), c2 in cells:
            if x1 < x2:
                if y1 < y2:
                    conc += c1 * c2
                elif y1 > y2:
                    disc += c1 * c2
    row, col = Counter(), Counter()
    for (x, y), c in cells:
        row[x] += c
        col[y] += c
    n0 = n * (n - 1) / 2.0
    n1 = sum(c * (c - 1) / 2.0 for c in row.values())
    n2 = sum(c * (c - 1) / 2.0 for c in col.values())
    denom = math.sqrt((n0 - n1) * (n0 - n2))
    return (conc - disc) / denom if denom > 0 else None


def cramers_v(table: Dict[Tuple[Any, Any], int]) -> Optional[float]:
    """Bias-corrected Cramer's V (Bergsma 2013)."""
    n = sum(table.values())
    if n < 2:
        return None
    rows, cols = Counter(), Counter()
    for (a, b), c in table.items():
        rows[a] += c
        cols[b] += c
    r, k = len(rows), len(cols)
    if r < 2 or k < 2:
        return None
    chi2 = 0.0
    for a in rows:
        for b in cols:
            expected = rows[a] * cols[b] / n
            if expected > 0:
                chi2 += (table.get((a, b), 0) - expected) ** 2 / expected
    phi2 = chi2 / n
    phi2c = max(0.0, phi2 - (k - 1) * (r - 1) / (n - 1))
    rc = r - (r - 1) ** 2 / (n - 1)
    kc = k - (k - 1) ** 2 / (n - 1)
    denom = min(kc - 1, rc - 1)
    return math.sqrt(phi2c / denom) if denom > 0 else None


class Pearson:
    __slots__ = ("n", "sx", "sy", "sxx", "syy", "sxy")

    def __init__(self) -> None:
        self.n = 0
        self.sx = self.sy = self.sxx = self.syy = self.sxy = 0.0

    def add(self, x: float, y: float) -> None:
        self.n += 1
        self.sx += x
        self.sy += y
        self.sxx += x * x
        self.syy += y * y
        self.sxy += x * y

    def r(self) -> Optional[float]:
        if self.n < 3:
            return None
        cov = self.sxy - self.sx * self.sy / self.n
        vx = self.sxx - self.sx ** 2 / self.n
        vy = self.syy - self.sy ** 2 / self.n
        return cov / math.sqrt(vx * vy) if vx > 0 and vy > 0 else None


# ---------------------------------------------------------------------------
# Metric registry: ratio (percent) and mean metrics
# ---------------------------------------------------------------------------
def _m(r: Dict[str, Any]) -> bool:
    return r.get("gender") == "男"


def _f(r: Dict[str, Any]) -> bool:
    return r.get("gender") == "女"


def _drinker30(r: Dict[str, Any]) -> bool:
    return r.get("alcohol_frequency") not in (None, "从不")


def _bmi_in(lo: float, hi: float, age_lo: int, age_hi: int) -> Tuple[Callable, Callable]:
    def den(r: Dict[str, Any]) -> bool:
        return bmi_of(r) is not None and isinstance(r.get("age"), int) and age_lo <= r["age"] <= age_hi

    def num(r: Dict[str, Any]) -> bool:
        b = bmi_of(r)
        return b is not None and lo <= b < hi

    return num, den


# id -> ("ratio", numerator_pred, denominator_pred) | ("mean", value_fn, filter_fn)
METRICS: Dict[str, Tuple[str, Callable, Callable]] = {
    "gender_male_pct": ("ratio", _m, lambda r: r.get("gender") is not None),
    "age_65plus_pct": ("ratio", lambda r: r["age"] >= 65, lambda r: isinstance(r.get("age"), int)),
    "han_pct": ("ratio", lambda r: r.get("race_ethnicity") == "汉族", lambda r: r.get("race_ethnicity") is not None),
    "college_plus_pct": ("ratio", lambda r: r["education"] != "高中及以下", lambda r: r.get("education") is not None),
    "college_plus_bj_pct": ("ratio", lambda r: r["education"] != "高中及以下",
                            lambda r: r.get("education") is not None and (r.get("current_location") or {}).get("province") == "北京市"),
    "college_plus_sh_pct": ("ratio", lambda r: r["education"] != "高中及以下",
                            lambda r: r.get("education") is not None and (r.get("current_location") or {}).get("province") == "上海市"),
    "college_plus_gd_pct": ("ratio", lambda r: r["education"] != "高中及以下",
                            lambda r: r.get("education") is not None and (r.get("current_location") or {}).get("province") == "广东省"),
    "income_m_25_54": ("mean", lambda r: r["annual_income"], lambda r: _m(r) and isinstance(r.get("age"), int)
                       and 25 <= r["age"] <= 54 and r.get("annual_income") is not None and r.get("industry") != "学生"),
    "income_f_25_54": ("mean", lambda r: r["annual_income"], lambda r: _f(r) and isinstance(r.get("age"), int)
                       and 25 <= r["age"] <= 54 and r.get("annual_income") is not None and r.get("industry") != "学生"),
    "only_child_pre1980_pct": ("ratio", lambda r: r["family_background"]["sibling_status"] == "独生子女",
                               lambda r: (r.get("family_background") or {}).get("sibling_status") is not None
                               and isinstance(r.get("birthday"), str) and int(r["birthday"][:4]) < 1980),
    "married_pct": ("ratio", lambda r: r["marital_status"] == "已婚", lambda r: r.get("marital_status") is not None),
    "widowed_pct": ("ratio", lambda r: r["marital_status"] == "丧偶单身", lambda r: r.get("marital_status") is not None),
    "divorced_pct": ("ratio", lambda r: r["marital_status"] == "离异单身", lambda r: r.get("marital_status") is not None),
    "smoke_male_pct": ("ratio", lambda r: r["smokes"] != "从不吸烟", lambda r: _m(r) and r.get("smokes") is not None),
    "smoke_female_pct": ("ratio", lambda r: r["smokes"] != "从不吸烟", lambda r: _f(r) and r.get("smokes") is not None),
    "smoke_all_pct": ("ratio", lambda r: r["smokes"] != "从不吸烟", lambda r: r.get("smokes") is not None),
    "drink30_male_pct": ("ratio", _drinker30, lambda r: _m(r) and r.get("alcohol_frequency") is not None),
    "drink30_female_pct": ("ratio", _drinker30, lambda r: _f(r) and r.get("alcohol_frequency") is not None),
    "drink_daily_among_drinkers_pct": ("ratio", lambda r: r["alcohol_frequency"] == "每天",
                                       lambda r: _drinker30(r)),
    "height_m_18_44": ("mean", lambda r: r["height_cm"], lambda r: _m(r) and isinstance(r.get("age"), int)
                       and 18 <= r["age"] <= 44 and r.get("height_cm") is not None),
    "height_f_18_44": ("mean", lambda r: r["height_cm"], lambda r: _f(r) and isinstance(r.get("age"), int)
                       and 18 <= r["age"] <= 44 and r.get("height_cm") is not None),
    "height_m_20_24": ("mean", lambda r: r["height_cm"], lambda r: _m(r) and isinstance(r.get("age"), int)
                       and 20 <= r["age"] <= 24 and r.get("height_cm") is not None),
    "height_f_20_24": ("mean", lambda r: r["height_cm"], lambda r: _f(r) and isinstance(r.get("age"), int)
                       and 20 <= r["age"] <= 24 and r.get("height_cm") is not None),
    "weight_m_adult": ("mean", lambda r: r["weight_kg"], lambda r: _m(r) and r.get("weight_kg") is not None),
    "weight_f_adult": ("mean", lambda r: r["weight_kg"], lambda r: _f(r) and r.get("weight_kg") is not None),
    "mandarin_pct": ("ratio", lambda r: "普通话" in (r.get("languages") or []),
                     lambda r: r.get("languages") is not None and r.get("country") == "CN"),
    "religion_none_pct": ("ratio", lambda r: r["religion"] == "无宗教/无神论者", lambda r: r.get("religion") is not None),
    "nonhetero_pct": ("ratio", lambda r: r["sexual_orientation"] != "异性恋", lambda r: r.get("sexual_orientation") is not None),
    "drug_never_pct": ("ratio", lambda r: r["drugs"] == "从不接触", lambda r: r.get("drugs") is not None),
    "cn_pct": ("ratio", lambda r: r["country"] == "CN", lambda r: r.get("country") is not None),
}
_ow_n, _ow_d = _bmi_in(24.0, 28.0, 18, 200)
_ob_n, _ob_d = _bmi_in(28.0, 1e9, 18, 200)
_ow59_n, _ow59_d = _bmi_in(24.0, 28.0, 20, 59)
_ob59_n, _ob59_d = _bmi_in(28.0, 1e9, 20, 59)
METRICS["overweight_pct"] = ("ratio", _ow_n, _ow_d)
METRICS["obese_pct"] = ("ratio", _ob_n, _ob_d)
METRICS["overweight_2059_pct"] = ("ratio", _ow59_n, _ow59_d)
METRICS["obese_2059_pct"] = ("ratio", _ob59_n, _ob59_d)


# ---------------------------------------------------------------------------
# Features for the association matrix and structure checks
# ---------------------------------------------------------------------------
def _income_band(r: Dict[str, Any]) -> Optional[int]:
    v = r.get("annual_income")
    return _band(v, INCOME_CUTS) if isinstance(v, (int, float)) else None


def _bmi_band(r: Dict[str, Any]) -> Optional[int]:
    b = bmi_of(r)
    return None if b is None else _band(b, (18.5, 24.0, 28.0))


FEATURES: Dict[str, Callable[[Dict[str, Any]], Any]] = {
    "age_band": lambda r: _band(r["age"], AGE_CUTS) if isinstance(r.get("age"), int) else None,
    "gender": lambda r: r.get("gender"),
    "education": lambda r: r.get("education"),
    "income_band": _income_band,
    "marital_status": lambda r: r.get("marital_status"),
    "has_child": lambda r: None if r.get("offspring") is None else r["offspring"] != "无子女",
    "smokes": lambda r: r.get("smokes"),
    "drinks": lambda r: r.get("drinks"),
    "exercise": lambda r: r.get("exercise"),
    "health_status": lambda r: r.get("health_status"),
    "bmi_band": _bmi_band,
    "city_tier": lambda r: (r.get("current_location") or {}).get("tier_2020"),
    "industry": lambda r: r.get("industry"),
    "religion": lambda r: r.get("religion"),
    "social_frequency": lambda r: r.get("social_frequency"),
}
CAT_FEATURES = list(FEATURES)

# structure check id -> (kind, x_fn, y_fn, filter_fn); kind in {"tau", "pearson"}
STRUCTURE: Dict[str, Tuple[str, Callable, Callable, Callable]] = {
    "edu_income": ("tau", lambda r: EDU_ORD.get(r.get("education")), _income_band, lambda r: True),
    "age_bmi": ("tau", lambda r: r.get("age"), _bmi_band, lambda r: isinstance(r.get("age"), int) and r["age"] <= 60),
    "age_married": ("tau", lambda r: r.get("age"), lambda r: None if r.get("marital_status") is None
                    else int(r["marital_status"] == "已婚"), lambda r: isinstance(r.get("age"), int)),
    "age_has_child": ("tau", lambda r: r.get("age"), lambda r: None if r.get("offspring") is None
                      else int(r["offspring"] != "无子女"), lambda r: isinstance(r.get("age"), int)),
    "smoke_edu_male": ("tau", lambda r: EDU_ORD.get(r.get("education")), lambda r: SMOKE_ORD.get(r.get("smokes")), _m),
    "exercise_health": ("tau", lambda r: EXERCISE_ORD.get(r.get("exercise")), lambda r: HEALTH_ORD.get(r.get("health_status")),
                        lambda r: True),
    "height_weight_male": ("pearson", lambda r: r.get("height_cm"), lambda r: r.get("weight_kg"), _m),
    "height_weight_female": ("pearson", lambda r: r.get("height_cm"), lambda r: r.get("weight_kg"), _f),
    "age_height_male": ("pearson", lambda r: r.get("age"), lambda r: r.get("height_cm"), _m),
    "tier_income": ("tau", lambda r: TIER_ORD.get((r.get("current_location") or {}).get("tier_2020")),
                    _income_band, lambda r: r.get("country") == "CN"),
}


class Accumulator:
    """Single-pass accumulator for every statistic this report needs."""

    def __init__(self) -> None:
        self.n = 0
        self.ratio: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
        self.mean: Dict[str, List[float]] = defaultdict(lambda: [0, 0.0, 0.0])
        self.feature_counts: Dict[str, Counter] = {k: Counter() for k in CAT_FEATURES}
        self.pair_tables: Dict[Tuple[str, str], Counter] = {p: Counter() for p in combinations(CAT_FEATURES, 2)}
        self.tau_tables: Dict[str, Counter] = {k: Counter() for k, v in STRUCTURE.items() if v[0] == "tau"}
        self.pearson: Dict[str, Pearson] = {k: Pearson() for k, v in STRUCTURE.items() if v[0] == "pearson"}
        self.age_bracket = Counter()
        self.province = Counter()
        self.ethnicity = Counter()
        self.industry = Counter()

    def add(self, r: Dict[str, Any]) -> None:
        self.n += 1
        for mid, (kind, a, b) in METRICS.items():
            try:
                if kind == "ratio":
                    if b(r):
                        cell = self.ratio[mid]
                        cell[1] += 1
                        if a(r):
                            cell[0] += 1
                else:
                    if b(r):
                        v = float(a(r))
                        cell = self.mean[mid]
                        cell[0] += 1
                        cell[1] += v
                        cell[2] += v * v
            except (KeyError, TypeError):
                continue

        vals: Dict[str, Any] = {}
        for name, fn in FEATURES.items():
            try:
                v = fn(r)
            except (KeyError, TypeError):
                v = None
            if v is not None:
                vals[name] = v
                self.feature_counts[name][v] += 1
        for (a, b), table in self.pair_tables.items():
            if a in vals and b in vals:
                table[(vals[a], vals[b])] += 1

        for sid, (kind, xf, yf, ff) in STRUCTURE.items():
            try:
                if not ff(r):
                    continue
                x, y = xf(r), yf(r)
            except (KeyError, TypeError):
                continue
            if x is None or y is None:
                continue
            if kind == "tau":
                self.tau_tables[sid][(x, y)] += 1
            else:
                self.pearson[sid].add(float(x), float(y))

        age = r.get("age")
        if isinstance(age, int):
            self.age_bracket[next((i for i, ((lo, hi), _) in enumerate(GP.GENERAL_POP_AGE_BRACKETS) if lo <= age <= hi), -1)] += 1
        hk = r.get("hukou_location")
        if isinstance(hk, dict) and hk.get("province"):
            self.province[hk["province"]] += 1
        if r.get("race_ethnicity"):
            self.ethnicity[r["race_ethnicity"]] += 1
        if r.get("industry"):
            self.industry[r["industry"]] += 1


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def observed_metric(acc: Accumulator, mid: str) -> Tuple[Optional[float], Optional[float], int]:
    """Returns (value, standard_error, n)."""
    kind = METRICS[mid][0]
    if kind == "ratio":
        num, den = acc.ratio.get(mid, [0, 0])
        if den == 0:
            return None, None, 0
        p = num / den
        return 100.0 * p, 100.0 * math.sqrt(max(p * (1 - p), 1e-12) / den), den
    n, s, ss = acc.mean.get(mid, [0, 0.0, 0.0])
    if n < 2:
        return None, None, int(n)
    mu = s / n
    var = max(0.0, (ss - s * s / n) / (n - 1))
    return mu, math.sqrt(var / n), int(n)


def _reference_distributions() -> Dict[str, Dict[Any, float]]:
    regions = json.loads((BASE_DIR / "dicts" / "china_regions_2020.json").read_text(encoding="utf-8"))
    return {
        "jsd_age_bracket": {i: w for i, (_, w) in enumerate(GP.GENERAL_POP_AGE_BRACKETS)},
        "jsd_province": {p["name"]: float(p["pop_weight_2020"]) for p in regions["provinces"]},
        "jsd_ethnicity": {k: float(v) for k, v in GP.ETHNIC_2020_POP.items()},
        "jsd_industry": dict(GP.GENERAL_POP_INDUSTRY_WEIGHTS),
    }


def evaluate_checks(acc: Accumulator, targets: Dict[str, Any], preset: Optional[str]) -> List[Dict[str, Any]]:
    refs = _reference_distributions()
    observed_counts = {
        "jsd_age_bracket": acc.age_bracket, "jsd_province": acc.province,
        "jsd_ethnicity": acc.ethnicity, "jsd_industry": acc.industry,
    }
    results: List[Dict[str, Any]] = []
    for chk in targets["checks"]:
        if preset is not None and preset not in chk["presets"]:
            continue
        cid = chk["id"]
        row = {k: chk.get(k) for k in ("id", "target", "tol", "min", "max", "range", "severity", "tier", "source", "note")}
        if "ratio_of" in chk:
            num_id, den_id = chk["ratio_of"]
            a, _, na = observed_metric(acc, num_id)
            b, _, nb = observed_metric(acc, den_id)
            val, se, n = (a / b if a is not None and b else None), 0.0, min(na, nb)
            if val is not None:  # delta-method standard error of a ratio of means
                _, sa, _ = observed_metric(acc, num_id)
                _, sb, _ = observed_metric(acc, den_id)
                se = val * math.sqrt((sa / a) ** 2 + (sb / b) ** 2)
        elif cid in refs:
            val = jsd_bits({k: float(v) for k, v in observed_counts[cid].items() if k != -1}, refs[cid])
            n = acc.n
            # Finite-sample bias of the empirical JSD (bits): E[JSD] ~ (k-1) / (8 N ln 2). Treated like a
            # standard error so small runs are not failed for sampling noise alone.
            k_cat = sum(1 for w in refs[cid].values() if w > 0)
            se = (k_cat - 1) / (8.0 * max(n, 1) * math.log(2))
        else:
            val, se, n = observed_metric(acc, cid)
        row.update(observed=val, se=se, n=n)
        if val is None or (isinstance(val, float) and math.isnan(val)):
            row["status"] = "NO_DATA"
        else:
            slack = 3.0 * (se or 0.0)
            if "target" in chk:
                ok = abs(val - chk["target"]) <= chk["tol"] + slack
            elif "range" in chk:
                ok = chk["range"][0] - slack <= val <= chk["range"][1] + slack
            else:
                ok = (("min" not in chk) or val >= chk["min"] - slack) and (("max" not in chk) or val <= chk["max"] + slack)
            row["status"] = "PASS" if ok else ("FAIL" if chk["severity"] == "fail" else "WARN")
        results.append(row)
    return results


def evaluate_structure(acc: Accumulator, targets: Dict[str, Any], preset: Optional[str]) -> List[Dict[str, Any]]:
    out = []
    for chk in targets["structure_checks"]:
        if preset is not None and "presets" in chk and preset not in chk["presets"]:
            continue
        sid = chk["id"]
        kind = STRUCTURE[sid][0]
        stat = tau_b(acc.tau_tables[sid]) if kind == "tau" else acc.pearson[sid].r()
        n = sum(acc.tau_tables[sid].values()) if kind == "tau" else acc.pearson[sid].n
        row = {"id": sid, "desc": chk["desc"], "min": chk.get("min"), "max": chk.get("max"),
               "tier": chk.get("tier"), "observed": stat, "n": n}
        if stat is None:
            row["status"] = "NO_DATA"
        else:
            ok = (("min" not in chk) or stat >= chk["min"]) and (("max" not in chk) or stat <= chk["max"])
            row["status"] = "PASS" if ok else "FAIL"
        out.append(row)
    return out


def association_matrix(acc: Accumulator) -> Dict[str, Dict[str, Optional[float]]]:
    mat: Dict[str, Dict[str, Optional[float]]] = {a: {b: None for b in CAT_FEATURES} for a in CAT_FEATURES}
    for (a, b), table in acc.pair_tables.items():
        v = cramers_v(table)
        mat[a][b] = mat[b][a] = None if v is None else round(v, 4)
    for a in CAT_FEATURES:
        mat[a][a] = 1.0
    return mat


def compare_with_reference(syn: Accumulator, ref: Accumulator, thresholds: Dict[str, float]) -> Dict[str, Any]:
    marginals = {}
    for name in CAT_FEATURES:
        if syn.feature_counts[name] and ref.feature_counts[name]:
            marginals[name] = round(jsd_bits({k: float(v) for k, v in syn.feature_counts[name].items()},
                                             {k: float(v) for k, v in ref.feature_counts[name].items()}), 5)
    sm, rm = association_matrix(syn), association_matrix(ref)
    diffs = []
    for a, b in combinations(CAT_FEATURES, 2):
        if sm[a][b] is not None and rm[a][b] is not None:
            diffs.append(abs(sm[a][b] - rm[a][b]))
    mad = sum(diffs) / len(diffs) if diffs else None
    directional = {}
    for sid, (kind, *_rest) in STRUCTURE.items():
        s_stat = tau_b(syn.tau_tables[sid]) if kind == "tau" else syn.pearson[sid].r()
        r_stat = tau_b(ref.tau_tables[sid]) if kind == "tau" else ref.pearson[sid].r()
        if s_stat is not None and r_stat is not None:
            directional[sid] = {"synthetic": round(s_stat, 4), "reference": round(r_stat, 4),
                                "sign_agrees": (s_stat >= 0) == (r_stat >= 0)}
    worst = max(marginals.values()) if marginals else None
    passed = (worst is None or worst <= thresholds["max_marginal_jsd"]) and (mad is None or mad <= thresholds["max_assoc_mad"])
    return {"marginal_jsd": marginals, "worst_marginal_jsd": worst, "assoc_mad": mad,
            "directional": directional, "thresholds": thresholds, "passed": passed}


# ---------------------------------------------------------------------------
# I/O and rendering
# ---------------------------------------------------------------------------
def detect_preset(target: Path, files: List[Path]) -> Optional[str]:
    folder = target if target.is_dir() else target.parent
    for mf in sorted(folder.glob(f"*{MANIFEST_SUFFIX}")):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        listed = {Path(f["path"]).name for f in data.get("files", [])}
        if not listed or any(f.name in listed for f in files):
            preset = (data.get("config") or {}).get("preset")
            if preset in GP.VALID_PRESETS:
                return preset
    return None


def stream(files: Iterable[Path], limit: Optional[int]) -> Iterator[Dict[str, Any]]:
    count = 0
    for fp in files:
        for rec in VD.iter_records_from_file(fp):
            yield rec
            count += 1
            if limit is not None and count >= limit:
                return


def build_accumulator(path: Path, limit: Optional[int]) -> Tuple[Accumulator, List[Path]]:
    files = VD.collect_input_files(path)
    acc = Accumulator()
    for rec in stream(files, limit):
        acc.add(rec)
    return acc, files


def _fmt(v: Optional[float], nd: int = 3) -> str:
    return "—" if v is None else f"{v:.{nd}f}"


def render_markdown(report: Dict[str, Any]) -> str:
    L = [f"# DateGen Fidelity Report — `{report['source']}`", ""]
    L.append(f"- **Records**: `{report['n']:,}`  |  **Preset**: `{report['preset']}`  |  **Overall**: `{'PASS' if report['passed'] else 'FAIL'}`")
    if report["preset"] != "general_population":
        L.append("- ⚠️ This preset is a **selected population** (online daters), not a national sample: no national-marginal checks are applied. "
                 "Only structural checks and the association matrix are meaningful.")
    L.append("- Pass rule: `|obs − target| ≤ tol + 3·SE`. Tiers: A official same-definition · B official adapted · C secondary/academic · D prior.")
    L.append("")
    if report["calibration"]:
        L += ["## 1. Calibration vs 2020 targets", "", "| Check | Observed | Target (± tol) | SE | Tier | Sev. | Status | Source |",
              "| :--- | ---: | :--- | ---: | :-: | :-: | :-: | :--- |"]
        for c in report["calibration"]:
            if c["target"] is not None:
                tgt = f"{c['target']} ± {c['tol']}"
            elif c["range"] is not None:
                tgt = f"[{c['range'][0]}, {c['range'][1]}]"
            else:
                tgt = (f"≥ {c['min']}" if c["min"] is not None else "") + (f"≤ {c['max']}" if c["max"] is not None else "")
            L.append(f"| `{c['id']}` | {_fmt(c['observed'], 4 if c['id'].startswith('jsd') else 2)} | {tgt} | "
                     f"{_fmt(c['se'], 3)} | {c['tier']} | {c['severity']} | **{c['status']}** | {c['source']} |")
        L.append("")
    L += ["## 2. Structure checks (internal plausibility, not real-data fidelity)", "",
          "| Check | Observed | Bound | Tier | Status |", "| :--- | ---: | :--- | :-: | :-: |"]
    for s in report["structure"]:
        bound = (f"≥ {s['min']}" if s["min"] is not None else "") + (f"≤ {s['max']}" if s["max"] is not None else "")
        L.append(f"| {s['desc']} | {_fmt(s['observed'])} | {bound} | {s['tier']} | **{s['status']}** |")
    L.append("")
    if report.get("reference"):
        ref = report["reference"]
        L += ["## 3. Comparison with reference microdata", "",
              f"- Worst marginal JSD: `{_fmt(ref['worst_marginal_jsd'], 4)}` (≤ {ref['thresholds']['max_marginal_jsd']})",
              f"- Association-matrix MAD (Cramér's V): `{_fmt(ref['assoc_mad'], 4)}` (≤ {ref['thresholds']['max_assoc_mad']})",
              f"- Result: **{'PASS' if ref['passed'] else 'FAIL'}**", "",
              "| Feature | Marginal JSD |", "| :--- | ---: |"]
        for k, v in sorted(ref["marginal_jsd"].items(), key=lambda kv: -kv[1]):
            L.append(f"| `{k}` | {v:.4f} |")
        L += ["", "| Direction check | Synthetic | Reference | Sign agrees |", "| :--- | ---: | ---: | :-: |"]
        for k, v in ref["directional"].items():
            L.append(f"| `{k}` | {v['synthetic']} | {v['reference']} | {'✅' if v['sign_agrees'] else '❌'} |")
        L.append("")
    else:
        L += ["## 3. Comparison with reference microdata", "",
              "_Not run (no `--reference`). Without real microdata this report is **calibration** evidence only; "
              "it does not establish joint-distribution fidelity._", ""]
    L += ["## 4. Association matrix (bias-corrected Cramér's V)", "", "See the JSON report (`association_matrix`).", ""]
    return "\n".join(L)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Quantitative fidelity report for DateGen datasets.")
    ap.add_argument("input", help=".json/.jsonl/.csv file or directory of shards")
    ap.add_argument("--preset", choices=GP.VALID_PRESETS, default=None,
                    help="Preset the data was generated with (auto-detected from the manifest if omitted)")
    ap.add_argument("--targets", default=str(DEFAULT_TARGETS), help="Path to calibration_targets.json")
    ap.add_argument("--reference", default=None,
                    help="Real/semi-real microdata (.json/.jsonl/.csv) already mapped to this project's field names")
    ap.add_argument("--max-records", type=int, default=None, help="Only read the first N records")
    ap.add_argument("--report-md", default=None)
    ap.add_argument("--report-json", default=None)
    ap.add_argument("--quiet", action="store_true")
    return ap.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        targets = json.loads(Path(args.targets).read_text(encoding="utf-8"))
        path = Path(args.input)
        acc, files = build_accumulator(path, args.max_records)
    except (OSError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    preset = args.preset or detect_preset(path, files)
    if preset is None:
        print("error: could not detect the preset (no manifest found); pass --preset", file=sys.stderr)
        return 2
    if acc.n == 0:
        print("error: no records read", file=sys.stderr)
        return 2

    calibration = evaluate_checks(acc, targets, preset)
    structure = evaluate_structure(acc, targets, preset)
    report: Dict[str, Any] = {
        "source": path.name, "n": acc.n, "preset": preset,
        "calibration": calibration, "structure": structure,
        "association_matrix": association_matrix(acc),
    }
    passed = all(c["status"] != "FAIL" for c in calibration) and all(s["status"] != "FAIL" for s in structure)
    if args.reference:
        ref_acc, _ = build_accumulator(Path(args.reference), None)
        report["reference"] = compare_with_reference(acc, ref_acc, targets["reference_thresholds"])
        passed = passed and report["reference"]["passed"]
    report["passed"] = passed

    md = render_markdown(report)
    if not args.quiet:
        print(md)
    if args.report_md:
        Path(args.report_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_md).write_text(md, encoding="utf-8")
    if args.report_json:
        Path(args.report_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
