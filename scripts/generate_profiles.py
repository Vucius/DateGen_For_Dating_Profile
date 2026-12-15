#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
DateGen For Dating Profile - Simulated Dating Profile Dataset Generator (2020 Baseline).

Generates realistic, cross-field consistent simulated dating profile datasets grounded in
2020 Mainland China demographic, socioeconomic, health, and behavioral statistics archived
in `range_references/Archive/` and standardized vocabularies in `dicts/`.

Features:
- Zero third-party dependencies (Python 3.9+ standard library only)
- Strict logical constraints (legal marriage age, DINK/pet consistency, anatomical ratios,
  age-gated education & retirement, country-location coherence, grouped optional missingness)
- 2020 Census 56-ethnic-group long-tail weights, general-population GB/T 4754 industry weights,
  and multi-factor health linkage (age + BMI + exercise + smoking + drinking)
- Constant-memory streaming export (JSON, JSONL, CSV), sharding (--shard-size), and
  reproducible dataset splitting (--split train/val/test)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import platform
import random
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dategen_rules as R  # noqa: E402

GENERATOR_VERSION = "2.3.0"
BASELINE_YEAR = R.BASELINE_YEAR
VALID_PRESETS = ("urban_dating", "tier1_elite", "general_population")

# 10 minority groups traditionally associated with Islam in China
MUSLIM_ETHNIC_GROUPS = {
    "回族", "维吾尔族", "哈萨克族", "东乡族", "柯尔克孜族",
    "撒拉族", "塔吉克族", "乌孜别克族", "保安族", "塔塔尔族",
}

# Exact 2020 7th National Census populations for all 56 Chinese ethnic groups
# Source: 《中国人口普查年鉴-2020》表2-1 (excluding active military)
ETHNIC_2020_POP: Dict[str, int] = {
    "汉族": 1284446389,
    "壮族": 19568546,
    "维吾尔族": 11774538,
    "回族": 11377914,
    "苗族": 11067929,
    "满族": 10423303,
    "彝族": 9830327,
    "土家族": 9587732,
    "藏族": 7060731,
    "蒙古族": 6290204,
    "布依族": 3576752,
    "侗族": 3495993,
    "瑶族": 3309341,
    "白族": 2091543,
    "哈尼族": 1733166,
    "朝鲜族": 1702479,
    "黎族": 1605964,
    "哈萨克族": 1562518,
    "畲族": 1497281,
    "傣族": 1329585,
    "傈僳族": 772508,
    "东乡族": 727472,
    "仡佬族": 675400,
    "拉祜族": 498302,
    "佤族": 429709,
    "水族": 411847,
    "纳西族": 326295,
    "羌族": 308839,
    "土族": 289573,
    "仫佬族": 287975,
    "锡伯族": 190481,
    "柯尔克孜族": 186708,
    "撒拉族": 165153,
    "景颇族": 160271,
    "达斡尔族": 134737,
    "布朗族": 120496,
    "毛南族": 105749,
    "塔吉克族": 51069,
    "普米族": 44145,
    "阿昌族": 43879,
    "怒族": 37523,
    "鄂温克族": 34617,
    "京族": 33112,
    "基诺族": 23143,
    "德昂族": 20764,
    "保安族": 20436,
    "俄罗斯族": 16505,
    "裕固族": 14378,
    "乌孜别克族": 12370,
    "独龙族": 7426,
    "鄂伦春族": 6965,
    "门巴族": 6553,
    "赫哲族": 5373,
    "珞巴族": 3682,
    "塔塔尔族": 3556,
    "高山族": 3479,
}

# Province-specific minority affinity hints (calibrated so national Han share aligns with 91.11%)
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
    "海南省": [("黎族", 0.145), ("苗族", 0.008)],
    "甘肃省": [("回族", 0.05), ("东乡族", 0.025), ("藏族", 0.02)],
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
    "其他": (62_000, 0.52),
}

# 2020 7th Census national employment structure (GB/T 4754-2017 mapped to 14 categories)
GENERAL_POP_INDUSTRY_WEIGHTS: Dict[str, float] = {
    "其他": 0.210,           # Includes GB/T 4754 Category A (农林牧渔 20.6%)
    "传统制造/工业": 0.200,  # Categories C + B + D
    "消费品/零售": 0.150,    # Category F (批发零售 14.1%)
    "建筑/房地产": 0.130,    # Categories E (11.3%) + K
    "餐饮/旅游/服务业": 0.090,
    "交通/物流/仓储": 0.050,
    "教育/科研": 0.045,
    "公务员/公共服务": 0.035,
    "医疗/健康/生物": 0.025,
    "互联网/IT": 0.020,      # Category I (1.7%)
    "金融/银行/投资": 0.016, # Category J (1.5%)
    "媒体/广告/艺术": 0.012,
    "自由职业": 0.012,
    "学生": 0.005,
}

TIER_INCOME_MULTIPLIER: Dict[str, float] = {
    "海外": 1.65,
    "一线": 1.48,
    "新一线": 1.15,
    "二线": 0.96,
    "三线": 0.80,
    "四线": 0.70,
    "五线": 0.62,
}

EDUCATION_ORDER = list(R.EDUCATION_ORDER)
EDUCATION_INCOME_MULTIPLIER: Dict[str, float] = {
    "高中及以下": 0.72,
    "大专": 0.86,
    "本科": 1.05,
    "硕士": 1.32,
    "博士": 1.55,
}

# MBTI non-uniform weights from range_references/Archive/中国人群MBTI人格类型分布与网络画像报告.md
# The digest's suggested vector sums to 0.94; the values below are that vector normalized
# (w / 0.94, rounded to 4 d.p.) so the documented numbers equal the effective probabilities.
MBTI_WEIGHTS: Dict[str, float] = {
    "INFP": 0.1170, "ENFP": 0.0957, "ISFJ": 0.0851, "ESFJ": 0.0851,
    "INFJ": 0.0745, "INTP": 0.0745, "ISFP": 0.0638, "ISTJ": 0.0638,
    "ENFJ": 0.0638, "ESTJ": 0.0532, "INTJ": 0.0426, "ENTP": 0.0426,
    "ISTP": 0.0426, "ESTP": 0.0319, "ESFP": 0.0319, "ENTJ": 0.0319,
}

# 2020 7th Census adult (18+) age structure. 18-64 from 公报第五号 5-yr groups (18-19 = 2/5 of
# 15-19); 65+ from 《中国人口普查年鉴-2020》 5-yr groups (65-69: 74.01M, 70-74: 49.59M,
# 75-79: 31.24M, 80-84: 20.38M, 85-89: 10.83M, 90-94: 3.65M, 95-100: ~0.94M). Unit: 10k persons.
GENERAL_POP_AGE_BRACKETS: List[Tuple[Tuple[int, int], float]] = [
    ((18, 19), 2907.4), ((20, 24), 7494.2), ((25, 29), 9184.7), ((30, 34), 12414.5),
    ((35, 39), 9901.3), ((40, 44), 9295.5), ((45, 49), 11422.5), ((50, 54), 12116.4),
    ((55, 59), 10140.1), ((60, 64), 7332.9), ((65, 69), 7400.6), ((70, 74), 4959.0),
    ((75, 79), 3123.9), ((80, 84), 2038.3), ((85, 89), 1082.7), ((90, 94), 365.3),
    ((95, 100), 93.9),
]

# Proxy within-province city weights by 2020 commercial tier (三级·建模估算). The regions dict
# has no city-level census population, so larger-tier cities are up-weighted instead of
# uniform sampling (which over-represented small prefecture cities).
HUKOU_CITY_TIER_WEIGHT: Dict[str, float] = {
    "一线": 3.0, "新一线": 2.4, "二线": 1.8, "三线": 1.3, "四线": 1.0, "五线": 0.8,
}

# Male smoking relative risk by education (relative to 大专 = 1.0; 三级·建模估算 consistent
# with the documented inverse education gradient in Chinese adult tobacco surveys).
SMOKING_EDU_FACTOR: Dict[str, float] = {
    "高中及以下": 1.15, "大专": 1.0, "本科": 0.82, "硕士": 0.70, "博士": 0.62,
}

# Age-dependent BMI means (piecewise-linear knots; 三级·建模估算). Calibrated so that the
# general_population preset reproduces the 2020 nutrition report adult anchors: mean weight
# 69.6 kg (M) / 59.0 kg (F) and overweight 34.3% (24<=BMI<28) / obesity 16.4% (BMI>=28).
# A flat N(23.5, 3.4) / N(22.0, 3.0) BMI (the previous model) under-produced obesity (~6%) and
# female weight (-4.7 kg) because adult BMI rises steadily into the 50s-60s.
BMI_MEAN_KNOTS: Dict[str, List[Tuple[int, float]]] = {
    "男": [(18, 21.8), (25, 23.6), (35, 25.0), (45, 25.6), (55, 25.8), (65, 25.3), (75, 24.3), (90, 22.0)],
    "女": [(18, 20.6), (25, 21.9), (35, 23.5), (45, 24.7), (55, 25.6), (65, 25.7), (75, 25.0), (90, 22.8)],
}
BMI_LOG_SIGMA = 0.145

# Cohort height gradient (cm per year of age around the 18-44 anchor midpoint age 31.5); the
# 2000->2020 secular trend of the 20-24 group is +2.9 cm / +2.0 cm (国民体质监测 2000 vs 2020).
HEIGHT_COHORT_SLOPE_YOUNG: Dict[str, float] = {"男": 0.15, "女": 0.13}   # age <= 44
HEIGHT_COHORT_SLOPE_OLD: Dict[str, float] = {"男": 0.12, "女": 0.10}     # age > 44 (cohort + age loss)
HEIGHT_ANCHOR_MID_AGE = 31.5

