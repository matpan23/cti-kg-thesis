# Week 1 â€” APTnotes PDF â†’ reproducible text snapshot

## Purpose

The Panza corpus is already plain text, while the new APTnotes corpus is PDF. Before corpus-wide deduplication, IoC extraction, or LLM extraction, all reports need a stable text representation.

This step extracts embedded PDF text and freezes the exact text snapshot that downstream offsets will refer to.

## No OCR by default

OCR is deliberately not performed automatically. Most CTI PDFs contain embedded text; OCR introduces recognition errors; offsets must remain reproducible; low-text PDFs should first be identified and reviewed.

Documents with little extracted text are marked `REVIEW_REQUIRED_LOW_TEXT`. They are not deleted.

## Provenance

For every unique PDF SHA-1, the script records the original PDF path, original APTnotes SHA-1, extracted text path, SHA-256 of the text snapshot, page count, character counts, PyMuPDF version, and page-level start/end offsets.

Page text is joined with the exact separator `\n\f\n`, allowing later character offsets to be mapped back to a PDF page.

## Exact duplicates inside APTnotes

APTnotes index entries are grouped by the official report SHA-1 before extraction. If two selected entries have the same SHA-1, both remain in the entry-level provenance manifest, the physical document is extracted once, and the duplicate is recorded in `aptnotes_duplicate_sha1_groups.csv`.

## Outputs

`outputs/week1/aptnotes_text/` contains:

- `aptnotes_unique_document_manifest.csv`
- `aptnotes_entry_text_manifest.csv`
- `aptnotes_duplicate_sha1_groups.csv`
- `aptnotes_page_offsets.csv`
- `manual_text_quality_review.csv`
- `summary.json`
- `text/<year>/*.txt`

The `text/` files are derived snapshots. Do not edit them manually.
