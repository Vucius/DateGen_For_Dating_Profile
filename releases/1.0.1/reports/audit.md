# Dataset Quality Audit Report — `release 1.0.1`

- **Audit Status**: `PASS (0 violations, 0 soft warnings)`
- **Total Records**: `100,000`
- **Name Uniqueness**: `72,203` (72.2%)
- **Hobbies Uniqueness**: `99,315` (99.31%)
- **Ethnicities Covered**: `44`

## 1. Hard Schema & Cross-Field Violations

No schema or cross-field logical violations detected.

## 2. Soft Semantic Plausibility Warnings

No semantic plausibility warnings.

## 3. 2020 Baseline Demographic & Health Summary

| Metric | Observed Value | 2020 Reference Anchor |
| :--- | :--- | :--- |
| Gender Split | {'男': 51.0, '女': 49.0} | 七普 男 51.24% / 女 48.76% |
| Age (Mean / Median / Range) | 46.94 / 47.0 / [18, 100] | 范围 [18, 100] |
| Age 65+ Share | 17.25% | 七普 成年人中约 17.2%（general_population） |
| Han Ethnicity Share | 91.09% | 七普 91.11% |
| College+ (大专及以上) Share | 19.99% | 七普 成年人约 19–20%（general_population） |
| Mainland China (`CN`) Share | 100.0% | 96%–100% |
| Male / Female Mean Height | 167.65 cm / 156.22 cm | 2020 营养报告 18–44 岁 169.7 / 158.0 cm |
| Male / Female Mean Weight | 69.78 kg / 58.91 kg | 2020 营养报告 成人 69.6 / 59.0 kg |
| Male / Female Smoking Rate | 48.49% / 1.97% | 2020 总率 25.8%；性别按 2018 结构推算 49.0% / 2.0% |
| Exercise 4+/week Share | 14.8% | 2020 全民健身 经常锻炼(≥3次/周) 成人约 30%（口径不完全对应） |
| Healthy Rate (Regular vs No Exercise) | 36.11% vs 11.82% | 运动显著正向保护 |
| Annual Income (Median / Mean) | ¥44,000 / ¥57,422 | 城镇私营 ¥57.7k / 非私营 ¥97.4k |
| Top 5 Industries | {'其他': 36.59, '传统制造/工业': 15.51, '消费品/零售': 11.62, '建筑/房地产': 9.9, '餐饮/旅游/服务业': 6.93} | 按预设口径区分 |
| Education Distribution | {'高中及以下': 80.01, '大专': 9.86, '本科': 8.68, '硕士': 1.29, '博士': 0.16} | 按预设口径区分 |
| City Tier Distribution | {'三线': 25.82, '四线': 19.6, '二线': 19.42, '新一线': 18.44, '一线': 8.72, '五线': 8.0} | 含一至五线及海外 |

## 4. Field Missingness (%)

`{'partner_preference': 72.58}`
