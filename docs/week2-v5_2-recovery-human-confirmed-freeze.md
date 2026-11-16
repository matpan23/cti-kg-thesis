# Week2 V5.2 recovery â€” HUMAN_CONFIRMED freeze

This package freezes the user's explicit confirmation of the manual pre-review.

It is OFFLINE and makes zero Azure calls.

Confirmed QA:
- 100 recovery QA items;
- grounding: YES 100;
- semantic label: YES 72 / NO 15 / UNCERTAIN 13;
- overall: YES 70 / NO 18 / UNCERTAIN 12;
- assertions with nonblank support field: YES 37 / NO 12 / UNCERTAIN 6.

Confirmed residual VALID_EMPTY review:
- 2 remaining recall misses;
- 1 acceptable empty under the refined extraction policy.

Important methodological note:
these 100 rows are a manual QA set, not a global accuracy estimate over all recovered candidate items.
All 14 entity relations and all 41 event arguments are included; entity/event mentions are sampled.
The freeze step does not silently reclassify unreviewed candidate items and does not start full-corpus extraction.

## Controlled step

Extract this package into the repository root, then run:

```powershell
python src\week2_freeze_v5_2_recovery_human_qa.py `
  --config configs\week2_v5_2_recovery_human_confirmed_freeze.yaml
```

Expected marker:
`WEEK2_V5_2_RECOVERY_HUMAN_QA_FREEZE_OK`

Expected:
- status = HUMAN_CONFIRMED
- azure_calls_made = 0
- qa.rows = 100
- qa.overall = YES 70 / NO 18 / UNCERTAIN 12
- residual_valid_empty.remaining_recall_misses = 2
- residual_valid_empty.acceptable_empty_under_refined_policy = 1

Stop after the freeze and inspect the JSON before constructing the authoritative combined Test20 recovery policy.
