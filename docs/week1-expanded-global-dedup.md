# Week 1 â€” Expanded Global Dedup V2

## Error fixed

V1 failed on Windows with:

`OSError: [Errno 22] Invalid argument`

while reopening an old APTnotes text snapshot under:

`outputs\week1\combined_dedup\text_snapshots\aptnotes\...`

This is the same path/reopen failure class encountered in the previous
Panza + APTnotes dedup series.

## V2 design

V2 removes old text-snapshot reopening from the analytical path.

### Panza
- reconstruct from the immutable `reports-Panza.zip` member;
- verify raw SHA-256;
- reproduce V6 decoding;
- require reconstructed text SHA-256 to equal the old authoritative hash.

### APTnotes
- reconstruct from immutable raw PDF bytes;
- robust Windows extended-path fallback for the RAW file;
- verify document SHA-1;
- use pinned `PyMuPDF==1.28.2`;
- `page.get_text("text", sort=False)`;
- separator `\n\f\n`;
- require reconstructed text SHA-256 to equal the old authoritative hash.

### CyberMonitor
- reconstruct from the already verified raw PDFs;
- do not reopen the previous CyberMonitor `.txt` snapshots;
- verify raw SHA-1;
- reproduce text with the same pinned extraction method;
- require reconstructed text SHA-256 to equal the prior CyberMonitor text hash.

All exact/near-duplicate work then uses the text already held in memory.

New V2 snapshots are written only as provenance artifacts.

## Expected corpus before expanded exact dedup

- frozen Panza + APTnotes baseline: 353
- usable CyberMonitor: 692
- total: 1045

## Run prepare

```powershell
pip install -r requirements-week1-expanded-dedup-v2.txt
pip freeze > requirements-lock.txt
python src\week1_expanded_combined_dedup_v2.py --config configs\week1_expanded_combined_dedup_v2.yaml
```

Expected marker:

`WEEK1_EXPANDED_DEDUP_PREPARE_OK`

Do **not** run the finalizer until near-duplicate candidates are reviewed.

## V2 outputs

`outputs/week1/expanded_dedup_v2/`

including:

- `raw_reconstruction_audit.csv`
- `expanded_pre_exact_manifest.csv`
- `expanded_exact_deduplicated_manifest.csv`
- `expanded_exact_duplicate_groups.csv`
- `expanded_near_duplicate_pairs.csv`
- `manual_expanded_near_duplicate_review.csv`
- `summary.json`
- `text_snapshots_v2/`

## Finalizer after manual review

```powershell
python src\week1_expanded_combined_dedup_finalize_v2.py --config configs\week1_expanded_combined_dedup_v2.yaml
```

Authoritative expanded manifest after finalization:

`outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv`
