# Week 1 â€” CyberMonitor PDF download

## Preconditions

The 20-row metadata QA has been completed.

Accepted state before download:

- no `NO` judgments;
- at most one row containing `UNCERTAIN`.

The remaining uncertainty is documented and local rather than systemic.

## Reproducibility

The downloader does not use the moving `master` URLs stored in the source index.

Instead, each repository path is reconstructed against the pinned CyberMonitor commit:

`cbf136e24f5d2a4d89619580455aae8b9b0aeadb`

This ensures that a rerun downloads the same repository snapshot.

## Acceptance criterion

A PDF is retained only when:

`SHA1(downloaded bytes) == SHA1 published by CyberMonitor`

No Content-Type or filename guess is used as the integrity decision.

## Storage

Verified raw documents are stored as:

`corpus/source/cybermonitor/raw/<year>/<sha1>.pdf`

Using SHA-1 as the local filename:

- avoids Windows path-length problems;
- prevents filename collisions;
- gives a stable immutable raw locator.

The original filename and repository path remain in the manifests.

## Resume behavior

If a raw PDF already exists, the downloader computes its SHA-1.

Only an exact hash match produces:

`EXISTING_VERIFIED`

Otherwise the file is not trusted and the script attempts a fresh download.

## Recommended execution

First smoke test:

```powershell
python src\week1_cybermonitor_download.py --config configs\week1_cybermonitor_download_smoke.yaml
```

Expected:

`WEEK1_CYBERMONITOR_DOWNLOAD_OK`

with 5/5 verified.

Only after that, full run:

```powershell
python src\week1_cybermonitor_download.py --config configs\week1_cybermonitor_download_full.yaml
```

The full run is resumable. The 5 smoke-test PDFs should become `EXISTING_VERIFIED`.

## Outputs

Smoke:

`outputs/week1/cybermonitor_download_smoke/`

Full:

`outputs/week1/cybermonitor_download/`

Each contains:

- `download_manifest.csv`
- `successful_reports.csv`
- `failures.csv`
- `summary.json`

## Next step

After all 700 selected PDFs are verified:

1. extract text with PyMuPDF;
2. identify scanned/low-text/unreadable cases;
3. manually review only flagged quality cases;
4. form the expanded Panza + APTnotes + CyberMonitor corpus;
5. rerun exact and near-duplicate checks globally;
6. rerun cross-vendor alias verification;
7. evaluate Gate 1 again.
