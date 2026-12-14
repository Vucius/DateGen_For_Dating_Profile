#!/usr/bin/env python3
"""
DateGen For Dating Profile - Dataset Quality Validator & Statistical Auditor.

Validates generated datasets (.json, .jsonl, .csv, or directory of shards) against:
1. Schema conformance (required keys, types, numeric ranges, dictionary vocabularies)
2. Cross-field logical redlines (legal marriage age, DINK/offspring, pet-DINK/pets,
   pets mutual exclusion, drinking/frequency, country/location, anatomical ratios,
   age-gated education, income/bracket alignment, grouped missingness)
3. 2020 baseline statistical audit & Data Card export (Markdown / JSON)

Zero third-party dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple


INT_FIELDS = {"age", "annual_income", "credit_score", "height_cm", "weight_kg"}
JSON_ENCODED_CSV_FIELDS = {
    "hukou_location", "current_location", "languages", "family_background",
    "measurements_cm", "diet", "interest_tags", "music_pref", "movie_pref",
    "pets", "values_priority", "emotional_needs", "relationship_history",
    "deal_breakers", "partner_preference",
}

REQUIRED_FIELDS = (
    "user_id", "name", "gender", "sexual_orientation", "age", "birthday",
    "country", "hukou_location", "current_location", "education",
    "industry", "annual_income", "income_bracket", "marital_status",
    "smokes", "drinks", "alcohol_frequency", "drugs", "exercise", "religion",
)

POSITIVE_PETS = {"喜欢猫", "喜欢狗", "猫狗双全"}
NEGATIVE_PETS = {"不喜欢宠物", "对宠物过敏"}


def _income_to_bracket(annual_income: int) -> str:
    if annual_income < 100_000:
        return "10万以下"
    if annual_income < 200_000:
        return "10-20万"
    if annual_income < 300_000:
        return "20-30万"
    if annual_income < 500_000:
        return "30-50万"
    return "50万以上"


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
                        rec[k] = int(v)
                    elif k in JSON_ENCODED_CSV_FIELDS:
                        rec[k] = json.loads(v)
                    else:
                        rec[k] = v
                yield rec
    else:
        raise ValueError(f"Unsupported dataset file format: {path}")


def collect_input_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        files = sorted(
            p for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in (".jsonl", ".json", ".csv")
        )
        if not files:
            raise FileNotFoundError(f"No .json/.jsonl/.csv dataset files found in {target}")
        return files
    raise FileNotFoundError(f"Input path does not exist: {target}")


def load_dicts(dicts_dir: Path) -> Dict[str, Any]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(dicts_dir.glob("*.json"))}


def audit_records(records: Iterable[Dict[str, Any]], dicts: Dict[str, Any]) -> Dict[str, Any]:
    valid_countries = {c["code"] for c in dicts["countries"]["countries"]}
    valid_eth = set(dicts["race_ethnicity"]["chinese_ethnic_groups"] + dicts["race_ethnicity"]["global_races"])

    violations: Counter[str] = Counter()
    violation_samples: Dict[str, List[str]] = {}

    def flag(rule: str, uid: str) -> None:
        violations[rule] += 1
        samples = violation_samples.setdefault(rule, [])
        if len(samples) < 5:
            samples.append(uid)

    total = 0
    names_set = set()
    hobbies_set = set()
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
        uid = str(p.get("user_id", f"row_{total}"))

        # 1. Required fields presence
        for rk in REQUIRED_FIELDS:
            if p.get(rk) is None:
                flag(f"missing_required:{rk}", uid)

        for k, v in p.items():
            if v is None:
                null_counts[k] += 1

        # Basic values
        name = p.get("name")
        if isinstance(name, str):
            names_set.add(name)
            if not (2 <= len(name) <= 50):
                flag("name_length_out_of_range", uid)

        gender = p.get("gender")
        if gender not in dicts["gender"]:
            flag("invalid_enum:gender", uid)
        else:
            gender_c[gender] += 1

        if p.get("sexual_orientation") not in dicts["sexual_orientation"]:
            flag("invalid_enum:sexual_orientation", uid)

        age = p.get("age")
        birthday = p.get("birthday")
        if isinstance(age, int):
            ages.append(age)
            if not (18 <= age <= 100):
                flag("age_out_of_range", uid)
        else:
            flag("invalid_type:age", uid)

        if isinstance(birthday, str):
            try:
                bday = dt.date.fromisoformat(birthday)
                if not (dt.date(1920, 1, 1) <= bday <= dt.date(2002, 12, 31)):
                    flag("birthday_out_of_range", uid)
                if isinstance(age, int) and 2020 - bday.year != age:
                    flag("age_birthday_mismatch", uid)
            except ValueError:
                flag("invalid_birthday_format", uid)

        country = p.get("country")
        cur_loc = p.get("current_location")
        if country not in valid_countries:
            flag("invalid_enum:country", uid)
        else:
            country_c[country] += 1
        if isinstance(cur_loc, dict):
            tier_c[cur_loc.get("tier_2020", "unknown")] += 1
            if country != "CN" and cur_loc.get("country_code") != country:
                flag("country_location_mismatch", uid)
            if country == "CN" and cur_loc.get("country_code") != "CN":
                flag("country_location_mismatch", uid)

        eth = p.get("race_ethnicity")
        if eth is not None:
            if eth not in valid_eth:
                flag("invalid_enum:race_ethnicity", uid)
            else:
                eth_c[eth] += 1

        # Socioeconomic
        edu = p.get("education")
        if edu not in dicts["education"]:
            flag("invalid_enum:education", uid)
        else:
            edu_c[edu] += 1
            if isinstance(age, int):
                if (age < 21 and edu in ("本科", "硕士", "博士")) or (age < 23 and edu in ("硕士", "博士")) or (age < 26 and edu == "博士"):
                    flag("underage_education", uid)

        ind = p.get("industry")
        if ind not in dicts["industries"]:
            flag("invalid_enum:industry", uid)
        else:
            ind_c[ind] += 1
            if isinstance(age, int) and age >= 65 and ind in ("互联网/IT", "学生"):
                flag("elderly_invalid_industry", uid)

        inc = p.get("annual_income")
        brk = p.get("income_bracket")
        if isinstance(inc, int):
            incomes.append(inc)
            if inc < 0:
                flag("negative_income", uid)
            if brk != _income_to_bracket(inc):
                flag("income_bracket_mismatch", uid)

        ms = p.get("marital_status")
        off = p.get("offspring")
        if ms not in dicts["marital_status"]:
            flag("invalid_enum:marital_status", uid)
        else:
            marital_c[ms] += 1
            if isinstance(age, int):
                if ((gender == "男" and age < 22) or (gender == "女" and age < 20)) and ms in ("已婚", "离异单身", "丧偶单身"):
                    flag("underage_marriage", uid)
        if off is not None and off not in dicts["offspring"]:
            flag("invalid_enum:offspring", uid)

        # Coupled missingness checks
        c_score = p.get("credit_score")
        c_rating = p.get("credit_rating")
        if (c_score is None) != (c_rating is None):
            flag("unpaired_missing:credit", uid)
        if c_score is not None and not (350 <= c_score <= 950):
            flag("credit_score_out_of_range", uid)
        if c_rating is not None and c_rating not in dicts["credit_rating"]:
            flag("invalid_enum:credit_rating", uid)

        h = p.get("height_cm")
        w = p.get("weight_kg")
        m = p.get("measurements_cm")
        if (h is None) != (w is None):
            flag("unpaired_missing:height_weight", uid)
        if h is None and m is not None:
            flag("unpaired_missing:measurements_without_hw", uid)
        if h is not None:
            if not (100 <= h <= 250):
                flag("height_out_of_range", uid)
            if gender == "男":
                male_heights.append(h)
            elif gender == "女":
                female_heights.append(h)
        if w is not None:
            if not (30 <= w <= 200):
                flag("weight_out_of_range", uid)
            if gender == "男":
                male_weights.append(w)
            elif gender == "女":
                female_weights.append(w)
        if m is not None:
            if not (isinstance(m, list) and len(m) == 3):
                flag("invalid_type:measurements_cm", uid)
            else:
                b, wst, hip = m
                if not (60 <= b <= 130 and 45 <= wst <= 120 and 70 <= hip <= 130):
                    flag("measurements_out_of_range", uid)
                if wst >= b or wst >= hip:
                    flag("anatomical_measurements_inversion", uid)

        # Habits & health
        smokes = p.get("smokes")
        drinks = p.get("drinks")
        alc_f = p.get("alcohol_frequency")
        exercise = p.get("exercise")
        health = p.get("health_status")
        if smokes not in dicts["smokes"]:
            flag("invalid_enum:smokes", uid)
        else:
            if gender == "男":
                male_total_n += 1
                if smokes != "从不吸烟":
                    male_smoke_n += 1
            elif gender == "女":
                female_total_n += 1
                if smokes != "从不吸烟":
                    female_smoke_n += 1

        if drinks not in dicts["drinks"]:
            flag("invalid_enum:drinks", uid)
        if alc_f not in dicts["alcohol_frequency"]:
            flag("invalid_enum:alcohol_frequency", uid)
        if drinks == "从不饮酒" and alc_f != "从不":
            flag("drinking_frequency_contradiction", uid)

        if health is not None:
            if health not in dicts["health_status"]:
                flag("invalid_enum:health_status", uid)
            else:
                health_c[health] += 1
                if exercise in ("规律运动(每周1-3次)", "运动达人(每周4次以上)"):
                    hi_ex_total += 1
                    if health == "健康":
                        hi_ex_healthy += 1
                elif exercise == "从不运动":
                    no_ex_total += 1
                    if health == "健康":
                        no_ex_healthy += 1

        # Interests, pets & family_view 3-way consistency
        hobbies = p.get("hobbies")
        if hobbies is not None:
            non_null_hobbies += 1
            hobbies_set.add(hobbies)
            if len(hobbies) > 200:
                flag("hobbies_too_long", uid)

        pets = p.get("pets")
        fv = p.get("family_view")
        if pets is not None:
            if not isinstance(pets, list) or not pets or not set(pets).issubset(set(dicts["pets"])):
                flag("invalid_enum_or_type:pets", uid)
            else:
                if (set(pets) & POSITIVE_PETS) and (set(pets) & NEGATIVE_PETS):
                    flag("pets_self_contradiction", uid)
        if fv is not None and fv not in dicts["family_view"]:
            flag("invalid_enum:family_view", uid)
        if fv in ("丁克主义/不要孩子", "希望丁宠(只养宠物)") and off not in (None, "无子女"):
            flag("dink_with_offspring_contradiction", uid)
        if fv == "希望丁宠(只养宠物)" and isinstance(pets, list) and (set(pets) & NEGATIVE_PETS):
            flag("pet_dink_hates_pets_contradiction", uid)

        # Relationship history & partner preference
        rh = p.get("relationship_history")
        if isinstance(rh, dict):
            rc = rh.get("relationship_count", -1)
            lsm = rh.get("longest_single_months", -1)
            if not (0 <= rc <= 20 and 0 <= lsm <= 120):
                flag("relationship_history_out_of_range", uid)
            if ms in ("已婚", "离异单身", "丧偶单身", "恋爱中/有伴侣") and rc < 1:
                flag("marital_without_relationship", uid)
            if isinstance(age, int) and age <= 20 and rc >= 4:
                flag("age_relationship_count_implausible", uid)

        pp = p.get("partner_preference")
        if isinstance(pp, dict):
            pref = pp.get("preferred", {})
            ar = pref.get("age_range", [0, 0])
            hr = pref.get("height_range_cm", [0, 0])
            if ar[0] > ar[1] or hr[0] > hr[1]:
                flag("partner_preference_inverted_range", uid)

    def pct(n: int, denom: int) -> float:
        return round((n / denom) * 100.0, 2) if denom > 0 else 0.0

    report: Dict[str, Any] = {
        "total_records": total,
        "total_violations": sum(violations.values()),
        "passed": sum(violations.values()) == 0 and total > 0,
        "violations": dict(violations),
        "violation_samples": violation_samples,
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
            "cn_pct": pct(country_c.get("CN", 0), total),
            "han_pct": pct(eth_c.get("汉族", 0), sum(eth_c.values())),
            "city_tier_pct": {k: pct(v, total) for k, v in tier_c.most_common()},
            "education_pct": {k: pct(v, total) for k, v in edu_c.most_common()},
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
            "healthy_pct_regular_exercise": pct(hi_ex_healthy, hi_ex_total),
            "healthy_pct_no_exercise": pct(no_ex_healthy, no_ex_total),
        },
        "missingness_pct": {
            k: pct(v, total) for k, v in sorted(null_counts.items()) if v > 0
        },
    }
    return report


def render_markdown_report(report: Dict[str, Any], source_label: str) -> str:
    status = "PASS (0 violations)" if report["passed"] else f"FAIL ({report['total_violations']} violations)"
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
        "",
        "## 1. Hard Consistency & Schema Violations",
        "",
    ]
    if not report["violations"]:
        lines.append("No schema or cross-field logical violations detected.")
    else:
        lines.append("| Rule | Count | Sample IDs |")
        lines.append("| :--- | :---: | :--- |")
        for rule, cnt in sorted(report["violations"].items()):
            samples = ", ".join(report["violation_samples"].get(rule, []))
            lines.append(f"| `{rule}` | {cnt} | {samples} |")

    lines.extend([
        "",
        "## 2. 2020 Baseline Demographic & Health Summary",
        "",
        "| Metric | Observed Value | 2020 Reference Anchor |",
        "| :--- | :--- | :--- |",
        f"| Gender Split | {dm['gender_pct']} | 全国 男 51.24% / 女 48.76% |",
        f"| Age (Mean / Median / Range) | {dm['age_mean']} / {dm['age_median']} / {dm['age_min_max']} | 范围 [18, 100] |",
        f"| Han Ethnicity Share | {dm['han_pct']}% | 七普 91.11% |",
        f"| Mainland China (`CN`) Share | {dm['cn_pct']}% | 96%–100% |",
        f"| Male / Female Mean Height | {eh['male_height_mean_cm']} cm / {eh['female_height_mean_cm']} cm | 卫健委 169.7 / 158.0 cm |",
        f"| Male / Female Mean Weight | {eh['male_weight_mean_kg']} kg / {eh['female_weight_mean_kg']} kg | 卫健委 69.6 / 59.0 kg |",
        f"| Male / Female Smoking Rate | {eh['male_smoking_pct']}% / {eh['female_smoking_pct']}% | 疾控 50.5% / 2.1% (全国) |",
        f"| Healthy Rate (Regular vs No Exercise) | {eh['healthy_pct_regular_exercise']}% vs {eh['healthy_pct_no_exercise']}% | 运动显著正向保护 |",
        f"| Annual Income (Median / Mean) | ¥{eh['annual_income_median_cny']:,} / ¥{eh['annual_income_mean_cny']:,} | 城镇私营 ¥57.7k / 非私营 ¥97.4k |",
        f"| Top 5 Industries | {dm['top_5_industries_pct']} | 按预设口径区分 |",
        f"| Education Distribution | {dm['education_pct']} | 按预设口径区分 |",
        f"| City Tier Distribution | {dm['city_tier_pct']} | 含一至五线及海外 |",
    ])
    if report["missingness_pct"]:
        lines.extend(["", "## 3. Optional Field Missingness (%)", "", f"`{report['missingness_pct']}`"])
    lines.append("")
    return "\n".join(lines)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate DateGen dating profile datasets and generate 2020 baseline quality reports."
    )
    parser.add_argument("input", type=str, help="Path to a .json/.jsonl/.csv file or directory of shards")
    parser.add_argument("--dicts-dir", type=str, default=None, help="Path to dicts/ directory")
    parser.add_argument("--report-md", type=str, default=None, help="Optional path to write Markdown Data Card report")
    parser.add_argument("--report-json", type=str, default=None, help="Optional path to write JSON audit report")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    base_dir = Path(__file__).resolve().parent.parent
    dicts_dir = Path(args.dicts_dir) if args.dicts_dir else base_dir / "dicts"
    target = Path(args.input)

    files = collect_input_files(target)
    dicts = load_dicts(dicts_dir)

    def stream_all() -> Iterator[Dict[str, Any]]:
        for fp in files:
            yield from iter_records_from_file(fp)

    report = audit_records(stream_all(), dicts)
    md = render_markdown_report(report, source_label=target.name)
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
