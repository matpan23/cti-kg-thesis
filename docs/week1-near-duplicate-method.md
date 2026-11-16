# Week 1 â€” Near-duplicate detection

## Purpose
Detect reports that are not byte-identical but may be the same CTI report republished with formatting or minor textual changes.

## Method
- The exact duplicate stage remains authoritative for byte-identical files.
- Exact-duplicate extras are excluded before this stage.
- Text is normalized only in memory (NFKC, lowercase, generic tokenization); source files remain unchanged.
- Each document is represented with 5-word shingles.
- A deterministic 128-permutation MinHash signature is generated with seed 42.
- Because the current corpus is small, exact pairwise Jaccard similarity over shingle sets is also computed for every pair and used for the final candidate ranking.

## Operational thresholds
These thresholds are project choices to generate a review queue; they are not claimed as literature-derived constants.
- candidate: Jaccard >= 0.60
- likely near-duplicate: Jaccard >= 0.80
- strong near-duplicate: Jaccard >= 0.90

## Important rule
No near-duplicate is removed automatically. Candidate pairs must be reviewed by a human first. This preserves traceability and avoids accidentally deleting distinct reports that share long quoted passages or common vendor boilerplate.

## Human review values
Use only:
- `SAME_REPORT`
- `DIFFERENT_REPORT`
- `UNCERTAIN`

The reviewed file will be used in the next step to build the cleaned corpus manifest.
