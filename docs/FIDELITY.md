# Fidelity evaluation guide

`scripts/fidelity_report.py` quantifies how closely a generated dataset follows its 2020 targets and,
when real microdata is available, how close its *joint* structure is to reality.

## 1. Calibration + structure report (no external data needed)

```bash
python3 scripts/generate_profiles.py -n 50000 --preset general_population --format jsonl --seed 2020 \
  -o datasets/gp_2020.jsonl
python3 scripts/fidelity_report.py datasets/gp_2020.jsonl \
  --report-md datasets/gp_2020_fidelity.md --report-json datasets/gp_2020_fidelity.json
echo $?   # 0 = every fail-severity check passed, 1 = at least one failed, 2 = usage / IO error
```

* The preset is auto-detected from the `*_manifest.json` next to the data (or pass `--preset`).
* A calibration check passes when `|observed − target| ≤ tol + 3·SE`, so a pass is not a sampling accident and
  a very large run cannot fail on noise alone. Targets, tolerances, tiers and sources live in
  [`range_references/calibration_targets.json`](../range_references/calibration_targets.json).
* `fail` checks gate the exit code; `warn` checks (weak or conflicting evidence) are only reported.
* Only `general_population` is compared with national statistics. `urban_dating` / `tier1_elite` are selected
  populations: they get structure checks and the association matrix only.
* Structure checks assert direction and minimum effect size (e.g. Kendall τ-b education↔income ≥ 0.15). They
  show the generator is internally plausible; they do **not** show agreement with real data.

## 2. Comparing with real microdata (`--reference`)

No real microdata ships with this repository. CGSS (<http://cgss.ruc.edu.cn>), CFPS
(<https://opendata.pku.edu.cn/dataverse/CFPS>) and CHARLS (<https://charls.pku.edu.cn>) are free for academic
use but require registration and acceptance of a data-use agreement, so you must download them yourself.

1. Recode the real survey into this project's field names and value vocabularies (see `dicts/` and
   `schema/profile.schema.json`). Only the fields the report uses are needed: `age`, `gender`, `education`,
   `annual_income`, `marital_status`, `offspring`, `smokes`, `drinks`, `exercise`, `health_status`,
   `height_cm`, `weight_kg`, `current_location.tier_2020`, `industry`, `religion`, `social_frequency`
   (missing fields are skipped, not errors). Save as `.csv`/`.jsonl`.
2. Run:

```bash
python3 scripts/fidelity_report.py datasets/gp_2020.jsonl --reference real_recoded.jsonl \
  --report-md datasets/fidelity_vs_real.md
```

It reports per-feature marginal JSD, the mean absolute difference between the two Cramér's V matrices
(`assoc_mad`) and whether each structure statistic has the same sign in both datasets. Default gates
(`reference_thresholds` in the targets file): worst marginal JSD ≤ 0.05, `assoc_mad` ≤ 0.06.

> [!WARNING]
> Compare like with like: select the matching population in the real survey (age ≥ 18, mainland, same
> year window) and use the `general_population` preset. Comparing the urban presets with a national survey
> will — correctly — fail.

## 3. What is still missing

* TSTR / TRTR (train on synthetic, test on real) needs a modelling library (scikit-learn) that this
  stdlib-only repo deliberately does not depend on; run it in your own environment on the exported data.
* Privacy / near-duplicate metrics (distance-to-closest-record) are not meaningful here because records are
  sampled from marginals, not from individuals; the ethics statement should say so explicitly.
* Quality of free text (`hobbies`, `summary_text`) is out of scope: those fields are template-generated.
