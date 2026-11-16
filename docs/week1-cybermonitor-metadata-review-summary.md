# Week 1 â€” CyberMonitor metadata review summary

This step validates the 20 manually reviewed CyberMonitor metadata rows before
the 700-report PDF download.

Input:

`outputs/week1/cybermonitor_prepare/manual_cybermonitor_metadata_review_20.csv`

Required manual columns:

- `vendor_ok`
- `date_ok`
- `title_ok`

Allowed values:

- `YES`
- `NO`
- `UNCERTAIN`

The script requires exactly 20 rows.

## Output

`outputs/week1/cybermonitor_metadata_review/`

- `summary.json`
- `flagged_metadata_rows.csv` only if at least one row contains NO or UNCERTAIN

## Interpretation

`PASS_ALL_YES` means all 60 reviewed cells are YES and the metadata join is ready
for the download stage.

`REVIEW_FLAGGED_ROWS_BEFORE_DOWNLOAD` means at least one manually reviewed field
is NO or UNCERTAIN and those rows should be inspected before downloading the 700
selected PDFs.
