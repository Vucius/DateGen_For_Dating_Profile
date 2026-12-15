# SPDX-License-Identifier: MIT
"""
DateGen shared rules: single source of truth for constants and cross-field constraints
used by BOTH `generate_profiles.py` (to generate) and `validate_dataset.py` (to audit).

Keeping these in one module guarantees that the generator and the validator can never
silently drift apart (e.g. the credit-score/rating mapping or education minimum ages).
"""

from __future__ import annotations

from typing import Dict, FrozenSet, Optional, Tuple

BASELINE_YEAR = 2020

EDUCATION_ORDER = ("高中及以下", "大专", "本科", "硕士", "博士")

# Minimum age (in the 2020 baseline) at which a degree can plausibly be *completed*
# in Mainland China: high school ~18, 3-yr junior college ~20-21, 4-yr bachelor ~21-22,
# master ~23-24, doctorate ~26+. Using the earliest plausible completion age.
EDUCATION_MIN_AGE: Dict[str, int] = {
    "高中及以下": 18,
    "大专": 20,
    "本科": 21,
    "硕士": 23,
    "博士": 26,
}

# Legal minimum marriage age (Civil Code Art. 1047)
LEGAL_MARRIAGE_AGE: Dict[str, int] = {"男": 22, "女": 20}

# Credit rating -> admissible Sesame-style score interval (inclusive)
CREDIT_SCORE_RANGES: Dict[str, Tuple[int, int]] = {
    "征信优秀/无逾期": (720, 860),
    "征信较好": (660, 730),
    "征信一般": (580, 660),
    "有少许逾期已还清": (550, 630),
    "有严重逾期/黑名单": (350, 540),
}

POSITIVE_PETS: FrozenSet[str] = frozenset({"喜欢猫", "喜欢狗", "猫狗双全"})
NEGATIVE_PETS: FrozenSet[str] = frozenset({"不喜欢宠物", "对宠物过敏"})

# Exactly one "primary" diet must be present; allergy is an optional add-on.
PRIMARY_DIETS: FrozenSet[str] = frozenset({"荤素均沾", "素食主义", "清真饮食"})

# distance_tolerance -> partner_preference.preferred.location_scope (deterministic)
LOCATION_SCOPE_MAP: Dict[str, str] = {
    "仅同城同区": "同城同区",
    "接受同城跨区": "同城",
    "接受周边城市/同省": "同省或周边城市",
    "接受全国异地": "不限城市（全国）",
    "接受全球异国": "不限地域",
}
LOCATION_SCOPE_UNSPECIFIED = "未说明"

# distance_tolerance values that presuppose a Mainland China admin hierarchy
DOMESTIC_ONLY_DISTANCE: FrozenSet[str] = frozenset({"仅同城同区", "接受周边城市/同省", "接受全国异地"})
OVERSEAS_DISTANCE_OPTIONS: Tuple[str, ...] = ("接受同城跨区", "接受全球异国")

PARTNERED_STATUSES: FrozenSet[str] = frozenset({"已婚", "离异单身", "丧偶单身", "恋爱中/有伴侣"})
CURRENTLY_PARTNERED: FrozenSet[str] = frozenset({"已婚", "恋爱中/有伴侣"})

# Industries gated by age (statutory retirement / minimum professional entry age)
CIVIL_SERVICE_MAX_AGE = 59          # 公务员/公共服务: statutory retirement (60M / 55-60F)
PROFESSIONAL_MIN_AGE = 21           # 公务员/医疗 require completed post-secondary training
YOUNG_PROFESSIONAL_GATED = frozenset({"公务员/公共服务", "医疗/健康/生物"})

# ---------------------------------------------------------------------------
# Free-text semantic keyword sets (used for generator filtering and validator warnings)
# ---------------------------------------------------------------------------
ALCOHOL_KEYWORDS: Tuple[str, ...] = ("酒",)
MEAT_KEYWORDS: Tuple[str, ...] = ("烧烤", "靓汤", "烧鸟", "火锅")
EXERCISE_KEYWORDS: Tuple[str, ...] = (
    "徒步", "夜跑", "慢跑", "羽毛球", "撸铁", "骑行", "游泳", "滑雪", "攀岩", "网球",
    "篮球", "帕梅拉", "瑜伽", "乒乓球", "马拉松", "桨板", "皮划艇", "街舞", "爵士舞",
    "尊巴", "拉丁舞",
)
# Activities implausible for older cohorts in the 2020 baseline (applied at age >= 50)
YOUTH_CULTURE_KEYWORDS: Tuple[str, ...] = (
    "开黑", "漫展", "高达手办", "二次元", "电竞", "王者荣耀", "LOL", "音游",
    "白金奖杯", "剧本杀", "密室逃脱", "帕梅拉", "Livehouse", "街舞", "网红甜品",
    "动森", "追番",
)
YOUTH_CULTURE_MIN_AGE = 50
# High-intensity sports implausible for the elderly (applied at age >= 65)
INTENSE_SPORT_KEYWORDS: Tuple[str, ...] = ("马拉松", "攀岩", "滑雪", "撸铁", "桨板", "皮划艇")
INTENSE_SPORT_MAX_AGE = 64
# Phrases presupposing current employment
WORKING_PHRASES: Tuple[str, ...] = ("工作之余", "下班后", "工作之外")


def contains_any(text: Optional[str], keywords: Tuple[str, ...]) -> bool:
    return bool(text) and any(k in text for k in keywords)


def income_to_bracket(annual_income: int) -> str:
    if annual_income < 100_000:
        return "10万以下"
    if annual_income < 200_000:
        return "10-20万"
    if annual_income < 300_000:
        return "20-30万"
    if annual_income < 500_000:
        return "30-50万"
    return "50万以上"


def adult_months(age: int) -> int:
    """Months elapsed since turning 18 (2020 baseline)."""
    return max(0, (age - 18) * 12)


def is_int(x: object) -> bool:
    """Strict integer check (Python bool is a subclass of int)."""
    return isinstance(x, int) and not isinstance(x, bool)
