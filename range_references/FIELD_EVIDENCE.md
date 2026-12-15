# 字段证据等级台账 (Field Evidence Ledger)

本台账回答一个问题：**数据集里的每个字段，其分布到底有多少真实统计依据？**
它是 [SOURCES.md](SOURCES.md)（来源登记）的“可用于论文”的精简版，并与可执行的校准检查绑定
（[calibration_targets.json](calibration_targets.json) + `scripts/fidelity_report.py`）。

> [!IMPORTANT]
> 本数据集是**合成数据**。只有标记为 **A/B** 且带“校准检查”的字段，其**边缘分布**经过了量化校准。
> **任何字段之间的联合分布（相关性）都没有用真实微观数据验证过**——`fidelity_report.py --reference`
> 已就绪，但 CGSS / CFPS 等微观数据需自行申请（见 [FIDELITY.md](../docs/FIDELITY.md)）。
> 论文中应写成“边缘分布按 2020 年官方统计校准；联合结构为建模假设”，不要写成“反映真实人群”。

## 证据等级

| 等级 | 含义 | 论文表述建议 |
| :-: | :--- | :--- |
| **A** | 官方统计，口径与字段一致，已有自动校准检查 | “按 {来源 年份} 校准” |
| **B** | 官方统计，但年份偏移或口径经换算（换算方式已记录），有校准检查 | “按 {来源} 换算校准（{年份}）” |
| **C** | 学术/行业/转载来源，或来源间冲突，仅作 `warn` 检查 | “参考 {来源}，未经原表核验” |
| **D** | 建模先验，无量化依据 | “建模先验，不代表真实人群” |
| **E** | 由其他字段规则推导 / 工程字段 | “规则派生” |

`urban_dating` / `tier1_elite` 是**自选择人群**（线上相亲用户），**没有全国统计可对照**；
下表的校准检查只对 `general_population` 预设生效，两个城市预设的所有分布本质上都是 D 级先验。

## 逐字段

