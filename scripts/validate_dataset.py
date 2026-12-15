#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
DateGen For Dating Profile - Dataset Quality Validator & Statistical Auditor.

Validates generated datasets (.json, .jsonl, .csv, or a directory of shards) against:
1. Full JSON Schema conformance (`schema/profile.schema.json`, Draft 2020-12 subset:
   type/enum/pattern/format(date)/min/max/length/items/prefixItems/uniqueItems/
   required/additionalProperties) for ALL 51 fields, plus user_id uniqueness.
2. Hard cross-field logical rules (shared with the generator via `dategen_rules.py`).
   Any hard violation => audit FAIL (exit code 1).
3. Soft semantic plausibility warnings (free text vs structured attributes). Reported
   separately; they do not fail the audit.
4. 2020 baseline statistical summary & Data Card export (Markdown / JSON).

Zero third-party dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dategen_rules as R  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMA_PATH = BASE_DIR / "schema" / "profile.schema.json"

INT_FIELDS = {"age", "annual_income", "credit_score", "height_cm", "weight_kg"}
JSON_ENCODED_CSV_FIELDS = {
    "hukou_location", "current_location", "languages", "family_background",
    "measurements_cm", "diet", "interest_tags", "music_pref", "movie_pref",
    "pets", "values_priority", "emotional_needs", "relationship_history",
    "deal_breakers", "partner_preference",
}
# Format priority when several formats of the same stem coexist in one directory
FORMAT_PRIORITY = {".jsonl": 0, ".json": 1, ".csv": 2}
MANIFEST_SUFFIX = "_manifest.json"

# Kept for backward compatibility with earlier imports
POSITIVE_PETS = R.POSITIVE_PETS
NEGATIVE_PETS = R.NEGATIVE_PETS
_income_to_bracket = R.income_to_bracket


# ---------------------------------------------------------------------------
# I/O
# ---------------------------------------------------------------------------
def iter_records_from_file(path: Path) -> Iterator[Dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield json.loads(line)
    elif suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"Expected JSON array in {path}, got {type(data).__name__}")
        yield from data
    elif suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                rec: Dict[str, Any] = {}
                for k, v in raw.items():
                    if v == "":
                        rec[k] = "" if k == "avatar" else None
                    elif k in INT_FIELDS:
                        try:
                            rec[k] = int(v)
                        except ValueError:
                            rec[k] = v  # left as string -> schema type violation
                    elif k in JSON_ENCODED_CSV_FIELDS:
                        try:
                            rec[k] = json.loads(v)
                        except json.JSONDecodeError:
                            rec[k] = v
                    else:
                        rec[k] = v
                yield rec
    else:
        raise ValueError(f"Unsupported dataset file format: {path}")


def collect_input_files(target: Path, notes: Optional[List[str]] = None) -> List[Path]:
    """Collect dataset files. In a directory, manifests are skipped and, when the same stem
    exists in several formats (e.g. after `--format all`), only one format is read so
    records are never double/triple counted."""
    if target.is_file():
        return [target]
    if target.is_dir():
        candidates = [
            p for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in FORMAT_PRIORITY and not p.name.endswith(MANIFEST_SUFFIX)
        ]
        by_stem: Dict[str, List[Path]] = {}
        for p in candidates:
            by_stem.setdefault(p.stem, []).append(p)
        files: List[Path] = []
        for stem in sorted(by_stem):
            group = sorted(by_stem[stem], key=lambda p: FORMAT_PRIORITY[p.suffix.lower()])
            files.append(group[0])
            if len(group) > 1 and notes is not None:
                notes.append(
                    f"`{stem}`: read `{group[0].name}`, skipped duplicate format(s) "
                    + ", ".join(f"`{g.name}`" for g in group[1:])
                )
        if not files:
            raise FileNotFoundError(f"No .json/.jsonl/.csv dataset files found in {target}")
        return files
    raise FileNotFoundError(f"Input path does not exist: {target}")


def load_dicts(dicts_dir: Path) -> Dict[str, Any]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(dicts_dir.glob("*.json"))}


