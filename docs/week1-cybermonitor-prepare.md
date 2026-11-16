# Week 1 â€” CyberMonitor corpus expansion, Step C1: metadata preparation

## Why this step exists

Gate 1 currently passes the report-count requirement but fails the cross-vendor-density
requirement:

- final usable corpus: 353 reports
- required median distinct vendors per attested alias cluster: >= 2
- observed median raw publishers: 1.0
- observed median canonical vendors: 1.0

Because the raw-publisher median is already 1.0, vendor canonicalization cannot rescue
the gate: normalization only merges publisher labels; it cannot create new independent
publishers.

The thesis plan therefore requires corpus expansion before Week 2.

## Source

CyberMonitor:

`CyberMonitor/APT_CyberCriminal_Campagin_Collections`

The experiment pins repository commit:

`cbf136e24f5d2a4d89619580455aae8b9b0aeadb`

This prevents the metadata snapshot from silently changing across runs.

## What is downloaded in this step

Only:

- `index.csv`
- `README.md`

No PDFs are downloaded yet.

Both files are stored under:

`corpus/source/cybermonitor/metadata/`

and SHA-256 hashed in the summary.

## Why both index.csv and README.md are needed

`index.csv` provides:

- publication date
- SHA-1
- filename
- direct PDF download URL

The README provides the original reporting vendor and human-readable report title.

The script joins them through the repository directory referenced by each README
`closed_book` link.

## Pre-dedup before any PDF download

CyberMonitor contains material that also exists in APTnotes.

Because both collections expose SHA-1 values, the script removes exact APTnotes overlap
*before* the large PDF download.

This is only a first exact-dedup pass.

After downloading the CyberMonitor selection we will still perform the full global
deduplication across:

- Panza
- APTnotes
- CyberMonitor

including near-duplicate detection.

## Selection strategy

Candidate requirements:

- valid SHA-1
- first row for a CyberMonitor SHA-1
- not already present in APTnotes by SHA-1
- unique README metadata match
- known vendor
- valid year >= 2000
- PDF download URL

The selection then uses deterministic:

`round_robin_by_vendor_recent_first_seed42`

The target is currently 700 reports.

This deliberately favors publisher diversity without using MITRE/Malpedia actor alias
lists to choose documents, preserving the non-contamination rule.

## Manual QA

Before downloading hundreds of PDFs, manually review:

`outputs/week1/cybermonitor_prepare/manual_cybermonitor_metadata_review_20.csv`

Columns to fill:

- `vendor_ok`
- `date_ok`
- `title_ok`
- `notes`

Allowed judgments:

- YES
- NO
- UNCERTAIN

## Outputs

`outputs/week1/cybermonitor_prepare/`

- `cybermonitor_inventory.csv`
- `cybermonitor_selected.csv`
- `manual_cybermonitor_metadata_review_20.csv`
- `vendor_distribution.csv`
- `summary.json`

## Next step

Only after metadata QA passes do we download the selected PDFs, verify each file against
the CyberMonitor SHA-1, extract text, and repeat the global combined deduplication.
