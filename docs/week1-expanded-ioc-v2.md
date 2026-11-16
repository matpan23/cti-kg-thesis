# Week 1 â€” IoC extraction on final expanded corpus V2

## Purpose

Rerun deterministic IoC extraction on the authoritative final Week-1 corpus
after CyberMonitor expansion and global deduplication.

Input:

`outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv`

Expected reports:

`988`

Composition:

- APTnotes: 258
- CyberMonitor: 635
- Panza: 95

This replaces the earlier IoC run on the 353-report corpus as the final
Week-1 IoC extraction.

## Important methodological rule

IoCs are extracted deterministically with `iocsearcher` before any LLM
extraction.

Pinned version:

`iocsearcher==3.1.0`

Selected observable types:

- url
- fqdn
- ip4
- ip6
- ip4Net
- md5
- sha1
- sha256
- email
- cve
- onionAddress
- packageName
- ttp
- registry
- arn

## Text reconstruction

The script does not reopen old text snapshots.

For every report it reconstructs text from immutable raw evidence:

- Panza: original ZIP member, verified with SHA-256;
- APTnotes: raw PDF, verified with SHA-1;
- CyberMonitor: raw PDF, verified with SHA-1.

PDF extraction is pinned to:

`PyMuPDF==1.28.2`

with:

`page.get_text("text", sort=False)`

and separator:

`\n\f\n`

The resulting text SHA-256 must match `source_text_sha256` in the final
expanded manifest.

## Offsets

Each occurrence stores absolute offsets in the reconstructed document text:

- `start_offset`
- `end_offset`

Validation requires:

```python
text[start_offset:end_offset] == raw_value
```

Any mismatch increments `offset_validation_failures`.

## Outputs

`outputs/week1/iocs_expanded_v2/`

- `ioc_matches.csv`
- `ioc_unique_values.csv`
- `ioc_type_counts.csv`
- `report_ioc_counts.csv`
- `manual_ioc_review_30.csv`
- `summary.json`

## Run

```powershell
pip install -r requirements-week1-expanded-ioc-v2.txt
pip freeze > requirements-lock.txt
python src/week1_expanded_ioc_extraction_v2.py --config configs/week1_expanded_ioc_v2.yaml
```

Expected marker:

`WEEK1_EXPANDED_IOC_EXTRACTION_OK`

## Validation target

The final run must show:

- `final_manifest_reports = 988`
- `reports_processed = 988`
- `offset_validation_failures = 0`

The generated 30-row manual sample is then reviewed for:

- correct IoC type;
- correct normalized value;
- relevance as a CTI observable.

Only after this rerun and review is the final Week-1 IoC step considered closed.
