# Federated-learning client partitioning

`scripts/partition_clients.py` turns one generated dataset into K client shards (`client_000.jsonl` …), an
optional IID global test set (`global_test.jsonl`) and a `partition_manifest.json` that quantifies the resulting
heterogeneity. Pure standard library; deterministic for a given (data, scheme, parameters, seed); source and
output SHA-256 are recorded.

```bash
# 1. generate a national sample (the only preset calibrated to national statistics)
python3 scripts/generate_profiles.py -n 100000 --preset general_population --format jsonl --seed 2020 -o datasets/gp.jsonl

# 2a. natural feature skew: one client per province group, 10 clients, 10% IID global test set
python3 scripts/partition_clients.py datasets/gp.jsonl -o datasets/fl_province --scheme group \
    --key current_location.province --clients 10 --label education --holdout 0.1 --seed 7

# 2b. label skew: Dirichlet(alpha) over a label field, mild quantity skew
python3 scripts/partition_clients.py datasets/gp.jsonl -o datasets/fl_dir03 --scheme dirichlet \
    --label marital_status --clients 20 --alpha 0.3 --size-skew 0.5 --holdout 0.1 --seed 7

# 2c. IID control
python3 scripts/partition_clients.py datasets/gp.jsonl -o datasets/fl_iid --scheme iid --clients 20 --seed 7
```

| Scheme | Heterogeneity type | Knobs |
| :--- | :--- | :--- |
| `iid` | none (control) | `--size-skew` for unequal client sizes |
| `group` | covariate/feature shift, "natural" clients | `--key` (dotted path or derived feature: `age_band`, `city_tier`, `income_band`, …), `--clients` (bin-packs whole groups; default one per group) |
| `dirichlet` | label shift | `--label`, `--alpha` (0.1 severe … 100 ≈ IID), `--size-skew` |

Keys and labels accept dotted paths (`hukou_location.province`) or any derived feature in
`fidelity_report.FEATURES`. Lists and dicts are serialised to a canonical string.

## Reading the manifest

`heterogeneity` contains, over training records only:

* `weighted_mean_label_jsd_bits` / `max_label_jsd_bits`: Jensen–Shannon divergence (bits, 0–1) between each
  client's label distribution and the global one.
* `feature_skew_weighted_jsd_bits`: the same statistic for `age_band`, `gender`, `education`, `income_band`,
  `marital_status`, `city_tier`, `health_status` — report these next to your accuracy curves so reviewers can
  see how non-IID the setting really is.
* `size_gini`, `size_min/max`, `empty_clients` (very small alpha can create empty clients — change the seed or
  raise alpha if your algorithm cannot handle them).

## Choosing a setting responsibly

1. **Use `general_population` for geographic / demographic clients.** The urban presets are selected populations
   and carry no national regional structure.
2. **Only one regional gradient is census-anchored.** Since generator 2.2.0, college+ prevalence varies by
   residence province (北京、上海、天津、江苏、浙江、广东 anchored to the 七普 table; the other 25 share a residual
   ratio). Other regional differences (income level by province, smoking by province, ethnicity hints) are weak or
   modelling assumptions, so a `group` partition by province is a *plausible* feature shift, not a measured one.
   Check `feature_skew_weighted_jsd_bits` for the partition you actually get.
3. **Dirichlet skew is synthetic by construction**, as in the FL literature; state alpha and the label field.
4. The manifest and the generator manifest together make the experiment reproducible: cite generator version,
   seed, scheme, parameters and the SHA-256 values.
5. Joint distributions are still unvalidated against real data (see `range_references/FIELD_EVIDENCE.md`), so FL
   conclusions about *relative* algorithm behaviour are more defensible than absolute accuracies.
