# Week 4 Annotation Protocol v1.1 â€” Changelog

The v1 three-report pilot is retained as a frozen diagnostic run.

## Problems found in v1

The comparative audit showed:

- A annotated substantially more mentions and relations than B;
- repeated boundary disagreement;
- inconsistent treatment of titles, headers, captions and source URLs;
- inconsistent treatment of generic/contextual noun phrases;
- relation disagreement propagated from different endpoint inventories;
- a JSON Schema/guideline mismatch:
  - guidelines used per-item `annotator`;
  - schema forbade that property;
- human-added mentions used `Annotator_A` / `Annotator_B` as `proposal_source`, while the schema allowed only `GLINER`, `HUMAN_ADDED`, `NONE`;
- the v1 relation candidate rule used the union of human relations and therefore did not define meaningful `(ABSENT, ABSENT)` candidates for Cohen's Îº.

## v1.1 changes

1. **Two-stage annotation**
   - entities first;
   - relations only after one common mention inventory is frozen.

2. **Shared candidate IDs**
   - Îº uses candidate IDs, not fuzzy span matching.

3. **Human-added mention second pass**
   - new spans from A/B are anonymized, merged by exact span, frozen, and independently reviewed by both.

4. **Strict span boundaries**
   - no leading articles;
   - no generic descriptors when a proper lexical name is present;
   - no post-hoc fuzzy merging.

5. **Generic anaphora excluded**
   - `the group`, `the malware`, `victim`, `client`, etc. are not entity mentions by themselves.

6. **Scaffolding excluded**
   - titles, headers, footers, figure/table captions, metadata and citation URLs are not threat-knowledge evidence.

7. **Reference URL vs malicious URL clarified**
   - source/navigation URL excluded;
   - malicious/IOC URL included.

8. **Dates and isolated numeric values excluded**
   - formal technical identifiers remain allowed.

9. **GLiNER confidence hidden**
   - annotators do not see model label or score.

10. **Relation evidence restricted to one frozen evidence unit**
    - no cross-sentence relation construction.

11. **Relation candidate universe fixed before relation annotation**
    - all unordered non-overlapping mention pairs in the same frozen evidence unit.

12. **Relation Îº fixed**
    - presence/absence is decided over the frozen pair universe, which includes `(ABSENT, ABSENT)` cases.

13. **Predicate agreement separated from Îº**
    - exact wording, direction, status and semantic equivalence are reported separately.

14. **Schema fixed**
    - one top-level `annotator_id`;
    - no per-item annotator;
    - `proposal_source` is `GLINER` or `HUMAN_ADDED`;
    - explicit candidate-universe hashes;
    - explicit PRESENT/ABSENT relation candidates.

## Gate policy

Gate 3 remains conservative:

- pooled `kappa_entity >= 0.70`
- pooled `kappa_relation >= 0.70`

and structural/candidate-universe validation must pass.
