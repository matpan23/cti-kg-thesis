# Week 1 â€” APTnotes acquisition, Step A

## Purpose

Expand the CTI corpus before the Week 1 go/no-go gate.

The thesis plan requires at least 300 usable reports after deduplication and explicitly
names APTnotes as an allowed corpus-expansion source. This step does **not** download
threat reports yet. It freezes a reproducible snapshot of the official APTnotes metadata
and produces a deterministic candidate selection for review.

## Source

Official APTnotes data repository:

- `https://github.com/aptnotes/data`
- `APTnotes.csv`
- `APTnotes.json`

APTnotes documents that its report index contains:

- Filename
- Title
- Source
- Link
- SHA-1
- Date
- Year

and that report files are stored on Box.

## Why a two-step acquisition

Downloading hundreds of files before inspecting the metadata would make the corpus
harder to defend methodologically.

Step A therefore:

1. downloads and hashes the official metadata snapshot;
2. filters obvious non-report artefacts;
3. selects 260 candidates deterministically;
4. balances the selection across `Source` values using a source round-robin;
5. keeps newer reports first within each source;
6. creates a 20-row manual metadata-review sample.

Only after reviewing this output do we perform Step B (actual report download).

## Sampling strategy

`round_robin_by_source_recent`

This is not intended to estimate the natural frequency distribution of CTI vendors.
It is a deliberate corpus-construction strategy for a thesis whose central requirement is
cross-vendor correlation. The selection decision is therefore recorded and versioned.

The final experimental corpus will still be deduplicated and its actual vendor density
will be measured before passing Gate 1.

## Files

Input metadata is stored read-only under:

`corpus/source/aptnotes/metadata/`

Outputs are stored under:

`outputs/week1/aptnotes/`

Important outputs:

- `aptnotes_all_candidates.csv`
- `aptnotes_selected_candidates.csv`
- `aptnotes_selected_source_counts.csv`
- `manual_aptnotes_metadata_review_20.csv`
- `summary.json`

## Manual review values

Use only:

- `YES`
- `NO`
- `UNCERTAIN`

for `vendor_ok`, `date_ok`, and `title_ok`.

## Non-contamination

APTnotes is used here as a **corpus source**, not as an alias-resolution oracle.
No APTnotes-derived alias mapping is fed to the entity resolver.
