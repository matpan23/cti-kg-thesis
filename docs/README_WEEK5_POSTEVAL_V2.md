# Week 5 v2 — post-evaluation utilities

These utilities implement the parts of Week 5 that can be frozen **before**
the complete Gold25 results exist.

They do not change the Week 5 v2 scorer.

## 1. Sensitivity analysis

The official Week 5 result remains the evaluation against the **arbitrated gold**.

Once the same prediction file has been scored three times:

- arbitrated gold;
- A-only pre-arbitration gold;
- B-only pre-arbitration gold;

run:

```powershell
python src/week5_sensitivity_summary_v2.py `
  --arbitrated outputs/week5/full-gold-arbitrated-v2/results/metrics.json `
  --a-only outputs/week5/full-gold-A-only-v2/results/metrics.json `
  --b-only outputs/week5/full-gold-B-only-v2/results/metrics.json
```

Outputs:

```text
outputs/week5/full-gold-sensitivity-v2/
├── sensitivity_partial_f1.csv
├── metrics_week5_sensitivity_v2.json
└── sensitivity_summary.md
```

This is diagnostic only. It does not replace the official arbitrated Gate 4 result.

## 2. Error-analysis sample

After the official FULL_GOLD run has produced
`relation_partial_errors.csv`, generate the frozen 100-row review sample:

```powershell
python src/week5_error_analysis_sample_v2.py `
  --errors outputs/week5/full-gold-arbitrated-v2/results/relation_partial_errors.csv `
  --gold-relations <FULL_GOLD_RELATION_ASSERTIONS.csv> `
  --gold-entities <FULL_GOLD_ENTITY_INVENTORY.csv> `
  --pred-relations <FULL_GOLD_PIPELINE_PREDICTIONS.csv>
```

The script deterministically samples:

- 50 FP
- 50 FN
- seed 42

and writes:

```text
outputs/week5/full-gold-error-analysis-v2/
├── error_review_100.csv
├── ERROR_ANALYSIS_INSTRUCTIONS.txt
└── metrics_error_sample.json
```

For each row classify one category:

```text
SPAN_WRONG
PREDICATE_TOO_GENERIC
HALLUCINATED_RELATION
MISSING_RELATION
GOLD_ERROR
```

These correspond to the five error families frozen in the thesis execution plan.

## Tests

```powershell
python src/test_week5_posteval_v2.py
```

## Git

These scripts/config/docs can be committed now because they do not depend on
future annotation outcomes:

```powershell
git add src/week5_sensitivity_summary_v2.py
git add src/week5_error_analysis_sample_v2.py
git add src/test_week5_posteval_v2.py
git add configs/week5_posteval_v2.json
git add docs/README_WEEK5_POSTEVAL_V2.md

git commit -m "week5: add frozen sensitivity and error-analysis utilities"
```
