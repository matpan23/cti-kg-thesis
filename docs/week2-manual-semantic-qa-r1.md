# Week 2 â€” Manual Semantic QA after V4 + Grounding R1

This is the manual inspection step required before scaling the extraction to the full corpus.

The central execution plan says to run the schema-free extractor on 20 reports in Standard,
inspect the output manually, iterate if necessary, and only then scale.

This QA is an **engineering QA sample**, not the Week-4 gold set.

## What is sampled

A deterministic seed-42 sample of 60 accepted items:

- 20 entity mentions
- 15 event mentions
- 25 relation assertions

The sampler deliberately oversamples the provenance cases most likely to fail:

- recovered mention pointers;
- non-contiguous evidence represented by a bounding span;
- the rare order-canonicalized relation.

The 3 R1-invalid chunks are exported separately for inspection.

## Run

```powershell
python src/week2_prepare_manual_semantic_qa_r1.py `
  --config configs/week2_manual_semantic_qa_r1.yaml
```

Expected marker:

`WEEK2_MANUAL_SEMANTIC_QA_R1_PREPARE_OK`

## Review file

Open:

`outputs/week2/manual_semantic_qa_r1/manual_semantic_qa_60.csv`

Use only:

- `YES`
- `NO`
- `UNCERTAIN`

in the review columns.

### Entity / event rows

Fill:

- `review_grounding_ok`: does the quoted original evidence really contain/support this mention?
- `review_semantic_label_ok`: is the free-form type/event label appropriate for the text?
- `review_description_supported`: is the generated description supported by the evidence?
- `review_relation_supported`: leave blank.
- `review_overall_ok`: YES only when the extraction is acceptable as an evidence-graph item.

### Relation rows

Fill:

- `review_grounding_ok`: are the subject/object and evidence traceable to the text?
- `review_semantic_label_ok`: does the free-form relation label match what the evidence says?
- `review_description_supported`: leave blank.
- `review_relation_supported`: does the evidence explicitly support subject â†’ relation â†’ object?
- `review_overall_ok`: YES only when the relation should enter the immutable evidence graph.

Use `UNCERTAIN` whenever the report text itself is unclear.

Do not fix or rewrite the model output inside the review columns.

## Invalid chunks

Also inspect:

`outputs/week2/manual_semantic_qa_r1/manual_invalid_chunks_3.csv`

For each row, mark `review_invalid_reason_expected` as YES/NO/UNCERTAIN:
is it reasonable that no item could be accepted under the conservative grounding rules?

## Decision after review

Do not scale to the full corpus until this manual QA is summarized.

If failures concentrate in the R1 recovery/gap strata, revise the provenance policy.
If semantic failures are widespread even in STANDARD rows, revise the extraction prompt.
If the sample is broadly correct and remaining errors are conservative omissions, freeze
V4 + R1 and proceed to the batched full-corpus extraction.
