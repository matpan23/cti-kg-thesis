# Week 4 Pilot 3 â€” Comparative Human Annotation Audit v1

## Scope
Compares frozen independent annotations A vs B for G09, G11 and G24.

The original human annotation JSON files are treated as immutable. This audit does not overwrite them.

## Structural integrity
All six annotation files pass:
- document SHA-256 check;
- exact mention surface slicing;
- exact evidence-text slicing;
- subject/object reference integrity;
- duplicate ID checks;
- report_complete=true.

Strict JSON Schema validation fails for a **format/protocol inconsistency**, not because offsets/evidence are corrupt:
1. the written guidelines include an `annotator` field in per-item records, while the JSON Schema forbids it;
2. human-added mentions use `Annotator_A` / `Annotator_B` as `proposal_source`, while the schema permits `HUMAN_ADDED`.

For comparison only, these are interpreted as redundant annotator metadata and HUMAN_ADDED provenance respectively.

## Mention agreement
Combined:
- A mentions: 453
- B mentions: 354
- exact span matches: 315
- exact Dice: 0.781
- exact Jaccard: 0.640
- exact + trivial-boundary matches: 325
- aligned Dice: 0.805
- aligned Jaccard: 0.674

A conservative candidate universe composed of GLiNER proposals plus human-added candidates,
with only exact/trivial article-or-quote boundary normalization, gives:

- n11=325
- n10=128
- n01=29
- n00=95
- provisional entity kappa = **0.375**

This is below the Gate 3 threshold 0.70.

## Relation agreement
Combined:
- A relations: 253
- B relations: 151
- matched endpoint/evidence relations: 107
- A-only: 146
- B-only: 44
- relation-presence Dice: 0.530
- relation-presence Jaccard: 0.360
- normalized predicate surface exact agreement on matched relations: 0.654
- assertion-status agreement on matched relations: 0.991

### Important IAA issue
The v1 guidelines say to build relation candidates from the union of A/B identified relations.
That union has no `(absent, absent)` items by construction. Cohen's kappa therefore becomes
prevalence-sensitive/unstable and is not a defensible Gate 3 statistic until the negative
candidate universe is explicitly defined **before** re-running the pilot.

## Main disagreement patterns observed
1. Span boundaries: minimal span vs determiner/expanded phrase (`group` vs `the group`, etc.).
2. Scaffolding/title/reference URL treatment is not fully uniform.
3. Scope of generic/contextual noun phrases differs substantially.
4. Human-added mentions differ greatly: A adds many more candidates than B.
5. Relation disagreement is largely propagated by endpoint mention disagreement.
6. On relations that do align, assertion status is highly consistent, while free predicate wording often differs semantically/syntactically.

## Gate 3 assessment
**NOT PASSED.**

This pilot did exactly what it was supposed to do: it exposed repeated annotation-policy
disagreements before the full 25-report campaign.

Recommended next step:
1. freeze this pilot as diagnostic;
2. create guideline/protocol v1.1;
3. explicitly fix schema/provenance fields and IAA candidate-universe construction;
4. sharpen boundary/scaffolding/generic-mention rules;
5. re-run the same 3-report pilot independently;
6. proceed to all 25 only if both gate metrics are valid and >= 0.70.
