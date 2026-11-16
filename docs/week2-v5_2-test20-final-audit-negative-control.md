# Week2 V5.2 â€” final authoritative Test20 audit + recovery negative control

This is the final safety gate before deciding what can be scaled to the full 24,570-chunk corpus.

Why this step exists
--------------------
The Test20 authoritative materialization is valid, but the R2 recovery prompt was developed and
tested only on HUMAN_CONFIRMED first-pass semantic omissions. That is a positive set.

At full-corpus scale there is no human label telling us whether a `VALID_EMPTY` chunk is:
- a semantic omission that should be recovered, or
- a legitimately empty/recommendation/front-matter chunk that should remain empty.

Therefore, before automating the recovery pass, we need a negative-control test.

The prepare script:
1. re-audits the authoritative combined Test20 integrity;
2. locates the existing `test20_problem_chunks_47_human_confirmed.csv`;
3. selects exactly the 9 HUMAN_CONFIRMED reasonable `VALID_EMPTY` chunks using:
   `status=VALID_EMPTY`, `review_status_expected=YES`,
   `review_contains_extractable_cti=NO`;
4. writes them to a 9-chunk JSONL;
5. makes ZERO Azure calls.

Controlled Step 1
-----------------
```powershell
python src\week2_prepare_v5_2_test20_final_audit_negative_control.py `
  --config configs\week2_v5_2_test20_final_audit_negative_control_prepare.yaml
```

Expected marker:
`WEEK2_V5_2_TEST20_FINAL_AUDIT_NEGCTRL_PREPARE_OK`

Expected:
- status = AUTHORITATIVE_TEST20_AUDIT_PASS_NEGATIVE_CONTROL_PREPARED
- azure_calls_made = 0
- authoritative chunks = 310
- negative controls = 9
- full_corpus_scale_started = false

STOP after preparation.

Only after the 9-control selection is verified should the R2 negative-control extraction be run:

```powershell
python src\week2_schemafree_extraction_v5_2_valid_empty_recovery_r2.py `
  --config configs\week2_v5_2_valid_empty_recovery_r2_negative_control_9.yaml
```

Then Grounding R1:

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py `
  --config configs\week2_v5_2_valid_empty_recovery_r2_negative_control_9_grounding_r1.yaml
```

Do not run those two commands until Step 1 has been checked.
