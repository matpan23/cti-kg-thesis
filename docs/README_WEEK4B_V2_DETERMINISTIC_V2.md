# Week4b v2 — Deterministic normalization precision V2

## Why this exists

The first separate deterministic-normalization annotation run is preserved as a diagnostic failure:

- 200 pairs;
- 66 agreements / 134 disagreements;
- Cohen's κ ≈ 0.046128;
- all 134 disagreements were A=DIFFERENT, B=SAME.

This pattern indicates a systematic interpretation split, not ordinary item-level ambiguity.
Do **not** arbitrate those 134 pairs and do **not** overwrite the run1 files.

The V2 guidelines clarify the key ambiguity:
`same roles` means the same **abstract semantic endpoint roles**, not identical concrete argument subtypes.

This is consistent with the frozen Week4b v2 design:
- deterministic Step1 removes tense/auxiliaries and stores modality/status/polarity/direction separately;
- semantic equivalence is not split by tense, modality, uncertainty or negation;
- role/direction changes remain disqualifying.

## Design

V2 creates three disjoint universes:

1. run1: 200 old pairs — excluded;
2. calibration: 24 new pairs;
3. evaluation: 200 new pairs — excludes both run1 and calibration.

Sampling remains the same as the original separate-precision patch:
distinct raw predicates that share the same `norm_key` and the same frozen `direction`,
uniformly reservoir-sampled over pairwise deterministic fusion decisions.

## Install

Extract this ZIP at repository root.

## 1. Tests

```powershell
python src/test_week4b_v2_step7_deterministic_v2.py
```

## 2. Preflight

```powershell
python src/week4b_v2_step7_deterministic_v2_prepare.py --check-only
```

It must report zero overlap among run1, calibration and evaluation.

## 3. Generate packages

```powershell
python src/week4b_v2_step7_deterministic_v2_prepare.py
```

This creates:

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-v2/
  calibration/
    ANNOTATORE_A_CALIBRATION_DETERMINISTIC_V2.zip
    ANNOTATORE_B_CALIBRATION_DETERMINISTIC_V2.zip
  evaluation/
    ANNOTATORE_A_EVALUATION_DETERMINISTIC_V2.zip
    ANNOTATORE_B_EVALUATION_DETERMINISTIC_V2.zip
  sampling_audit.json
```

### IMPORTANT

Send **only the calibration packages first**.
Do not send the 200-pair evaluation packages until the calibration is reviewed.

## 4. Calibration

After A and B return the 24 calibration rows:

```powershell
python src/week4b_v2_step7_deterministic_v2_calibration_agreement.py `
  --annotator-a <A_calibration_completed.csv> `
  --annotator-b <B_calibration_completed.csv>
```

The script reports agreement and κ using 0.70 as the existing reliability reference.
Calibration is diagnostic, not a precision estimate.

If κ is still low or disagreements show the same systematic split, revise the written guidelines
before the final evaluation. Do not modify the 200 evaluation sample itself.

## 5. Final 200-pair evaluation

Only after calibration is satisfactory, send:

```text
ANNOTATORE_A_EVALUATION_DETERMINISTIC_V2.zip
ANNOTATORE_B_EVALUATION_DETERMINISTIC_V2.zip
```

When both return:

```powershell
python src/week4b_v2_step7_deterministic_v2_agreement.py `
  --annotator-a <A_evaluation_completed.csv> `
  --annotator-b <B_evaluation_completed.csv>
```

Official gate: Cohen's κ >= 0.70.

If FAIL:
- freeze the run as diagnostic;
- do not arbitrate;
- do not report a validated deterministic precision.

If PASS:
fill only the disagreements in:

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/agreement/disagreements_for_arbitration.csv
```

## 6. Final precision

```powershell
python src/week4b_v2_step7_deterministic_v2_finalize.py `
  --agreement-csv outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/agreement/pairwise_agreement.csv `
  --agreement-metrics outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/agreement/metrics_evaluation_agreement.json `
  --arbitration-csv outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/agreement/disagreements_for_arbitration.csv `
  --private-key outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/private/system_key_PRIVATE.csv
```

Output:
- deterministic-normalization precision = SAME / 200;
- Wilson 95% CI;
- error list;
- pre-arbitration κ.

No new deterministic precision pass/fail threshold is introduced.

## Historical integrity

Run1 remains part of the thesis record as a failed IAA attempt.
V2 does not relabel it and does not reuse its 200 pairs.
