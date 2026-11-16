# Week 4 â€” IAA Candidate Universe Specification v1.2

The construction rules from v1.1 remain valid, with one methodological addition:
annotators must first pass `week4-calibration-v1.2`.

## Entity universe

### E1 base

`U_E0` is the exact-deduplicated public GLiNER span proposal set.

Candidate identity is exact:

`(report_id, start_char, end_char_exclusive, surface)`

No fuzzy matching.

### E2 supplement

Human additions from A and B are:

- frozen after E1;
- anonymized;
- exact-deduplicated;
- appended as shared HUMAN_ADDED candidates;
- reviewed independently by both annotators.

The final entity universe is:

`U_E = U_E0 âˆª U_H`

Every candidate receives exactly one PRESENT/ABSENT decision from each annotator.

Cohen's Îº uses candidate IDs directly.

## Relation universe

Unchanged from v1.1.

Only after Entity Gate PASS:

1. arbitrate/freeze accepted mention inventory;
2. freeze evidence units;
3. enumerate all unordered non-overlapping mention pairs within an evidence unit;
4. freeze `U_R` before relation annotation;
5. A/B independently label PRESENT/ABSENT.

Never construct `U_R` as the union of observed human relations.
