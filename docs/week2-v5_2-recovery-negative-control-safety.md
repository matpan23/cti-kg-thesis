# V5.2 recovery negative-control safety freeze

Purpose: decide whether R2 may be applied automatically to all `VALID_EMPTY` chunks at full-corpus scale.

Negative controls were already HUMAN_CONFIRMED as legitimate empties:
- first-pass status `VALID_EMPTY`;
- `review_status_expected=YES`;
- `review_contains_extractable_cti=NO`.

Observed R2 + Grounding R1:
- 6 remain VALID_EMPTY;
- 2 become VALID and contain 43 accepted grounded entities;
- 1 becomes INVALID;
- Grounding R1 changes none of these results.

Strict automation safety rule:
all 9 legitimate-empty controls must remain VALID_EMPTY with zero accepted items.

Therefore this test is expected to freeze:
`RECOVERY_AUTOMATION_SAFETY_GATE_FAIL`.

Interpretation:
- 2/9 = 22.22% is the over-extraction chunk rate **on this 9-control negative-control set**;
- it is NOT global false-positive rate, precision, or accuracy;
- 1/9 = 11.11% is a recovery INVALID rate on the same small control set;
- R2 can remain a human-guided diagnostic/recovery experiment;
- R2 must NOT be applied indiscriminately to every full-corpus `VALID_EMPTY`;
- full-corpus scaling, when authorized, should use the frozen baseline V5.2 + Grounding R1.

Run offline:

```powershell
python src\week2_freeze_v5_2_recovery_negative_control_safety.py `
  --config configs\week2_v5_2_recovery_negative_control_safety.yaml
```

Expected marker:
`WEEK2_V5_2_RECOVERY_NEGATIVE_CONTROL_SAFETY_FREEZE_OK`

Stop after the JSON. No Azure calls are made.
