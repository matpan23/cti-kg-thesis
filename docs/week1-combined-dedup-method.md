# Week 1 â€” Combined Panza + APTnotes deduplication

## Why this experiment exists

The thesis Week 1 gate requires at least 300 usable reports **after deduplication**.
The two corpora must therefore be combined before the count can be considered valid.

The procedure follows the thesis plan:

1. exact duplicate removal;
2. MinHash/shingling near-duplicate analysis;
3. manual review before removing near-duplicates.

## Inputs

### Panza

The script does not restart the old Panza decisions from scratch.

It consumes:

- the 96-report exact-deduplicated manifest;
- the manually reviewed Panza near-duplicate CSV.

The previously confirmed duplicate is removed with the same deterministic policy used
earlier, producing the 95 usable Panza reports.

### APTnotes

The script consumes:

- 259 unique APTnotes SHA-1 documents;
- the 20-report metadata audit already completed;
- the text-quality review;
- the repair manifest.

The two `.0`-named PDF files are accepted only through their verified repaired text
snapshots. The scanned Senate PDF marked `human_usable=NO` is excluded from corpus v1.

This yields 258 APTnotes text documents before cross-corpus deduplication.

## Stable combined text snapshots

Every included document is copied/materialized into:

`outputs/week1/combined_dedup/text_snapshots/`

Downstream similarity calculations use these exact UTF-8 snapshots. Each snapshot has a
SHA-256 in the combined manifest.

Raw source files remain unchanged.

## Exact deduplication

The first combined-stage comparison groups documents whose **text snapshot bytes are
identical**.

For a cross-collection exact duplicate, the representative policy is:

1. prefer APTnotes metadata;
2. then earlier date;
3. then stable report ID.

All members and provenance are retained in the exact-duplicate logs.

## Near duplicates

Text is normalized with:

- Unicode NFKC;
- lowercase;
- generic tokenization.

Five-word shingles are generated.

At the current corpus size, candidate selection uses **exact shingle Jaccard**, so no
candidate is lost because of MinHash approximation. A 128-permutation MinHash signature is
still calculated and recorded as the scalable estimator required by the experimental
method.

Thresholds are unchanged from the first Panza experiment:

- candidate: Jaccard >= 0.60
- likely: Jaccard >= 0.80
- strong: Jaccard >= 0.90

These thresholds never delete a report automatically.

## Manual review

The prepare script writes:

`manual_combined_near_duplicate_review.csv`

For every row use exactly one of:

- `DUPLICATE`
- `NOT_DUPLICATE`
- `UNCERTAIN`

Review copies of both full text snapshots are placed in:

`review_pairs/`

Do not run the finalizer until every candidate row has been reviewed.

## Finalization

After manual review:

`week1_combined_dedup_finalize.py`

creates:

- `final_cleaned_corpus_manifest.csv`
- `final_summary.json`

Only then is the **report-count half** of Gate 1 final.

The other half of Gate 1 â€” median >= 2 distinct vendors per attested alias cluster â€”
remains a separate Week 1 experiment using exact case-insensitive alias matching.
