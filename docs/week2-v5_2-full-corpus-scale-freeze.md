# Week2 â€” freeze full-corpus extraction configuration

This is an OFFLINE freeze step. It makes zero Azure calls and does NOT start the 24,570-chunk extraction.

Frozen decision
---------------
The full corpus, when authorized, will use:

1. first pass: **V5.2 schema-free extraction**;
2. second pass: **Grounding R1 offline**;
3. **NO automatic R2 pass over `VALID_EMPTY`**;
4. R2 remains only a human-guided diagnostic/recovery experiment.

Why R2 is excluded from automatic scale
---------------------------------------
On the 9 HUMAN_CONFIRMED legitimate-empty negative controls, R2 + Grounding R1 produced:
- 6 preserved `VALID_EMPTY`;
- 2 over-extraction `VALID`;
- 1 `INVALID`;
- 43 accepted grounded entities.

This is enough to reject indiscriminate automatic use on every full-corpus `VALID_EMPTY`.
The 22.2% observed value is only the over-extraction chunk rate on the 9-control set, not
global precision, accuracy, or false-positive rate.

What this freeze validates
--------------------------
- 988 reports;
- 24,570 unique chunks;
- authoritative Test20 materialized;
- negative-control safety freeze preserved;
- Test20 V5.2 prompt version/seed/worker settings preserved;
- R2 automatic recovery explicitly disabled.

The script writes two frozen YAML files under:
`outputs/week2/full_corpus_v5_2_scale_freeze/`

It does not copy them into `configs/` yet and does not start any Azure job.

Controlled step
---------------
```powershell
python src\week2_freeze_v5_2_full_corpus_scale_config.py `
  --config configs\week2_v5_2_full_corpus_scale_freeze.yaml
```

Expected marker:
`WEEK2_V5_2_FULL_CORPUS_SCALE_CONFIG_FREEZE_OK`

Expected status:
`FULL_CORPUS_V5_2_PLUS_GROUNDING_R1_CONFIG_FROZEN_READY_FOR_SCALE_DECISION`

STOP after the JSON.
