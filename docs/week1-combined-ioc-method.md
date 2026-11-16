# Week 1 â€” Deterministic IoC extraction on the final 353-report corpus

## Thesis-plan requirement

Week 1 requires `iocsearcher` to run on the whole deduplicated corpus, with offsets,
before any LLM extraction.

The official iocsearcher library API exposes all matches with normalized value, raw value,
and start offset. The pipeline preserves those fields and validates each offset by checking:

`text[start_offset:end_offset] == raw_value`

## Corpus input

The authoritative input is:

`outputs/week1/combined_dedup/final_cleaned_corpus_manifest.csv`

Expected count: 353 usable reports after deduplication.

The pipeline does not rely on reopening the combined `.txt` snapshots, because Windows
path reopening caused problems during corpus construction.

Instead it deterministically reconstructs the *same* text representation from immutable
raw sources and verifies the reconstructed text SHA-256 against the final manifest.

### Panza

- reads the original report from `reports-Panza.zip`;
- verifies raw SHA-256;
- decodes with the same V6 rules.

### APTnotes

- reads the acquired raw document;
- verifies official APTnotes SHA-1;
- opens raw bytes with PyMuPDF;
- uses `page.get_text("text", sort=False)`;
- joins pages with `\n\f\n`;
- verifies the resulting text SHA-256 against combined-dedup V6.

## Selected CTI observable types

The searcher runs its full pattern set; the experiment retains the following CTI-relevant
types:

- url
- fqdn
- ip4 / ip6 / ip4Net
- md5 / sha1 / sha256
- email
- cve
- onionAddress
- packageName
- ttp
- registry
- arn

The full all-type counts are still recorded in `summary.json`, so the filtering decision is
auditable.

## Important interpretation

iocsearcher performs syntactic indicator extraction. It does **not** establish that every
matched domain, URL, IP, or other observable is malicious.

The output should therefore be described initially as:

- technical indicator candidates, or
- cyber-observable candidates.

Contextual malicious/benign filtering is a separate task.

## Outputs

- `ioc_matches.csv`: one row per occurrence, including offsets and context
- `ioc_unique_values.csv`: normalized value aggregation across reports/publishers
- `ioc_type_counts.csv`
- `report_ioc_counts.csv`
- `manual_ioc_review_30.csv`
- `summary.json`

## Manual sample

The 30-occurrence audit is sampled deterministically with seed 42 and round-robin coverage
across IOC types when possible.

Allowed manual-review values will be:

- YES
- NO
- UNCERTAIN

for correctness/relevance fields.

Do not fill the manual audit until the full-run summary has been inspected.
