# Week 5 — Evaluation harness v2

**Run status:** DIAGNOSTIC_ONLY
**Gate 4:** NOT_ASSESSED_PILOT (required pooled Partial relation F1 >= 0.75).

## Scope
- Gold entity mentions PRESENT: **259**.
- Gold relation assertions: **169**.
- Scored ENTITY_RELATION predictions: **17**.
- EVENT_ARGUMENT excluded from relation denominator: **57**.
- Relation predictions with unresolved endpoints: **1**.

## Entity extraction
- **Entity Exact:** TP=0, FP=0, FN=259, P=0.0000, R=0.0000, F1=0.0000.
- **Entity Partial:** TP=0, FP=0, FN=259, P=0.0000, R=0.0000, F1=0.0000.

## Relation extraction
- **Pair Detection:** TP=8, FP=9, FN=161, P=0.4706, R=0.0473, F1=0.0860.
- **Relation Exact: NOT_ASSESSED** — WEEK4B_V2_PREDICATE_MAP_MISSING.
- **Relation Partial: NOT_ASSESSED** — WEEK4B_V2_PREDICATE_MAP_MISSING.
- **Relation Strict: NOT_ASSESSED** — WEEK4B_V2_PREDICATE_MAP_MISSING.

## Negation diagnostic
- Gold NEGATED assertions: **1**.
- Partial matches aligned to NEGATED Gold: **None**.

## Interpretation
- G09/G11/G24 is a diagnostic pilot and never satisfies Gate 4.
- Official relation Exact/Partial/Strict are intentionally unavailable until the Week4b-v2 predicate map is present.
- Pair Detection remains usable before predicate canonicalization because it ignores the predicate.
- Failed endpoint localization is never repaired semantically and remains an FP.
