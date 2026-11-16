# Fix: chunking summary field names

The project's actual `outputs/week2/chunking_v1/summary.json` uses:

- `input_reports: 988`
- `total_chunks: 24570`

The freeze script now reads these exact fields first. No corpus, extraction output, Test20 result, or scale policy is modified.
