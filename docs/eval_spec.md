# Week 5 — Evaluation Specification v2

**Status:** FROZEN BEFORE FULL-GOLD RESULTS  
**Date:** 2026-11-16  
**Scope:** extraction quality on the manually adjudicated Gold set.  
**Gate 4:** pooled relation **Partial F1 >= 0.75** on the completed Gold set. The current G09/G11/G24 run is diagnostic only and MUST NOT be reported as Gate 4.

## 1. Evaluation unit and scope

Week 5 evaluates two outputs separately:

1. **Entity mentions**: text spans identifying entities.
2. **Entity relations**: directed subject–predicate–object assertions between entity mentions.

`EVENT_ARGUMENT` assertions are **excluded from the Week 5 relation denominator** and are retained for a separate event benchmark in Week 9. They must never be silently projected into entity relations.

All metrics are micro-averaged pooled over reports and are also exported per report. Matching is always restricted to the **same report** and is one-to-one.

## 2. Gold data

### 2.1 Entities

Only rows with `gold_decision = PRESENT` are positive Gold mentions. A Gold mention is identified by:

- `report_id`
- `candidate_id`
- `start_char`
- `end_char_exclusive`
- `surface`

### 2.2 Relations

Each row of the final Gold relation assertion file is a positive Gold relation. Relation endpoints are resolved through the final Gold entity inventory. `assertion_status` (`ASSERTED`, `HEDGED`, `NEGATED`) is preserved.

`NEGATED` relations remain in the Gold relation universe. In addition to the normal scores, the harness exports the number and identities of predictions aligned to `NEGATED` Gold assertions.

## 3. Prediction validity

A predicted mention with an invalid or unverifiable offset is **not repaired for scoring** and remains an FP. It is exported with an error reason.

For relation exports that contain endpoint surfaces but not endpoint offsets, the harness may deterministically localize each endpoint **inside that prediction's evidence span**. Localization is accepted only when the normalized surface has a unique occurrence inside the evidence. Ambiguous or missing endpoint localization leaves the relation unmatched and therefore FP.

This localization is a formatting bridge, not semantic correction.

## 4. Entity metrics

### 4.1 Exact entity match

A prediction matches a Gold mention iff:

- same `report_id`;
- identical `start_char`;
- identical `end_char_exclusive`.

Surface/type labels do not override the span criterion.

### 4.2 Partial entity match

A prediction and a Gold mention are eligible iff:

- same `report_id`;
- their character spans overlap by at least **1 character**.

Eligible pairs are sorted by:

1. overlap characters descending;
2. span IoU descending;
3. stable Gold ID;
4. stable prediction ID.

Pairs are greedily accepted in that order, enforcing one Gold and one prediction at most once. This is the frozen one-to-one greatest-overlap policy.

### 4.3 Entity scores

For Exact and Partial separately:

- `TP = matched one-to-one pairs`
- `FP = #predictions - TP`
- `FN = #Gold - TP`
- `Precision = TP / #predictions`
- `Recall = TP / #Gold`
- `F1 = 2PR / (P+R)`

## 5. Predicate representation from Week 4b v2

Official relation scoring uses the frozen Week 4b v2 mapping. For every raw predicate it should provide:

- deterministic **normalized predicate** from Step 1 (lemmatized content, prepositions retained; modality/polarity removed into attributes);
- **canonical predicate** from Step 4;
- **direction/orientation** relative to the canonical relation (`FORWARD` or `INVERSE`) for strict scoring.

Tail predicates that are not semantically merged must still receive an identity canonical value. The evaluation mapping must cover the **complete evaluated predicate universe on both sides (Gold and predictions)**. Gold predicate strings are canonicalized independently with the same Week 4b v2 procedure, without using Gold–prediction pair labels or endpoint matches.

If the mapping is absent, the harness may run endpoint/pair diagnostics, but **official Exact/Partial/Strict relation F1 and Gate 4 remain NOT_ASSESSED**.

