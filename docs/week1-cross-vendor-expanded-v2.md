# Week 1 â€” Expanded cross-vendor verification V2

## Purpose

Rerun the decisive Gate 1 cross-vendor experiment on the finalized expanded
corpus:

`outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv`

Expected corpus size:

`988`

## Reference data is frozen

This experiment deliberately reuses:

`outputs/week1/alias_sources/alias_inventory.csv`

from the original MITRE ATT&CK + Malpedia source-preparation step.

The reference aliases are NOT refreshed. This is important because the only
experimental variable should be the corpus expansion, not a newer alias
ground truth.

This preserves Option A:

- MITRE/Malpedia are evaluation/reference data only;
- they are not used to select reports;
- they are not resolver input.

## Text reconstruction

The experiment does not reopen text snapshots from the manifest.

It reconstructs text from immutable raw sources:

- Panza: original ZIP member + raw SHA-256 verification;
- APTnotes: raw PDF + SHA-1 verification;
- CyberMonitor: raw PDF + SHA-1 verification.

PDF extraction is pinned to:

`PyMuPDF==1.28.2`

with:

`page.get_text("text", sort=False)`

and page separator:

`\n\f\n`

The reconstructed text SHA-256 must equal the authoritative hash in the final
expanded manifest.

## Publisher normalization

The first run showed that case-only variants such as `Mandiant/mandiant` can
artificially split one publisher.

V2 therefore uses a conservative policy:

1. Panza domain->brand map where explicitly known;
2. small global map for clear label variants only;
3. otherwise case-insensitive identity.

No threat-actor alias data is used for publisher normalization.

## Exact actor alias matching

Same definition as the original Gate-1 experiment:

- exact case-insensitive alias matching;
- alphanumeric boundary guard;
- aliases shorter than 3 characters excluded;
- ambiguous aliases belonging to multiple reference clusters excluded;
- density measured over **every attested reference cluster**.

## Run

```powershell
pip install -r requirements-week1-cross-vendor-expanded-v2.txt
pip freeze > requirements-lock.txt
python src\week1_cross_vendor_exact_match_expanded_v2.py --config configs\week1_cross_vendor_expanded_v2.yaml
```

Expected marker:

`WEEK1_CROSS_VENDOR_MATCH_OK`

## Gate

The thesis plan requires:

- >= 300 usable reports after deduplication;
- median >= 2 distinct vendors per attested alias cluster.

The report-count half is already passed with 988 reports.

The vendor-density result from this script is still marked provisional until
`publisher_normalization_audit.csv` is inspected.

## Outputs

`outputs/week1/cross_vendor_expanded_v2/`

- `reference_clusters.csv`
- `reference_cluster_aliases.csv`
- `reference_union_bridges.csv`
- `ambiguous_reference_bridges.csv`
- `ambiguous_final_aliases.csv`
- `alias_matches.csv`
- `cluster_attestation.csv`
- `entity_vendor_matrix_long.csv`
- `entity_vendor_matrix_wide.csv`
- `publisher_normalization_audit.csv`
- `trap_cases.csv`
- `summary.json`
