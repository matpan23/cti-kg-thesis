# Week 1 â€” Cross-vendor alias verification, Step A: reference snapshots

## Thesis-plan requirement

The Week 1 plan requires two external alias sources:

1. MITRE ATT&CK Groups
2. Malpedia

They are used to test whether known alias clusters are actually attested across multiple
publishers in the corpus.

## Non-contamination rule

This repository uses **Option A**:

> External alias lists are evaluation/reference data only. They are not input features for
> the final entity-resolution pipeline.

The alias snapshots created here must therefore never be loaded into the resolver's
candidate scoring features.

## MITRE ATT&CK

The experiment pins Enterprise ATT&CK **v19.1**, rather than using an unversioned moving
URL.

Only active, non-deprecated `intrusion-set` objects are retained.

For each group:

- ATT&CK external group ID (Gxxxx)
- canonical name
- STIX `aliases`

are preserved.

## Malpedia

The experiment stores:

- `/api/get/version`
- public actor metadata from `/api/get/actors`

If the bulk actor endpoint cannot be parsed, the code falls back to:

- `/api/list/actors`
- `/api/get/actor/<actor_id>`

Malpedia actor metadata exposes a common name (`value`) and synonyms
(`meta.synonyms`).

Malpedia sometimes contains MITRE identifiers such as `G0007` inside the synonym list.
Those identifiers are preserved for audit but marked separately and will not be treated
as human-readable actor aliases in the Week 1 exact-name matching metric.

## Cross-source overlap

`cross_source_exact_overlap.csv` lists MITRE and Malpedia clusters that share at least one
alias exactly, case-insensitively.

This step does not yet merge the clusters. It only exposes the overlap so the next step
can construct a defensible reference cluster union.

## Outputs

Raw immutable reference snapshots:

`corpus/source/reference_aliases/`

Derived audit outputs:

`outputs/week1/alias_sources/`

- `mitre_actor_clusters.csv`
- `malpedia_actor_clusters.csv`
- `alias_inventory.csv`
- `cross_source_exact_overlap.csv`
- `summary.json`
