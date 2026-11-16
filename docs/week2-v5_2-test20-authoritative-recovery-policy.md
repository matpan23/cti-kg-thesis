# Week2 V5.2 â€” authoritative Test20 recovery policy freeze

This is an OFFLINE policy-freeze step. It makes zero Azure calls and does not yet
materialize the final combined 310-chunk Test20.

The HUMAN_CONFIRMED manual QA is used as an **evaluation overlay**, not to selectively
rewrite sampled algorithmic outputs. This is intentional: manually deleting/correcting only
the reviewed sample would bias the Test20 extraction.

Frozen recovery source policy:
- default: R2 + Grounding R1;
- weaponization and SIS unsafe-state hard residuals: R3 hard + Grounding R1;
- title/front-matter residual: R3.1 + Grounding R1;
- R3.2: permanently excluded because it regressed to INVALID.

Residual VALID_EMPTY:
- 2 HUMAN_CONFIRMED residual recall misses;
- 1 HUMAN_CONFIRMED acceptable empty under the refined policy;
- no further prompt iteration is forced for these three cases.

Next, after this policy passes its integrity gate, the combined 310-chunk Test20 can be
materialized by replacing only the 29 HUMAN_CONFIRMED first-pass semantic-omission chunks,
while preserving provenance and the separate human QA overlay.

## Controlled step

```powershell
python src\week2_freeze_v5_2_test20_authoritative_recovery_policy.py `
  --config configs\week2_v5_2_test20_authoritative_recovery_policy.yaml
```

Expected marker:

`WEEK2_V5_2_TEST20_AUTHORITATIVE_RECOVERY_POLICY_FREEZE_OK`

Expected:
- azure_calls_made = 0
- status = AUTHORITATIVE_RECOVERY_POLICY_FROZEN_NOT_YET_MATERIALIZED_IN_COMBINED_TEST20
- recovery_targets = 29
- recovery_nonempty_machine_outputs = 26
- residual_valid_empty = 3
- HUMAN_CONFIRMED overall QA = 70 YES / 18 NO / 12 UNCERTAIN
- residual policy = 2 recall misses / 1 acceptable empty
- full_corpus_scale_started = false

Stop after this step and inspect the JSON before materializing the combined Test20.
