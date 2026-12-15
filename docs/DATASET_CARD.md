# Dataset Card — DateGen (synthetic mainland-China dating profiles, 2020 baseline)

Format follows *Datasheets for Datasets* (Gebru et al.). Facts below are checked against the repository at
generator **2.3.0**; numbers come from `releases/<version>/reports/` and
[`range_references/FIELD_EVIDENCE.md`](../range_references/FIELD_EVIDENCE.md).

## 1. Motivation
* **Purpose**: a *synthetic* tabular population of dating-app-style profiles for methodology experiments —
  primarily federated-learning (FL) algorithm comparisons under controlled heterogeneity — where real user data
  cannot be shared.
* **Not** built to describe, predict or make decisions about real people or the real dating market.
* Created and maintained by the repository owner (see `CITATION.cff`). No external funding is recorded.

## 2. Composition
* **Instance**: one fictional adult profile, 50 fields (schema: [`schema/profile.schema.json`](../schema/profile.schema.json)):
  identity (name, gender, orientation, age, birthday, locations, ethnicity, languages), socio-economic
  (education, industry, income, marital status, offspring, credit), body/health, lifestyle, interests,
  values/psychology, relationship attitudes, and a derived `partner_preference`.
* **Size**: any `N` (generator is streaming). Reference release: 100,000 records, `general_population` preset,
  4 shards of 25,000.
* **Presets**: `general_population` (adults 18–100, calibrated to national marginals) and two *selected-population*
  presets `urban_dating`, `tier1_elite` (design priors; **no national anchor**).
* **Missing values**: none by default; `--missing-rate` adds grouped, completely-at-random missingness.
  `partner_preference` is structurally null for married profiles (~73% in `general_population`).
* **Labels / targets**: none are defined. Typical FL tasks use an existing field (e.g. `education`,
  `marital_status`, `health_status`) as a pseudo-label — pick it deliberately.
* **Real individuals**: none. The generator reads only aggregate statistics (census tables, survey marginals,
  surname frequency tables). Any resemblance of a name/birthday/location combination to a real person is coincidental
  (≈16% of names repeat at 30k records, so names are not identifiers; `user_id` is).

## 3. Collection / generation process
* Pure-Python sampler (`scripts/generate_profiles.py`), seeded; output is byte-identical for the same seed,
  code version and preset, independent of `PYTHONHASHSEED` (verified).
* Hard cross-field rules (minimum degree ages, legal marriage age, credit score ↔ rating, diet/religion/alcohol
  consistency, …) are enforced at generation time and audited by `scripts/validate_dataset.py` (0 violations on
  all presets at 30k records).
* Every output has a manifest (`*_manifest.json`: config, generator version, git commit with `-dirty` flag,
  Python version, per-file SHA-256). Official releases are built by `scripts/build_release.py`, which refuses a
  dirty git tree and fails on any audit violation or failed fidelity check.

## 4. Preprocessing / splits
* No cleaning. Optional hold-out splits (`--split`) and FL client partitions
  (`scripts/partition_clients.py`: `iid`, feature-skewed `group`, label-skewed `dirichlet`) are deterministic and
  recorded in manifests; see [FEDERATED.md](FEDERATED.md).

## 5. Evidence and validation (what is and is not established)
| Level | Status |
| :--- | :--- |
| Hard logical constraints | Audited, 0 violations (all presets) |
| **Marginals of `general_population`** | Calibrated to 2020 official statistics where available: 37 automatic checks (`|obs−target| ≤ tol + 3·SE`), all fail-severity checks pass; weak/conflicting anchors are `warn` only. Evidence grade per field in FIELD_EVIDENCE.md |
| Regional structure | Only college+ prevalence by province has census anchors (6 provinces + residual) |
| Known-direction associations | 10 structure checks (education↔income, age↔BMI, …) — internal plausibility only |
| **Joint distribution vs real data** | **Not validated.** `fidelity_report.py --reference` exists but no CGSS/CFPS/CHARLS microdata was used |
| `urban_dating`, `tier1_elite` | Design priors only; not calibrated to any statistic |
| Fields graded D/E | modelling priors or rule-derived (MBTI, attachment, values, political views, credit, measurements, `partner_preference`, hobbies text, …) |

## 6. Known limitations and biases
1. Synthetic ≠ real: relative comparisons of FL algorithms are more defensible than absolute accuracies.
2. Gender pay gap is a parameter (F/M ≈ 0.79) from second-hand ranges; the 2020 official ratio is unpublished.
3. Pre-1980 only-child rates and many other conditional rates are assumptions (grade D).
4. `partner_preference` is a near-deterministic function of the owner's own attributes (age-centre offset sd ≈ 1 year)
   and there is no “seeking gender” field: **do not use it as an independent matching label or ground truth.**
5. Text fields (`hobbies`, `summary_text`) are template-generated, not natural language.
6. Missingness is MCAR only; real data are typically MAR/MNAR.
7. Calibration is 2020 / mainland China only (several anchors are 2015–2019 or 2018; stated per field). Do not
   transfer to other years or regions without recalibrating.
8. Sampling is from marginals, so privacy metrics such as distance-to-closest-record are not meaningful.

## 7. Uses
* **Intended**: benchmarking FL / non-IID algorithms, testing data pipelines and schema validators, teaching.
* **Discouraged**: estimating real-world prevalence or effects; training models intended to infer sensitive traits
  of real people; claims about any group based on this data.
* **Prohibited by design intent**: profiling, targeting or discriminating against real individuals or groups.

## 8. Ethics and sensitive attributes
The schema includes attributes that are sensitive for real people: sexual orientation, religion, political
orientation, health, drug use, credit standing, ethnicity. Here they are **sampled values with no link to any
person**; they exist so that FL experiments can include realistic categorical structure. Risks to manage:
* *Stereotype reinforcement*: marginals/associations are coarse modelling choices; do not present associations in
  this data as findings about real groups.
* *Misuse*: a classifier trained on this data to predict e.g. orientation or religion has no validity for real people.
* *No consent/IRB issue* arises from the data itself (no human subjects), but downstream papers should still state
  that the data are synthetic and describe the above limitations. Check your institution's policy.

## 9. Distribution and licence
* Dual licence (see [LICENSING.md](../LICENSING.md)): **MIT** for source code; **CC BY-NC-SA 4.0** for the generated
  datasets, dictionaries and documentation. The non-commercial clause is a deliberate default and can be relaxed
  (CC BY 4.0 / CC0) by the owner before the first DOI-issuing release.
* Third-party PDFs/snapshots in `range_references/Archive/` are not covered by these licences.
* Data files are not stored in git. Publish `releases/<version>/` (shards, `LICENSE`, `SHA256SUMS`, `RELEASE.json`,
  reports) to a DOI-issuing archive (e.g. Zenodo) and put the DOI in `CITATION.cff`.

## 10. Maintenance
* Versioning: generator semver (`GENERATOR_VERSION`); any change that alters sampled output bumps it and is logged
  in `range_references/Archive/2020年基准替代来源补充核验.md` §11.
* Contact / issues: via the repository (set the URL in `CITATION.cff`).

## 11. How to cite
Cite the release (version, DOI once minted), the generator version and the seed/preset from `RELEASE.json`, and state
that marginals are calibrated to 2020 statistics while joint distributions are unvalidated.
