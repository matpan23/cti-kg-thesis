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

---

## 6. Amendment A2 (2026-11-26, written and committed before any A2 number is computed)

**Question.** Does the predicate layer (layer 2) help: is a relation recognised more often as the same fact once
predicates are normalised and canonicalised, and at which cost in wrong fusions?

**Configurations** (the three of the plan, week 11):
- **C0 — no canonicalisation**: predicate = raw string after `lexical_norm` (case, whitespace, outer punctuation);
- **C1 — deterministic normalisation only**: Week 4b v2 Step-1 `norm_key` + direction attribute;
- **C2 — normalisation + canonicalisation (EDC)**: canonical id of the frozen post-repair registry + direction.
All mappings come from the frozen extended predicate map (`raw_to_canonical_v2_1_extended.csv`), no new LLM call.

**Measure 1 — relation agreement with the Gold (Gold25, all 25 reports, official variant A_OR_B).**
Endpoint rule held fixed at the Pair Detection rule (both endpoints overlap, one-to-one greedy matching as the
harness). A prediction matches a gold unit under Ck if, for at least one gold alternative, the predicates are equal
under Ck **and the direction is consistent**: C0 requires the DIRECT orientation; C1 and C2 require DIRECT when
the two direction attributes agree and REVERSED when they differ. Systems: thesis pipeline **v6.1** (main) and v5.2.
Report P/R/F1 per configuration, and the paired bootstrap 95% CI (1,000 resamples of the 25 reports, seed 42) of
the F1 differences C1−C0 and C2−C1.

**Measure 2 — schema compression and fusion correctness (corpus v5.2, frozen Week 4b numbers, no new run).**
Distinct units, compression ratio, assertion share on shared units; fusion precision with Wilson 95% CI:
C1 = the 200 deterministic pairs (final adjudicated set, κ reported as is), C2 increment = the 38 post-repair pairs.

**Measure 3 — cross-report aggregation in the graph (corpus v6.1, layer 3 conservative entities).**
For each Ck, aggregate the v6.1 entity relations by (subject entity, predicate key, object entity), with inverse
direction normalised for C1/C2. Report distinct facts, facts supported by ≥ 2 reports, and distinct relation types.

**Interpretation rule (fixed now).** A higher agreement under C2 counts as evidence that layer 2 helps only together
with Measure 2: an equality obtained through a fusion is as reliable as that fusion's precision.
Negative results are reported as such. No configuration is tuned on the Gold.

---

## 7. Amendment A4 (2026-11-26, committed before the run)

**Question.** How much do the results depend on the model family? (A4: cloud vs open-weight vs GLiNER.)

**Systems.**
- **Cloud (reference, already frozen):** v6.1 on gpt-4.1-mini, Gold25 run of week 5.
- **Open-weight:** Llama-3.3-70B-Instruct (Azure AI Foundry, Global Standard, deployment `Llama-3.3-70B-Instruct`).
  Same frozen v6.1 system prompt and user message, same 317 Gold25 chunks and evidence units, temperature 0,
  seed 42. The only difference is how the output format is enforced. The Azure structured-output (`parse`) path
  is not available for this model, so the JSON Schema of the same Pydantic model is appended to the system prompt,
  JSON mode is requested, and the output is validated with the same Pydantic class. One repair retry is allowed
  per chunk, quoting the validation error. Chunks still invalid count as failed, and their items as missing.
  Same downstream: occurrence split R2 + grounding R1, export with `--dedup`, harness v2.1. Predicates absent from
  the map are added with the frozen deterministic rule (`week9_extend_predicate_map_full.py`, separate output file;
  the Gold25 map is not modified).
- **GLiNER (entities only):** the frozen GLiNER proposals that formed the entity candidate universe of the Gold
  (`urchade/gliner_medium-v2.1`, threshold 0.3; candidates `MC*`, 7,458; human additions `HM*` excluded).
  Limit stated in advance: the Gold spans are these proposals, so GLiNER is favoured on span boundaries. Its
  entity scores are an upper bound for GLiNER, not a fair comparison.

**Metrics.** Entity Exact/Partial, Pair Detection, Relation Exact/Partial/Strict (A_OR_B), per-type entity
scores, predicate compatibility given a correct pair, failure rate, tokens, cost. Single official run, no tuning.

---

## 8. Amendment J (2026-11-26, committed before any judge number is computed)

**Question.** Can an LLM judge from a family different from the extractor (gpt-4.1-mini) replace the human
reviewer for row-level grading of graph answers? The same-family judge failed (κ = 0.08 on 30 rows; §Gate 6 results).

**Judge.** Llama-3.3-70B-Instruct (same Azure deployment as A4), temperature 0, seed 42, JSON mode, output
`{"verdict": CORRECT|INCORRECT|UNSURE, "reason": str}`, one repair retry. The judge sees exactly what the human saw
in the Gate 6 sheet (`human_full_gate6_annotated.csv`): question, graph answer, evidence; plus the rubric of the
query's mode, frozen from `week10_gate6_judge.py` (relation, multihop, alias, identity, actor, indicator).
`construct` rows are not judged.