| # | 字段 | 等级 | 数据年份 | 锚点 / 依据 | 校准检查 | 备注 |
| :-: | :--- | :-: | :-: | :--- | :--- | :--- |
| 1 | `user_id` | E | — | 顺序编号 | — | 唯一性由校验器检查 |
| 2 | `name` | B | 2020 | 公安部姓名报告：姓氏权重、分年代名字库 | — | 20k 条唯一率约 86.6%，重名不可避免 |
| 3 | `gender` | A | 2020 | 七普公报(第四号) | `gender_male_pct` | 仅 general_population；城市预设为设计值 |
| 4 | `sexual_orientation` | C | 2015 | 中国人的性 2015 自认同性恋 4.4% / 同性爱欲 5.1% | `nonhetero_pct` (warn) | 原表未核；同性/双性拆分为 D |
| 5 | `age` | A | 2020 | 七普年鉴分年龄人口 | `age_65plus_pct`, `jsd_age_bracket` | |
| 6 | `birthday` | E | — | 由 age 推导 | — | |
| 7 | `country` | E | — | 预设定义 | `cn_pct` | 海外权重为工程假设 (D) |
| 8 | `hukou_location` | A | 2020 | 七普 31 省人口；GB/T 2260 | `jsd_province` | 市/区级权重为线级代理 (D) |
| 9 | `current_location` | D | 2020 | 第一财经 2020 城市线级 | — | 迁移流向为建模假设 |
| 10 | `avatar` | E | — | 空串/占位 | — | |
| 11 | `race_ethnicity` | A | 2020 | 七普年鉴表 2-1 (56 民族) | `han_pct`, `jsd_ethnicity` | 省内民族比例为提示值 |
| 12 | `languages` | B | 2020 | 语委报告：普通话 80.72% | `mandarin_pct` | 英语/日语等为 D；v2.1.0 起 general_population 按年龄×学历校准普通话 |
| 13 | `education` | B | 2020 | 七普公报(第六号) | `college_plus_pct`, `college_plus_{bj,sh,gd}_pct` | 成人口径为换算值；v2.2.0 起按居住省加入地区梯度（仅 6 省有七普锚点，其余 25 省共享残差比例） |
| 14 | `industry` | B | 2020 | 七普年鉴就业行业 → 14 类归并 | `jsd_industry` (warn) | 归并与门控会偏离原结构 |
| 15 | `annual_income` | B/C | 2020 | 统计局分行业工资 + 对数正态拟合；性别差异系数 F/M≈0.79 | `income_ratio_f_over_m` (warn) | 性别比无 2020 官方公布值（2010 城镇 67.3%，二手口径 75%-82%）；无个人收入分布微观校验；v2.3.0 起含性别项 |
| 16 | `income_bracket` | E | — | 由 annual_income 推导 | — | |
| 17 | `marital_status` | B | 2020 | 七普长表 | `married_pct`, `widowed_pct`, `divorced_pct` (warn) | 离婚占比来源冲突，见补充核验 §11 |
| 18 | `offspring` | C | 2020 | 民政/七普家庭结构 | — | 与婚姻联动规则为 D |
| 19 | `credit_score` / `credit_rating` | D | — | 央行未公布分布 | — | 商业口径，建模先验 |
| 20 | `family_background` | C/D | 2020 | 户规模、独生子女率(80/90 后)；1980 年前出生队列仅有定性依据 | `only_child_pre1980_pct` (warn, max 8%) | 1980 年后分城乡取值针对相亲主体；1980 年前数值（1970 前 3%、1970s 4%–8%）为建模假设 (D)；v2.3.0 修正此前对所有早期队列统一 25% 的错误 |
| 21 | `height_cm` | A/C | 2015-19 / 2020 | 营养报告 18-44 岁；体质监测 20-24 岁 | `height_*_18_44` (fail), `height_*_20_24` (warn) | 两项调查相差约 1.5 cm，已折中并加代际斜率 |
| 22 | `weight_kg` | A | 2015-19 | 营养报告 18+ 均重；超重 34.3% / 肥胖 16.4% | `weight_*_adult`, `overweight_pct`, `obese_pct` | v2.1.0 改为年龄相关 BMI |
| 23 | `measurements_cm` | D | 1988/2014-18 | 无全国 2020 厘米均值 | — | 由身高/BMI 回归生成，**不应用作真实三围** |
| 24 | `health_status` | C | 2020 | 营养/体质/心理蓝皮书 | — | 多因素线性模型系数为 D |
| 25 | `smokes` | B | 2020/2018 | 总率 25.8%；性别结构 2018 | `smoke_*_pct` | 性别拆分为推算；学历梯度为 D |
| 26 | `drinks` / `alcohol_frequency` | A | 2020 | 营养报告：30 天饮酒率 M46.2%/F10.2%，每天饮酒 19.9% | `drink30_*`, `drink_daily_*` | **仅 general_population**；城市预设沿用旧先验 (D) |
| 27 | `drugs` | A | 2020 | 毒情报告：0.13% | `drug_never_pct` | |
| 28 | `diet` | C | 2020 | 江西食物过敏调查 5.8% | — | 素食比例为 D |
| 29 | `exercise` | C | 2020 | 全民健身公报：经常锻炼 30.3% | — | 档位与“≥3 次/周”不能严格对应，**未设检查** |
| 30 | `travel_frequency` | D | 2019 | 文旅部公报 (2020 为疫情异常年) | — | |
| 31 | `social_frequency` | D | — | CAICT 方向性佐证 | — | |
| 32 | `interest_tags` / `music_pref` / `movie_pref` | C | 2020 | 艾瑞/猫眼/CAICT | — | 权重为行业口径，非概率样本 |
| 33 | `hobbies` | E | — | 模板拼接 | — | **模板文本，不适合作为 NLP 语料** |
| 34 | `pets` | C | 2020 | 派读宠物白皮书 | — | |
| 35 | `mbti` | D | — | 网测平台口径 | — | 刻意反映线上自选择偏差 |
| 36 | `attachment_style` | D | 2006 文献 | ECR 中文版综述 | — | |
| 37 | `values_priority` | D | — | CGSS 综述（定性） | — | |
| 38 | `consumption_view` | C | 2020 | CAICT 信息消费调查 | — | |
| 39 | `family_view` | D | 2020 | 来源原文未找到 | — | |
| 40 | `religion` | B | 2018 | CGSS 2018 (Pew 2023) | `religion_none_pct` | 年份偏移 |
| 41 | `political_views` | D | — | 无量化来源 | — | |
| 42 | `emotional_needs` | D | — | 方向性佐证 | — | |
| 43 | `relationship_history` | D | — | 无全国数据 | — | 受年龄/婚姻约束 |
| 44 | `deal_breakers` | D | — | 方向性佐证 | — | |
| 45 | `distance_tolerance` | D | 2020 | DT 财经 N=5,190 方向一致 | — | |
| 46 | `willing_to_move` | D | — | 无量化来源 | — | |
| 47 | `partner_preference` | E | — | 由本人画像 + 规则推导 | — | **与本人属性强耦合，不是独立偏好信号** |

## 联合结构（相关性）的证据状态

| 关系 | 状态 |
| :--- | :--- |
| 学历↔收入、年龄↔BMI、年龄↔婚姻/子女、吸烟↔学历、运动↔健康、身高↔体重、年龄↔身高、城市线级↔收入 | 仅有**方向与最小效应量**检查（`structure_checks`），属内部合理性，**不是对真实数据的拟合** |
| 其余所有字段对 | 未验证；`fidelity_report.py` 输出 15×15 Cramér's V 矩阵供对照真实数据 |
| 与真实微观数据（CGSS/CFPS/CHARLS）的边缘/关联/方向对比 | **未执行**——无数据；工具已就绪（`--reference`） |

## 如何在论文里引用

1. 数据为合成，生成器版本、seed、git commit 见各 `*_manifest.json`。
2. 引用 `fidelity_report.py` 的 Markdown/JSON 输出作为校准证据，并**同时声明联合分布未经真实数据验证**。
3. 对 C/D 级字段不要使用“2020 年统计”措辞；对城市预设写明“自选择人群设计值”。
