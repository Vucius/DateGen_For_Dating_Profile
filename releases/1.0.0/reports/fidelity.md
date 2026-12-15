# DateGen Fidelity Report — `release 1.0.0`

- **Records**: `100,000`  |  **Preset**: `general_population`  |  **Overall**: `PASS`
- Pass rule: `|obs − target| ≤ tol + 3·SE`. Tiers: A official same-definition · B official adapted · C secondary/academic · D prior.

## 1. Calibration vs 2020 targets

| Check | Observed | Target (± tol) | SE | Tier | Sev. | Status | Source |
| :--- | ---: | :--- | ---: | :-: | :-: | :-: | :--- |
| `gender_male_pct` | 51.00 | 51.24 ± 1.0 | 0.158 | A | fail | **PASS** | 七普公报(第四号): 男 51.24% |
| `age_65plus_pct` | 17.25 | 17.3 ± 1.0 | 0.119 | A | fail | **PASS** | 七普年鉴-2020 分年龄人口 (18-100 岁，65+ ≈ 17.3%) |
| `han_pct` | 91.09 | 91.11 ± 0.8 | 0.090 | A | fail | **PASS** | 七普公报(第二号) |
| `college_plus_pct` | 19.99 | 19.5 ± 2.5 | 0.126 | B | fail | **PASS** | 七普公报(第六号): 全人口 15.47%；成人口径按年龄结构换算 ≈19-20% |
| `college_plus_bj_pct` | 47.75 | 52.9 ± 7.0 | 1.029 | B | fail | **PASS** | 七普年鉴: 北京大专及以上 41.98/100 人，约为全国 15.47 的 2.71 倍；× 成人全国 19.5% |
| `college_plus_sh_pct` | 43.82 | 42.7 ± 7.0 | 1.029 | B | fail | **PASS** | 七普年鉴: 上海 33.87/100 人，约为全国 2.19 倍 |
| `college_plus_gd_pct` | 20.25 | 19.8 ± 3.0 | 0.381 | B | fail | **PASS** | 七普年鉴: 广东 15.70/100 人，约为全国 1.01 倍 |
| `income_ratio_f_over_m` | 0.79 | [0.65, 0.88] | 0.005 | C | warn | **PASS** | 2010 第三期妇女地位调查: 城镇女性为男性 67.3%；2020 前后咨询/人社口径 75%-82%（二手）；第四期(2020)未公布比例 |
| `only_child_pre1980_pct` | 3.81 | ≤ 8.0 | 0.078 | D | warn | **PASS** | 独生子女政策自 1979/1980 起；此前出生队列独生子女极少（定性依据，数值为建模假设） |
| `married_pct` | 72.58 | 71.33 ± 3.0 | 0.141 | B | fail | **PASS** | 七普长表 15 岁以上有配偶 71.33% |
| `widowed_pct` | 6.99 | 5.9 ± 1.5 | 0.081 | B | fail | **PASS** | 七普长表 丧偶 5.69% (15+)，换算到 18+ ≈5.9% |
| `divorced_pct` | 3.02 | [1.0, 3.5] | 0.054 | C | warn | **PASS** | 归档要点 1.38% 与二次转载估计 2%-3% 相互冲突，原表未核 |
| `smoke_male_pct` | 48.49 | 49.0 ± 2.0 | 0.221 | B | fail | **PASS** | 2020 总率 25.8% (卫健委) × 2018 性别结构 (疾控中心 50.5%/2.1%) |
| `smoke_female_pct` | 1.97 | 2.0 ± 0.6 | 0.063 | B | fail | **PASS** | 同上 |
| `smoke_all_pct` | 25.69 | 25.8 ± 1.5 | 0.138 | A | fail | **PASS** | 国家卫健委 2021 控烟进展通报: 15 岁及以上 25.8% |
| `drink30_male_pct` | 45.58 | 46.2 ± 2.5 | 0.221 | A | fail | **PASS** | 《中国居民营养与慢性病状况报告(2020)》: 18+ 男性 30 天内饮酒率 |
| `drink30_female_pct` | 9.93 | 10.2 ± 1.5 | 0.135 | A | fail | **PASS** | 同上 |
| `drink_daily_among_drinkers_pct` | 19.52 | 19.9 ± 3.0 | 0.236 | A | fail | **PASS** | 同上: 饮酒者中几乎每天饮酒 19.9% |
| `height_m_18_44` | 169.62 | 169.7 ± 0.6 | 0.043 | A | fail | **PASS** | 营养报告(2020) 18-44 岁男性 (底层监测 2015-2019) |
| `height_f_18_44` | 157.98 | 158.0 ± 0.6 | 0.040 | A | fail | **PASS** | 营养报告(2020) 18-44 岁女性 |
| `height_m_20_24` | 171.20 | 172.6 ± 2.0 | 0.110 | C | warn | **PASS** | 第五次国民体质监测(2020) 20-24 岁；多个转载一致，未见原表 |
| `height_f_20_24` | 159.27 | 160.6 ± 2.0 | 0.101 | C | warn | **PASS** | 同上 |
| `weight_m_adult` | 69.78 | 69.6 ± 1.0 | 0.052 | A | fail | **PASS** | 营养报告(2020) 18+ 男性均重 |
| `weight_f_adult` | 58.91 | 59.0 ± 1.0 | 0.045 | A | fail | **PASS** | 营养报告(2020) 18+ 女性均重 |
| `overweight_pct` | 35.01 | 34.3 ± 2.0 | 0.151 | A | fail | **PASS** | 营养报告(2020): 18+ 超重率 34.3% (24<=BMI<28) |
| `obese_pct` | 17.32 | 16.4 ± 2.0 | 0.120 | A | fail | **PASS** | 营养报告(2020): 18+ 肥胖率 16.4% (BMI>=28) |
| `overweight_2059_pct` | 34.88 | 35.0 ± 2.5 | 0.176 | A | warn | **PASS** | 第五次国民体质监测(2020) 20-59 岁超重 35.0% |
| `obese_2059_pct` | 17.18 | 14.6 ± 3.0 | 0.139 | A | warn | **PASS** | 第五次国民体质监测(2020) 20-59 岁肥胖 14.6% |
| `mandarin_pct` | 80.46 | 80.72 ± 2.0 | 0.125 | A | fail | **PASS** | 教育部/国家语委《中国语言文字事业发展报告(2020)》: 普通话普及率 80.72% |
| `religion_none_pct` | 89.98 | 90.0 ± 2.5 | 0.095 | B | fail | **PASS** | CGSS 2018 (Pew 2023): 无制度性宗教归属约 90% |
| `nonhetero_pct` | 5.00 | 5.0 ± 1.0 | 0.069 | C | warn | **PASS** | 中国人的性 2015: 自认同性恋 4.4%、同性爱欲 5.1% [待核原表] |
| `drug_never_pct` | 99.50 | ≥ 99.5 | 0.022 | A | fail | **PASS** | 国家禁毒委《2020年中国毒情形势报告》: 现有吸毒人员约占总人口 0.13% |
| `cn_pct` | 100.00 | ≥ 100.0 | 0.000 | A | fail | **PASS** | 预设定义: 大陆全人口抽样 |
| `jsd_age_bracket` | 0.0000 | ≤ 0.005 | 0.000 | A | fail | **PASS** | 七普年鉴-2020 分年龄人口 (JSD, bits) |
| `jsd_province` | 0.0000 | ≤ 0.005 | 0.000 | A | fail | **PASS** | 七普 31 省常住人口占比 (JSD, bits) |
| `jsd_ethnicity` | 0.0012 | ≤ 0.005 | 0.000 | A | fail | **PASS** | 七普年鉴-2020 表 2-1 56 民族 (JSD, bits) |
| `jsd_industry` | 0.0284 | ≤ 0.03 | 0.000 | B | warn | **PASS** | 七普年鉴 就业行业结构 (已按 GB/T 4754 归并到 14 类；年龄/学生/退休门控会改变分布) |