**Validation set.** All human-graded rows of Gate 6 v6.1 (131 rows, 15 queries). Human verdicts are the reference;
no prompt change after seeing any agreement number.

**Measures.** Raw agreement and Cohen's κ on three classes; κ on the binary collapse (CORRECT vs not CORRECT);
confusion matrix; per-mode agreement; bootstrap 95% CI of the binary κ (rows resampled, 2,000 draws, seed 42).
The same measures are computed for the old gpt-4.1-mini verdicts on the same rows, for comparison.

**Decision rule (fixed now).** The judge may be used in later experiments (QA set) only if the binary κ ≥ 0.60
and the lower CI bound ≥ 0.40. Otherwise it is reported as failed and grading stays human.

---

## 9. Amendment A1 (2026-11-26, committed before the run)

**Question.** How much does the schema-free design cost compared with a closed schema? (A1: closed vs open.)

**Systems.**
- **Open (reference, already frozen):** v6.1 on gpt-4.1-mini, Gold25 run of week 5.
- **Closed:** the same model deployment, chunks, evidence units, runner, temperature 0 and seed 42. Only two things
  change. (1) The output schema: `semantic_type` becomes a closed list of 26 STIX 2.1 object types (SDO + the
  relevant SCO), `relation_label` a closed list of 34 STIX 2.1 relationship types (written with spaces instead of
  hyphens), enforced by structured output; events and event arguments are not emitted, since STIX has no event
  object. (2) A closed-schema block appended to the frozen v6.1 prompt replaces the free-form instructions: the
  entity test (Q1–Q5), relation rules R1–R3 and R6–R9 and the grounding contract are unchanged; hedges are dropped
  from the label; negated relations are not emitted; no alias relationship exists, so "related to" is the only
  option for alias statements. Entities that fit no STIX type are not extracted.
  Code: `src/week11_a1_closed_schema.py`; configs `configs/week11_a1_closed_gold25.yaml` and
  `configs/week11_a1_closed_grounding_r2.yaml`. A 3-chunk smoke run is part of the same official run (resumed
  by checkpoint, as in A4).
  *Correction before the official run (2026-11-26):* a first 3-chunk smoke (`outputs/week11/a1/closed/`, discarded)
  used shortened field descriptions instead of the frozen ones. Since field descriptions reach the model through the
  structured-output schema, the closed classes now inherit the frozen v5.2 classes and override only `semantic_type`
  and `relation_label`. The official run writes to `outputs/week11/a1/closed_r1/` and its smoke starts from zero.
  The discarded smoke was not evaluated against the Gold.
- Same downstream as v6.1: occurrence split R2 + grounding R1, export with `--dedup`, harness v2.1.
  Closed labels absent from the predicate map are added with the frozen deterministic rule
  (`week9_extend_predicate_map_full.py`, separate output file; the Gold25 map is not modified).

**Metrics.** Entity Exact/Partial, Pair Detection, Relation Exact/Partial/Strict (A_OR_B); per-type entity scores;
share of Gold relations whose predicate has no STIX equivalent (alias, negated); tokens and cost.
Paired bootstrap over reports (2,000 draws, seed 42) for the open − closed difference in relation F1
(Pair, Partial, Strict).

**Expectations stated in advance.** The closed schema is favoured on Strict, because its labels are few and
canonical, and penalised on Exact, because Gold predicates are free-form. Its recall should drop on alias,
negated and hedged relations and on entities outside STIX. A1 supports the schema-free design only if the
open − closed difference on Pair and Partial F1 is ≥ 0 with a CI that does not lie entirely below 0. A closed
schema that wins is reported as such. Single official run, no tuning.

---

## 10. Amendment T — emergent entity types (2026-11-26, committed before any type result)

