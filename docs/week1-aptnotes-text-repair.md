# Week 1 â€” APTnotes text repair

This step handles the three documents flagged by the first PDF-text extraction.

## Two `.0` files

APTnotes filenames such as `...v1.0` and `...1.0` caused the downloader to interpret
`.0` as a filename extension. The downloaded bytes themselves may still be valid PDF.

The repair script therefore checks the file signature:

`%PDF-`

If present, the file is processed as a PDF regardless of its filename suffix.

This is a filename-handling bug, not evidence that the source document is invalid.

## Low-text PDF

The seven-page Senate document produced almost no embedded text. This step does not OCR
it automatically. It records per-page text and image counts so that OCR can be justified
only if the file is actually image/scanned content.

## Outputs

`outputs/week1/aptnotes_text_repair/`

- `repair_manifest.csv`
- `page_diagnostics.csv`
- `recovered_page_offsets.csv`
- `summary.json`
- `text/` for any recovered documents

No raw APTnotes file is renamed, edited, or deleted.