## 2. Structure checks (internal plausibility, not real-data fidelity)

| Check | Observed | Bound | Tier | Status |
| :--- | ---: | :--- | :-: | :-: |
| 学历 ↔ 年收入档 (Kendall τ-b) | 0.222 | ≥ 0.15 | D | **PASS** |
| 年龄 ↔ BMI 档 (τ-b) | 0.226 | ≥ 0.05 | B | **PASS** |
| 年龄 ↔ 已婚 (τ-b) | 0.217 | ≥ 0.1 | B | **PASS** |
| 年龄 ↔ 有子女 (τ-b) | 0.274 | ≥ 0.15 | B | **PASS** |
| 男性: 吸烟 ↔ 学历 (τ-b) | -0.087 | ≤ -0.02 | B | **PASS** |
| 运动 ↔ 健康 (τ-b) | 0.187 | ≥ 0.03 | C | **PASS** |
| 男性: 身高 ↔ 体重 (Pearson r) | 0.450 | ≥ 0.3 | B | **PASS** |
| 女性: 身高 ↔ 体重 (Pearson r) | 0.374 | ≥ 0.3 | B | **PASS** |
| 男性: 年龄 ↔ 身高 (Pearson r) | -0.324 | ≤ -0.05 | B | **PASS** |
| 现居城市线级(高→低) ↔ 年收入档 (τ-b) | 0.230 | ≥ 0.03 | B | **PASS** |

## 3. Comparison with reference microdata

_Not run (no `--reference`). Without real microdata this report is **calibration** evidence only; it does not establish joint-distribution fidelity._

## 4. Association matrix (bias-corrected Cramér's V)

See the JSON report (`association_matrix`).