**Question.** Which entity types emerge from the schema-free v6.1 extraction, how stable is the induced type set,
and how well does it align with external CTI vocabularies? (Plan week 9, items 1–3; engineer's point 5.)

**Input.** The free-form `semantic_type` of all 231,058 grounded entity mentions of the v6.1 full corpus
(`outputs/week5/extraction_v6/full/grounding_r2/entity_mentions.csv`). Nothing from the Gold is used.

**Method — the 4b v2 method applied to types** (`src/week11_types_*.py`, outputs `outputs/week11/types/`):
1. *Deterministic normalisation:* casefold; `_ - /` → space; punctuation removed; nouns lemmatised with spaCy
   `en_core_web_sm` (plural → singular); order kept. Empty result → identity key `raw::<type>`.
2. *Head:* norm keys sorted by mentions; head = keys covering 85% of mentions, cap 400 (if binding, declared,
   with the coverage reached). The tail stays self-canonical.
3. *Define:* gpt-4.1-mini, temperature 0, structured output: one-sentence definition of the kind of referent,
   grounded on the key and 3 real mentions (surface + evidence sentence, distinct reports where possible).
4. *Canonicalise:* in frequency order; text-embedding-3-large (1024 d) of the definitions; top-5 existing
   canonical types by cosine; LLM MERGE/CREATE. MERGE only if both keys denote the same class of referent;
   broader/narrower (e.g. ransomware vs malware), related or co-occurring types are CREATE. Over-merge is the worse
   error; when uncertain, CREATE.
5. *Metrics:* compression (raw → key → canonical), share of mentions on a shared unit, units covering 80/90%.

**Fusion precision.** Blind sample (seed 42) of 100 fused key pairs (distinct keys under the same canonical,
uniform) + 50 nearby non-fused pairs (highest definition cosine, different canonicals), shuffled, each with 2
example mentions per key. One human annotator (Matteo), label SAME/DIFFERENT ("same class of referent").
Fusion precision with Wilson 95% CI; target ≥ 0.85 as in 4b v2. Below target it is reported as such (no rerun).
Single annotator: no κ, declared as a limit.

**Stability (3 bootstrap subsets).** Reports resampled with replacement (same size, seeds 1, 2, 3); per subset:
counts → head (same rule) → canonicalisation in that subset's frequency order. Definitions are frozen from the
full run (keys absent from the full head are defined once with the same prompt). Reported: number of head keys and
canonical types per subset; pairwise co-assignment agreement with the full run on shared keys (pairwise
precision/recall/F1 of "same canonical" and adjusted Rand index). Descriptive, no threshold.

**Alignment with STIX 2.1 / ATT&CK (as a measuring stick, not a schema).** Each head canonical type is mapped by
gpt-4.1-mini to one STIX 2.1 object type (the 26 types of §9, or NONE) and one ATT&CK object class (Group,
Software, Campaign, Technique, Tactic, Mitigation, Data Source, Asset, or NONE). The human checks every mapping of
the canonical types that cover 80% of head mentions (at most 60) and corrects it; only these verified mappings
enter the alignment rate (by type and by mention). LLM-human agreement on them is reported. Reference figure:
AutoSchemaKG reports 92% alignment; no threshold.

**Out of scope, declared:** event types and event-argument roles (time).

---

## 11. Amendment Q — retrieval comparison on the QA set (2026-11-26, committed before any QA number)

**Question.** Does the graph help retrieve the evidence needed to answer questions, compared with vector RAG?
(Plan week 11, item 2; engineer's point 6.)

**Questions and expected answers (fixed before querying any system).** The 70 questions of
`outputs/week11/qa/qa_set_final.jsonl` (seed 42), built by `src/week11_build_qa.py` from sources independent of the
graph: exact (20) and local multi-hop (15) from human-annotated Gold25 relations (relevant = chunks holding the gold
evidence span; multi-hop needs both); cross-report (15) from CyberMonitor campaign folders (relevant = the other reports
of the folder); temporal (10) and global (10) from a text oracle on non-ambiguous MITRE/Malpedia aliases (relevant =
reports whose text contains an alias of the actor, in the given year for temporal). The text oracle favours lexical
matching; declared. Questions are the natural-language rewrites (`question_nl`), embedded once.

**Systems (no LLM call, deterministic; `src/week11_qa_retrieval.py`).** Corpus: the 24,570 chunks of the v6.1 graph.
- **VECTOR:** cosine between question and chunk embeddings (text-embedding-3-large, 1024 d); report score = best chunk.
- **GRAPH:** entity linking of the question on the name groups of layer 3 v6.1 (conservative), longest match, keys of
  ≥ 3 characters; each linked canonical entity weighted by idf over reports. Chunk score = Σ idf of linked entities
  whose mentions resolve in the chunk + 0.5 × Σ idf of their one-hop neighbours (observed relations) in the chunk.
  Report score = same sums over the report.
- **HYBRID:** Reciprocal Rank Fusion of VECTOR and GRAPH (k = 60).
- Cross-report questions name a query report: all systems start from that report (VECTOR: mean of its chunk
  embeddings; GRAPH: its canonical entities, idf-weighted); the query report is excluded. Temporal questions: the year
  filter on report dates is applied to all systems.

**Metrics.** Chunk level (exact, multi-hop): Recall@5, Recall@10, MRR, and for multi-hop the share of questions with
all relevant chunks in the top 10. Report level (cross-report, temporal, global): nDCG@10, P@10, MAP. Macro average per
category. Paired bootstrap over questions (2,000 draws, seed 42) for HYBRID − VECTOR and GRAPH − VECTOR on Recall@10
(chunk level) and nDCG@10 (report level).

**Out of scope, declared.** Answer generation and answer grading: no LLM judge passed validation (§8), and retrieval
of the evidence is the part the graph is meant to improve. Single run, no tuning; negative results reported as such.