## 6. Relation metrics

Let a Gold relation have endpoint spans `(Gs, Go)` and a prediction `(Ps, Po)`.

### 6.1 Exact relation

A prediction matches Gold iff:

- same report;
- endpoint spans are exact, **ignoring direction**: `(Ps=Gs and Po=Go)` OR `(Ps=Go and Po=Gs)`;
- the Week 4b v2 **normalized predicate key is identical**.

Matching is one-to-one. When multiple eligible pairs exist, exact endpoint identity is tied by stable IDs.

### 6.2 Partial relation — Gate 4 metric

A prediction matches Gold iff:

- same report;
- both endpoints overlap Gold endpoints by at least 1 character in either the direct or reversed orientation;
- predicate compatibility holds by at least one frozen rule:
  1. same normalized predicate; OR
  2. same canonical predicate; OR
  3. at least one shared **content lemma** in the Step-1 normalized predicate representation.

Direction is ignored for Partial.

Eligible pairs are ranked by total endpoint overlap characters, then endpoint IoU, then predicate compatibility strength (`normalized > canonical > shared lemma`), then stable IDs. Greedy one-to-one matching is applied.

**Gate 4 uses pooled Partial relation F1.**

### 6.3 Strict relation

Strict is the adapted direction-sensitive score. A prediction matches Gold iff:

- same report;
- endpoint spans are exact;
- same canonical predicate;
- direction is correct after accounting for Week 4b's `FORWARD`/`INVERSE` orientation.

Therefore:

- same canonical orientation -> endpoints must be in the same subject/object order;
- opposite canonical orientation -> endpoints must be reversed.

If canonical or direction fields are unavailable/incomplete, Strict is reported as `NOT_ASSESSED`, never imputed.

### 6.4 Pair detection

Pair detection evaluates relation endpoint discovery **without predicate scoring**. A pair matches when both endpoints overlap by at least 1 character in either orientation. Matching is one-to-one using greatest total endpoint overlap.

This separates failures to identify the entity pair from failures to name/canonicalize the predicate.

## 7. Negation diagnostic

`NEGATED` Gold assertions are retained in all relation denominators. For each relation criterion the harness separately exports matched Gold assertions whose `assertion_status = NEGATED`.

This diagnostic prevents a structurally correct triple on a negated fact from being hidden inside aggregate F1. Negation itself is not added to the predicate string.

## 8. Error exports

The harness must generate, at minimum:

- entity match ledger (Exact and Partial);
- entity FP/FN ledger;
- relation match ledger (Exact, Partial, Strict when available, Pair Detection);
- relation FP/FN ledger;
- predictions aligned to NEGATED Gold;
- endpoint-localization failures;
- per-report metrics;
- pooled metrics JSON;
- a human-readable Markdown report.

For later thesis analysis, sample **50 FP + 50 FN** from the completed Gold run and manually categorize error causes. The pilot does not satisfy this final error-analysis requirement.

## 9. Baseline comparability

The same Gold files, report texts, endpoint policy, predicate map and scorer must be used for:

- thesis extraction pipeline;
- Neo4j GraphRAG with `schema="FREE"`;
- LlamaIndex `DynamicLLMPathExtractor`;
- any optional additional baseline.

Baseline outputs must be converted only to the scorer's neutral CSV schema; conversion must not use Gold labels or Gold matches.

## 10. Gate policy

- G09/G11/G24 = **pilot diagnostic**, never Gate 4.
- Full completed Gold = official Gate 4 run.
- Pass condition: pooled **Partial relation F1 >= 0.75**.
- If below threshold, only prompt/chunking/extraction fixes are allowed before rerun; entity resolution Weeks 6–8 must not be used to inflate extraction scores.

This file is the frozen scoring contract. Any later change must create a new version and explicitly report both versions; this file must not be silently edited after full-Gold results are observed.
