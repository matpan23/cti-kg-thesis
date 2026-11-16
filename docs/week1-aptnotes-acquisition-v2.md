# Week 1 â€” APTnotes acquisition, Step A2

## Why V2 exists

The first metadata-only run showed case-only duplicates in the APTnotes `Source` field,
for example:

- `Ahnlab` / `AhnLab`
- `checkpoint` / `Checkpoint`
- `CISA` / `cisa`

Treating these strings as separate sources inflated the apparent source diversity and also
gave those organizations more than one turn in the round-robin candidate selection.

No reports had been downloaded yet, so the issue is corrected before acquisition.

## Conservative source normalization

V2 uses only:

1. leading/trailing whitespace removal;
2. internal whitespace collapse;
3. Unicode/Python case-insensitive comparison via `casefold()`.

It does **not** merge semantically related but differently named organizations.

The original raw `Source` value is always preserved.

## New audit output

`aptnotes_source_variants.csv`

This records every raw spelling, the normalized source key, and the selected canonical
display variant.

## Reproducibility

V1 outputs remain under:

`outputs/week1/aptnotes/`

V2 outputs are written separately to:

`outputs/week1/aptnotes_v2/`

This preserves the history of the correction instead of silently overwriting the first run.

## About report age

No year cutoff is introduced in V2. Historical CTI reports are potentially useful for this
thesis because threat-actor naming changes over time and across publishers. The complete
year distribution is therefore recorded and can later be used for stratified analysis.

## Manual metadata review

Do not reuse the V1 review sample.

Use the V2 file:

`outputs/week1/aptnotes_v2/manual_aptnotes_metadata_review_20.csv`

Allowed values:

- `YES`
- `NO`
- `UNCERTAIN`

for `source_ok`, `date_ok`, and `title_ok`.
