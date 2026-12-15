# DateGen For Dating Profile

Dating Profile Dataset Generator and Dictionary Registry.

This repository provides structured dictionaries, configuration files, and tools for programmatically generating high-quality simulated dating profile datasets based on a standard dating profile schema.

> [!IMPORTANT]
> - 本项目的字典数据（如行政区划、民族、宗教、消费观念、信用评级等）和数值范围设计，主要是基于**中国大陆地区**的社会背景、统计数据及文化习惯进行制定的。如果您的应用面向其他国家或地域，请务必根据当地实际情况、法律法规和文化差异对相应字典和数据范围进行调整。
> - 本项目及字典中的所有数据定义与统计范围**以 2020 年为基准**。如在其他年份（历史年份或未来年份）使用，请根据当时的实际社会和经济状况调整数据范围。
> - 并非所有字段的统计依据都来自 2020 年：吸烟（2020 年总率 + 2018 年性别结构）、宗教（CGSS 2018）、身高体重（2015–2019 监测，以 2020 年体质监测交叉验证）、三围（GB/T 10000）等存在年份偏移，MBTI/依恋类型等为建模先验。逐字段年份与 2020 替代来源见 [SOURCES.md §五](range_references/SOURCES.md)。

---

## Directory Structure

```text
DateGen_For_Dating_Profile/
├── data format specification.org   # Original schema & data range specification
├── LICENSE                          # MIT (source code)
├── LICENSE-DATA                     # CC BY-NC-SA 4.0 (datasets, dictionaries, docs)
├── LICENSING.md                     # Which licence applies to which files
├── TODO.md                          # Critical path to "academically usable" (owner actions only)
├── MEMO.md                          # Deferred items, each with a trigger for when to pick it up
├── README.md                        # Documentation (This file)
├── docs/                            # DATASET_CARD.md (datasheet + ethics), FIDELITY.md, FEDERATED.md
├── releases/                        # Built releases: reports, SHA256SUMS, RELEASE.json (data shards git-ignored)
├── datasets/                        # Output folder for generated dating profile datasets
│   └── .gitkeep
├── dicts/                           # Standardized categorical dictionary files (JSON)
│   ├── alcohol_frequency.json
│   ├── attachment_style.json
│   ├── china_regions_2020.json      # 2020 China 31 provinces, city tiers & GB/T 2260 codes
│   ├── chinese_names_pool.json      # 2020 surname weights & cohort given-name pool
│   ├── consumption_view.json
│   ├── countries.json               # ISO 3166-1 country codes & names
│   ├── credit_rating.json
│   ├── deal_breakers.json
│   ├── diet.json
│   ├── distance_tolerance.json
│   ├── drinks.json
│   ├── drugs.json
│   ├── education.json
│   ├── emotional_needs.json
│   ├── exercise.json
│   ├── family_background.json
│   ├── family_view.json
│   ├── gender.json
│   ├── health_status.json
│   ├── income_brackets.json
│   ├── industries.json
│   ├── interest_tags.json
│   ├── languages.json
│   ├── marital_status.json
│   ├── mbti.json
│   ├── movie_pref.json
│   ├── music_pref.json
│   ├── offspring.json
│   ├── pets.json
│   ├── political_views.json
│   ├── race_ethnicity.json
│   ├── religion.json
│   ├── sexual_orientation.json
│   ├── smokes.json
│   ├── social_frequency.json
│   ├── travel_frequency.json
│   ├── values_priority.json
│   └── willing_to_move.json
├── range_references/                # Reference documents explaining data ranges and intervals
│   ├── SOURCES.md                   # Master data source & authority registry for all 38 dicts
│   ├── FIELD_EVIDENCE.md            # Per-field evidence grade (A-E) & what is / is not validated
│   ├── calibration_targets.json     # Machine-readable 2020 targets, tolerances & tiers
│   └── Archive/                     # 2020-baseline statistical digests, PDFs & snapshots
├── schema/                          # Machine-readable JSON Schema (Draft 2020-12)
│   └── profile.schema.json
├── scripts/                         # Script directory
│   ├── dategen_rules.py             # Shared constants & cross-field rules (generator + validator)
│   ├── generate_dicts.py            # Script to generate categorical dictionary JSON files
│   ├── build_release.py             # Reproducible, hash-pinned release builder (generate + validate + fidelity + SHA256SUMS)
│   ├── fidelity_report.py           # Quantitative fidelity report (calibration, JSD, structure, optional real-data comparison)
│   ├── partition_clients.py         # Federated-learning client partitioner (iid / group / dirichlet) with heterogeneity manifest
│   ├── generate_profiles.py         # Core 2020-baseline streaming dataset generator
│   └── validate_dataset.py          # Automated dataset quality validator & 2020 Data Card auditor
└── tests/                           # Automated schema & statistical consistency tests
    └── test_generate_profiles.py
```

