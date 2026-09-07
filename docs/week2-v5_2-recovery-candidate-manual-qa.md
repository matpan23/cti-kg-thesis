# Test20 V5.2 recovery candidate + manual QA preparation

This step is OFFLINE: zero Azure calls.

It freezes a **candidate, not authoritative** recovery view for the 29 HUMAN_CONFIRMED first-pass `VALID_EMPTY` semantic omissions.

Candidate merge policy:
- default: R2 + Grounding R1;
- override the weaponization chunk and SIS unsafe-state scenario with R3 hard + Grounding R1;
- override the title/front-matter chunk with R3.1 + Grounding R1, because it achieved a grounded event and is the best observed version;
- exclude R3.2 because it regressed the title chunk to INVALID.

Expected candidate result before human semantic QA:
- 29 total recovery targets;
- 26 non-empty candidate recoveries (89.655%);
- 3 residual VALID_EMPTY;
- accepted items: 98 entities, 55 events, 14 entity relations, 41 event arguments = 208 total.

The script prepares:
- candidate merged accepted/rejection/validation CSVs;
- `manual_recovery_semantic_qa_100.csv`;
- `manual_residual_valid_empty_review_3.csv`;
- `candidate_recovery_summary.json`.

QA design:
- all 14 accepted entity relations;
- all 41 accepted event arguments;
- 25 entity mentions;
- 20 event mentions;
- special R3/R3.1 recovered mentions are forced into the mention sample;
- total = 100 QA items, deterministic seed 42.

Do NOT merge this candidate into authoritative Test20 outputs before the human QA is completed and confirmed.

## Run

```powershell
python src\week2_prepare_v5_2_recovery_candidate_manual_qa.py `
  --config configs\week2_v5_2_recovery_candidate_manual_qa.yaml
```

Expected marker:
`WEEK2_V5_2_RECOVERY_CANDIDATE_QA_PREPARE_OK`

Expected:
- `azure_calls_made = 0`
- `chunks_total = 29`
- `nonempty_recovered_chunks = 26`
- `accepted_total = 208`
- `manual_qa.rows = 100`
- `residual_valid_empty_review_rows = 3`

Stop after preparation and inspect the summary before filling the QA CSV.
