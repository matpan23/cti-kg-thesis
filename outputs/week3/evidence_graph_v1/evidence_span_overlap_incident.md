# Week 3 â€” EvidenceSpan overlap provenance incident

During the first Gate 2 audit, 1,653 of 87,850 assertions did not have a complete
`source Chunk -> HAS_EVIDENCE_SPAN -> EvidenceSpan` path, although every assertion
already had exactly one `EVIDENCED_BY` edge and correct endpoints.

Diagnosis found 1,252 missing unique `(chunk_id, span_id)` ownership pairs.
The cause was loader-side deduplication of `EvidenceSpan` nodes by absolute report
offset while retaining only one chunk ownership edge for spans occurring in
overlapping chunks.

The loader was patched so that:

- `EvidenceSpan` nodes remain deduplicated by absolute report span;
- `HAS_EVIDENCE_SPAN` is materialized for every unique `(chunk_id, span_id)` pair;
- writes remain idempotent via `MERGE`.

After the patch:

- EvidenceSpan nodes: 368,902
- unique Chunk/EvidenceSpan pairs: 386,132
- HAS_EVIDENCE_SPAN relationships: 386,132
- assertions with complete provenance path: 87,850 / 87,850
- assertions with exact chunk-slice evidence: 87,850 / 87,850
- Gate 2 assertion evidence coverage: 100%