---

## Directory Descriptions

### 1. `dicts/`
Contains standardized categorical values, options, and structured JSON structures extracted from the data format specification. These files are used as the vocabulary/choices when generating profile properties.

### 2. `datasets/`
The target output folder where generated profile datasets (e.g. JSON, CSV formats) will be saved.

### 3. `range_references/`
Contains reference documents, explanations, standards, or criteria explaining value ranges and intervals for various profile fields:
- [SOURCES.md](range_references/SOURCES.md): Master traceability table mapping all 38 dictionaries and non-dictionary fields to their 2020-baseline statistical sources, authority tiers, standards, and scope/methodology notes.
- `Archive/`: Structured statistical digests (`.md`) and archived first-hand reports (`.pdf`, `.mhtml`).

### 4. `schema/`
Contains the machine-readable JSON Schema (Draft 2020-12) in [profile.schema.json](schema/profile.schema.json) defining all 51 profile properties, required/nullable types, value bounds, and enum vocabularies.

### 5. `scripts/`
Contains utility scripts:
- `dategen_rules.py`: Single source of truth for constants and cross-field constraints (education minimum ages, credit score/rating mapping, semantic keyword sets) shared by the generator and the validator.
- `generate_dicts.py`: Extracts and writes the 35 categorical dictionary JSON files.
- `generate_profiles.py`: Programmatically generates 2020-baseline simulated dating profile datasets (JSON, JSONL, CSV) with O(1)-memory streaming, sharding, train/val/test splitting, strict cross-field coherence, leakage-free missingness, and a reproducibility manifest (`*_manifest.json`: config, git commit, Python version, per-file SHA-256 and row counts).
- `build_release.py`: One-command official release (`--version 1.0.0`): generates the sharded `general_population` dataset, audits it, runs the fidelity checks, and writes `SHA256SUMS` + `RELEASE.json`. Refuses to run on a dirty git tree (or use `--allow-dirty` for a marked draft) and fails on any violation. See [docs/DATASET_CARD.md](docs/DATASET_CARD.md) for scope, limitations and ethics.
- `fidelity_report.py`: Quantitative statistical-fidelity audit. Checks observed marginals against [`calibration_targets.json`](range_references/calibration_targets.json) (`|obs − target| ≤ tol + 3·SE`), Jensen–Shannon distances to census distributions, known-direction association checks, a 15×15 Cramér's V matrix, and — if you supply recoded real microdata via `--reference` — marginal/association/direction agreement. Exit code is non-zero when a `fail`-severity check fails. See [docs/FIDELITY.md](docs/FIDELITY.md).
- `partition_clients.py`: Splits a dataset into FL client shards (`iid`, feature-skewed `group`, label-skewed `dirichlet`) with an optional IID global test set and a manifest of per-client label/feature skew (JSD). See [docs/FEDERATED.md](docs/FEDERATED.md).
- `validate_dataset.py`: Audits any generated dataset (`.json`, `.jsonl`, `.csv`, or sharded directory) against the **full JSON Schema** (all 51 fields), `user_id` uniqueness, hard cross-field rules (audit fails on any violation), and soft semantic plausibility warnings, then outputs a 2020 baseline Data Card report. In a directory, manifests are ignored and duplicate formats of the same stem (e.g. after `--format all`) are read only once.

### 6. `tests/`
Contains automated tests verifying schema ranges, dictionary conformance, logical redlines, streaming/sharded/split exports, and 2020 statistical distributions.

---

## Profile Fields & Data Ranges Reference

Below is a summary of the profile attributes defined in the schema:

### 1. Basic Profile (基础身份信息)

