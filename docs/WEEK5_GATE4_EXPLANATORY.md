# Week 5 — Explanatory metrics for the Gate 4 result (engineer request, 2026-11-24)

All on Gold25 (25 reports, 3,783 entities, 1,332 relation units), spec v2.1, official variant
A_OR_B, frozen one-to-one ledgers, final extended predicate map (1,173 new rows, 0 missing).
Scripts: `src/week5_evaluation_harness_v2_1.py`, `src/week5_gate4_explanatory_metrics.py`.
Correction note: an earlier draft of this table reported v6.1 entity P/R as .472/.477 (exact)
and .631/.637 (partial); the correct values are below (F1 unchanged).

## 1–2. Precision / Recall / F1, with the Neo4j GraphRAG FREE baseline

| System | Entities exact | Entities partial | Pair detection | Rel. exact | **Rel. partial** | Rel. strict |
|---|---|---|---|---|---|---|
| GraphRAG FREE, official localization (unique) | .464/.187/.267 | .569/.229/.327 | .038/.068/.049 | .014/.026/.018 | .027/.048/**.035** | .008/.015/.011 |
| GraphRAG FREE, first-occurrence localization (diagnostic) | .449/.265/.334 | .555/.327/.412 | .057/.101/.072 | .021/.037/.026 | .037/.066/**.048** | .014/.024/.017 |
| Thesis pipeline v5.2 | .305/.381/.339 | .482/.603/.535 | .167/.110/.132 | .045/.029/.035 | .126/.083/**.100** | .028/.018/.022 |
| Thesis pipeline v6.1 + occurrence split, dedup | .458/.491/.474 | .613/.657/.634 | .239/.215/.227 | .089/.080/.084 | .181/.163/**.171** | .088/.080/.084 |

Baseline: Neo4j GraphRAG 1.24 `LLMEntityRelationExtractor` (the extraction component of
`SimpleKGPipeline`), default prompt, empty schema (FREE), same model gpt-4.1-mini, temperature 0,
chunks of 4,000 chars / 200 overlap; the library's Neo4j writer was bypassed because on Neo4j
2026.07 it stored entities but no relationships (`src/week5_baseline_neo4j_graphrag_extractor_v2_1.py`).
It returns names, not offsets: under the frozen rule (unique occurrence in the source chunk)
1,709 of 2,368 relations stay unlocalized and count as FP; the first-occurrence variant leaves 286.
Relationship types (e.g. HAS_WEBSITE) rendered as phrases before normalization
(`src/week5_baseline_postprocess_v2_1.py`).

## 3. Predicate correctness given a correctly detected pair

| | GraphRAG (unique) | GraphRAG (first occ.) | v5.2 | v6.1 |
|---|---|---|---|---|
| correctly detected pairs | 90 | 134 | 146 | 287 |
| predicate compatible (Partial rule) | 71% | 66% | 75% | 75% |
| same normalized predicate (Exact rule) | 40% | 39% | 53% | 60% |
| same canonical predicate + direction (Strict rule) | 28% | 28% | 38% | 59% |

## 4. Entities by reference type, partial matching (P / R / F1)

Types assigned identically to Gold and predicted mentions from evaluation-only public lists
(Option A): ACTOR = MITRE groups + Malpedia actors; MALWARE_TOOL = MITRE software;
IOC = full-match pattern (hash, IPv4, CVE, URL/domain incl. defanged).

| Type (Gold n) | GraphRAG (unique) | GraphRAG (first occ.) | v5.2 | v6.1 |
|---|---|---|---|---|
| ACTOR (414) | .86/.22/.35 | .76/.33/.46 | .81/.46/.59 | .82/.77/.79 |
| MALWARE_TOOL (228) | .89/.21/.34 | .89/.34/.49 | .91/.60/.72 | .88/.75/.81 |
| IOC (614) | .90/.19/.32 | .91/.31/.46 | .84/.63/.72 | .83/.64/.72 |

## 5. Sensitivity (Relation Partial F1: A_OR_B / A only / B only)

GraphRAG unique .035/.033/.031 · GraphRAG first occ. .048/.044/.044 · v5.2 .100/.088/.093 ·
v6.1 .171/.158/.157.

## 6. Secondary diagnostic: cross-unit and coreference-dependent pairs (engineer request #3)

Script: `src/week5_gate4_coref_diagnostic.py` (output `results/THESIS_PIPELINE_V6_1_OS_DEDUP__A_OR_B/coref_diagnostic.json`);
cross-unit counts on evaluated relations from `src/week5_gate4_endpoint_diagnosis.py`.

Where these pairs go in the v6.1 Gold25 run (1,731 raw entity relations):

| Stage | Entity relations removed | Reason |
|---|---|---|
| raw validator | 316 (18.3% of raw) | an endpoint is not inside the relation's evidence span: the relation needs coreference |
| raw validator | 550 | an endpoint mention was itself rejected (not groundable / ambiguous) |
| grounding R1 | 303 | endpoints span more than 2 evidence units (cross-unit) |
| grounding R1 | 157 | endpoint mention rejected |

Among the 1,201 relations that reach the evaluation:
- 0 have an endpoint outside the evidence span (guaranteed by grounding);
- 4 have an anaphoric surface as endpoint ("the RYUK group", "this server"). The prompt asks for the
  antecedent name, so pronouns are rare;
- 114 link two Gold entities that are in different evidence units, outside the R1 candidate
  universe. They cannot match by construction and count as false positives.

Reading: provenance constraints (an endpoint must lie in the evidence span; at most 2 evidence units) remove
the coreference-dependent and long-distance relations before evaluation. The Gold R1 universe is also restricted
to pairs inside an evidence unit. Cross-unit and coreference relations are therefore mostly outside the
measured task. They cost recall at extraction time (≈620 removed relations) and 114 FPs at evaluation time.
Coreference resolution across evidence units is listed as future work.
