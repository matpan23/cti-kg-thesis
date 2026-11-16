# Week 1 â€” Manual IoC review summary

This step closes the QA loop for the deterministic IoC pre-extraction stage.

Input:

`outputs/week1/iocs/manual_ioc_review_30.csv`

The script requires exactly 30 reviewed rows and accepts only:

- YES
- NO
- UNCERTAIN

for:

- `is_correct_type`
- `is_correct_value`
- `is_relevant_cti_observable`

## Metrics

The audit separates two different questions.

### Syntactic extraction quality

`is_correct_type` and `is_correct_value` measure whether iocsearcher classified and
captured the predicted object correctly.

Because the sample contains predicted positives, these quantities are interpretable as a
manual precision audit, not recall.

Both a resolved-only rate and a conservative rate (UNCERTAIN not counted as correct) are
reported.

### CTI relevance

`is_relevant_cti_observable` asks a different question: whether the correctly extracted
technical item is actually relevant to the threat activity described in context.

A legitimate reference URL can therefore be:

- correct type = YES
- correct value = YES
- CTI relevant = NO

This distinction must be preserved in the thesis.

## Outputs

`outputs/week1/iocs_review/`

- `summary.json`
- `manual_ioc_review_by_type.csv`

No source or IoC extraction file is modified.