| Field | Required | Format / Range / Allowed Values | Dictionary File |
| :--- | :---: | :--- | :--- |
| **姓名** (Name) | Yes | Free text (Length limit: 2 - 50 characters) | [chinese_names_pool.json](dicts/chinese_names_pool.json) |
| **性别** (Gender) | Yes | `["男", "女"]` | [gender.json](dicts/gender.json) |
| **性取向** (Orientation) | Yes | `["异性恋", "同性恋", "双性恋"]` | [sexual_orientation.json](dicts/sexual_orientation.json) |
| **年龄 / 生日** (Age/Birthday) | Yes | Age: `[18, 100]` (int)<br>Birthday: `[1920-01-01, 2002-12-31]` | - |
| **国家** (Country) | Yes | ISO code (e.g. `"CN"`, `"US"`) or name in Chinese | [countries.json](dicts/countries.json) |
| **户籍/工作生活地** (Location) | Yes | Administrative division codes or city name | [china_regions_2020.json](dicts/china_regions_2020.json) |
| **照片/头像** (Avatar) | No | Image file, URL, or empty string | - |
| **种族/民族** (Race/Ethnicity) | No | 56 Chinese ethnic groups or international race groups | [race_ethnicity.json](dicts/race_ethnicity.json) |
| **语言能力** (Languages) | No | Multiselect list of languages | [languages.json](dicts/languages.json) |

### 2. Socioeconomic Attributes (社会与经济属性)

| Field | Required | Format / Range / Allowed Values | Dictionary File |
| :--- | :---: | :--- | :--- |
| **学历** (Education) | Yes | `["高中及以下", "大专", "本科", "硕士", "博士"]` | [education.json](dicts/education.json) |
| **工作/行业/收入** (Job/Income) | Yes | Industry list & income range `[0, 10,000,000+]` or brackets | [industries.json](dicts/industries.json)<br>[income_brackets.json](dicts/income_brackets.json) |
| **婚姻状况** (Marital Status) | Yes | `["未婚单身", "离异单身", "丧偶单身", "恋爱中/有伴侣", "已婚"]` | [marital_status.json](dicts/marital_status.json) |
| **offspring** (Children) | Yes | Children custody/presence options (no empty value, per specification) | [offspring.json](dicts/offspring.json) |
| **信用分/征信** (Credit Score) | No | Sesame Credit `[350, 950]` or rating list | [credit_rating.json](dicts/credit_rating.json) |
| **family_background** (Family) | No | Structured siblings, parents social security & status | [family_background.json](dicts/family_background.json) |

### 3. Physical & Health Traits (外在身心体征)

| Field | Required | Range / Format |
| :--- | :---: | :--- |
| **身高** (Height) | No | Integer `[100, 250]` (cm) |
| **weight** (Weight) | No | Integer `[30, 200]` (kg) |
| **三围比例** (Measurements) | No | `[Bust, Waist, Hips]` where Bust: `[60, 130]`, Waist: `[45, 120]`, Hips: `[70, 130]` (cm) |
| **健康状况** (Health) | No | Options defined in [health_status.json](dicts/health_status.json) |

### 4. Lifestyle & Habits (生活习惯与日常社交)

- **smokes** (Smoking Habit): [smokes.json](dicts/smokes.json)
- **drinks** (Drinking Habit): [drinks.json](dicts/drinks.json)
- **alcohol_frequency** (Drinking Freq): [alcohol_frequency.json](dicts/alcohol_frequency.json)
- **drugs** (Drug/Med Usage): [drugs.json](dicts/drugs.json)
- **diet** (Dietary Habits): [diet.json](dicts/diet.json)
- **exercise** (Exercise Frequency): [exercise.json](dicts/exercise.json)
- **travel_frequency** (Travel Frequency): [travel_frequency.json](dicts/travel_frequency.json)
- **social_frequency** (Social Active Freq): [social_frequency.json](dicts/social_frequency.json)

### 5. Interests & Hobbies (兴趣爱好)

- **interest_tags** (Interests Tags): [interest_tags.json](dicts/interest_tags.json)
- **hobbies** (Specific Hobbies): Free text, recommended limit 200 characters.
- **music_pref** (Music Genres): [music_pref.json](dicts/music_pref.json)
- **movie_pref** (Movie Genres): [movie_pref.json](dicts/movie_pref.json)
- **pets** (Pets Likings): [pets.json](dicts/pets.json)

### 6. Values & Psychology (思想观念与心理特质)

- **性格/心理** (Personality): 16 MBTI Types [mbti.json](dicts/mbti.json)
- **attachment_style** (Attachment): [attachment_style.json](dicts/attachment_style.json)
- **values_priority** (Values Priority): Priority list of 5 pillars [values_priority.json](dicts/values_priority.json)
- **消费观念** (Consumption View): [consumption_view.json](dicts/consumption_view.json)
- **家庭观念** (Family View): [family_view.json](dicts/family_view.json)
- **religion** (Religion): [religion.json](dicts/religion.json)
- **political_views** (Political Views): [political_views.json](dicts/political_views.json)

### 7. Relationship Orientation (情感态度与关系倾向)