# Gender pay gap multipliers applied on top of the industry/education/experience model. The ratio
# F/M = 0.84/1.06 ≈ 0.79 sits inside the 75%-82% range reported for urban workers around 2020
# (consulting / 人社 summaries; 三级·二手来源). The only official anchors are 2010 (第三期中国妇女社会地位调查:
# urban women earn 67.3%, rural 56% of men); the 2020 (第四期) bulletin does not publish a ratio. The
# pension gap is smaller (D, assumption). Multipliers are centred so the overall mean stays ~unchanged.
GENDER_INCOME_MULT: Dict[str, float] = {"男": 1.06, "女": 0.84}
GENDER_PENSION_MULT: Dict[str, float] = {"男": 1.05, "女": 0.88}

# Probability of being an only child by birth cohort *before* the one-child policy (1979/1980).
# Qualitative anchor only (policy history: pre-1980 cohorts are overwhelmingly non-only-children,
# "single digit" even in big cities); the numeric values are modelling assumptions (D).
ONLY_CHILD_P_PRE1970 = 0.03
ONLY_CHILD_P_1970S = {"urban": 0.08, "other": 0.04}

# Regional college+ (大专及以上) prevalence relative to the national figure (15.47 per 100 residents),
# from 七普公报(第六号) / 年鉴 per-100k table: 北京 41.98, 上海 33.87, 天津 26.94, 江苏 18.66, 浙江 16.99,
# 广东 15.70 (see range_references/Archive/2020年第七次全国人口普查_受教育程度与文化程度统计.md).
# Only these six provinces are census-anchored; the remaining 25 share one residual multiplier chosen
# at init so the national mean multiplier stays exactly 1 (三级·建模估算 for individual provinces).
PROVINCE_COLLEGE_RATIO_ANCHORS: Dict[str, float] = {
    "北京市": 41.98 / 15.47, "上海市": 33.87 / 15.47, "天津市": 26.94 / 15.47,
    "江苏省": 18.66 / 15.47, "浙江省": 16.99 / 15.47, "广东省": 15.70 / 15.47,
}

# Mandarin proficiency by age for the general_population preset (national 80.72%, 语委 2020),
# with an education modifier; (age upper bound, probability).
MANDARIN_BY_AGE: List[Tuple[int, float]] = [(24, 0.985), (34, 0.97), (44, 0.94), (54, 0.86), (64, 0.76), (200, 0.58)]
MANDARIN_EDU_FACTOR: Dict[str, float] = {"高中及以下": 0.93, "大专": 1.06, "本科": 1.10, "硕士": 1.12, "博士": 1.12}

HOBBY_PHRASES_BY_TAG: Dict[str, List[str]] = {
    "户外运动": [
        "周末徒步爬山", "城市夜跑", "羽毛球约球", "健身房撸铁", "骑行露营", "游泳",
        "滑雪", "攀岩飞盘", "打网球", "清晨慢跑", "约朋友打篮球", "居家帕梅拉跟练",
        "瑜伽普拉提", "郊野公园徒步", "周末乒乓球", "马拉松备赛", "划桨板皮划艇", "自驾看日出",
    ],
    "动漫游戏": [
        "追番看日漫国漫", "Switch主机游戏", "Steam独立游戏", "偶尔和朋友开黑", "逛漫展",
        "拼高达手办", "玩塞尔达和动森", "研究剧情向单机RPG", "线下桌游剧本杀", "收集二次元周边",
        "看电竞赛事直播", "打王者荣耀或LOL", "玩音游放松", "追连载漫画", "刷主机白金奖杯",
        "密室逃脱解谜", "玩策略模拟经营游戏", "收藏黑胶动漫原声",
    ],
    "硬核科技": [
        "折腾数码外设", "摄影修图", "装机与硬件测评", "关注AI与航天科普", "写点小工具和开源项目",
        "无人机航拍", "体验最新5G手机和智能穿戴", "捣鼓智能家居联动", "客制化机械键盘", "研究胶片相机",
        "看科技发布会与评测", "折腾NAS家庭影音库", "玩树莓派和极客小发明", "关注新能源与汽车评测",
        "学习数据分析与自动化脚本", "收藏Hi-Fi耳机", "研究3D打印手作", "关注天文观测",
    ],
    "音乐舞蹈": [
        "看Livehouse和音乐节", "弹吉他唱歌", "练琴听黑胶", "周末K歌", "街舞或爵士舞练习",
        "听古典音乐会", "收集独立乐队专辑", "练钢琴放松", "在网易云挖宝小众歌单", "去音乐剧现场",
        "学习尤克里里", "听民谣发呆", "周末跳尊巴燃脂", "参加合唱团排练", "研究电子合成器",
        "听爵士乐配晚风", "跟着节奏练拉丁舞", "自弹自唱录小样",
    ],
    "文学阅读": [
        "看悬疑推理小说", "读历史传记和社科书", "逛独立书店", "写影评和读书笔记", "周末看展听话剧",
        "读科幻经典作品", "看心理学与自我成长书籍", "参加线下读书沙龙", "逛博物馆和美术馆",
        "读散文诗集", "收集纸质书与藏书票", "听文化类播客", "写日记随笔", "研究中国近代史",
        "看先锋实验戏剧", "读侦探小说解谜", "逛旧书摊淘绝版书", "品茶看书度过午后",
    ],
    "美食烹饪": [
        "周末自己下厨做家常菜", "研究烘焙甜点", "手冲咖啡和咖啡馆探店", "打卡城市苍蝇馆子",
        "火锅烧烤爱好者", "品茶与微醺调酒", "研究减脂轻食餐", "跟着菜谱复刻川湘菜",
        "周末早起逛菜市场", "制作意面和日式料理", "精酿啤酒小酌", "测评网红甜品店",
        "煲养生老火靓汤", "搜罗各地特色小吃", "自制果茶和低糖蛋糕", "和朋友组局吃日料烧鸟",
        "学习红酒品鉴", "研究空气炸锅快手美食",
    ],
}

HOBBY_CLOSINGS = [
    "希望能找到同频搭子。",
    "有共同爱好的话会很聊得来。",
    "期待以后能一起解锁更多新鲜体验。",
    "生活节奏张弛有度，喜欢把平凡日子过得有趣。",
    "周末不宅的时候基本都在折腾这些。",
    "欢迎互相安利私藏好物和宝藏去处。",
    "",
]

PARTNER_TRAIT_POOL = [
    "情绪稳定", "三观合拍", "有责任心", "沟通顺畅", "尊重彼此空间",
    "热爱生活", "真诚善良", "有上进心", "幽默风趣", "孝顺顾家",
    "有同理心", "独立自主", "性格温和", "遇事能商量", "生活有仪式感",
]

# Optional fields eligible for nulling when missing_rate > 0.
# Strongly coupled fields are grouped so they drop together cleanly.
# NOTE: `offspring` is REQUIRED (data format specification.org lists no '空' option).
OPTIONAL_SINGLE_FIELDS = [
    "race_ethnicity", "languages", "family_background", "health_status",
    "diet", "travel_frequency", "social_frequency", "interest_tags", "hobbies",
    "music_pref", "movie_pref", "pets", "mbti", "attachment_style", "values_priority",
    "consumption_view", "family_view", "political_views", "emotional_needs",
    "relationship_history", "deal_breakers", "distance_tolerance", "willing_to_move",
    "partner_preference",
]

