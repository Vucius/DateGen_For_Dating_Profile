#!/usr/bin/env python3
"""
DateGen For Dating Profile - Simulated Dating Profile Dataset Generator (2020 Baseline).

Generates realistic, cross-field consistent simulated dating profile datasets grounded in
2020 Mainland China demographic, socioeconomic, health, and behavioral statistics archived
in `range_references/Archive/` and standardized vocabularies in `dicts/`.

Zero third-party dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


BASELINE_YEAR = 2020
VALID_PRESETS = ("urban_dating", "tier1_elite", "general_population")

# 10 minority groups traditionally associated with Islam in China
MUSLIM_ETHNIC_GROUPS = {
    "回族", "维吾尔族", "哈萨克族", "东乡族", "柯尔克孜族",
    "撒拉族", "塔吉克族", "乌孜别克族", "保安族", "塔塔尔族",
}

# Province-specific minority affinity hints (for realistic regional ethnicity sampling)
PROVINCE_ETHNIC_HINTS: Dict[str, List[Tuple[str, float]]] = {
    "广西壮族自治区": [("壮族", 0.31), ("瑶族", 0.03), ("苗族", 0.01)],
    "新疆维吾尔自治区": [("维吾尔族", 0.44), ("哈萨克族", 0.06), ("回族", 0.04)],
    "宁夏回族自治区": [("回族", 0.35)],
    "西藏自治区": [("藏族", 0.86)],
    "内蒙古自治区": [("蒙古族", 0.17), ("满族", 0.02)],
    "云南省": [("彝族", 0.11), ("哈尼族", 0.035), ("白族", 0.04), ("傣族", 0.025), ("壮族", 0.025)],
    "贵州省": [("苗族", 0.11), ("布依族", 0.07), ("侗族", 0.04), ("土家族", 0.04), ("彝族", 0.025), ("仡佬族", 0.015)],
    "青海省": [("藏族", 0.24), ("回族", 0.15), ("土族", 0.035), ("撒拉族", 0.02)],
    "辽宁省": [("满族", 0.12), ("蒙古族", 0.015), ("朝鲜族", 0.006)],
    "吉林省": [("朝鲜族", 0.04), ("满族", 0.035)],
    "湖南省": [("土家族", 0.04), ("苗族", 0.03), ("侗族", 0.013)],
    "四川省": [("彝族", 0.035), ("藏族", 0.02)],
}

# 2020 industry median annual wage anchors (CNY, aligned with NBS 2020 private/non-private wages)
INDUSTRY_INCOME_ANCHOR_CNY: Dict[str, Tuple[float, float]] = {
    "互联网/IT": (155_000, 0.55),
    "金融/银行/投资": (140_000, 0.58),
    "教育/科研": (105_000, 0.45),
    "医疗/健康/生物": (115_000, 0.50),
    "公务员/公共服务": (100_000, 0.35),
    "媒体/广告/艺术": (100_000, 0.55),
    "建筑/房地产": (95_000, 0.55),
    "消费品/零售": (75_000, 0.48),
    "传统制造/工业": (80_000, 0.42),
    "交通/物流/仓储": (78_000, 0.42),
    "餐饮/旅游/服务业": (58_000, 0.45),
    "学生": (12_000, 0.60),
    "自由职业": (95_000, 0.72),
    "其他": (72_000, 0.50),
}

TIER_INCOME_MULTIPLIER: Dict[str, float] = {
    "一线": 1.48,
    "新一线": 1.15,
    "二线": 0.96,
    "三线": 0.80,
    "四线": 0.70,
    "五线": 0.65,
}

EDUCATION_ORDER = ["高中及以下", "大专", "本科", "硕士", "博士"]
EDUCATION_INCOME_MULTIPLIER: Dict[str, float] = {
    "高中及以下": 0.72,
    "大专": 0.86,
    "本科": 1.05,
    "硕士": 1.32,
    "博士": 1.55,
}

# MBTI non-uniform weights from range_references/Archive/中国人群MBTI人格类型分布与网络画像报告.md
MBTI_WEIGHTS: Dict[str, float] = {
    "INFP": 0.11, "ENFP": 0.09, "ISFJ": 0.08, "ESFJ": 0.08,
    "INFJ": 0.07, "INTP": 0.07, "ISFP": 0.06, "ISTJ": 0.06,
    "ENFJ": 0.06, "ESTJ": 0.05, "INTJ": 0.04, "ENTP": 0.04,
    "ISTP": 0.04, "ESTP": 0.03, "ESFP": 0.03, "ENTJ": 0.03,
}

HOBBY_PHRASES_BY_TAG: Dict[str, List[str]] = {
    "户外运动": ["周末徒步爬山", "城市夜跑", "羽毛球约球", "健身房撸铁", "骑行露营", "游泳", "滑雪", "攀岩飞盘"],
    "动漫游戏": ["追番看日漫国漫", "Switch主机游戏", "Steam独立游戏", "偶尔和朋友开黑", "逛漫展", "拼高达手办"],
    "硬核科技": ["折腾数码外设", "摄影修图", "装机与硬件测评", "关注AI与航天科普", "写点小工具和开源项目", "无人机航拍"],
    "音乐舞蹈": ["看Livehouse和音乐节", "弹吉他唱歌", "练琴听黑胶", "周末K歌", "街舞或爵士舞练习", "听古典音乐会"],
    "文学阅读": ["看悬疑推理小说", "读历史传记和社科书", "逛独立书店", "写影评和读书笔记", "周末看展听话剧"],
    "美食烹饪": ["周末自己下厨做家常菜", "研究烘焙甜点", "手冲咖啡和咖啡馆探店", "打卡城市苍蝇馆子", "火锅烧烤爱好者", "品茶与微醺调酒"],
}

PARTNER_TRAIT_POOL = [
    "情绪稳定", "三观合拍", "有责任心", "沟通顺畅", "尊重彼此空间",
    "热爱生活", "真诚善良", "有上进心", "幽默风趣", "孝顺顾家",
]

# Fields marked Required=No in README.md (eligible for optional missingness when missing_rate > 0)
OPTIONAL_FIELDS = [
    "avatar", "race_ethnicity", "languages", "offspring", "credit_score", "credit_rating",
    "family_background", "height_cm", "weight_kg", "measurements_cm", "health_status",
    "travel_frequency", "social_frequency", "interest_tags", "hobbies", "music_pref",
    "movie_pref", "pets", "mbti", "attachment_style", "values_priority", "consumption_view",
    "family_view", "political_views", "emotional_needs", "relationship_history",
    "deal_breakers", "distance_tolerance", "willing_to_move", "partner_preference",
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _weighted_choice(rng: random.Random, items: Sequence[Any], weights: Sequence[float]) -> Any:
    return rng.choices(items, weights=weights, k=1)[0]


def _weighted_sample_without_replacement(
    rng: random.Random,
    items: Sequence[Any],
    weights: Sequence[float],
    k: int,
) -> List[Any]:
    """Plackett-Luce style weighted sampling without replacement."""
    pool_items = list(items)
    pool_weights = [max(0.0, float(w)) for w in weights]
    k = min(k, len(pool_items))
    result: List[Any] = []
    for _ in range(k):
        total = sum(pool_weights)
        if total <= 0:
            idx = rng.randrange(len(pool_items))
        else:
            r = rng.random() * total
            acc = 0.0
            idx = len(pool_items) - 1
            for i, w in enumerate(pool_weights):
                acc += w
                if r <= acc:
                    idx = i
                    break
        result.append(pool_items.pop(idx))
        pool_weights.pop(idx)
    return result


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


class DatingProfileGenerator:
    """Statistically grounded 2020 Mainland China dating profile generator."""

    def __init__(
        self,
        dicts_dir: Optional[Path] = None,
        preset: str = "urban_dating",
        seed: Optional[int] = None,
        avatar_mode: str = "empty",
        missing_rate: float = 0.0,
    ) -> None:
        if preset not in VALID_PRESETS:
            raise ValueError(f"Unsupported preset '{preset}'. Choose from {VALID_PRESETS}.")
        if avatar_mode not in ("empty", "placeholder"):
            raise ValueError("avatar_mode must be 'empty' or 'placeholder'.")
        if not (0.0 <= missing_rate <= 0.8):
            raise ValueError("missing_rate must be between 0.0 and 0.8.")

        self.base_dir = Path(__file__).resolve().parent.parent
        self.dicts_dir = Path(dicts_dir) if dicts_dir else self.base_dir / "dicts"
        self.preset = preset
        self.avatar_mode = avatar_mode
        self.missing_rate = missing_rate
        self.rng = random.Random(seed)

        self.dicts = self._load_all_dicts()
        self._prepare_region_indexes()

    def _load_all_dicts(self) -> Dict[str, Any]:
        loaded: Dict[str, Any] = {}
        for path in sorted(self.dicts_dir.glob("*.json")):
            with path.open("r", encoding="utf-8") as f:
                loaded[path.stem] = json.load(f)
        required = {
            "gender", "sexual_orientation", "marital_status", "offspring", "industries",
            "income_brackets", "education", "health_status", "credit_rating", "mbti",
            "attachment_style", "emotional_needs", "deal_breakers", "values_priority",
            "consumption_view", "family_background", "family_view", "race_ethnicity",
            "religion", "smokes", "drinks", "alcohol_frequency", "drugs", "diet",
            "exercise", "travel_frequency", "social_frequency", "pets", "languages",
            "interest_tags", "music_pref", "movie_pref", "political_views",
            "distance_tolerance", "willing_to_move", "countries", "china_regions_2020",
            "chinese_names_pool",
        }
        missing = required - set(loaded.keys())
        if missing:
            raise FileNotFoundError(f"Missing required dictionary files in {self.dicts_dir}: {sorted(missing)}")
        return loaded

    def _prepare_region_indexes(self) -> None:
        regions = self.dicts["china_regions_2020"]
        self.provinces: List[Dict[str, Any]] = regions["provinces"]
        self.province_weights: List[float] = [p["pop_weight_2020"] for p in self.provinces]
        self.tier_cities: Dict[str, List[Tuple[Dict[str, Any], Dict[str, Any]]]] = {
            "一线": [], "新一线": [], "二线": [], "三线": [], "四线": [], "五线": [],
        }
        for prov in self.provinces:
            for city in prov["cities"]:
                tier = city.get("tier_2020", "三线")
                self.tier_cities.setdefault(tier, []).append((prov, city))

    # ------------------------------------------------------------------
    # Field Generators
    # ------------------------------------------------------------------
    def _gen_gender(self) -> str:
        if self.preset == "general_population":
            weights = [0.5124, 0.4876]
        elif self.preset == "tier1_elite":
            weights = [0.50, 0.50]
        else:
            weights = [0.54, 0.46]
        return _weighted_choice(self.rng, self.dicts["gender"], weights)

    def _gen_age_and_birthday(self) -> Tuple[int, str]:
        if self.preset == "general_population":
            brackets = [(18, 24), (25, 29), (30, 34), (35, 39), (40, 49), (50, 59), (60, 74), (75, 100)]
            weights = [0.10, 0.09, 0.12, 0.10, 0.20, 0.21, 0.14, 0.04]
        elif self.preset == "tier1_elite":
            brackets = [(18, 24), (25, 29), (30, 34), (35, 39), (40, 49), (50, 60)]
            weights = [0.14, 0.40, 0.28, 0.12, 0.05, 0.01]
        else:  # urban_dating
            brackets = [(18, 24), (25, 29), (30, 34), (35, 39), (40, 49), (50, 100)]
            weights = [0.24, 0.34, 0.22, 0.10, 0.07, 0.03]

        lo, hi = _weighted_choice(self.rng, brackets, weights)
        age = self.rng.randint(lo, hi)
        birth_year = int(_clamp(BASELINE_YEAR - age, 1920, 2002))
        age = BASELINE_YEAR - birth_year

        start = dt.date(birth_year, 1, 1)
        end = dt.date(birth_year, 12, 31)
        day_offset = self.rng.randint(0, (end - start).days)
        birthday = (start + dt.timedelta(days=day_offset)).isoformat()
        return age, birthday

    def _gen_name(self, gender: str, birth_year: int) -> str:
        pool = self.dicts["chinese_names_pool"]
        grp_weights = pool["surname_group_weights"]
        group = _weighted_choice(
            self.rng,
            ["top_10", "common_90", "rare", "compound"],
            [grp_weights["top_10"], grp_weights["common_90"], grp_weights["rare"], grp_weights["compound"]],
        )
        if group == "top_10":
            items = [x["surname"] for x in pool["surnames"]["top_10"]]
            weights = [x["weight"] for x in pool["surnames"]["top_10"]]
            surname = _weighted_choice(self.rng, items, weights)
        elif group == "compound":
            items = [x["surname"] for x in pool["surnames"]["compound"]]
            weights = [x["weight"] for x in pool["surnames"]["compound"]]
            surname = _weighted_choice(self.rng, items, weights)
        else:
            surname = self.rng.choice(pool["surnames"][group])

        if birth_year < 1980:
            cohort = "pre_1980"
            len_key = "default"
        elif birth_year < 1990:
            cohort = "1980s"
            len_key = "1980s_1990s"
        elif birth_year < 2000:
            cohort = "1990s"
            len_key = "1980s_1990s"
        else:
            cohort = "2000s"
            len_key = "2000s"

        lw = pool["given_name_length_weights"][len_key]
        name_len = int(_weighted_choice(self.rng, [1, 2, 3], [lw["1"], lw["2"], lw["3"]]))
        gender_pool = pool["given_names_by_cohort"][cohort][gender]

        if name_len == 1:
            given = self.rng.choice(gender_pool["single"])
        elif name_len == 2:
            if self.rng.random() < 0.65:
                given = self.rng.choice(gender_pool["double"])
            else:
                c1 = self.rng.choice(gender_pool["single"])
                c2 = self.rng.choice(gender_pool["single"])
                given = c1 + c2
        else:
            # 3-char given name (rare ~1%)
            given = self.rng.choice(gender_pool["double"]) + self.rng.choice(gender_pool["single"])

        full_name = surname + given
        return full_name[:50]

    def _gen_sexual_orientation(self) -> str:
        if self.preset == "tier1_elite":
            weights = [0.92, 0.045, 0.035]
        elif self.preset == "urban_dating":
            weights = [0.935, 0.038, 0.027]
        else:
            weights = [0.95, 0.03, 0.02]
        return _weighted_choice(self.rng, self.dicts["sexual_orientation"], weights)

    def _gen_country(self) -> str:
        c_list = self.dicts["countries"]["countries"]
        if self.preset == "general_population":
            return "CN"
        codes = [x["code"] for x in c_list]
        weights = [x["default_weight"] for x in c_list]
        return _weighted_choice(self.rng, codes, weights)

    def _format_location(self, prov: Dict[str, Any], city: Dict[str, Any]) -> Dict[str, str]:
        dist = self.rng.choice(city["districts"])
        if prov["name"] == city["name"]:
            full_name = f"{prov['name']}-{dist['name']}"
        else:
            full_name = f"{prov['name']}-{city['name']}-{dist['name']}"
        return {
            "province_code": prov["code"],
            "province": prov["name"],
            "city_code": city["code"],
            "city": city["name"],
            "district_code": dist["code"],
            "district": dist["name"],
            "tier_2020": city.get("tier_2020", "三线"),
            "full_name": full_name,
        }

    def _gen_locations(self) -> Tuple[Dict[str, str], Dict[str, str]]:
        # Hukou follows 2020 provincial population shares
        hukou_prov = _weighted_choice(self.rng, self.provinces, self.province_weights)
        hukou_city = self.rng.choice(hukou_prov["cities"])
        hukou_loc = self._format_location(hukou_prov, hukou_city)

        # Current location reflects 2020 migration / urbanization
        if self.preset == "tier1_elite":
            # Heavily concentrated in Tier-1 & New Tier-1
            target_tier = _weighted_choice(self.rng, ["一线", "新一线", "二线"], [0.52, 0.36, 0.12])
            if hukou_city.get("tier_2020") == target_tier and self.rng.random() < 0.45:
                cur_loc = self._format_location(hukou_prov, hukou_city)
            else:
                cur_prov, cur_city = self.rng.choice(self.tier_cities[target_tier])
                cur_loc = self._format_location(cur_prov, cur_city)
            return hukou_loc, cur_loc

        if self.preset == "general_population":
            same_city_p, intra_prov_p = 0.70, 0.18
        else:  # urban_dating
            same_city_p, intra_prov_p = 0.55, 0.25

        r = self.rng.random()
        if r < same_city_p:
            cur_loc = self._format_location(hukou_prov, hukou_city)
        elif r < same_city_p + intra_prov_p and len(hukou_prov["cities"]) > 1:
            # Move within province, preferring higher-tier cities
            tier_rank = {"一线": 5.0, "新一线": 4.0, "二线": 3.0, "三线": 1.5, "四线": 1.0, "五线": 0.8}
            c_weights = [tier_rank.get(c.get("tier_2020", "三线"), 1.0) for c in hukou_prov["cities"]]
            cur_city = _weighted_choice(self.rng, hukou_prov["cities"], c_weights)
            cur_loc = self._format_location(hukou_prov, cur_city)
        else:
            # Inter-provincial migration gravitates toward Tier-1 / New Tier-1 / Tier-2
            target_tier = _weighted_choice(self.rng, ["一线", "新一线", "二线"], [0.35, 0.42, 0.23])
            cur_prov, cur_city = self.rng.choice(self.tier_cities[target_tier])
            cur_loc = self._format_location(cur_prov, cur_city)

        return hukou_loc, cur_loc

    def _gen_ethnicity(self, hukou_province: str) -> str:
        groups = self.dicts["race_ethnicity"]["chinese_ethnic_groups"]
        hints = PROVINCE_ETHNIC_HINTS.get(hukou_province)
        if hints:
            minority_total = sum(p for _, p in hints)
            r = self.rng.random()
            if r < minority_total:
                eths = [e for e, _ in hints]
                wts = [p for _, p in hints]
                return _weighted_choice(self.rng, eths, wts)
            if r < minority_total + 0.01:
                return self.rng.choice(groups)
            return "汉族"

        # National baseline: 91.11% Han, 8.89% minorities
        if self.rng.random() < 0.945:
            return "汉族"
        top5 = ["壮族", "维吾尔族", "回族", "苗族", "满族"]
        if self.rng.random() < 0.55:
            return _weighted_choice(self.rng, top5, [0.30, 0.18, 0.18, 0.17, 0.17])
        others = [g for g in groups if g != "汉族" and g not in top5]
        return self.rng.choice(others)

    def _gen_education(self, age: int, city_tier: str) -> str:
        edu_opts = self.dicts["education"]  # ["高中及以下", "大专", "本科", "硕士", "博士"]
        if self.preset == "tier1_elite":
            weights = [0.03, 0.12, 0.55, 0.25, 0.05]
        elif self.preset == "general_population":
            if age >= 55:
                weights = [0.78, 0.13, 0.08, 0.008, 0.002]
            elif age >= 40:
                weights = [0.58, 0.20, 0.19, 0.025, 0.005]
            else:
                weights = [0.35, 0.26, 0.33, 0.052, 0.008]
        else:  # urban_dating
            if city_tier in ("一线", "新一线"):
                weights = [0.08, 0.20, 0.52, 0.17, 0.03]
            else:
                weights = [0.18, 0.28, 0.43, 0.095, 0.015]

        # Age constraints: realistic minimum ages for Master/PhD
        if age < 22:
            weights = [weights[0], weights[1], weights[2], 0.0, 0.0]
        elif age < 25:
            weights = [weights[0], weights[1], weights[2], weights[3], 0.0]
        return _weighted_choice(self.rng, edu_opts, weights)

    def _gen_languages(self, education: str, age: int, hukou_prov: str, cur_prov: str) -> List[str]:
        langs: List[str] = []
        if self.rng.random() < 0.985:
            langs.append("普通话")

        # English probability strongly linked to education & age
        edu_idx = EDUCATION_ORDER.index(education)
        eng_p = {0: 0.15, 1: 0.42, 2: 0.72, 3: 0.90, 4: 0.96}[edu_idx]
        if age > 45:
            eng_p *= 0.45
        if self.rng.random() < eng_p:
            langs.append("英语")

        # Cantonese regional linkage
        canton_p = 0.58 if ("广东省" in (hukou_prov, cur_prov) or "广西壮族自治区" in (hukou_prov, cur_prov)) else 0.04
        if self.rng.random() < canton_p:
            langs.append("粤语")

        if self.rng.random() < (0.15 if age <= 35 else 0.04):
            langs.append("日语")
        if self.rng.random() < (0.08 if age <= 35 else 0.02):
            langs.append("韩语")
        if self.rng.random() < 0.025:
            langs.append("德语")
        if self.rng.random() < 0.025:
            langs.append("法语")
        if self.rng.random() < 0.02:
            langs.append("其他")

        if not langs:
            langs.append("普通话")
        return langs

    def _gen_industry_and_income(
        self,
        age: int,
        education: str,
        city_tier: str,
    ) -> Tuple[str, int, str]:
        industries = self.dicts["industries"]
        base_weights = {
            "互联网/IT": 0.14, "金融/银行/投资": 0.09, "教育/科研": 0.09, "医疗/健康/生物": 0.07,
            "公务员/公共服务": 0.07, "媒体/广告/艺术": 0.05, "建筑/房地产": 0.06, "消费品/零售": 0.10,
            "传统制造/工业": 0.11, "交通/物流/仓储": 0.04, "餐饮/旅游/服务业": 0.08,
            "学生": 0.04, "自由职业": 0.04, "其他": 0.02,
        }
        if self.preset == "tier1_elite":
            base_weights["互联网/IT"] = 0.24
            base_weights["金融/银行/投资"] = 0.17
            base_weights["教育/科研"] = 0.12
            base_weights["医疗/健康/生物"] = 0.09
            base_weights["传统制造/工业"] = 0.05
            base_weights["餐饮/旅游/服务业"] = 0.03

        # Age & education gating for Student / Professional industries
        if age > 28 or (age > 24 and education in ("高中及以下", "大专", "本科")):
            base_weights["学生"] = 0.0
        elif age <= 21:
            base_weights["学生"] = 0.48
        if education == "博士":
            base_weights["教育/科研"] *= 3.5
            base_weights["医疗/健康/生物"] *= 2.0
            base_weights["互联网/IT"] *= 1.8
            base_weights["餐饮/旅游/服务业"] *= 0.1

        weights = [base_weights[ind] for ind in industries]
        industry = _weighted_choice(self.rng, industries, weights)

        # Income via log-normal anchored on 2020 NBS industry wage * tier * education * experience
        median_cny, sigma = INDUSTRY_INCOME_ANCHOR_CNY[industry]
        if industry == "学生":
            income = int(_clamp(round(self.rng.lognormvariate(math.log(12_000), 0.7), -2), 0, 35_000))
        else:
            tier_mult = TIER_INCOME_MULTIPLIER.get(city_tier, 0.85)
            edu_mult = EDUCATION_INCOME_MULTIPLIER[education]
            exp_years = max(0, age - 22)
            exp_mult = 1.0 + min(exp_years, 18) * 0.032
            if age > 55:
                exp_mult *= 0.82
            preset_mult = 1.18 if self.preset == "tier1_elite" else (0.78 if self.preset == "general_population" else 1.0)
            adj_median = median_cny * tier_mult * edu_mult * exp_mult * preset_mult
            raw = self.rng.lognormvariate(math.log(max(adj_median, 15_000)), sigma)
            income = int(_clamp(round(raw, -3), 0, 10_000_000))

        bracket = _income_to_bracket(income)
        return industry, income, bracket

    def _gen_marital_and_offspring(self, age: int, gender: str) -> Tuple[str, str]:
        # ["未婚单身", "离异单身", "丧偶单身", "恋爱中/有伴侣", "已婚"]
        statuses = self.dicts["marital_status"]
        if self.preset == "general_population":
            if age < 25:
                weights = [0.68, 0.01, 0.001, 0.16, 0.149]
            elif age < 30:
                weights = [0.34, 0.02, 0.002, 0.12, 0.518]
            elif age < 40:
                weights = [0.11, 0.035, 0.005, 0.04, 0.81]
            elif age < 60:
                weights = [0.03, 0.04, 0.03, 0.01, 0.89]
            else:
                weights = [0.015, 0.02, 0.24, 0.005, 0.72]
        else:
            # Dating profile scene
            if age < 25:
                weights = [0.91, 0.01, 0.001, 0.075, 0.004]
            elif age < 30:
                weights = [0.86, 0.06, 0.003, 0.062, 0.015]
            elif age < 36:
                weights = [0.74, 0.18, 0.01, 0.04, 0.03]
            elif age < 45:
                weights = [0.46, 0.42, 0.05, 0.03, 0.04]
            else:
                weights = [0.18, 0.52, 0.24, 0.02, 0.04]

        marital_status = _weighted_choice(self.rng, statuses, weights)

        # Conditional offspring ["无子女", "有子女且由我抚养", "有子女且对方抚养"]
        off_opts = self.dicts["offspring"]
        if marital_status in ("未婚单身", "恋爱中/有伴侣"):
            off_weights = [0.99, 0.007, 0.003]
        elif marital_status == "离异单身":
            off_weights = [0.44, 0.34, 0.22] if gender == "女" else [0.46, 0.26, 0.28]
        elif marital_status == "丧偶单身":
            off_weights = [0.25, 0.70, 0.05]
        else:  # 已婚
            off_weights = [0.25, 0.73, 0.02] if age >= 28 else [0.65, 0.34, 0.01]

        offspring = _weighted_choice(self.rng, off_opts, off_weights)
        return marital_status, offspring

    def _gen_credit(self, annual_income: int) -> Tuple[int, str]:
        # ["征信优秀/无逾期", "有少许逾期已还清", "有严重逾期/黑名单", "征信一般", "征信较好"]
        ratings = self.dicts["credit_rating"]
        if annual_income >= 200_000:
            weights = [0.54, 0.07, 0.01, 0.10, 0.28]
        else:
            weights = [0.40, 0.10, 0.02, 0.18, 0.30]
        rating = _weighted_choice(self.rng, ratings, weights)

        score_ranges = {
            "征信优秀/无逾期": (720, 860),
            "征信较好": (660, 730),
            "征信一般": (580, 660),
            "有少许逾期已还清": (550, 630),
            "有严重逾期/黑名单": (350, 540),
        }
        lo, hi = score_ranges[rating]
        mid = (lo + hi) / 2.0
        sd = (hi - lo) / 4.0
        score = int(_clamp(round(self.rng.gauss(mid, sd)), lo, hi))
        return score, rating

    def _gen_family_background(self, birth_year: int, city_tier: str) -> Dict[str, str]:
        fb = self.dicts["family_background"]
        # Urban 80s/90s have ~70% only-child rate
        if 1980 <= birth_year <= 2002 and city_tier in ("一线", "新一线", "二线"):
            only_p = 0.68
        elif 1980 <= birth_year <= 2002:
            only_p = 0.45
        else:
            only_p = 0.25
        sibling = _weighted_choice(self.rng, fb["sibling_status"], [only_p, 1.0 - only_p])
        ss_p = 0.82 if city_tier in ("一线", "新一线", "二线") else 0.64
        social_sec = _weighted_choice(self.rng, fb["parents_social_security"], [ss_p, 1.0 - ss_p])
        parents_rel = _weighted_choice(self.rng, fb["parents_relationship"], [0.82, 0.18])
        return {
            "sibling_status": sibling,
            "parents_social_security": social_sec,
            "parents_relationship": parents_rel,
        }

    def _gen_physical_and_health(self, gender: str, age: int) -> Tuple[int, int, List[int], str]:
        # Height & Weight grounded in 2020 Nutrition & Chronic Disease Report
        if gender == "男":
            height = int(_clamp(round(self.rng.gauss(169.7, 6.5)), 150, 200))
            bmi = _clamp(self.rng.gauss(23.5, 3.5), 16.5, 36.0)
            b_mu, w_mu, h_mu = 92.5, 81.2, 94.0
            b_sd, w_sd, h_sd = 6.8, 7.5, 5.5
            bmi_ref = 23.5
        else:
            height = int(_clamp(round(self.rng.gauss(158.0, 6.0)), 140, 185))
            bmi = _clamp(self.rng.gauss(22.0, 3.2), 15.8, 34.0)
            b_mu, w_mu, h_mu = 84.0, 71.5, 90.5
            b_sd, w_sd, h_sd = 5.5, 6.2, 5.2
            bmi_ref = 22.0

        weight = int(_clamp(round(bmi * (height / 100.0) ** 2), 30, 200))
        bmi_delta = bmi - bmi_ref
        bust = int(_clamp(round(self.rng.gauss(b_mu + bmi_delta * 1.4, b_sd * 0.75)), 60, 130))
        waist = int(_clamp(round(self.rng.gauss(w_mu + bmi_delta * 1.9, w_sd * 0.75)), 45, 120))
        hips = int(_clamp(round(self.rng.gauss(h_mu + bmi_delta * 1.3, h_sd * 0.75)), 70, 130))

        # Health status ["健康", "亚健康/有轻微慢性病", "有重大疾病/残疾"]
        if age < 35:
            h_weights = [0.34, 0.63, 0.03]
        elif age < 55:
            h_weights = [0.24, 0.71, 0.05]
        else:
            h_weights = [0.15, 0.74, 0.11]
        health = _weighted_choice(self.rng, self.dicts["health_status"], h_weights)
        return height, weight, [bust, waist, hips], health

    def _gen_religion_and_diet(self, ethnicity: str) -> Tuple[str, List[str]]:
        # ["无宗教/无神论者", "佛教", "基督教/天主教", "伊斯兰教", "道教", "其他宗教"]
        rel_opts = self.dicts["religion"]
        if ethnicity in MUSLIM_ETHNIC_GROUPS:
            rel_weights = [0.12, 0.005, 0.005, 0.86, 0.005, 0.005]
        elif ethnicity == "藏族":
            rel_weights = [0.18, 0.80, 0.005, 0.005, 0.005, 0.005]
        else:
            rel_weights = [0.85, 0.09, 0.032, 0.003, 0.015, 0.01]
        religion = _weighted_choice(self.rng, rel_opts, rel_weights)

        # Diet ["荤素均沾", "素食主义", "清真饮食", "特定过敏/海鲜忌口"]
        diets: List[str] = []
        if religion == "伊斯兰教":
            main_diet = _weighted_choice(self.rng, ["清真饮食", "荤素均沾"], [0.92, 0.08])
        elif religion == "佛教":
            main_diet = _weighted_choice(self.rng, ["荤素均沾", "素食主义"], [0.86, 0.14])
        else:
            main_diet = _weighted_choice(self.rng, ["荤素均沾", "素食主义"], [0.97, 0.03])
        diets.append(main_diet)

        # Independent ~8.5% allergy overlay (CDC China self-reported 8-12%)
        if self.rng.random() < 0.085:
            diets.append("特定过敏/海鲜忌口")
        return religion, diets

    def _gen_habits(
        self,
        gender: str,
        annual_income: int,
        mbti: str,
    ) -> Dict[str, str]:
        # Smoking (strongly gender-correlated)
        if gender == "男":
            s_weights = [0.50, 0.18, 0.32] if self.preset == "general_population" else [0.65, 0.20, 0.15]
        else:
            s_weights = [0.96, 0.03, 0.01]
        smokes = _weighted_choice(self.rng, self.dicts["smokes"], s_weights)

        # Drinking & strictly consistent frequency
        if gender == "男":
            d_weights = [0.32, 0.52, 0.16]
        else:
            d_weights = [0.62, 0.35, 0.03]
        drinks = _weighted_choice(self.rng, self.dicts["drinks"], d_weights)

        if drinks == "从不饮酒":
            alcohol_freq = "从不"
        elif drinks == "偶尔饮/社交饮":
            alcohol_freq = _weighted_choice(self.rng, ["从不", "每月几次", "每周几次"], [0.02, 0.78, 0.20])
        else:
            alcohol_freq = _weighted_choice(self.rng, ["每月几次", "每周几次", "每天"], [0.10, 0.68, 0.22])

        drugs = _weighted_choice(self.rng, self.dicts["drugs"], [0.995, 0.004, 0.001])

        exercise = _weighted_choice(self.rng, self.dicts["exercise"], [0.13, 0.27, 0.38, 0.22])

        # Travel frequency (income-correlated)
        if annual_income >= 250_000:
            t_weights = [0.14, 0.46, 0.35, 0.05]
        elif annual_income >= 100_000:
            t_weights = [0.26, 0.51, 0.21, 0.02]
        else:
            t_weights = [0.42, 0.45, 0.12, 0.01]
        travel_freq = _weighted_choice(self.rng, self.dicts["travel_frequency"], t_weights)

        # Social frequency (MBTI E/I correlated)
        if mbti.startswith("E"):
            soc_weights = [0.18, 0.52, 0.30]
        else:
            soc_weights = [0.46, 0.46, 0.08]
        social_freq = _weighted_choice(self.rng, self.dicts["social_frequency"], soc_weights)

        return {
            "smokes": smokes,
            "drinks": drinks,
            "alcohol_frequency": alcohol_freq,
            "drugs": drugs,
            "exercise": exercise,
            "travel_frequency": travel_freq,
            "social_frequency": social_freq,
        }

    def _gen_interests(
        self,
        gender: str,
        age: int,
        industry: str,
        exercise: str,
    ) -> Dict[str, Any]:
        # ["户外运动", "动漫游戏", "硬核科技", "音乐舞蹈", "文学阅读", "美食烹饪"]
        tags_opts = self.dicts["interest_tags"]
        tag_weights = [0.42, 0.40, 0.24, 0.46, 0.36, 0.58]
        if exercise in ("规律运动(每周1-3次)", "运动达人(每周4次以上)"):
            tag_weights[0] *= 1.5
        if gender == "男":
            tag_weights[1] *= 1.25
            tag_weights[2] *= 1.6
        else:
            tag_weights[3] *= 1.2
            tag_weights[4] *= 1.2
        if industry == "互联网/IT":
            tag_weights[2] *= 1.8
        if age > 40:
            tag_weights[1] *= 0.35

        k_tags = self.rng.randint(2, 4)
        interest_tags = _weighted_sample_without_replacement(self.rng, tags_opts, tag_weights, k_tags)

        # Synthesize free-text hobbies (<=200 chars)
        phrases: List[str] = []
        for tag in interest_tags:
            phrases.append(self.rng.choice(HOBBY_PHRASES_BY_TAG[tag]))
        if len(phrases) >= 3:
            templates = [
                f"平时喜欢{phrases[0]}、{phrases[1]}，周末有空会去{phrases[2]}。",
                f"业余时间偏爱{phrases[0]}、{phrases[1]}，休息日经常{phrases[2]}，希望能找到同频搭子。",
            ]
            hobbies = self.rng.choice(templates)
        else:
            hobbies = f"平时喜欢{phrases[0]}，周末经常{phrases[1]}。"
        hobbies = hobbies[:200]

        # Music prefs (1-3)
        music_opts = self.dicts["music_pref"]
        music_w = [0.58, 0.36, 0.22, 0.24, 0.20, 0.28, 0.14, 0.38]
        if gender == "男":
            music_w[2] *= 1.3
            music_w[4] *= 1.3
        music_pref = _weighted_sample_without_replacement(self.rng, music_opts, music_w, self.rng.randint(1, 3))

        # Movie prefs (1-3)
        movie_opts = self.dicts["movie_pref"]
        movie_w = [0.35, 0.40, 0.52, 0.48, 0.38, 0.16, 0.22]
        if gender == "男":
            movie_w[0] *= 1.3
            movie_w[4] *= 1.3
        else:
            movie_w[2] *= 1.25
        movie_pref = _weighted_sample_without_replacement(self.rng, movie_opts, movie_w, self.rng.randint(1, 3))

        pets = _weighted_choice(self.rng, self.dicts["pets"], [0.30, 0.28, 0.08, 0.29, 0.05])
        return {
            "interest_tags": interest_tags,
            "hobbies": hobbies,
            "music_pref": music_pref,
            "movie_pref": movie_pref,
            "pets": pets,
        }

    def _gen_psychology_and_values(self, annual_income: int) -> Dict[str, Any]:
        mbti_opts = self.dicts["mbti"]
        mbti_w = [MBTI_WEIGHTS[m] for m in mbti_opts]
        mbti = _weighted_choice(self.rng, mbti_opts, mbti_w)

        attachment_style = _weighted_choice(
            self.rng, self.dicts["attachment_style"], [0.44, 0.19, 0.16, 0.15, 0.06]
        )

        # Full 5-item permutation via Plackett-Luce
        val_opts = self.dicts["values_priority"]
        values_priority = _weighted_sample_without_replacement(
            self.rng, val_opts, [0.24, 0.26, 0.20, 0.16, 0.14], len(val_opts)
        )

        # Consumption view correlated with income
        if annual_income >= 300_000:
            c_weights = [0.10, 0.42, 0.36, 0.12]
        elif annual_income >= 100_000:
            c_weights = [0.14, 0.49, 0.32, 0.05]
        else:
            c_weights = [0.22, 0.50, 0.25, 0.03]
        consumption_view = _weighted_choice(self.rng, self.dicts["consumption_view"], c_weights)

        family_view = _weighted_choice(self.rng, self.dicts["family_view"], [0.45, 0.08, 0.12, 0.35])
        political_views = _weighted_choice(self.rng, self.dicts["political_views"], [0.65, 0.20, 0.15])
        return {
            "mbti": mbti,
            "attachment_style": attachment_style,
            "values_priority": values_priority,
            "consumption_view": consumption_view,
            "family_view": family_view,
            "political_views": political_views,
        }

    def _gen_relationship_orientation(
        self,
        age: int,
        gender: str,
        sexual_orientation: str,
        height_cm: int,
        education: str,
        marital_status: str,
        smokes: str,
        drinks: str,
        pets: str,
        family_view: str,
    ) -> Dict[str, Any]:
        # Emotional needs (1-3)
        en_opts = self.dicts["emotional_needs"]
        en_w = [0.62, 0.68, 0.54, 0.55 if age >= 30 else 0.40]
        emotional_needs = _weighted_sample_without_replacement(self.rng, en_opts, en_w, self.rng.randint(1, 3))

        # Relationship history consistent with age & marital_status
        if marital_status in ("离异单身", "丧偶单身", "恋爱中/有伴侣", "已婚"):
            rel_count = _weighted_choice(self.rng, [1, 2, 3, 4, 5, 6], [0.30, 0.34, 0.20, 0.09, 0.05, 0.02])
        else:
            if age <= 24:
                rel_count = _weighted_choice(self.rng, [0, 1, 2, 3, 4], [0.34, 0.36, 0.20, 0.07, 0.03])
            else:
                rel_count = _weighted_choice(self.rng, [0, 1, 2, 3, 4, 5, 6, 8], [0.16, 0.26, 0.28, 0.15, 0.08, 0.04, 0.02, 0.01])

        max_possible_months = min(120, max(0, (age - 18) * 12))
        if rel_count == 0:
            longest_single = max_possible_months
        else:
            band = _weighted_choice(self.rng, [(0, 12), (13, 36), (37, 72), (73, 120)], [0.28, 0.34, 0.26, 0.12])
            lo_m = min(band[0], max_possible_months)
            hi_m = min(band[1], max_possible_months)
            longest_single = self.rng.randint(lo_m, max(lo_m, hi_m))

        relationship_history = {
            "relationship_count": rel_count,
            "longest_single_months": longest_single,
        }

        # Deal breakers (2-4 items)
        db_opts = self.dicts["deal_breakers"]
        db_w = [0.95, 0.93, 0.65, 0.58, 0.72]
        deal_breakers = _weighted_sample_without_replacement(self.rng, db_opts, db_w, self.rng.randint(2, 4))

        distance_tolerance = _weighted_choice(
            self.rng, self.dicts["distance_tolerance"], [0.28, 0.46, 0.18, 0.06, 0.02]
        )
        willing_to_move = _weighted_choice(
            self.rng, self.dicts["willing_to_move"], [0.10, 0.62, 0.28]
        )

        # Partner preference (preferred + forbidden) derived logically from self profile
        if gender == "男" and sexual_orientation == "异性恋":
            p_age_lo = max(18, age - self.rng.randint(4, 7))
            p_age_hi = min(100, age + self.rng.randint(1, 4))
            p_height_range = [self.rng.choice([155, 158, 160]), self.rng.choice([172, 175, 178])]
        elif gender == "女" and sexual_orientation == "异性恋":
            p_age_lo = max(18, age - self.rng.randint(1, 3))
            p_age_hi = min(100, age + self.rng.randint(4, 8))
            min_h = max(170, min(182, height_cm + self.rng.randint(8, 14)))
            p_height_range = [min_h, max(min_h + 10, 190)]
        else:
            p_age_lo = max(18, age - 5)
            p_age_hi = min(100, age + 5)
            p_height_range = [160, 188]

        edu_idx = EDUCATION_ORDER.index(education)
        min_edu_idx = max(0, edu_idx - (0 if self.rng.random() < 0.65 else 1))
        min_edu = EDUCATION_ORDER[min_edu_idx]

        loc_scope_map = {
            "仅同城同区": "同城同区",
            "接受同城跨区": "同城",
            "接受周边城市/同省": "同省或周边城市",
            "接受全国异地": "不限城市（全国）",
            "接受全球异国": "不限地域",
        }
        loc_scope = loc_scope_map[distance_tolerance]
        traits = self.rng.sample(PARTNER_TRAIT_POOL, k=self.rng.randint(2, 3))

        forbidden_smokes = ["经常吸烟"] if (smokes == "从不吸烟" and self.rng.random() < (0.72 if gender == "女" else 0.55)) else []
        forbidden_drinks = ["经常饮酒"] if (drinks == "从不饮酒" and self.rng.random() < 0.45) else []
        forbidden_family = []
        if family_view == "丁克主义/不要孩子" and self.rng.random() < 0.85:
            forbidden_family.append("传统顾家/渴望生子")
        elif family_view == "传统顾家/渴望生子" and self.rng.random() < 0.80:
            forbidden_family.append("丁克主义/不要孩子")

        forbidden_notes: List[str] = list(deal_breakers[:3])
        if forbidden_smokes:
            forbidden_notes.append("经常吸烟")
        if forbidden_drinks:
            forbidden_notes.append("酗酒")
        if pets in ("不喜欢宠物", "对宠物过敏") and self.rng.random() < 0.70:
            forbidden_notes.append("养大型或过多宠物")
        if forbidden_family:
            forbidden_notes.append(f"生育观冲突({forbidden_family[0]})")

        preferred_summary = (
            f"期望对方{p_age_lo}-{p_age_hi}岁、身高{p_height_range[0]}cm以上、{min_edu}及以上、"
            f"{loc_scope}，希望{'、'.join(traits)}。"
        )
        forbidden_summary = f"不接受{'、'.join(forbidden_notes)}。"

        partner_preference = {
            "preferred": {
                "age_range": [p_age_lo, p_age_hi],
                "height_range_cm": p_height_range,
                "min_education": min_edu,
                "location_scope": loc_scope,
                "traits": traits,
                "summary_text": preferred_summary,
            },
            "forbidden": {
                "deal_breakers": deal_breakers,
                "smokes": forbidden_smokes,
                "drinks": forbidden_drinks,
                "family_view_conflict": forbidden_family,
                "summary_text": forbidden_summary,
            },
        }

        return {
            "emotional_needs": emotional_needs,
            "relationship_history": relationship_history,
            "deal_breakers": deal_breakers,
            "distance_tolerance": distance_tolerance,
            "willing_to_move": willing_to_move,
            "partner_preference": partner_preference,
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def generate_one(self, idx: int) -> Dict[str, Any]:
        gender = self._gen_gender()
        age, birthday = self._gen_age_and_birthday()
        birth_year = int(birthday[:4])
        name = self._gen_name(gender, birth_year)
        sexual_orientation = self._gen_sexual_orientation()
        country = self._gen_country()
        hukou_loc, current_loc = self._gen_locations()
        avatar = (
            f"avatars/synthetic_{'male' if gender == '男' else 'female'}_{idx:06d}.png"
            if self.avatar_mode == "placeholder"
            else ""
        )
        ethnicity = self._gen_ethnicity(hukou_loc["province"])
        education = self._gen_education(age, current_loc["tier_2020"])
        languages = self._gen_languages(education, age, hukou_loc["province"], current_loc["province"])
        industry, annual_income, income_bracket = self._gen_industry_and_income(
            age, education, current_loc["tier_2020"]
        )
        marital_status, offspring = self._gen_marital_and_offspring(age, gender)
        credit_score, credit_rating = self._gen_credit(annual_income)
        family_background = self._gen_family_background(birth_year, hukou_loc["tier_2020"])
        height_cm, weight_kg, measurements_cm, health_status = self._gen_physical_and_health(gender, age)
        religion, diet = self._gen_religion_and_diet(ethnicity)
        psych = self._gen_psychology_and_values(annual_income)
        habits = self._gen_habits(gender, annual_income, psych["mbti"])
        interests = self._gen_interests(gender, age, industry, habits["exercise"])
        rel = self._gen_relationship_orientation(
            age=age,
            gender=gender,
            sexual_orientation=sexual_orientation,
            height_cm=height_cm,
            education=education,
            marital_status=marital_status,
            smokes=habits["smokes"],
            drinks=habits["drinks"],
            pets=interests["pets"],
            family_view=psych["family_view"],
        )

        profile: Dict[str, Any] = {
            "user_id": f"DG2020_{idx:06d}",
            # 1. Basic Profile
            "name": name,
            "gender": gender,
            "sexual_orientation": sexual_orientation,
            "age": age,
            "birthday": birthday,
            "country": country,
            "hukou_location": hukou_loc,
            "current_location": current_loc,
            "avatar": avatar,
            "race_ethnicity": ethnicity,
            "languages": languages,
            # 2. Socioeconomic
            "education": education,
            "industry": industry,
            "annual_income": annual_income,
            "income_bracket": income_bracket,
            "marital_status": marital_status,
            "offspring": offspring,
            "credit_score": credit_score,
            "credit_rating": credit_rating,
            "family_background": family_background,
            # 3. Physical & Health
            "height_cm": height_cm,
            "weight_kg": weight_kg,
            "measurements_cm": measurements_cm,
            "health_status": health_status,
            # 4. Lifestyle & Habits
            "smokes": habits["smokes"],
            "drinks": habits["drinks"],
            "alcohol_frequency": habits["alcohol_frequency"],
            "drugs": habits["drugs"],
            "diet": diet,
            "exercise": habits["exercise"],
            "travel_frequency": habits["travel_frequency"],
            "social_frequency": habits["social_frequency"],
            # 5. Interests & Hobbies
            "interest_tags": interests["interest_tags"],
            "hobbies": interests["hobbies"],
            "music_pref": interests["music_pref"],
            "movie_pref": interests["movie_pref"],
            "pets": interests["pets"],
            # 6. Values & Psychology
            "mbti": psych["mbti"],
            "attachment_style": psych["attachment_style"],
            "values_priority": psych["values_priority"],
            "consumption_view": psych["consumption_view"],
            "family_view": psych["family_view"],
            "religion": religion,
            "political_views": psych["political_views"],
            # 7. Relationship Orientation
            "emotional_needs": rel["emotional_needs"],
            "relationship_history": rel["relationship_history"],
            "deal_breakers": rel["deal_breakers"],
            "distance_tolerance": rel["distance_tolerance"],
            "willing_to_move": rel["willing_to_move"],
            "partner_preference": rel["partner_preference"],
        }

        # Apply optional missingness only to non-required fields
        if self.missing_rate > 0.0:
            for field in OPTIONAL_FIELDS:
                if field == "avatar":
                    continue
                if self.rng.random() < self.missing_rate:
                    profile[field] = None

        return profile

    def generate_many(self, count: int) -> List[Dict[str, Any]]:
        if count < 0:
            raise ValueError("count must be >= 0")
        return [self.generate_one(i) for i in range(1, count + 1)]


def save_json(profiles: List[Dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(profiles, f, ensure_ascii=False, indent=2)


def save_jsonl(profiles: List[Dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        for p in profiles:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")


def save_csv(profiles: List[Dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not profiles:
        output_path.write_text("", encoding="utf-8-sig")
        return
    fieldnames = list(profiles[0].keys())
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in profiles:
            row = {}
            for k, v in p.items():
                if isinstance(v, (dict, list)):
                    row[k] = json.dumps(v, ensure_ascii=False)
                elif v is None:
                    row[k] = ""
                else:
                    row[k] = v
            writer.writerow(row)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate 2020-baseline Mainland China simulated dating profile datasets."
    )
    parser.add_argument("-n", "--count", type=int, default=100, help="Number of profiles to generate (default: 100)")
    parser.add_argument(
        "--preset",
        choices=VALID_PRESETS,
        default="urban_dating",
        help="Sampling distribution preset (default: urban_dating)",
    )
    parser.add_argument(
        "--format",
        choices=("json", "jsonl", "csv", "all"),
        default="json",
        help="Output format (default: json)",
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default=None,
        help="Output file path (or directory when --format=all). Defaults to datasets/profiles_2020_<preset>.<ext>",
    )
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    parser.add_argument(
        "--avatar-mode",
        choices=("empty", "placeholder"),
        default="empty",
        help="Avatar field mode (default: empty)",
    )
    parser.add_argument(
        "--missing-rate",
        type=float,
        default=0.0,
        help="Optional field null rate in [0.0, 0.8] (default: 0.0)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    gen = DatingProfileGenerator(
        preset=args.preset,
        seed=args.seed,
        avatar_mode=args.avatar_mode,
        missing_rate=args.missing_rate,
    )
    profiles = gen.generate_many(args.count)

    datasets_dir = gen.base_dir / "datasets"
    stem = f"profiles_2020_{args.preset}"

    if args.format == "all":
        out_dir = Path(args.output) if args.output else datasets_dir
        save_json(profiles, out_dir / f"{stem}.json")
        save_jsonl(profiles, out_dir / f"{stem}.jsonl")
        save_csv(profiles, out_dir / f"{stem}.csv")
        print(f"Generated {len(profiles)} profiles ({args.preset}) -> {out_dir}/{stem}.{{json,jsonl,csv}}")
    else:
        ext = args.format
        out_path = Path(args.output) if args.output else datasets_dir / f"{stem}.{ext}"
        if ext == "json":
            save_json(profiles, out_path)
        elif ext == "jsonl":
            save_jsonl(profiles, out_path)
        else:
            save_csv(profiles, out_path)
        print(f"Generated {len(profiles)} profiles ({args.preset}) -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