- **emotional_needs** (Emotional Needs): [emotional_needs.json](dicts/emotional_needs.json)
- **relationship_history** (Dating History): Number of relationships `[0, 20]`, longest single time `[0, 120]` months.
- **deal_breakers** (Dealbreakers/Redflags): [deal_breakers.json](dicts/deal_breakers.json)
- **distance_tolerance** (Distance Tolerance): [distance_tolerance.json](dicts/distance_tolerance.json)
- **willing_to_move** (Willingness to Relocate): [willing_to_move.json](dicts/willing_to_move.json)
- **择偶要求** (Partner Requirement): Structured `preferred` / `forbidden` filters plus summary text. `null` when missing **or** when `marital_status == "已婚"` (structurally not applicable).

---

## Generating Simulated Dating Profile Datasets

Run `scripts/generate_profiles.py` from the project root (pure Python 3 standard library, no third-party dependencies, O(1)-memory streaming export):

```bash
# Generate 1,000 urban dating profiles (JSON, reproducible seed)
python3 scripts/generate_profiles.py -n 1000 --preset urban_dating --format json --seed 2020

# Generate 500 Tier-1 elite dating profiles in all formats (JSON + JSONL + CSV)
python3 scripts/generate_profiles.py -n 500 --preset tier1_elite --format all --seed 42

# Generate 10,000 Mainland-China-only profiles split into train/val/test & 2,000-row shards
python3 scripts/generate_profiles.py -n 10000 --preset general_population --cn-only \
  --split 0.8,0.1,0.1 --shard-size 2000 --format jsonl --missing-rate 0.10 --seed 2020

# Validate any generated dataset and emit a 2020 baseline Data Card report
python3 scripts/validate_dataset.py datasets/profiles_2020_urban_dating.json \
  --report-md datasets/audit_report.md

# Quantify fidelity to the 2020 targets (preset auto-detected from the manifest)
python3 scripts/fidelity_report.py datasets/profiles_2020_general_population.jsonl \
  --report-md datasets/fidelity.md --report-json datasets/fidelity.json

# Partition into 10 province-based federated clients + 10% IID global test set
python3 scripts/partition_clients.py datasets/profiles_2020_general_population.jsonl -o datasets/fl \
  --scheme group --key current_location.province --clients 10 --label education --holdout 0.1 --seed 7
```

Available presets:
- `urban_dating` (default): 通用城市相亲/交友用户分布（2020 基准，主体 18–45 岁）
- `tier1_elite`: 一线/新一线高学历相亲用户分布
- `general_population`: 2020 年全国成年人口通用基准抽样（18–100 岁，对齐七普行业与民族分布）

Key CLI options:
- `--cn-only`: Lock `country` to `"CN"` (otherwise ~4% overseas Chinese/student profiles with matching overseas cities).
- `--missing-rate R`: Simulate realistic grouped optional field missingness (`0.0` to `0.8`), keeping coupled pairs (`credit_score`/`credit_rating`, `height_cm`/`weight_kg`) coherent. The MCAR mask is drawn **before** derivation, so derived fields (e.g. `partner_preference`) never leak a masked value.
- `--shard-size N`: Split output into numbered shard files of at most `N` records each.
- `--split 0.8,0.1,0.1`: Deterministically partition output into `train`/`val`/`test` (or 2-way `train`/`test`).

> [!NOTE]
> Only `general_population` is calibrated against national statistics. `urban_dating` / `tier1_elite` are selected
> (online-dater) populations: their distributions are design priors. Joint distributions (correlations) have **not**
> been validated against real microdata — see [FIELD_EVIDENCE.md](range_references/FIELD_EVIDENCE.md).

Runtime has **no third-party dependencies** (see `requirements.txt`; Python ≥ 3.9). CI (`.github/workflows/tests.yml`)
runs the unit tests plus a generate → validate → fidelity → partition smoke test on Python 3.9–3.12. Cite via
`CITATION.cff` (fill in the repository URL before release) and always report generator version, seed and preset.

### Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Regulating and Re-generating Dictionaries

If the specification rules or allowed values change, you can update the script `scripts/generate_dicts.py` and run it from the root of this project:

```bash
python3 scripts/generate_dicts.py
```

---

## License

Dual-licensed: **MIT** for the source code, **CC BY-NC-SA 4.0** for the generated datasets, dictionaries and documentation.
Third-party PDFs/web snapshots under `range_references/Archive/` belong to their original publishers. Details:
[LICENSING.md](LICENSING.md). Open owner tasks before a public release: [TODO.md](TODO.md); deferred items: [MEMO.md](MEMO.md).