OPTIONAL_COUPLED_GROUPS: List[Tuple[str, ...]] = [
    ("credit_score", "credit_rating"),
    ("height_cm", "weight_kg", "measurements_cm"),
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _interp_knots(knots: Sequence[Tuple[int, float]], x: float) -> float:
    if x <= knots[0][0]:
        return knots[0][1]
    for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return knots[-1][1]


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


_income_to_bracket = R.income_to_bracket


class DatingProfileGenerator:
    """Statistically grounded 2020 Mainland China dating profile generator."""

    def __init__(
        self,
        dicts_dir: Optional[Path] = None,
        preset: str = "urban_dating",
        seed: Optional[int] = None,
        avatar_mode: str = "empty",
        missing_rate: float = 0.0,
        cn_only: bool = False,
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
        self.cn_only = cn_only
        self.rng = random.Random(seed)

        self.dicts = self._load_all_dicts()
        self._prepare_indexes()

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

    def _prepare_indexes(self) -> None:
        regions = self.dicts["china_regions_2020"]
        self.provinces: List[Dict[str, Any]] = regions["provinces"]
        # pop_weight_2020 sums to ~0.9984 (31 provinces exclude ~2M active military);
        # normalize explicitly so effective probabilities are exactly the documented shares.
        raw_pw = [float(p["pop_weight_2020"]) for p in self.provinces]
        pw_total = sum(raw_pw)
        self.province_weights: List[float] = [w / pw_total for w in raw_pw]
        anchored_mass = sum(
            w * PROVINCE_COLLEGE_RATIO_ANCHORS[p["name"]]
            for p, w in zip(self.provinces, self.province_weights) if p["name"] in PROVINCE_COLLEGE_RATIO_ANCHORS
        )
        anchored_weight = sum(
            w for p, w in zip(self.provinces, self.province_weights) if p["name"] in PROVINCE_COLLEGE_RATIO_ANCHORS
        )
        residual = (1.0 - anchored_mass) / max(1e-9, 1.0 - anchored_weight)
        self.college_ratio_by_province: Dict[str, float] = {
            p["name"]: PROVINCE_COLLEGE_RATIO_ANCHORS.get(p["name"], residual) for p in self.provinces
        }
        self.tier_cities: Dict[str, List[Tuple[Dict[str, Any], Dict[str, Any]]]] = {
            "一线": [], "新一线": [], "二线": [], "三线": [], "四线": [], "五线": [],
        }
        for prov in self.provinces:
            for city in prov["cities"]:
                tier = city.get("tier_2020", "三线")
                self.tier_cities.setdefault(tier, []).append((prov, city))

        self.country_by_code: Dict[str, Dict[str, Any]] = {
            c["code"]: c for c in self.dicts["countries"]["countries"]
        }

        # Exact 55-minority Census 2020 long-tail weights
        all_groups = self.dicts["race_ethnicity"]["chinese_ethnic_groups"]
        self.minority_groups: List[str] = [g for g in all_groups if g != "汉族"]
        self.minority_weights: List[float] = [float(ETHNIC_2020_POP.get(g, 1000)) for g in self.minority_groups]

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
        # Brackets are narrow enough that within-bracket uniform sampling does not distort
        # the tail (previous (75,100)/(50,100) uniform brackets made 99-year-olds as common
        # as 76-year-olds).
        if self.preset == "general_population":
            brackets = [b for b, _ in GENERAL_POP_AGE_BRACKETS]
            weights = [w for _, w in GENERAL_POP_AGE_BRACKETS]
        elif self.preset == "tier1_elite":
            brackets = [(18, 24), (25, 29), (30, 34), (35, 39), (40, 49), (50, 60)]
            weights = [0.14, 0.40, 0.28, 0.12, 0.05, 0.01]
        else:  # urban_dating (digest: 50+ total 3%, decaying with age)
            brackets = [(18, 24), (25, 29), (30, 34), (35, 39), (40, 49), (50, 54), (55, 59), (60, 69), (70, 80)]
            weights = [0.24, 0.34, 0.22, 0.10, 0.07, 0.016, 0.009, 0.004, 0.001]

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
            if self.rng.random() < 0.45:
                given = self.rng.choice(gender_pool["double"])
            else:
                c1, c2 = self.rng.sample(gender_pool["single"], k=2)
                given = c1 + c2
        else:
            # 3-char given name (rare ~1%)
            given = self.rng.choice(gender_pool["double"]) + self.rng.choice(gender_pool["single"])

        full_name = surname + given
        return full_name[:50]

    def _gen_sexual_orientation(self) -> str:
        # Anchor: Renmin Univ. "中国人的性" national probability survey (Pan Suiming & Huang
        # Yingying; ages 18-61; 2015: self-identified homosexual ~4.4%, same-sex desire ~5.1%).
        # general_population 5% matches; urban/elite presets are higher for younger online
        # daters but stay well below the self-selected 2019-2020 college survey (~13.5%).
        # The homosexual/bisexual split is a modeling assumption.
        # See range_references/Archive/2020年基准替代来源补充核验.md §5.
        if self.preset == "tier1_elite":
            weights = [0.92, 0.045, 0.035]
        elif self.preset == "urban_dating":
            weights = [0.935, 0.038, 0.027]
        else:
            weights = [0.95, 0.03, 0.02]
        return _weighted_choice(self.rng, self.dicts["sexual_orientation"], weights)

    def _gen_country(self) -> str:
        if self.cn_only or self.preset == "general_population":
            return "CN"
        c_list = self.dicts["countries"]["countries"]
        codes = [x["code"] for x in c_list]
        weights = [x["default_weight"] for x in c_list]
        return _weighted_choice(self.rng, codes, weights)

    def _format_cn_location(self, prov: Dict[str, Any], city: Dict[str, Any]) -> Dict[str, str]:
        dist = self.rng.choice(city["districts"])
        if prov["name"] == city["name"]:
            full_name = f"{prov['name']}-{dist['name']}"
        else:
            full_name = f"{prov['name']}-{city['name']}-{dist['name']}"
        return {
            "country_code": "CN",
            "province_code": prov["code"],
            "province": prov["name"],
            "city_code": city["code"],
            "city": city["name"],
            "district_code": dist["code"],
            "district": dist["name"],
            "tier_2020": city.get("tier_2020", "三线"),
            "full_name": full_name,
        }

    def _format_overseas_location(self, country_code: str) -> Dict[str, str]:
        entry = self.country_by_code[country_code]
        cities = entry.get("major_cities") or [entry["name_zh"]]
        city_name = self.rng.choice(cities)
        country_zh = entry["name_zh"]
        full_name = country_zh if city_name == country_zh else f"{country_zh}-{city_name}"
        return {
            "country_code": country_code,
            "province_code": "",
            "province": country_zh,
            "city_code": "",
            "city": city_name,
            "district_code": "",
            "district": "",
            "tier_2020": "海外",
            "full_name": full_name,
        }

    def _gen_locations(self, country: str) -> Tuple[Dict[str, str], Dict[str, str]]:
        # Hukou follows 2020 provincial population shares
        hukou_prov = _weighted_choice(self.rng, self.provinces, self.province_weights)
        hukou_city = _weighted_choice(
            self.rng,
            hukou_prov["cities"],
            [HUKOU_CITY_TIER_WEIGHT.get(c.get("tier_2020", "三线"), 1.0) for c in hukou_prov["cities"]],
        )
        hukou_loc = self._format_cn_location(hukou_prov, hukou_city)

        # Overseas residents live in a matching city of their country
        if country != "CN":
            return hukou_loc, self._format_overseas_location(country)

        # Current location reflects 2020 migration / urbanization within Mainland China
        if self.preset == "tier1_elite":
            target_tier = _weighted_choice(self.rng, ["一线", "新一线", "二线"], [0.52, 0.36, 0.12])
            if hukou_city.get("tier_2020") == target_tier and self.rng.random() < 0.45:
                cur_loc = self._format_cn_location(hukou_prov, hukou_city)
            else:
                cur_prov, cur_city = self.rng.choice(self.tier_cities[target_tier])
                cur_loc = self._format_cn_location(cur_prov, cur_city)
            return hukou_loc, cur_loc

        if self.preset == "general_population":
            same_city_p, intra_prov_p = 0.70, 0.18
        else:  # urban_dating
            same_city_p, intra_prov_p = 0.55, 0.25

        r = self.rng.random()
        if r < same_city_p:
            cur_loc = self._format_cn_location(hukou_prov, hukou_city)
        elif r < same_city_p + intra_prov_p and len(hukou_prov["cities"]) > 1:
            tier_rank = {"一线": 5.0, "新一线": 4.0, "二线": 3.0, "三线": 1.6, "四线": 1.1, "五线": 0.8}
            c_weights = [tier_rank.get(c.get("tier_2020", "三线"), 1.0) for c in hukou_prov["cities"]]
            cur_city = _weighted_choice(self.rng, hukou_prov["cities"], c_weights)
            cur_loc = self._format_cn_location(hukou_prov, cur_city)
        else:
            target_tier = _weighted_choice(self.rng, ["一线", "新一线", "二线"], [0.35, 0.42, 0.23])
            cur_prov, cur_city = self.rng.choice(self.tier_cities[target_tier])
            cur_loc = self._format_cn_location(cur_prov, cur_city)

        return hukou_loc, cur_loc

    def _gen_ethnicity(self, hukou_province: str) -> str:
        hints = PROVINCE_ETHNIC_HINTS.get(hukou_province)
        if hints:
            minority_total = sum(p for _, p in hints)
            r = self.rng.random()
            if r < minority_total:
                eths = [e for e, _ in hints]
                wts = [p for _, p in hints]
                return _weighted_choice(self.rng, eths, wts)
            if r < minority_total + 0.008:
                return _weighted_choice(self.rng, self.minority_groups, self.minority_weights)
            return "汉族"

        # Calibrated non-hint province Han rate (~96.7%) so national weighted Han share aligns with 91.11%
        if self.rng.random() < 0.967:
            return "汉族"
        return _weighted_choice(self.rng, self.minority_groups, self.minority_weights)

    def _gen_education(self, age: int, city_tier: str, province: Optional[str] = None) -> str:
        edu_opts = self.dicts["education"]  # ["高中及以下", "大专", "本科", "硕士", "博士"]
        if self.preset == "tier1_elite":
            weights = [0.03, 0.12, 0.55, 0.25, 0.05]
        elif self.preset == "general_population":
            # Calibrated to 7th Census: college+ (大专及以上) ≈ 15,467 per 100k total population,
            # i.e. ~19-20% of adults 18+, with a steep cohort gradient (三级·按队列分解建模; the
            # per-age split is a modeling assumption, the adult total is the official anchor).
            if age >= 65:
                weights = [0.950, 0.030, 0.018, 0.0015, 0.0005]
            elif age >= 55:
                weights = [0.930, 0.045, 0.023, 0.0015, 0.0005]
            elif age >= 45:
                weights = [0.870, 0.070, 0.054, 0.005, 0.001]
            elif age >= 35:
                weights = [0.750, 0.110, 0.115, 0.022, 0.003]
            elif age >= 25:
                weights = [0.600, 0.170, 0.190, 0.035, 0.005]
            else:
                weights = [0.550, 0.220, 0.210, 0.020, 0.000]
            # Regional gradient (residence-based, as in the census): scale the college+ probability
            # by the province ratio while keeping the within-college level mix unchanged.
            ratio = self.college_ratio_by_province.get(province or "", 1.0)
            p_college = min(0.92, (1.0 - weights[0]) * ratio)
            old_college = max(1e-9, 1.0 - weights[0])
            weights = [1.0 - p_college] + [w * p_college / old_college for w in weights[1:]]
        else:  # urban_dating
            if city_tier in ("一线", "新一线", "海外"):
                weights = [0.08, 0.20, 0.52, 0.17, 0.03]
            else:
                weights = [0.18, 0.28, 0.43, 0.095, 0.015]

        # Strict minimum completed-degree age constraints (shared with the validator)
        weights = [
            w if age >= R.EDUCATION_MIN_AGE[lvl] else 0.0
            for w, lvl in zip(weights, R.EDUCATION_ORDER)
        ]
        if sum(weights[1:]) == 0.0:
            weights[0] = 1.0
        return _weighted_choice(self.rng, edu_opts, weights)

    def _gen_languages(self, education: str, age: int, hukou_prov: str, cur_prov: str, country: str) -> List[str]:
        langs: List[str] = []
        if self.preset == "general_population":
            # National Mandarin proficiency 80.72% (教育部/语委 2020): strong age and education gradient
            p_mandarin = next(p for ub, p in MANDARIN_BY_AGE if age <= ub) * MANDARIN_EDU_FACTOR[education]
            mandarin_p = min(0.995, p_mandarin) if country == "CN" else 0.985
        else:
            mandarin_p = 0.985
        if self.rng.random() < mandarin_p:
            langs.append("普通话")

        edu_idx = EDUCATION_ORDER.index(education)
        eng_p = {0: 0.15, 1: 0.42, 2: 0.72, 3: 0.90, 4: 0.96}[edu_idx]
        if country in ("US", "GB", "CA", "AU", "NZ", "SG", "IE"):
            eng_p = max(eng_p, 0.96)
        elif country != "CN":
            eng_p = max(eng_p, 0.85)
        if age > 45:
            eng_p *= 0.45
        if self.rng.random() < eng_p:
            langs.append("英语")

        canton_p = 0.58 if ("广东省" in (hukou_prov, cur_prov) or "广西壮族自治区" in (hukou_prov, cur_prov) or country in ("HK", "MO")) else 0.04
        if self.rng.random() < canton_p:
            langs.append("粤语")

        if self.rng.random() < (0.85 if country == "JP" else (0.14 if age <= 35 else 0.04)):
            langs.append("日语")
        if self.rng.random() < (0.85 if country == "KR" else (0.08 if age <= 35 else 0.02)):
            langs.append("韩语")
        if self.rng.random() < (0.80 if country in ("DE", "CH") else 0.025):
            langs.append("德语")
        if self.rng.random() < (0.80 if country == "FR" else 0.025):
            langs.append("法语")
        if self.rng.random() < (0.35 if country in ("ES", "IT", "RU", "TH", "VN", "MY", "ID", "NL", "SE") else 0.02):
            langs.append("其他")

        if not langs:
            # non-Mandarin speakers fall back to a regional dialect / minority language ("其他")
            langs.append("其他" if self.preset == "general_population" else "普通话")
        return langs

    def _gen_industry_and_income(
        self,
        age: int,
        gender: str,
        education: str,
        city_tier: str,
    ) -> Tuple[str, int, str, bool]:
        """Returns (industry, annual_income, income_bracket, is_retired)."""
        industries = self.dicts["industries"]

        # Retirement transition (China statutory retirement: ~60M / 55F; >=65 predominantly retired)
        is_retired = False
        if age >= 65:
            is_retired = self.rng.random() < 0.94
        elif (gender == "男" and age >= 60) or (gender == "女" and age >= 55):
            is_retired = self.rng.random() < 0.55

        if is_retired:
            industry = _weighted_choice(self.rng, ["其他", "自由职业"], [0.92, 0.08])
            tier_mult = TIER_INCOME_MULTIPLIER.get(city_tier, 0.80)
            edu_mult = EDUCATION_INCOME_MULTIPLIER[education]
            base_pension = 36_000 if self.preset != "general_population" else 24_000
            adj_median = base_pension * (0.55 + 0.45 * tier_mult) * (0.75 + 0.25 * edu_mult) * GENDER_PENSION_MULT[gender]
            raw = self.rng.lognormvariate(math.log(max(adj_median, 8_000)), 0.50)
            income = int(_clamp(round(raw, -3), 0, 450_000))
            return industry, income, _income_to_bracket(income), True

        if self.preset == "general_population":
            base_weights = dict(GENERAL_POP_INDUSTRY_WEIGHTS)
        else:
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

        # Age & education gating for Student / Professional / Senior industries
        if age >= 65:
            base_weights["互联网/IT"] = 0.0
            base_weights["学生"] = 0.0
        elif age > 28 or (age > 24 and education in ("高中及以下", "大专", "本科")):
            base_weights["学生"] = 0.0
        elif age <= 21:
            base_weights["学生"] = 0.58 if self.preset != "general_population" else 0.36
        if education == "博士":
            base_weights["学生"] = 0.0  # a completed doctorate is no longer a student
        if age > R.CIVIL_SERVICE_MAX_AGE:
            base_weights["公务员/公共服务"] = 0.0
        if age < R.PROFESSIONAL_MIN_AGE:
            for gated in R.YOUNG_PROFESSIONAL_GATED:
                base_weights[gated] = 0.0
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
            adj_median = median_cny * tier_mult * edu_mult * exp_mult * preset_mult * GENDER_INCOME_MULT[gender]
            raw = self.rng.lognormvariate(math.log(max(adj_median, 15_000)), sigma)
            income = int(_clamp(round(raw, -3), 0, 10_000_000))

        return industry, income, _income_to_bracket(income), False

    def _gen_marital_and_offspring(self, age: int, gender: str) -> Tuple[str, str]:
        # ["未婚单身", "离异单身", "丧偶单身", "恋爱中/有伴侣", "已婚"]
        statuses = self.dicts["marital_status"]
        below_legal_marriage_age = age < R.LEGAL_MARRIAGE_AGE[gender]

        if below_legal_marriage_age:
            weights = [0.80, 0.0, 0.0, 0.20, 0.0] if self.preset == "general_population" else [0.91, 0.0, 0.0, 0.09, 0.0]
        elif self.preset == "general_population":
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
        if below_legal_marriage_age:
            offspring = "无子女"
        elif marital_status in ("未婚单身", "恋爱中/有伴侣"):
            offspring = _weighted_choice(self.rng, off_opts, [0.992, 0.005, 0.003])
        elif marital_status == "离异单身":
            off_weights = [0.44, 0.34, 0.22] if gender == "女" else [0.46, 0.26, 0.28]
            offspring = _weighted_choice(self.rng, off_opts, off_weights)
        elif marital_status == "丧偶单身":
            # "对方抑养" is impossible when the other parent is deceased
            offspring = _weighted_choice(self.rng, off_opts, [0.25, 0.75, 0.0])
        else:  # 已婚: children live within the current marriage ("对方抑养" is ill-defined)
            off_weights = [0.25, 0.75, 0.0] if age >= 28 else [0.65, 0.35, 0.0]
            offspring = _weighted_choice(self.rng, off_opts, off_weights)

        return marital_status, offspring

    def _gen_credit(self, annual_income: int) -> Tuple[int, str]:
        ratings = self.dicts["credit_rating"]
        if annual_income >= 200_000:
            weights = [0.54, 0.07, 0.01, 0.10, 0.28]
        else:
            weights = [0.40, 0.10, 0.02, 0.18, 0.30]
        rating = _weighted_choice(self.rng, ratings, weights)

        score_ranges = R.CREDIT_SCORE_RANGES
        lo, hi = score_ranges[rating]
        mid = (lo + hi) / 2.0
        sd = (hi - lo) / 4.0
        score = int(_clamp(round(self.rng.gauss(mid, sd)), lo, hi))
        return score, rating

    def _gen_family_background(self, birth_year: int, city_tier: str) -> Dict[str, str]:
        fb = self.dicts["family_background"]
        if 1980 <= birth_year <= 2002 and city_tier in ("一线", "新一线", "二线", "海外"):
            only_p = 0.68
        elif 1980 <= birth_year <= 2002:
            only_p = 0.45
        elif birth_year >= 1970:
            urban = city_tier in ("一线", "新一线", "二线", "海外")
            only_p = ONLY_CHILD_P_1970S["urban" if urban else "other"]
        else:
            only_p = ONLY_CHILD_P_PRE1970
        sibling = _weighted_choice(self.rng, fb["sibling_status"], [only_p, 1.0 - only_p])
        ss_p = 0.82 if city_tier in ("一线", "新一线", "二线", "海外") else 0.64
        social_sec = _weighted_choice(self.rng, fb["parents_social_security"], [ss_p, 1.0 - ss_p])
        parents_rel = _weighted_choice(self.rng, fb["parents_relationship"], [0.82, 0.18])
        return {
            "sibling_status": sibling,
            "parents_social_security": social_sec,
            "parents_relationship": parents_rel,
        }

    @staticmethod
    def _mean_height(gender: str, age: int, anchor: float) -> float:
        """Mean height (cm): 18-44 anchor at the midpoint age, with a cohort gradient."""
        young_slope = HEIGHT_COHORT_SLOPE_YOUNG[gender]
        if age <= 44:
            return anchor + young_slope * (HEIGHT_ANCHOR_MID_AGE - age)
        at_44 = anchor + young_slope * (HEIGHT_ANCHOR_MID_AGE - 44)
        return at_44 - HEIGHT_COHORT_SLOPE_OLD[gender] * (age - 44)

    def _sample_bmi(self, gender: str, age: int) -> float:
        mean_bmi = _interp_knots(BMI_MEAN_KNOTS[gender], age)
        # log-normal (right-skewed) with E[BMI] = mean_bmi
        bmi = mean_bmi * math.exp(self.rng.gauss(-0.5 * BMI_LOG_SIGMA ** 2, BMI_LOG_SIGMA))
        return _clamp(bmi, 15.8, 38.0)

    def _gen_physical(self, gender: str, age: int) -> Tuple[int, int, List[int], float]:
        """Height, weight, anatomically consistent [bust, waist, hips], and BMI.

        Height anchors (169.7 / 158.0 cm) are the 18-44 means of the 2020 nutrition report
        (2015-2019 surveillance), with a cohort gradient (taller when younger; shorter above 44
        through secular trend + age-related loss; 三级·建模估算). BMI is age-dependent and
        log-normal (see BMI_MEAN_KNOTS).
        """
        if gender == "男":
            height = int(_clamp(round(self.rng.gauss(self._mean_height(gender, age, 169.7), 6.5)), 150, 200))
            bmi = self._sample_bmi(gender, age)
            weight = int(_clamp(round(bmi * (height / 100.0) ** 2), 30, 200))
            bust = int(_clamp(round(self.rng.gauss(93.0 + (height - 170) * 0.28 + (bmi - 23.5) * 1.55, 3.2)), 76, 130))
            hips = int(_clamp(round(self.rng.gauss(94.0 + (height - 170) * 0.26 + (bmi - 23.5) * 1.40, 3.0)), 78, 130))
            waist_raw = round(self.rng.gauss(80.0 + (height - 170) * 0.22 + (bmi - 23.5) * 1.85, 3.0))
            max_waist = min(118, bust - 2, hips - 2)
            waist = int(_clamp(waist_raw, 60, max(60, max_waist)))
        else:
            height = int(_clamp(round(self.rng.gauss(self._mean_height(gender, age, 158.0), 6.0)), 140, 185))
            bmi = self._sample_bmi(gender, age)
            weight = int(_clamp(round(bmi * (height / 100.0) ** 2), 30, 200))
            bust = int(_clamp(round(self.rng.gauss(84.0 + (height - 158) * 0.22 + (bmi - 22.0) * 1.40, 2.8)), 70, 125))
            # No forced hips > bust: both orderings occur naturally (only waist is constrained)
            hips = int(_clamp(round(self.rng.gauss(90.5 + (height - 158) * 0.25 + (bmi - 22.0) * 1.50, 2.8)), 76, 130))
            waist_raw = round(self.rng.gauss(69.5 + (height - 158) * 0.18 + (bmi - 22.0) * 1.85, 2.6))
            margin = 2 if bmi >= 31.0 else 4
            max_waist = min(116, bust - margin, hips - margin - 2)
            waist = int(_clamp(waist_raw, 52, max(52, max_waist)))

        return height, weight, [bust, waist, hips], bmi

    def _gen_health_status(
        self,
        age: int,
        bmi: float,
        exercise: str,
        smokes: str,
        drinks: str,
    ) -> str:
        """Multi-factor health status incorporating age, exercise protective effect, smoking, drinking, and BMI."""
        if age < 35:
            p_healthy, p_major = 0.40, 0.025
        elif age < 55:
            p_healthy, p_major = 0.28, 0.045
        else:
            p_healthy, p_major = 0.17, 0.105

        ex_delta = {
            "运动达人(每周4次以上)": 0.18,
            "规律运动(每周1-3次)": 0.11,
            "偶尔运动(每周1次以下)": -0.02,
            "从不运动": -0.14,
        }[exercise]
        p_healthy += ex_delta

        if smokes == "经常吸烟":
            p_healthy -= 0.12
            p_major += 0.025
        elif smokes == "偶尔吸/社交吸":
            p_healthy -= 0.04

        if drinks == "经常饮酒":
            p_healthy -= 0.09
            p_major += 0.020

        if bmi >= 28.0:
            p_healthy -= 0.11
            p_major += 0.025
        elif bmi < 17.5:
            p_healthy -= 0.05

        p_healthy = _clamp(p_healthy, 0.05, 0.78)
        p_major = _clamp(p_major, 0.01, min(0.25, 1.0 - p_healthy - 0.05))
        p_sub = max(0.05, 1.0 - p_healthy - p_major)
        return _weighted_choice(self.rng, self.dicts["health_status"], [p_healthy, p_sub, p_major])

    def _gen_religion_and_diet(self, ethnicity: str) -> Tuple[str, List[str]]:
        rel_opts = self.dicts["religion"]
        if ethnicity in MUSLIM_ETHNIC_GROUPS:
            rel_weights = [0.12, 0.005, 0.005, 0.86, 0.005, 0.005]
        elif ethnicity == "藏族":
            rel_weights = [0.18, 0.80, 0.005, 0.005, 0.005, 0.005]
        else:
            # Calibrated to CGSS 2018 formal affiliation (Pew Research Center 2023, "Measuring
            # Religion in China"): ~90% unaffiliated, Buddhist ~4%, Christian ~2%. Islam is
            # carried mainly by the 10 Muslim ethnic groups above (7th Census populations).
            rel_weights = [0.920, 0.040, 0.021, 0.001, 0.008, 0.010]
        religion = _weighted_choice(self.rng, rel_opts, rel_weights)

        diets: List[str] = []
        if religion == "伊斯兰教":
            main_diet = _weighted_choice(self.rng, ["清真饮食", "荤素均沾"], [0.92, 0.08])
        elif religion == "佛教":
            main_diet = _weighted_choice(self.rng, ["荤素均沾", "素食主义"], [0.86, 0.14])
        else:
            main_diet = _weighted_choice(self.rng, ["荤素均沾", "素食主义"], [0.97, 0.03])
        diets.append(main_diet)

        # Self-reported adverse food reactions 5.8% (China CDC Weekly 2022, Jiangxi survey
        # launched Jan 2020, N=21,273; shrimp the leading trigger) -> "特定过敏/海鲜忌口"
        if self.rng.random() < 0.058:
            diets.append("特定过敏/海鲜忌口")
        return religion, diets

    def _gen_psychology_and_values(
        self,
        annual_income: int,
        offspring: str,
        age: int,
    ) -> Dict[str, Any]:
        mbti_opts = self.dicts["mbti"]
        mbti_w = [MBTI_WEIGHTS[m] for m in mbti_opts]
        mbti = _weighted_choice(self.rng, mbti_opts, mbti_w)

        attachment_style = _weighted_choice(
            self.rng, self.dicts["attachment_style"], [0.44, 0.19, 0.16, 0.15, 0.06]
        )

        val_opts = self.dicts["values_priority"]
        val_w = [0.24, 0.28, 0.18, 0.16, 0.14] if age >= 35 else [0.25, 0.23, 0.22, 0.16, 0.14]
        values_priority = _weighted_sample_without_replacement(self.rng, val_opts, val_w, len(val_opts))

        if annual_income >= 300_000:
            c_weights = [0.10, 0.42, 0.36, 0.12]
        elif annual_income >= 100_000:
            c_weights = [0.14, 0.49, 0.32, 0.05]
        else:
            c_weights = [0.22, 0.50, 0.25, 0.03]
        consumption_view = _weighted_choice(self.rng, self.dicts["consumption_view"], c_weights)

        # family_view strictly consistent with offspring:
        # ["传统顾家/渴望生子", "丁克主义/不要孩子", "希望丁宠(只养宠物)", "追求绝对平等与个人空间"]
        if offspring != "无子女":
            fv_weights = [0.68, 0.0, 0.0, 0.32]
        elif age >= 45:
            fv_weights = [0.58, 0.06, 0.06, 0.30]
        else:
            fv_weights = [0.45, 0.08, 0.12, 0.35]
        family_view = _weighted_choice(self.rng, self.dicts["family_view"], fv_weights)

        political_views = _weighted_choice(self.rng, self.dicts["political_views"], [0.65, 0.20, 0.15])
        return {
            "mbti": mbti,
            "attachment_style": attachment_style,
            "values_priority": values_priority,
            "consumption_view": consumption_view,
            "family_view": family_view,
            "political_views": political_views,
        }

    def _gen_habits(
        self,
        gender: str,
        annual_income: int,
        mbti: str,
        education: str,
        religion: str,
        diet: List[str],
    ) -> Dict[str, str]:
        # Smoking: gender x preset base rate, modulated by the inverse education gradient.
        # General-population anchor: 2020 total 25.8% (健康中国行动 2021 通报); sex split scaled
        # from the 2018 CATS structure (50.5% / 2.1%) x 25.8/26.6 -> male ~49.0%, female ~2.0%.
        # Urban/elite male ≈ 32-35% (digest correction for urban educated daters).
        if gender == "男":
            base_smoker = 0.442 if self.preset == "general_population" else 0.38
            occasional_share = 0.36 if self.preset == "general_population" else 0.57
        else:
            # 2020 female ≈ 2.0% (2018 structure scaled to the 2020 total); urban samples slightly higher
            base_smoker = 0.018 if self.preset == "general_population" else 0.03
            occasional_share = 0.65
        smoker_p = _clamp(base_smoker * SMOKING_EDU_FACTOR[education], 0.0, 0.95)
        s_weights = [1.0 - smoker_p, smoker_p * occasional_share, smoker_p * (1.0 - occasional_share)]
        smokes = _weighted_choice(self.rng, self.dicts["smokes"], s_weights)

        if "清真饮食" in diet or religion == "伊斯兰教":
            # Declared Islamic adherence / halal diet implies abstinence from alcohol
            d_weights = [1.0, 0.0, 0.0]
        elif self.preset == "general_population":
            # 2020 nutrition report: 18+ past-30-day drinking 46.2% (M) / 10.2% (F); among drinkers
            # roughly 28% are habitual ("经常饮酒"), see alcohol_frequency below (daily ≈ 19.9%).
            drink_rate = 0.462 if gender == "男" else 0.102
            d_weights = [1.0 - drink_rate, drink_rate * 0.72, drink_rate * 0.28]
        elif gender == "男":
            # Urban dating presets keep the lifetime-style prior (not anchored to a 2020 statistic).
            d_weights = [0.32, 0.52, 0.16]
        else:
            d_weights = [0.62, 0.35, 0.03]
        drinks = _weighted_choice(self.rng, self.dicts["drinks"], d_weights)

        if drinks == "从不饮酒":
            alcohol_freq = "从不"
        elif drinks == "偶尔饮/社交饮":
            alcohol_freq = _weighted_choice(self.rng, ["每月几次", "每周几次"], [0.80, 0.20])
        elif self.preset == "general_population":
            # daily share among all drinkers ≈ 0.28 * 0.70 ≈ 19.6% (2020 report: 19.9%)
            alcohol_freq = _weighted_choice(self.rng, ["每月几次", "每周几次", "每天"], [0.05, 0.25, 0.70])
        else:
            alcohol_freq = _weighted_choice(self.rng, ["每月几次", "每周几次", "每天"], [0.10, 0.68, 0.22])

        drugs = _weighted_choice(self.rng, self.dicts["drugs"], [0.995, 0.004, 0.001])
        # ["从不运动", "偶尔运动(每周1次以下)", "规律运动(每周1-3次)", "运动达人(每周4次以上)"]
        if self.preset == "general_population":
            # National adults: 经常锻炼 (>=3x/week) ≈ 30% (2020 全民健身公报, adult); the
            # dictionary's 4+/week bucket + part of the 1-3/week bucket cover that population.
            ex_weights = [0.28, 0.27, 0.30, 0.15]
        else:
            # Urban youth (18-39) distribution from the fitness digest
            ex_weights = [0.13, 0.27, 0.38, 0.22]
        exercise = _weighted_choice(self.rng, self.dicts["exercise"], ex_weights)

        if annual_income >= 250_000:
            t_weights = [0.14, 0.46, 0.35, 0.05]
        elif annual_income >= 100_000:
            t_weights = [0.26, 0.51, 0.21, 0.02]
        else:
            t_weights = [0.42, 0.45, 0.12, 0.01]
        travel_freq = _weighted_choice(self.rng, self.dicts["travel_frequency"], t_weights)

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

    def _gen_pets(self, family_view: str) -> List[str]:
        """Generate multi-select pets preference strictly consistent with family_view."""
        # dicts["pets"]: ["喜欢猫", "喜欢狗", "猫狗双全", "不喜欢宠物", "对宠物过敏"]
        if family_view == "希望丁宠(只养宠物)":
            return _weighted_choice(
                self.rng,
                [["喜欢猫"], ["喜欢狗"], ["猫狗双全"], ["喜欢猫", "喜欢狗"]],
                [0.40, 0.34, 0.18, 0.08],
            )
        choice = _weighted_choice(
            self.rng,
            [
                ["喜欢猫"],
                ["喜欢狗"],
                ["猫狗双全"],
                ["喜欢猫", "喜欢狗"],
                ["不喜欢宠物"],
                ["对宠物过敏"],
                ["不喜欢宠物", "对宠物过敏"],
            ],
            [0.29, 0.26, 0.08, 0.04, 0.27, 0.045, 0.015],
        )
        return list(choice)

    def _filter_phrases(self, phrases: List[str], blocked: Tuple[str, ...]) -> List[str]:
        return [p for p in phrases if not R.contains_any(p, blocked)] if blocked else list(phrases)

    def _gen_interests(
        self,
        gender: str,
        age: int,
        industry: str,
        is_retired: bool,
        exercise: str,
        drinks: str,
        diet: List[str],
        family_view: str,
        social_freq: str,
    ) -> Dict[str, Any]:
        tags_opts = self.dicts["interest_tags"]
        tag_weights = [0.42, 0.40, 0.24, 0.46, 0.36, 0.58]
        if exercise in ("规律运动(每周1-3次)", "运动达人(每周4次以上)"):
            tag_weights[0] *= 1.5
        elif exercise == "从不运动":
            tag_weights[0] = 0.0  # never-exercisers do not list outdoor sports as an interest
        if gender == "男":
            tag_weights[1] *= 1.25
            tag_weights[2] *= 1.6
        else:
            tag_weights[3] *= 1.2
            tag_weights[4] *= 1.2
        if industry == "互联网/IT":
            tag_weights[2] *= 1.8
        if age >= 60:
            tag_weights[1] *= 0.10
        elif age > 40:
            tag_weights[1] *= 0.35

        k_tags = self.rng.randint(2, 4)
        interest_tags = _weighted_sample_without_replacement(self.rng, tags_opts, tag_weights, k_tags)

        pets = self._gen_pets(family_view)

        # Semantic filters so free text never contradicts structured attributes
        blocked: Tuple[str, ...] = ()
        if drinks == "从不饮酒" or "清真饮食" in diet:
            blocked += R.ALCOHOL_KEYWORDS
        if "素食主义" in diet:
            blocked += R.MEAT_KEYWORDS
        if exercise == "从不运动":
            blocked += R.EXERCISE_KEYWORDS
        if age >= R.YOUTH_CULTURE_MIN_AGE:
            blocked += R.YOUTH_CULTURE_KEYWORDS
        if age > R.INTENSE_SPORT_MAX_AGE:
            blocked += R.INTENSE_SPORT_KEYWORDS

        phrases: List[str] = []
        for tag in interest_tags:
            candidates = [x for x in self._filter_phrases(HOBBY_PHRASES_BY_TAG[tag], blocked) if x not in phrases]
            if candidates:
                phrases.append(self.rng.choice(candidates))
        # Optionally sample a second detail from the primary tag for higher uniqueness
        if phrases and len(phrases) < 4 and self.rng.random() < 0.45:
            extra_candidates = [
                x for x in self._filter_phrases(HOBBY_PHRASES_BY_TAG[interest_tags[0]], blocked) if x not in phrases
            ]
            if extra_candidates:
                phrases.append(self.rng.choice(extra_candidates))
        if not phrases:
            phrases.append("散步晒太阳")

        # Occupation-aware lead-ins (students / retirees never say "下班后")
        if industry == "学生":
            lead, after, outside = "课余时间", "下课后", "学业之外"
        elif is_retired:
            lead, after, outside = "退休后的日子里", "平日里", "闲暇时"
        else:
            lead, after, outside = "工作之余", "下班后", "工作之外"

        closing = self.rng.choice(HOBBY_CLOSINGS)
        pet_bit = ""
        if any(p in R.POSITIVE_PETS for p in pets) and self.rng.random() < 0.25:
            pet_bit = "平时也是个资深撸宠爱好者，"

        if len(phrases) >= 4:
            templates = [
                f"{lead}喜欢{phrases[0]}和{phrases[1]}，周末经常安排{phrases[2]}，偶尔也会{phrases[3]}。{closing}",
                f"{pet_bit}日常最常做的事是{phrases[0]}、{phrases[1]}，假期偏爱{phrases[2]}或者{phrases[3]}。{closing}",
                f"兴趣比较杂，平时会{phrases[0]}、{phrases[1]}，闲下来就{phrases[2]}，也挺喜欢{phrases[3]}。{closing}",
            ]
        elif len(phrases) == 3:
            if social_freq == "宅/极少社交":
                templates = [
                    f"偏爱安静自在的节奏，平时喜欢{phrases[0]}和{phrases[1]}，周末常在家或附近{phrases[2]}。{closing}",
                    f"{pet_bit}休息日喜欢慢下来，{phrases[0]}、{phrases[1]}或者{phrases[2]}都能让我充好电。{closing}",
                ]
            else:
                templates = [
                    f"平时喜欢{phrases[0]}、{phrases[1]}，周末有空会去{phrases[2]}。{closing}",
                    f"业余时间偏爱{phrases[0]}和{phrases[1]}，休息日经常{phrases[2]}。{closing}",
                    f"{pet_bit}{after}经常{phrases[0]}，周末喜欢约朋友{phrases[1]}，偶尔也会去{phrases[2]}。{closing}",
                    f"生活里离不开{phrases[0]}和{phrases[1]}，天气好的时候特别想去{phrases[2]}。{closing}",
                    f"闲暇时最大的乐趣是{phrases[0]}，也会抽空{phrases[1]}、{phrases[2]}。{closing}",
                ]
        elif len(phrases) == 2:
            templates = [
                f"平时喜欢{phrases[0]}，周末经常{phrases[1]}。{closing}",
                f"{pet_bit}空闲时间主要用来{phrases[0]}，偶尔也会{phrases[1]}放松一下。{closing}",
                f"生活比较简单，平时爱{phrases[0]}，休假时喜欢{phrases[1]}。{closing}",
                f"{outside}热衷于{phrases[0]}，也一直保持着{phrases[1]}的习惯。{closing}",
            ]
        else:
            templates = [
                f"生活比较简单，{lead}最喜欢{phrases[0]}。{closing}",
                f"{pet_bit}{outside}的爱好不多，主要是{phrases[0]}。{closing}",
            ]
        hobbies = self.rng.choice(templates).strip()[:200]

        music_opts = self.dicts["music_pref"]
        music_w = [0.58, 0.36, 0.22, 0.24, 0.20, 0.28, 0.14, 0.38]
        if gender == "男":
            music_w[2] *= 1.3
            music_w[4] *= 1.3
        music_pref = _weighted_sample_without_replacement(self.rng, music_opts, music_w, self.rng.randint(1, 3))

        movie_opts = self.dicts["movie_pref"]
        movie_w = [0.35, 0.40, 0.52, 0.48, 0.38, 0.16, 0.22]
        if gender == "男":
            movie_w[0] *= 1.3
            movie_w[4] *= 1.3
        else:
            movie_w[2] *= 1.25
        movie_pref = _weighted_sample_without_replacement(self.rng, movie_opts, movie_w, self.rng.randint(1, 3))

        return {
            "interest_tags": interest_tags,
            "hobbies": hobbies,
            "music_pref": music_pref,
            "movie_pref": movie_pref,
            "pets": pets,
        }

    def _gen_relationship_orientation(
        self,
        age: int,
        gender: str,
        sexual_orientation: str,
        height_cm: int,
        education: str,
        marital_status: str,
        country: str,
        smokes: str,
        drinks: str,
        pets: List[str],
        family_view: str,
        hidden: Set[str],
    ) -> Dict[str, Any]:
        """Relationship attributes + partner preference.

        `hidden` is the set of fields that will be masked (missing) in the final record.
        partner_preference is derived ONLY from fields that remain visible, so masking a
        source field never leaves a deterministic copy of it behind (no data leakage).
        """
        en_opts = self.dicts["emotional_needs"]
        en_w = [0.62, 0.68, 0.54, 0.55 if age >= 30 else 0.40]
        emotional_needs = _weighted_sample_without_replacement(self.rng, en_opts, en_w, self.rng.randint(1, 3))

        # Relationship history strictly bounded by age & marital_status
        max_rel_for_age = min(20, max(1, (age - 16) // 2 + 1))
        if marital_status in R.PARTNERED_STATUSES:
            raw_cnt = _weighted_choice(self.rng, [1, 2, 3, 4, 5, 6], [0.30, 0.34, 0.20, 0.09, 0.05, 0.02])
            rel_count = max(1, min(raw_cnt, max_rel_for_age))
        else:
            if age <= 24:
                raw_cnt = _weighted_choice(self.rng, [0, 1, 2, 3, 4], [0.36, 0.38, 0.19, 0.05, 0.02])
            else:
                raw_cnt = _weighted_choice(self.rng, [0, 1, 2, 3, 4, 5, 6, 8], [0.16, 0.26, 0.28, 0.15, 0.08, 0.04, 0.02, 0.01])
            rel_count = min(raw_cnt, max_rel_for_age)

        adult_m = R.adult_months(age)
        if rel_count == 0:
            longest_single = min(120, adult_m)
        else:
            # Anyone with >=1 relationship cannot have been single for their entire adulthood
            cap = min(120, max(0, adult_m - 3)) if adult_m <= 120 else 120
            band = _weighted_choice(self.rng, [(0, 12), (13, 36), (37, 72), (73, 120)], [0.28, 0.34, 0.26, 0.12])
            lo_m = min(band[0], cap)
            hi_m = min(band[1], cap)
            longest_single = self.rng.randint(lo_m, max(lo_m, hi_m))

        relationship_history = {
            "relationship_count": rel_count,
            "longest_single_months": longest_single,
        }

        db_opts = self.dicts["deal_breakers"]
        db_w = [0.95, 0.93, 0.65, 0.58, 0.72]
        deal_breakers = _weighted_sample_without_replacement(self.rng, db_opts, db_w, self.rng.randint(2, 4))

        if country != "CN":
            # Overseas residents: no Mainland district/province hierarchy applies
            distance_tolerance = _weighted_choice(self.rng, list(R.OVERSEAS_DISTANCE_OPTIONS), [0.50, 0.50])
        else:
            distance_tolerance = _weighted_choice(
                self.rng, self.dicts["distance_tolerance"], [0.28, 0.46, 0.18, 0.06, 0.02]
            )
        willing_to_move = _weighted_choice(
            self.rng, self.dicts["willing_to_move"], [0.10, 0.62, 0.28]
        )

        base = {
            "emotional_needs": emotional_needs,
            "relationship_history": relationship_history,
            "deal_breakers": deal_breakers,
            "distance_tolerance": distance_tolerance,
            "willing_to_move": willing_to_move,
        }

        # Married people are not seeking partners: partner_preference is structurally N/A
        if marital_status == "已婚":
            base["partner_preference"] = None
            return base

        height_known = "height_cm" not in hidden
        if gender == "男" and sexual_orientation == "异性恋":
            p_age_lo = max(18, age - self.rng.randint(4, 7))
            p_age_hi = min(100, age + self.rng.randint(1, 4))
            hi_h = self.rng.choice([172, 175, 178])
            if height_known:
                hi_h = min(hi_h, height_cm + 3)
            lo_h = min(self.rng.choice([155, 158, 160]), hi_h - 8)
            p_height_range = [max(140, lo_h), hi_h]
        elif gender == "女" and sexual_orientation == "异性恋":
            p_age_lo = max(18, age - self.rng.randint(1, 3))
            p_age_hi = min(100, age + self.rng.randint(4, 8))
            ref_h = height_cm if height_known else self.rng.choice([155, 158, 161, 164])
            min_h = max(170, min(182, ref_h + self.rng.randint(8, 14)))
            p_height_range = [min_h, max(min_h + 10, 190)]
        else:
            p_age_lo = max(18, age - 5)
            p_age_hi = min(100, age + 5)
            p_height_range = [160, 188]

        edu_idx = EDUCATION_ORDER.index(education)
        min_edu_idx = max(0, edu_idx - (0 if self.rng.random() < 0.65 else 1))
        min_edu = EDUCATION_ORDER[min_edu_idx]

        loc_scope = (
            R.LOCATION_SCOPE_UNSPECIFIED if "distance_tolerance" in hidden
            else R.LOCATION_SCOPE_MAP[distance_tolerance]
        )
        traits = self.rng.sample(PARTNER_TRAIT_POOL, k=self.rng.randint(2, 3))

        forbidden_smokes = ["经常吸烟"] if (smokes == "从不吸烟" and self.rng.random() < (0.72 if gender == "女" else 0.55)) else []
        forbidden_drinks = ["经常饮酒"] if (drinks == "从不饮酒" and self.rng.random() < 0.45) else []
        forbidden_family: List[str] = []
        if "family_view" not in hidden:
            if family_view in ("丁克主义/不要孩子", "希望丁宠(只养宠物)") and self.rng.random() < 0.85:
                forbidden_family.append("传统顾家/渴望生子")
            elif family_view == "传统顾家/渴望生子" and self.rng.random() < 0.80:
                forbidden_family.append("丁克主义/不要孩子")
        forbidden_db: List[str] = [] if "deal_breakers" in hidden else list(deal_breakers)

        forbidden_notes: List[str] = list(forbidden_db[:3])
        if forbidden_smokes:
            forbidden_notes.append("经常吸烟")
        if forbidden_drinks:
            forbidden_notes.append("酗酒")
        if "pets" not in hidden and any(p in R.NEGATIVE_PETS for p in pets) and self.rng.random() < 0.70:
            forbidden_notes.append("养大型或过多宠物")
        if forbidden_family:
            forbidden_notes.append(f"生育观冲突({forbidden_family[0]})")

        traits_str = "、".join(traits)
        loc_bit = "" if loc_scope == R.LOCATION_SCOPE_UNSPECIFIED else f"{loc_scope}，"
        preferred_templates = [
            f"期望对方{p_age_lo}-{p_age_hi}岁、身高{p_height_range[0]}cm以上、{min_edu}及以上，{loc_bit}希望{traits_str}。",
            f"偏好{p_age_lo}到{p_age_hi}岁、{min_edu}及以上学历，身高{p_height_range[0]}-{p_height_range[1]}cm，{loc_bit}看重{traits_str}。",
            f"希望另一半在{p_age_lo}-{p_age_hi}岁之间，学历{min_edu}及以上、身高{p_height_range[0]}cm+，{loc_bit}最重要的是{traits_str}。",
        ]
        if forbidden_notes:
            forbidden_templates = [
                f"不接受{'、'.join(forbidden_notes)}。",
                f"原则底线：拒绝{'、'.join(forbidden_notes)}。",
                f"以下情况直接劝退：{'、'.join(forbidden_notes)}。",
            ]
        else:
            forbidden_templates = ["暂无特别的硬性禁区，人品端正就好。"]

        base["partner_preference"] = {
            "preferred": {
                "age_range": [p_age_lo, p_age_hi],
                "height_range_cm": p_height_range,
                "min_education": min_edu,
                "location_scope": loc_scope,
                "traits": traits,
                "summary_text": self.rng.choice(preferred_templates),
            },
            "forbidden": {
                "deal_breakers": forbidden_db,
                "smokes": forbidden_smokes,
                "drinks": forbidden_drinks,
                "family_view_conflict": forbidden_family,
                "summary_text": self.rng.choice(forbidden_templates),
            },
        }
        return base

    # ------------------------------------------------------------------
    # Missingness (MCAR mask drawn BEFORE derivation to avoid leakage)
    # ------------------------------------------------------------------
    def _draw_missing_mask(self) -> Set[str]:
        hidden: Set[str] = set()
        if self.missing_rate <= 0.0:
            return hidden
        for grp in OPTIONAL_COUPLED_GROUPS:
            if self.rng.random() < self.missing_rate:
                hidden.update(grp)
        # Independent privacy omission of measurements even when height/weight are present
        if "measurements_cm" not in hidden and self.rng.random() < self.missing_rate * 0.4:
            hidden.add("measurements_cm")
        for field in OPTIONAL_SINGLE_FIELDS:
            if self.rng.random() < self.missing_rate:
                hidden.add(field)
        return hidden

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def generate_one(self, idx: int) -> Dict[str, Any]:
        hidden = self._draw_missing_mask()

        gender = self._gen_gender()
        age, birthday = self._gen_age_and_birthday()
        birth_year = int(birthday[:4])
        name = self._gen_name(gender, birth_year)
        sexual_orientation = self._gen_sexual_orientation()
        country = self._gen_country()
        hukou_loc, current_loc = self._gen_locations(country)
        avatar = (
            f"avatars/synthetic_{'male' if gender == '男' else 'female'}_{idx:06d}.png"
            if self.avatar_mode == "placeholder"
            else ""
        )
        ethnicity = self._gen_ethnicity(hukou_loc["province"])
        education = self._gen_education(age, current_loc["tier_2020"], current_loc["province"])
        languages = self._gen_languages(education, age, hukou_loc["province"], current_loc["province"], country)
        industry, annual_income, income_bracket, is_retired = self._gen_industry_and_income(
            age, gender, education, current_loc["tier_2020"]
        )
        marital_status, offspring = self._gen_marital_and_offspring(age, gender)
        credit_score, credit_rating = self._gen_credit(annual_income)
        family_background = self._gen_family_background(birth_year, hukou_loc["tier_2020"])
        height_cm, weight_kg, measurements_cm, bmi = self._gen_physical(gender, age)
        religion, diet = self._gen_religion_and_diet(ethnicity)
        psych = self._gen_psychology_and_values(annual_income, offspring, age)
        habits = self._gen_habits(gender, annual_income, psych["mbti"], education, religion, diet)
        health_status = self._gen_health_status(age, bmi, habits["exercise"], habits["smokes"], habits["drinks"])
        interests = self._gen_interests(
            gender=gender,
            age=age,
            industry=industry,
            is_retired=is_retired,
            exercise=habits["exercise"],
            drinks=habits["drinks"],
            diet=diet,
            family_view=psych["family_view"],
            social_freq=habits["social_frequency"],
        )
        rel = self._gen_relationship_orientation(
            age=age,
            gender=gender,
            sexual_orientation=sexual_orientation,
            height_cm=height_cm,
            education=education,
            marital_status=marital_status,
            country=country,
            smokes=habits["smokes"],
            drinks=habits["drinks"],
            pets=interests["pets"],
            family_view=psych["family_view"],
            hidden=hidden,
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

        for field in hidden:
            profile[field] = None
        return profile

    def iter_profiles(self, count: int, start_idx: int = 1) -> Iterator[Dict[str, Any]]:
        """Lazy constant-memory profile iterator for large-scale dataset generation."""
        if count < 0:
            raise ValueError("count must be >= 0")
        for i in range(start_idx, start_idx + count):
            yield self.generate_one(i)

    def generate_many(self, count: int) -> List[Dict[str, Any]]:
        return list(self.iter_profiles(count))


# ------------------------------------------------------------------
# Streaming Writers, Sharding & Splitting
# ------------------------------------------------------------------
def save_json(profiles: Iterable[Dict[str, Any]], output_path: Path) -> int:
    """Stream-write a JSON array with O(1) memory overhead."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_path.open("w", encoding="utf-8") as f:
        f.write("[\n")
        for idx, p in enumerate(profiles):
            if idx > 0:
                f.write(",\n")
            f.write(json.dumps(p, ensure_ascii=False, indent=2))
            count += 1
        f.write("\n]\n" if count > 0 else "]\n")
    return count


def save_jsonl(profiles: Iterable[Dict[str, Any]], output_path: Path) -> int:
    """Stream-write newline-delimited JSON with O(1) memory overhead."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_path.open("w", encoding="utf-8") as f:
        for p in profiles:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
            count += 1
    return count


def save_csv(profiles: Iterable[Dict[str, Any]], output_path: Path) -> int:
    """Stream-write UTF-8-SIG CSV with O(1) memory overhead."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    it = iter(profiles)
    try:
        first = next(it)
    except StopIteration:
        output_path.write_text("", encoding="utf-8-sig")
        return 0

    fieldnames = list(first.keys())
    count = 0
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in itertools.chain([first], it):
            row = {}
            for k, v in p.items():
                if isinstance(v, (dict, list)):
                    row[k] = json.dumps(v, ensure_ascii=False)
                elif v is None:
                    row[k] = ""
                else:
                    row[k] = v
            writer.writerow(row)
            count += 1
    return count


def _parse_split_ratios(split_spec: str) -> List[Tuple[str, float]]:
    parts = [p.strip() for p in split_spec.split(",") if p.strip()]
    if len(parts) not in (2, 3):
        raise ValueError("--split expects 2 ratios (train,test) or 3 ratios (train,val,test), e.g. 0.8,0.1,0.1")
    ratios = [float(p) for p in parts]
    if any(r <= 0 for r in ratios) or abs(sum(ratios) - 1.0) > 1e-6:
        raise ValueError(f"--split ratios must be positive and sum to 1.0, got {ratios}")
    names = ["train", "test"] if len(ratios) == 2 else ["train", "val", "test"]
    return list(zip(names, ratios))


def _allocate_split_counts(total: int, splits: List[Tuple[str, float]]) -> List[Tuple[str, int]]:
    counts: List[Tuple[str, int]] = []
    allocated = 0
    for i, (name, ratio) in enumerate(splits):
        if i == len(splits) - 1:
            n = max(0, total - allocated)
        else:
            n = int(round(total * ratio))
            n = min(n, total - allocated)
            allocated += n
        counts.append((name, n))
    return counts


def _write_stream_for_formats(
    profile_iter: Iterable[Dict[str, Any]],
    out_dir: Path,
    stem: str,
    fmt: str,
    explicit_file: Optional[Path] = None,
) -> List[Tuple[Path, int]]:
    """Write a stream to one format (O(1) memory) or all three formats in a single pass.

    Returns a list of (path, record_count).
    """
    written: List[Tuple[Path, int]] = []
    if fmt == "json":
        target = explicit_file or (out_dir / f"{stem}.json")
        return [(target, save_json(profile_iter, target))]
    if fmt == "jsonl":
        target = explicit_file or (out_dir / f"{stem}.jsonl")
        return [(target, save_jsonl(profile_iter, target))]
    if fmt == "csv":
        target = explicit_file or (out_dir / f"{stem}.csv")
        return [(target, save_csv(profile_iter, target))]

    # fmt == "all": stream-write json, jsonl, csv simultaneously in a single O(1)-memory pass
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{stem}.json"
    jsonl_path = out_dir / f"{stem}.jsonl"
    csv_path = out_dir / f"{stem}.csv"

    with (
        json_path.open("w", encoding="utf-8") as fj,
        jsonl_path.open("w", encoding="utf-8") as fjl,
        csv_path.open("w", encoding="utf-8-sig", newline="") as fc,
    ):
        fj.write("[\n")
        csv_writer: Optional[csv.DictWriter] = None
        count = 0
        for p in profile_iter:
            if count > 0:
                fj.write(",\n")
            fj.write(json.dumps(p, ensure_ascii=False, indent=2))
            fjl.write(json.dumps(p, ensure_ascii=False) + "\n")
            if csv_writer is None:
                csv_writer = csv.DictWriter(fc, fieldnames=list(p.keys()))
                csv_writer.writeheader()
            row = {
                k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else ("" if v is None else v))
                for k, v in p.items()
            }
            csv_writer.writerow(row)
            count += 1
        fj.write("\n]\n" if count > 0 else "]\n")

    written.extend([(json_path, count), (jsonl_path, count), (csv_path, count)])
    return written


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_commit(base_dir: Path) -> Optional[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(base_dir), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        dirty = subprocess.run(
            ["git", "-C", str(base_dir), "status", "--porcelain"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return None


def write_manifest(
    manifest_path: Path,
    args: argparse.Namespace,
    base_dir: Path,
    files: List[Tuple[Path, int]],
    split_counts: List[Tuple[str, int]],
) -> Path:
    """Write a reproducibility manifest (config, environment, per-file SHA-256 & row counts)."""
    manifest = {
        "dataset": "DateGen_For_Dating_Profile",
        "generator_version": GENERATOR_VERSION,
        "baseline_year": BASELINE_YEAR,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "git_commit": _git_commit(base_dir),
        "python_version": platform.python_version(),
        "config": {
            "count": args.count,
            "preset": args.preset,
            "seed": args.seed,
            "format": args.format,
            "missing_rate": args.missing_rate,
            "cn_only": args.cn_only,
            "avatar_mode": args.avatar_mode,
            "shard_size": args.shard_size,
            "split": args.split,
        },
        "split_counts": {name or "all": n for name, n in split_counts},
        "reproducible": args.seed is not None,
        "files": [
            {"path": p.name, "records": n, "bytes": p.stat().st_size, "sha256": _sha256(p)}
            for p, n in files
        ],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_path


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
        help="Output file path (or directory when --format=all / --shard-size / --split). Defaults to datasets/",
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
    parser.add_argument(
        "--cn-only",
        action="store_true",
        help="Lock country to CN (Mainland China only) for all generated profiles",
    )
    parser.add_argument(
        "--shard-size",
        type=int,
        default=None,
        help="Split output into numbered shard files of at most N records each",
    )
    parser.add_argument(
        "--split",
        type=str,
        default=None,
        help="Split dataset into train/test (e.g. 0.8,0.2) or train/val/test (e.g. 0.8,0.1,0.1)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.count < 0:
        raise ValueError("--count must be >= 0")
    if args.shard_size is not None and args.shard_size <= 0:
        raise ValueError("--shard-size must be a positive integer")

    gen = DatingProfileGenerator(
        preset=args.preset,
        seed=args.seed,
        avatar_mode=args.avatar_mode,
        missing_rate=args.missing_rate,
        cn_only=args.cn_only,
    )

    datasets_dir = gen.base_dir / "datasets"
    base_stem = f"profiles_2020_{args.preset}"
    multi_file_mode = (args.format == "all") or (args.shard_size is not None) or (args.split is not None)

    if multi_file_mode:
        out_dir = Path(args.output) if args.output else datasets_dir
        explicit_file = None
    else:
        explicit_file = Path(args.output) if args.output else datasets_dir / f"{base_stem}.{args.format}"
        out_dir = explicit_file.parent

    if args.split:
        splits = _allocate_split_counts(args.count, _parse_split_ratios(args.split))
    else:
        splits = [("", args.count)]

    total_written_files: List[Tuple[Path, int]] = []
    next_idx = 1

    for split_name, split_count in splits:
        stem = f"{base_stem}_{split_name}" if split_name else base_stem
        if args.shard_size is not None and split_count > 0:
            n_shards = math.ceil(split_count / args.shard_size)
            remaining = split_count
            for s_idx in range(1, n_shards + 1):
                chunk_n = min(args.shard_size, remaining)
                shard_stem = f"{stem}_part{s_idx:04d}"
                files = _write_stream_for_formats(
                    gen.iter_profiles(chunk_n, start_idx=next_idx),
                    out_dir=out_dir,
                    stem=shard_stem,
                    fmt=args.format,
                )
                total_written_files.extend(files)
                next_idx += chunk_n
                remaining -= chunk_n
        else:
            files = _write_stream_for_formats(
                gen.iter_profiles(split_count, start_idx=next_idx),
                out_dir=out_dir,
                stem=stem,
                fmt=args.format,
                explicit_file=explicit_file if not multi_file_mode else None,
            )
            total_written_files.extend(files)
            next_idx += split_count

    manifest_dir = out_dir if multi_file_mode else total_written_files[0][0].parent
    manifest_path = write_manifest(
        manifest_dir / f"{base_stem}_manifest.json", args, gen.base_dir, total_written_files, splits
    )
    summary_target = str(out_dir) if multi_file_mode else str(total_written_files[0][0])
    print(
        f"Generated {args.count} profiles ({args.preset}, cn_only={args.cn_only}) "
        f"-> {len(total_written_files)} file(s) at {summary_target}; manifest: {manifest_path.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
