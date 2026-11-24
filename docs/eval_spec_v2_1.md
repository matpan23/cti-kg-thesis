# Week 5 — Evaluation Specification v2.1

**Status:** FROZEN BEFORE ANY GOLD25 RELATION EXACT/PARTIAL/STRICT SCORE
**Date:** 2026-11-24
**Supersedes:** nothing. `eval_spec.md` (v2) stays frozen and unchanged; v2.1 only adds the
three points below, which v2 did not define or implemented incorrectly. All other rules of v2
(entity Exact/Partial, endpoint overlap, predicate compatibility rules, greedy one-to-one
tie-breaking, Pair Detection, negation diagnostic, Gate 4 = pooled Relation Partial F1 >= 0.75)
apply unchanged. Implementation: `src/week5_evaluation_harness_v2_1.py` (imports v2 functions).

## 1. Gold relation unit with alternatives (new)

For the 22 non-pilot reports, Week 4 froze relation **presence** (Cohen's kappa on
PRESENT/ABSENT), but for pairs on which A and B agreed it kept both annotators' assertion
payloads (predicate wording, direction, evidence) without choosing one.

A Gold relation unit is one PRESENT relation candidate (entity pair within an evidence unit).
It carries one or more alternative assertions:

| Unit decided by | Alternatives |
|---|---|
| A/B agreement on PRESENT | every assertion of A **and** every assertion of B |
| arbitration (PRESENT) | the arbitrator's final assertions |
| pilot G09/G11/G24 | the frozen semantic gold (169 assertions, 166 units) |

A prediction matches a unit under a criterion if it satisfies that criterion against **at least
one** alternative. Each unit counts once in the denominator and can be matched by at most one
prediction (one-to-one greedy, v2 ordering; among alternatives the best one is used).

**Official variant: `A_OR_B`.** Rationale, fixed before results: both annotators judged the
relation present; the pilot semantic review (132 items) showed that both formulations are
frequently valid, and choosing one without a review would be arbitrary.
**Sensitivity variants (diagnostic):** `A_ONLY`, `B_ONLY` keep only one annotator's assertions
for agreed units (arbitrated and pilot units unchanged). They do not determine Gate 4.

## 2. Predicate map column fix (correction)

The Week 4b v2 map stores the Step-1 normalized predicate in column `norm_key`. Harness v2 did
not read that column and silently fell back to the lower-cased raw string. v2.1 reads
`norm_key`, as v2 §5 already required. Direction values are upper-cased (`FORWARD`/`INVERSE`).

## 3. Predicates outside the frozen map (defines v2 §5 operationally)

Gold and baseline predicate strings absent from the frozen map are processed by
`src/week5_extend_predicate_map_v2_1.py`: frozen Step-1 normalizer (spaCy `en_core_web_sm`);
canonical = canonical of the same `norm_key` if it exists in the frozen map, otherwise identity
(`norm_key`), as for frozen tail rows. No LLM, no Gold–prediction matches. If any evaluated
predicate is still missing, relation Exact/Partial/Strict are `NOT_ASSESSED`.

## 4. Inputs

`src/week5_build_gold25_v2_1.py` → `outputs/week5/gold25-v2_1/inputs/` (25 reports, 3,783
PRESENT entities, 1,332 relation units; texts verified by SHA-256).
`src/week5_export_pipeline_predictions_v2_1.py` → thesis pipeline predictions (frozen Week 2
v5.2 + grounding R1, SHA-256 verified; 872 entity relations, endpoint offsets by mention join).

## 5. Disclosure

Before this file was committed, the coordinator ran the v2.1 harness once without the extended
map to check coverage. That run produced only Entity and Pair Detection scores (both independent
of the alternative-assertion rule's predicate content); no Exact/Partial/Strict score existed.
