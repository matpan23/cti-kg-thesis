# Week4b v2 — separate precision patch

This patch implements the engineer's two requests without invalidating the already completed semantic annotation.

## Request 1 — weighted metrics

Already satisfied by Step 5. `metrics_v2.json` reports, separately for normalization-only, canonicalization increment and total raw→canonical:

- distinct-string compression ratio;
- share of assertions/edges landing on a shared unit;
- number of units covering 80% and 90% of assertions.

No rerun of Step 5 is required.

## Request 2 — separate fusion precision

The existing Step 6 semantic sample was intentionally built from **distinct `norm_key` pairs assigned to the same validated canonical ID**. Therefore its 200 FUSED pairs measure the precision of **semantic canonicalization (Step 4)**, not deterministic normalization.

Do not regenerate or relabel those 300 pairs.

A new 200-pair blind sample is added for deterministic normalization. Each sampled pair contains two distinct raw predicates that Step 1 maps to the same `norm_key` and the same `direction` value. The same-direction restriction is necessary because direction is stored separately by Step 1 while the frozen human question requires equal direction.

Sampling is uniform over pairwise deterministic fusion decisions using reservoir sampling, seed 42. The two annotators use the same SAME/DIFFERENT question and arbitration protocol.

### Generate deterministic sample

```powershell
python src/week4b_v2_step7_deterministic_sample.py
```

Send only:

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-sample/annotator_A_deterministic_package.zip
outputs/week4/week4b/week4b-v2-step7-deterministic-sample/annotator_B_deterministic_package.zip
```

Never send `private/deterministic_system_key_PRIVATE.csv` before annotation is complete.

### Agreement

When both deterministic annotations return:

```powershell
python src/week4b_v2_step7_deterministic_agreement.py `
  --annotator-a <A_completed.csv> `
  --annotator-b <B_completed.csv>
```

Compute kappa before arbitration, then fill only the disagreements in:

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-agreement/disagreements_for_arbitration.csv
```

### Deterministic precision

After arbitration:

```powershell
python src/week4b_v2_step7_deterministic_finalize.py `
  --agreement-csv outputs/week4/week4b/week4b-v2-step7-deterministic-agreement/pairwise_agreement.csv `
  --arbitration-csv outputs/week4/week4b/week4b-v2-step7-deterministic-agreement/disagreements_for_arbitration.csv `
  --private-key outputs/week4/week4b/week4b-v2-step7-deterministic-sample/private/deterministic_system_key_PRIVATE.csv
```

This reports deterministic-normalization precision + Wilson 95% CI. No new post-hoc pass/fail threshold is introduced for this newly requested metric.

### Existing semantic sample

Finish the already generated 300-pair Step 7 as before. Its official `fusion_precision` is now explicitly reported as **semantic canonicalization precision** because the 200 fused pairs use distinct normalized keys.

### Combined report

After both finalizers exist:

```powershell
python src/week4b_v2_step7_combined_validation_report.py `
  --step5-metrics outputs/week4/week4b/week4b-v2-step5/metrics_v2.json `
  --semantic-final outputs/week4/week4b/week4b-v2-step7/final/metrics_step7_final.json `
  --deterministic-final outputs/week4/week4b/week4b-v2-step7-deterministic-final/metrics_deterministic_precision.json
```

It writes the final table requested by the engineer, with weighted compression/coverage and separate deterministic vs semantic precision.
