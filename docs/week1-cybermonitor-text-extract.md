# Week 1 â€” CyberMonitor PDF text extraction and quality filtering

## Input

`outputs/week1/cybermonitor_download/successful_reports.csv`

Expected verified reports: `700`.

Every raw PDF is reverified before extraction:

`SHA1(raw bytes) == CyberMonitor SHA1`

## Extraction

PyMuPDF is used with:

`page.get_text("text", sort=False)`

Pages are joined with the same separator already used for APTnotes:

`\n\f\n`

For every text snapshot the script records raw SHA-1, text SHA-256, page count,
character/word counts, and absolute page offsets.

## Quality flags

No OCR is performed automatically.

A document is flagged for manual review if:

1. it contains fewer than 200 non-whitespace characters; or
2. it has at least 3 pages and fewer than 100 non-whitespace characters per page; or
3. PyMuPDF extraction fails.

These are review triggers, not automatic exclusion rules.

Statuses:

- `EXTRACTED_OK`
- `REVIEW_REQUIRED_LOW_TEXT`
- `REVIEW_REQUIRED_SPARSE_TEXT`
- `EXTRACTION_ERROR`

## Outputs

`outputs/week1/cybermonitor_text/`

- `cybermonitor_text_manifest.csv`
- `cybermonitor_page_offsets.csv`
- `manual_text_quality_review.csv`
- `summary.json`
- `text/<sha1>.txt`

## Manual review

If `review_required_total > 0`, fill only the flagged rows in
`manual_text_quality_review.csv` using:

- `human_usable = YES / NO / UNCERTAIN`
- `human_reason`

A scanned image-only report should normally be `NO` unless OCR is introduced later as a
separate, versioned experiment.

## Next stage

After text quality is closed, combine Panza + APTnotes + usable CyberMonitor and rerun
exact/near deduplication globally before rerunning the cross-vendor Gate 1 metric.
