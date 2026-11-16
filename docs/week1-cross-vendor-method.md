# Week 1 â€” Cross-vendor exact alias verification

This experiment implements the core Week 1 verification required by the thesis plan.

## Reference-cluster construction

MITRE ATT&CK and Malpedia are not naively concatenated.

Each source cluster begins as a separate node. A MITRE cluster and a Malpedia cluster are
joined only when they share an alias exactly, case-insensitively, and that alias maps to
exactly one cluster within each source.

Ambiguous shared aliases are not used as union bridges.

After union, an alias that still belongs to more than one final reference component is
excluded from the Gate-1 matching metric.

This is deliberately conservative.

## Corpus matching

Every eligible actor alias is searched in all 353 final reports with exact
case-insensitive matching.

A boundary guard prevents an alias such as `APT1` from matching inside a larger
alphanumeric token.

The exact matcher retains offsets and context for audit.

No fuzzy alias matching contributes to the coverage or vendor-density metric.

## Coverage

Two coverage quantities are reported:

1. multi-alias clusters / all reference clusters;
2. multi-alias clusters / attested reference clusters.

A `multi-alias cluster` means that at least two different known alias strings from the
same reference cluster are found in the corpus.

## Cross-vendor density

For every attested cluster the script measures:

- raw publisher strings;
- canonical vendors.

Gate 1 uses the canonical-vendor count.

The explicit domain/brand map exists to avoid false cross-vendor inflation such as:

- `www.microsoft.com` vs `Microsoft`
- `securelist.com` vs `Kaspersky`
- `www.welivesecurity.com` vs `ESET`
- `unit42.paloaltonetworks.com` vs `Palo Alto`

The result is still marked provisional until the publisher normalization audit is
inspected.

## Entity x vendor matrix

The experiment writes both:

- a long-format entity/vendor table;
- a wide matrix with one row per attested reference cluster and one column per canonical
  vendor.

Cell values are report counts, not raw mention counts.

## Trap cases

Trap cases are generated entirely outside the Gate metric.

Two aliases are a trap candidate when:

- they belong to different reference clusters;
- they are not exact matches;
- RapidFuzz character similarity >= 85.

The top 100 are written with expected regression label:

`DISTINCT_FROM`

They are intended for the Week 6 anti-over-merge gold set.

## Non-contamination

MITRE/Malpedia data is used only here as reference/evaluation data.

It must not be supplied to the final resolver as alias features.
