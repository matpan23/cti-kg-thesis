# Week 2 â€” V5 challenge comparison

Run this only after the full 30-chunk V5 challenge has completed.

It makes **zero Azure calls**.

## What it compares

The script compares V4+Grounding-R1 and V5 on the exact same 30 challenge chunks.

It produces:

- counts by chunk for V4+R1 versus V5;
- exact-signature regression checks against the human-confirmed V4 QA;
- recovery status for the 3 chunks that were INVALID under V4+R1;
- a scan for known predicate-fragment entity surfaces;
- a new manual V5 challenge QA file.

Exact-signature checks are only signals. They are **not** semantic accuracy metrics.

## Manual V5 QA

`v5_manual_challenge_qa.csv` contains:

- all accepted V5 relations in the 30-chunk challenge;
- 20 deterministic entity/event mentions, prioritizing problem/invalid chunks and difficult grounding cases.

Use only:

- YES
- NO
- UNCERTAIN

### Entity/event rows

Fill:

- `review_grounding_ok`
- `review_semantic_label_ok`
- leave `review_relation_supported` blank
- `review_overall_ok`
- `review_notes`

V5 no longer has generated entity/event descriptions, so there is no description-support column.

### Relation rows

Fill:

- `review_grounding_ok`
- `review_semantic_label_ok` for the predicate/relation wording
- `review_relation_supported`
- `review_overall_ok`
- `review_notes`

A relation is YES only if the cited evidence explicitly supports the shown
subject -> relation -> object assertion.

## Run

```powershell
python src/week2_compare_v5_challenge.py `
  --config configs/week2_v5_challenge_comparison.yaml
```

Expected:

`WEEK2_V5_CHALLENGE_COMPARISON_OK`

## Decision

Do not run V5 on all 310 Test20 chunks until the new V5 manual challenge QA has been reviewed.

The challenge is deliberately difficult and is not representative of corpus-wide accuracy.
Its purpose is regression testing and prompt selection.