def load_schema(schema_path: Path = DEFAULT_SCHEMA_PATH) -> Dict[str, Any]:
    return json.loads(schema_path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Minimal JSON Schema (Draft 2020-12 subset) validator
# ---------------------------------------------------------------------------
_TYPE_CHECKS: Dict[str, Callable[[Any], bool]] = {
    "null": lambda v: v is None,
    "boolean": lambda v: isinstance(v, bool),
    "integer": R.is_int,
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "string": lambda v: isinstance(v, str),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}


def schema_errors(instance: Any, schema: Dict[str, Any], path: str = "$") -> List[str]:
    """Return a list of '<json-path>: <message>' errors (empty if valid)."""
    errs: List[str] = []
    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPE_CHECKS[t](instance) for t in allowed):
            return [f"{path}: expected type {allowed}, got {type(instance).__name__}"]
    if "enum" in schema and instance not in schema["enum"]:
        errs.append(f"{path}: value not in enum")
    if instance is None:
        return errs
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errs.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errs.append(f"{path}: longer than maxLength {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errs.append(f"{path}: does not match pattern")
        if schema.get("format") == "date":
            try:
                dt.date.fromisoformat(instance)
            except ValueError:
                errs.append(f"{path}: invalid calendar date")
    if _TYPE_CHECKS["number"](instance):
        if "minimum" in schema and instance < schema["minimum"]:
            errs.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errs.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errs.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errs.append(f"{path}: more than maxItems {schema['maxItems']}")
        if schema.get("uniqueItems"):
            ser = [json.dumps(x, sort_keys=True, ensure_ascii=False) for x in instance]
            if len(ser) != len(set(ser)):
                errs.append(f"{path}: duplicate items")
        prefix = schema.get("prefixItems", [])
        for i, sub in enumerate(prefix):
            if i < len(instance):
                errs.extend(schema_errors(instance[i], sub, f"{path}[{i}]"))
        if isinstance(schema.get("items"), dict):
            for i, item in enumerate(instance[len(prefix):], start=len(prefix)):
                errs.extend(schema_errors(item, schema["items"], f"{path}[{i}]"))
    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errs.append(f"{path}: missing required key '{req}'")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for extra in sorted(set(instance) - set(props)):
                errs.append(f"{path}: unexpected key '{extra}'")
        for k, v in instance.items():
            if k in props:
                errs.extend(schema_errors(v, props[k], f"{path}.{k}"))
    return errs


def _rule_from_schema_error(err: str) -> str:
    path, _, msg = err.partition(": ")
    path = re.sub(r"\[\d+\]", "[]", path)
    kind = msg.split(" ")[0] if msg else "error"
    return f"schema:{path.lstrip('$.') or '$'}:{kind}"


# ---------------------------------------------------------------------------
# Region index for location validity
# ---------------------------------------------------------------------------
class RegionIndex:
    def __init__(self, dicts: Dict[str, Any]) -> None:
        self.provinces: Dict[str, str] = {}
        self.cities: Dict[str, Dict[str, str]] = {}
        self.districts: Dict[str, Dict[str, str]] = {}
        for p in dicts["china_regions_2020"]["provinces"]:
            self.provinces[p["code"]] = p["name"]
            for c in p["cities"]:
                self.cities[c["code"]] = {"name": c["name"], "province_code": p["code"], "tier": c.get("tier_2020", "三线")}
                for d in c.get("districts", []):
                    self.districts[d["code"]] = {"name": d["name"], "city_code": c["code"]}
        self.countries: Dict[str, Dict[str, Any]] = {c["code"]: c for c in dicts["countries"]["countries"]}

    def cn_location_ok(self, loc: Dict[str, Any]) -> bool:
        pc, cc, dc = loc.get("province_code"), loc.get("city_code"), loc.get("district_code")
        city = self.cities.get(cc)
        dist = self.districts.get(dc)
        return (
            loc.get("country_code") == "CN"
            and self.provinces.get(pc) == loc.get("province")
            and city is not None and city["province_code"] == pc
            and city["name"] == loc.get("city") and city["tier"] == loc.get("tier_2020")
            and dist is not None and dist["city_code"] == cc and dist["name"] == loc.get("district")
        )

    def overseas_location_ok(self, loc: Dict[str, Any], country: Any) -> bool:
        entry = self.countries.get(country)
        if entry is None or country == "CN":
            return False
        cities = entry.get("major_cities") or [entry["name_zh"]]
        return (
            loc.get("country_code") == country
            and loc.get("tier_2020") == "海外"
            and loc.get("province") == entry["name_zh"]
            and loc.get("city") in cities
        )


def _pair(x: Any) -> Optional[List[int]]:
    """Return x if it is a 2-element integer list, else None (never raises)."""
    if isinstance(x, list) and len(x) == 2 and all(R.is_int(v) for v in x):
        return x
    return None


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
def audit_records(
    records: Iterable[Dict[str, Any]],
    dicts: Dict[str, Any],
    schema: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if schema is None:
        schema = load_schema()
    regions = RegionIndex(dicts)

    violations: Counter[str] = Counter()
    violation_samples: Dict[str, List[str]] = {}
    warnings: Counter[str] = Counter()
    warning_samples: Dict[str, List[str]] = {}

    def _record(counter: Counter, samples: Dict[str, List[str]], rule: str, uid: str) -> None:
        counter[rule] += 1
        s = samples.setdefault(rule, [])
        if len(s) < 5:
            s.append(uid)

    def flag(rule: str, uid: str) -> None:
        _record(violations, violation_samples, rule, uid)

    def warn(rule: str, uid: str) -> None:
        _record(warnings, warning_samples, rule, uid)

    total = 0
    seen_ids: set = set()
    names_set: set = set()
    hobbies_set: set = set()
    non_null_hobbies = 0
    null_counts: Counter[str] = Counter()

    gender_c: Counter[str] = Counter()
    edu_c: Counter[str] = Counter()
    ind_c: Counter[str] = Counter()
    eth_c: Counter[str] = Counter()
    country_c: Counter[str] = Counter()
    tier_c: Counter[str] = Counter()
    marital_c: Counter[str] = Counter()
    health_c: Counter[str] = Counter()
    exercise_c: Counter[str] = Counter()

    ages: List[int] = []
    incomes: List[int] = []
    male_heights: List[int] = []
    female_heights: List[int] = []
    male_weights: List[int] = []
    female_weights: List[int] = []
    male_smoke_n = male_total_n = 0
    female_smoke_n = female_total_n = 0
    hi_ex_healthy = hi_ex_total = 0
    no_ex_healthy = no_ex_total = 0

    for p in records:
        total += 1
        if not isinstance(p, dict):
            flag("schema:$:not_an_object", f"row_{total}")
            continue
        uid = str(p.get("user_id", f"row_{total}"))

        # ---- 1. Full schema conformance -------------------------------------------------
        seen_rules = set()
        for err in schema_errors(p, schema):
            rule = _rule_from_schema_error(err)
            if rule not in seen_rules:  # count each rule at most once per record
                seen_rules.add(rule)
                flag(rule, uid)
        if uid in seen_ids:
            flag("duplicate_user_id", uid)
        seen_ids.add(uid)

        for k, v in p.items():
            if v is None:
                null_counts[k] += 1

        try:
            _audit_cross_fields(p, uid, dicts, regions, flag, warn)
        except Exception as exc:  # validator must never crash on malformed input
            flag(f"cross_field_check_error:{type(exc).__name__}", uid)

        # ---- Statistics (type-guarded) -----------------------------------------------
        gender = p.get("gender")
        age = p.get("age")
        if isinstance(p.get("name"), str):
            names_set.add(p["name"])
        if gender in dicts["gender"]:
            gender_c[gender] += 1
        if R.is_int(age):
            ages.append(age)
        if p.get("country") in regions.countries:
            country_c[p["country"]] += 1
        cur = p.get("current_location")
        if isinstance(cur, dict):
            tier_c[str(cur.get("tier_2020", "unknown"))] += 1
        eth = p.get("race_ethnicity")
        if isinstance(eth, str):
            eth_c[eth] += 1
        if p.get("education") in dicts["education"]:
            edu_c[p["education"]] += 1
        if p.get("industry") in dicts["industries"]:
            ind_c[p["industry"]] += 1
        if R.is_int(p.get("annual_income")):
            incomes.append(p["annual_income"])
        if p.get("marital_status") in dicts["marital_status"]:
            marital_c[p["marital_status"]] += 1
        h, w = p.get("height_cm"), p.get("weight_kg")
        if R.is_int(h):
            (male_heights if gender == "男" else female_heights if gender == "女" else []).append(h)
        if R.is_int(w):
            (male_weights if gender == "男" else female_weights if gender == "女" else []).append(w)
        smokes = p.get("smokes")
        if smokes in dicts["smokes"]:
            if gender == "男":
                male_total_n += 1
                male_smoke_n += smokes != "从不吸烟"
            elif gender == "女":
                female_total_n += 1
                female_smoke_n += smokes != "从不吸烟"
        exercise = p.get("exercise")
        if exercise in dicts["exercise"]:
            exercise_c[exercise] += 1
        health = p.get("health_status")
        if health in dicts["health_status"]:
            health_c[health] += 1
            if exercise in ("规律运动(每周1-3次)", "运动达人(每周4次以上)"):
                hi_ex_total += 1
                hi_ex_healthy += health == "健康"
            elif exercise == "从不运动":
                no_ex_total += 1
                no_ex_healthy += health == "健康"
        hobbies = p.get("hobbies")
        if isinstance(hobbies, str):
            non_null_hobbies += 1
            hobbies_set.add(hobbies)

    def pct(n: int, denom: int) -> float:
        return round((n / denom) * 100.0, 2) if denom > 0 else 0.0

    adult_college = sum(edu_c[k] for k in ("大专", "本科", "硕士", "博士"))
    return {
        "total_records": total,
        "total_violations": sum(violations.values()),
        "total_warnings": sum(warnings.values()),
        "passed": sum(violations.values()) == 0 and total > 0,
        "violations": dict(violations),
        "violation_samples": violation_samples,
        "warnings": dict(warnings),
        "warning_samples": warning_samples,
        "diversity": {
            "unique_names": len(names_set),
            "unique_name_pct": pct(len(names_set), total),
            "unique_hobbies": len(hobbies_set),
            "unique_hobbies_pct": pct(len(hobbies_set), non_null_hobbies),
            "unique_ethnicities": len(eth_c),
        },
        "demographics": {
            "gender_pct": {k: pct(v, total) for k, v in gender_c.most_common()},
            "age_mean": round(statistics.mean(ages), 2) if ages else None,
            "age_median": round(statistics.median(ages), 2) if ages else None,
            "age_min_max": [min(ages), max(ages)] if ages else None,
            "age_65plus_pct": pct(sum(1 for a in ages if a >= 65), len(ages)),
            "cn_pct": pct(country_c.get("CN", 0), total),
            "han_pct": pct(eth_c.get("汉族", 0), sum(eth_c.values())),
            "city_tier_pct": {k: pct(v, total) for k, v in tier_c.most_common()},
            "education_pct": {k: pct(v, total) for k, v in edu_c.most_common()},
            "college_plus_pct": pct(adult_college, sum(edu_c.values())),
            "marital_status_pct": {k: pct(v, total) for k, v in marital_c.most_common()},
            "top_5_industries_pct": {k: pct(v, total) for k, v in ind_c.most_common(5)},
        },
        "economic_and_health": {
            "annual_income_median_cny": int(statistics.median(incomes)) if incomes else None,
            "annual_income_mean_cny": int(statistics.mean(incomes)) if incomes else None,
            "male_height_mean_cm": round(statistics.mean(male_heights), 2) if male_heights else None,
            "female_height_mean_cm": round(statistics.mean(female_heights), 2) if female_heights else None,
            "male_weight_mean_kg": round(statistics.mean(male_weights), 2) if male_weights else None,
            "female_weight_mean_kg": round(statistics.mean(female_weights), 2) if female_weights else None,
            "male_smoking_pct": pct(male_smoke_n, male_total_n),
            "female_smoking_pct": pct(female_smoke_n, female_total_n),
            "exercise_4plus_pct": pct(exercise_c.get("运动达人(每周4次以上)", 0), sum(exercise_c.values())),
            "healthy_pct_regular_exercise": pct(hi_ex_healthy, hi_ex_total),
            "healthy_pct_no_exercise": pct(no_ex_healthy, no_ex_total),
        },
        "missingness_pct": {k: pct(v, total) for k, v in sorted(null_counts.items()) if v > 0},
    }


def _audit_cross_fields(
    p: Dict[str, Any],
    uid: str,
    dicts: Dict[str, Any],
    regions: RegionIndex,
    flag: Callable[[str, str], None],
    warn: Callable[[str, str], None],
) -> None:
    """Hard cross-field rules (flag) and soft plausibility checks (warn). Type-guarded."""
    gender = p.get("gender")
    age = p.get("age") if R.is_int(p.get("age")) else None
    country = p.get("country")
    edu = p.get("education")
    ind = p.get("industry")
    ms = p.get("marital_status")
    off = p.get("offspring")
    drinks = p.get("drinks")
    alc_f = p.get("alcohol_frequency")
    exercise = p.get("exercise")
    religion = p.get("religion")
    diet = p.get("diet") if isinstance(p.get("diet"), list) else None
    hobbies = p.get("hobbies") if isinstance(p.get("hobbies"), str) else None
    tags = p.get("interest_tags") if isinstance(p.get("interest_tags"), list) else []
    fv = p.get("family_view")
    pets = p.get("pets") if isinstance(p.get("pets"), list) else None

    # Age / birthday
    birthday = p.get("birthday")
    if isinstance(birthday, str) and age is not None:
        try:
            if R.BASELINE_YEAR - dt.date.fromisoformat(birthday).year != age:
                flag("age_birthday_mismatch", uid)
        except ValueError:
            pass  # already reported by schema (format: date)

    # Locations
    hukou = p.get("hukou_location")
    cur = p.get("current_location")
    if isinstance(hukou, dict) and not regions.cn_location_ok(hukou):
        flag("invalid_hukou_location", uid)
    if isinstance(cur, dict):
        ok = regions.cn_location_ok(cur) if country == "CN" else regions.overseas_location_ok(cur, country)
        if not ok:
            flag("country_location_mismatch", uid)

    # Education & industry gates
    if age is not None and edu in R.EDUCATION_MIN_AGE and age < R.EDUCATION_MIN_AGE[edu]:
        flag("underage_education", uid)
    if age is not None:
        if age >= 65 and ind in ("互联网/IT", "学生"):
            flag("elderly_invalid_industry", uid)
        if age > R.CIVIL_SERVICE_MAX_AGE and ind == "公务员/公共服务":
            flag("civil_servant_past_retirement", uid)
        if age < R.PROFESSIONAL_MIN_AGE and ind in R.YOUNG_PROFESSIONAL_GATED:
            flag("underage_professional_industry", uid)
    if ind == "学生" and edu == "博士":
        flag("student_with_completed_phd", uid)

    # Income
    inc = p.get("annual_income")
    if R.is_int(inc) and p.get("income_bracket") != R.income_to_bracket(inc):
        flag("income_bracket_mismatch", uid)

    # Marriage & offspring
    if age is not None and gender in R.LEGAL_MARRIAGE_AGE and age < R.LEGAL_MARRIAGE_AGE[gender]:
        if ms in ("已婚", "离异单身", "丧偶单身"):
            flag("underage_marriage", uid)
        if off not in (None, "无子女"):
            flag("underage_with_offspring", uid)
    if ms in ("丧偶单身", "已婚") and off == "有子女且对方抚养":
        flag("offspring_custody_contradiction", uid)

    # Credit
    c_score, c_rating = p.get("credit_score"), p.get("credit_rating")
    if (c_score is None) != (c_rating is None):
        flag("unpaired_missing:credit", uid)
    if R.is_int(c_score) and c_rating in R.CREDIT_SCORE_RANGES:
        lo, hi = R.CREDIT_SCORE_RANGES[c_rating]
        if not (lo <= c_score <= hi):
            flag("credit_score_rating_inconsistent", uid)

    # Physical
    h, w, m = p.get("height_cm"), p.get("weight_kg"), p.get("measurements_cm")
    if (h is None) != (w is None):
        flag("unpaired_missing:height_weight", uid)
    if h is None and m is not None:
        flag("unpaired_missing:measurements_without_hw", uid)
    if isinstance(m, list) and len(m) == 3 and all(R.is_int(x) for x in m):
        if m[1] >= m[0] or m[1] >= m[2]:
            flag("anatomical_measurements_inversion", uid)

    # Drinking (bidirectional) & halal
    if drinks == "从不饮酒" and alc_f not in (None, "从不"):
        flag("drinking_frequency_contradiction", uid)
    if drinks in ("偶尔饮/社交饮", "经常饮酒") and alc_f == "从不":
        flag("drinking_frequency_contradiction", uid)
    if diet is not None:
        primaries = [d for d in diet if d in R.PRIMARY_DIETS]
        if len(primaries) != 1:
            flag("diet_primary_not_exactly_one", uid)
        if "清真饮食" in diet and drinks in ("偶尔饮/社交饮", "经常饮酒"):
            flag("halal_diet_with_alcohol", uid)

    # Pets & family view
    if pets is not None and (set(pets) & R.POSITIVE_PETS) and (set(pets) & R.NEGATIVE_PETS):
        flag("pets_self_contradiction", uid)
    if fv in ("丁克主义/不要孩子", "希望丁宠(只养宠物)") and off not in (None, "无子女"):
        flag("dink_with_offspring_contradiction", uid)
    if fv == "希望丁宠(只养宠物)" and pets is not None and (set(pets) & R.NEGATIVE_PETS):
        flag("pet_dink_hates_pets_contradiction", uid)

    # Relationship history
    rh = p.get("relationship_history")
    if isinstance(rh, dict) and R.is_int(rh.get("relationship_count")) and R.is_int(rh.get("longest_single_months")):
        rc, lsm = rh["relationship_count"], rh["longest_single_months"]
        if ms in R.PARTNERED_STATUSES and rc < 1:
            flag("marital_without_relationship", uid)
        if age is not None:
            if age <= 20 and rc >= 4:
                flag("age_relationship_count_implausible", uid)
            am = R.adult_months(age)
            if lsm > am:
                flag("single_months_exceed_adulthood", uid)
            if rc >= 1 and 0 < am <= 120 and lsm >= am:
                flag("single_entire_adulthood_despite_relationship", uid)

    # Distance tolerance vs country
    dist = p.get("distance_tolerance")
    if country not in (None, "CN") and dist in R.DOMESTIC_ONLY_DISTANCE:
        flag("overseas_with_domestic_distance_scope", uid)

    # Partner preference: applicability, ranges, and leakage of masked fields
    pp = p.get("partner_preference")
    if isinstance(pp, dict):
        if ms == "已婚":
            flag("married_with_partner_preference", uid)
        pref = pp.get("preferred") if isinstance(pp.get("preferred"), dict) else {}
        forb = pp.get("forbidden") if isinstance(pp.get("forbidden"), dict) else {}
        ar, hr = _pair(pref.get("age_range")), _pair(pref.get("height_range_cm"))
        if (ar and ar[0] > ar[1]) or (hr and hr[0] > hr[1]):
            flag("partner_preference_inverted_range", uid)
        scope = pref.get("location_scope")
        if dist is None and scope not in (None, R.LOCATION_SCOPE_UNSPECIFIED):
            flag("leakage:distance_tolerance", uid)
        if dist in R.LOCATION_SCOPE_MAP and scope != R.LOCATION_SCOPE_MAP[dist]:
            flag("partner_location_scope_inconsistent", uid)
        f_db = forb.get("deal_breakers") if isinstance(forb.get("deal_breakers"), list) else []
        own_db = p.get("deal_breakers")
        if own_db is None and f_db:
            flag("leakage:deal_breakers", uid)
        if isinstance(own_db, list) and not set(f_db).issubset(set(own_db)):
            flag("partner_deal_breakers_inconsistent", uid)
        f_fv = forb.get("family_view_conflict") if isinstance(forb.get("family_view_conflict"), list) else []
        if fv is None and f_fv:
            flag("leakage:family_view", uid)
        if fv is not None and fv in f_fv:
            flag("family_view_conflicts_with_self", uid)
        # Soft: straight man preferring partners taller than himself
        if (
            gender == "男" and p.get("sexual_orientation") == "异性恋"
            and R.is_int(h) and hr and h < hr[0]
        ):
            warn("straight_male_shorter_than_pref_min_height", uid)

    # ---- Soft semantic plausibility warnings -------------------------------------
    if religion == "伊斯兰教" and drinks in ("偶尔饮/社交饮", "经常饮酒"):
        warn("muslim_drinks_alcohol", uid)
    if exercise == "从不运动":
        if "户外运动" in tags:
            warn("no_exercise_but_outdoor_tag", uid)
        if R.contains_any(hobbies, R.EXERCISE_KEYWORDS):
            warn("no_exercise_but_exercise_hobby", uid)
    if (drinks == "从不饮酒" or (diet and "清真饮食" in diet)) and R.contains_any(hobbies, R.ALCOHOL_KEYWORDS):
        warn("nondrinker_with_alcohol_hobby", uid)
    if diet and "素食主义" in diet and R.contains_any(hobbies, R.MEAT_KEYWORDS):
        warn("vegetarian_with_meat_hobby", uid)
    if age is not None:
        if age >= R.YOUTH_CULTURE_MIN_AGE and R.contains_any(hobbies, R.YOUTH_CULTURE_KEYWORDS):
            warn("older_adult_with_youth_culture_hobby", uid)
        if age > R.INTENSE_SPORT_MAX_AGE and R.contains_any(hobbies, R.INTENSE_SPORT_KEYWORDS):
            warn("elderly_with_intense_sport_hobby", uid)
        # Retirement status is not observable in the schema (non-retired 65+ may legitimately
        # say "工作之余"), so only students are checked.
        if ind == "学生" and R.contains_any(hobbies, R.WORKING_PHRASES):
            warn("student_mentions_work_in_hobbies", uid)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def _fmt_money(v: Optional[int]) -> str:
    return f"¥{v:,}" if isinstance(v, int) else "N/A"


def render_markdown_report(report: Dict[str, Any], source_label: str, notes: Optional[List[str]] = None) -> str:
    if report["total_records"] == 0:
        status = "FAIL (empty dataset)"
    elif report["passed"]:
        status = f"PASS (0 violations, {report['total_warnings']} soft warnings)"
    else:
        status = f"FAIL ({report['total_violations']} violations, {report['total_warnings']} soft warnings)"
    d = report["diversity"]
    dm = report["demographics"]
    eh = report["economic_and_health"]

    lines = [
        f"# Dataset Quality Audit Report — `{source_label}`",
        "",
        f"- **Audit Status**: `{status}`",
        f"- **Total Records**: `{report['total_records']:,}`",
        f"- **Name Uniqueness**: `{d['unique_names']:,}` ({d['unique_name_pct']}%)",
        f"- **Hobbies Uniqueness**: `{d['unique_hobbies']:,}` ({d['unique_hobbies_pct']}%)",
        f"- **Ethnicities Covered**: `{d['unique_ethnicities']}`",
    ]
    if notes:
        lines.extend(["", "**Input notes:**"] + [f"- {n}" for n in notes])

    lines.extend(["", "## 1. Hard Schema & Cross-Field Violations", ""])
    if not report["violations"]:
        lines.append("No schema or cross-field logical violations detected.")
    else:
        lines.append("| Rule | Count | Sample IDs |")
        lines.append("| :--- | :---: | :--- |")
        for rule, cnt in sorted(report["violations"].items()):
            lines.append(f"| `{rule}` | {cnt} | {', '.join(report['violation_samples'].get(rule, []))} |")

    lines.extend(["", "## 2. Soft Semantic Plausibility Warnings", ""])
    if not report["warnings"]:
        lines.append("No semantic plausibility warnings.")
    else:
        lines.append("| Warning | Count | Sample IDs |")
        lines.append("| :--- | :---: | :--- |")
        for rule, cnt in sorted(report["warnings"].items()):
            lines.append(f"| `{rule}` | {cnt} | {', '.join(report['warning_samples'].get(rule, []))} |")

    lines.extend([
        "",
        "## 3. 2020 Baseline Demographic & Health Summary",
        "",
        "| Metric | Observed Value | 2020 Reference Anchor |",
        "| :--- | :--- | :--- |",
        f"| Gender Split | {dm['gender_pct']} | 七普 男 51.24% / 女 48.76% |",
        f"| Age (Mean / Median / Range) | {dm['age_mean']} / {dm['age_median']} / {dm['age_min_max']} | 范围 [18, 100] |",
        f"| Age 65+ Share | {dm['age_65plus_pct']}% | 七普 成年人中约 17.2%（general_population） |",
        f"| Han Ethnicity Share | {dm['han_pct']}% | 七普 91.11% |",
        f"| College+ (大专及以上) Share | {dm['college_plus_pct']}% | 七普 成年人约 19–20%（general_population） |",
        f"| Mainland China (`CN`) Share | {dm['cn_pct']}% | 96%–100% |",
        f"| Male / Female Mean Height | {eh['male_height_mean_cm']} cm / {eh['female_height_mean_cm']} cm | 2020 营养报告 18–44 岁 169.7 / 158.0 cm |",
        f"| Male / Female Mean Weight | {eh['male_weight_mean_kg']} kg / {eh['female_weight_mean_kg']} kg | 2020 营养报告 成人 69.6 / 59.0 kg |",
        f"| Male / Female Smoking Rate | {eh['male_smoking_pct']}% / {eh['female_smoking_pct']}% | 2020 总率 25.8%；性别按 2018 结构推算 49.0% / 2.0% |",
        f"| Exercise 4+/week Share | {eh['exercise_4plus_pct']}% | 2020 全民健身 经常锻炼(≥3次/周) 成人约 30%（口径不完全对应） |",
        f"| Healthy Rate (Regular vs No Exercise) | {eh['healthy_pct_regular_exercise']}% vs {eh['healthy_pct_no_exercise']}% | 运动显著正向保护 |",
        f"| Annual Income (Median / Mean) | {_fmt_money(eh['annual_income_median_cny'])} / {_fmt_money(eh['annual_income_mean_cny'])} | 城镇私营 ¥57.7k / 非私营 ¥97.4k |",
        f"| Top 5 Industries | {dm['top_5_industries_pct']} | 按预设口径区分 |",
        f"| Education Distribution | {dm['education_pct']} | 按预设口径区分 |",
        f"| City Tier Distribution | {dm['city_tier_pct']} | 含一至五线及海外 |",
    ])
    if report["missingness_pct"]:
        lines.extend(["", "## 4. Field Missingness (%)", "", f"`{report['missingness_pct']}`"])
    lines.append("")
    return "\n".join(lines)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate DateGen dating profile datasets and generate 2020 baseline quality reports."
    )
    parser.add_argument("input", type=str, help="Path to a .json/.jsonl/.csv file or directory of shards")
    parser.add_argument("--dicts-dir", type=str, default=None, help="Path to dicts/ directory")
    parser.add_argument("--schema", type=str, default=None, help="Path to profile JSON Schema")
    parser.add_argument("--report-md", type=str, default=None, help="Optional path to write Markdown Data Card report")
    parser.add_argument("--report-json", type=str, default=None, help="Optional path to write JSON audit report")
    parser.add_argument("--quiet", action="store_true", help="Do not print the Markdown report to stdout")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    dicts_dir = Path(args.dicts_dir) if args.dicts_dir else BASE_DIR / "dicts"
    schema = load_schema(Path(args.schema)) if args.schema else load_schema()
    target = Path(args.input)

    notes: List[str] = []
    files = collect_input_files(target, notes)
    dicts = load_dicts(dicts_dir)

    def stream_all() -> Iterator[Dict[str, Any]]:
        for fp in files:
            yield from iter_records_from_file(fp)

    report = audit_records(stream_all(), dicts, schema)
    report["input_files"] = [f.name for f in files]
    report["input_notes"] = notes
    md = render_markdown_report(report, source_label=target.name, notes=notes)
    if not args.quiet:
        print(md)

    if args.report_md:
        out_md = Path(args.report_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
    if args.report_json:
        out_js = Path(args.report_json)
        out_js.parent.mkdir(parents=True, exist_ok=True)
        out_js.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
