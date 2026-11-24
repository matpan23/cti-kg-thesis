# Week4b v2 — independent post-repair evaluation

Purpose: evaluate semantic canonicalization after the one permitted targeted repair,
without reusing any pair from the original Step 6 evaluation.

## Why a fresh sample is mandatory

The original 300 Step 6 labels were used as hard constraints in the targeted repair.
Re-evaluating on those same pairs would create data leakage. This package excludes
all original unordered `norm_key` pairs before sampling.

## 1. Feasibility check

```powershell
python src/week4b_v2_step6_postrepair_sample.py --check-only
```

The check must report at least 200 fresh fused candidates and 100 fresh non-fused
candidates.

## 2. Generate fresh blind packages

```powershell
python src/week4b_v2_step6_postrepair_sample.py
```

Send only:

- `outputs/week4/week4b/week4b-v2-postrepair-eval/sample/annotator_A_postrepair_package.zip`
- `outputs/week4/week4b/week4b-v2-postrepair-eval/sample/annotator_B_postrepair_package.zip`

Never send the private key.

## 3. Agreement after both annotators return

Save the completed files as:

```text
outputs/week4/week4b/week4b-v2-postrepair-eval/annotator_A_completed.csv
outputs/week4/week4b/week4b-v2-postrepair-eval/annotator_B_completed.csv
```

Then reuse the already frozen generic Step 7 agreement script:

```powershell
python src/week4b_v2_step7_agreement.py `
  --annotator-a outputs/week4/week4b/week4b-v2-postrepair-eval/annotator_A_completed.csv `
  --annotator-b outputs/week4/week4b/week4b-v2-postrepair-eval/annotator_B_completed.csv `
  --output-dir outputs/week4/week4b/week4b-v2-postrepair-eval/agreement
```

Arbitrate only disagreements.

## 4. Finalize post-repair

```powershell
python src/week4b_v2_step7_postrepair_finalize.py `
  --agreement-csv outputs/week4/week4b/week4b-v2-postrepair-eval/agreement/pairwise_agreement.csv `
  --agreement-metrics outputs/week4/week4b/week4b-v2-postrepair-eval/agreement/metrics_step7_agreement.json `
  --arbitration-csv outputs/week4/week4b/week4b-v2-postrepair-eval/agreement/disagreements_for_arbitration.csv `
  --private-key outputs/week4/week4b/week4b-v2-postrepair-eval/sample/private/postrepair_system_key_PRIVATE.csv
```

The post-repair result is final. The frozen protocol permits exactly one targeted
Step 4 rerun, so a second repair is not allowed even if precision remains below 0.85.
