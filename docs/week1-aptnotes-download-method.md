# Week 1 â€” APTnotes acquisition, Step B

## Goal

Download the selected APTnotes reports while preserving provenance and verifying file
integrity against the SHA-1 published by the official APTnotes index.

## Why a 5-report smoke test first

APTnotes stores report files on Box. The official APTnotes downloader resolves the public
Box preview page to a file download URL and verifies the downloaded bytes with SHA-1.

Because third-party hosting behavior can change over time, this project first downloads
only 5 selected reports. The full 260-report acquisition is run only after the smoke test
shows that the current Box flow still works.

## Integrity rule

A file is accepted into the raw corpus only if:

`SHA1(downloaded bytes) == SHA-1 from APTnotes.csv`

Hash mismatches are deleted and logged as failures.

## Raw corpus immutability

Successful files are stored under:

`corpus/source/aptnotes/raw/<year>/`

These files must not be edited after acquisition.

## Output logs

Smoke:

`outputs/week1/aptnotes_download_smoke/`

Full:

`outputs/week1/aptnotes_download/`

Each contains:

- `download_manifest.csv`
- `successful_reports.csv`
- `failures.csv`
- `summary.json`

## Manual review preflight

The downloader refuses to start unless all 20 rows in:

`outputs/week1/aptnotes_v2/manual_aptnotes_metadata_review_20.csv`

contain one of:

- YES
- NO
- UNCERTAIN

for source/date/title review fields.

The review is a metadata-quality audit; individual NO values do not automatically delete
reports from the corpus.

## Reproducibility

The downloader preserves:

- APTnotes selection rank
- source spelling and normalized source
- title/date/year
- original Box shared link
- expected SHA-1
- actual SHA-1
- local path
- MIME type
- HTTP/download status
- failure reason

## Important

Do not run the full configuration before the smoke configuration has been inspected.
