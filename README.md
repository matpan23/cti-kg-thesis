# Text-first CTI Knowledge Graph — MSc thesis repository

Code, frozen artefacts and evaluation protocol of the MSc thesis on building a Cyber Threat Intelligence (CTI)
knowledge graph directly from unstructured reports, without a predefined schema (Università di Salerno).
Every number in chapters 5–7 of the thesis (`thesis/`) is produced by a versioned script in `src/` on frozen
artefacts in `outputs/`; the evaluation protocol and all its amendments are in `docs/eval_spec_v2_1.md`.

## Architecture (four layers)

| Layer | Content | Main code |
|---|---|---|
| 1. Evidence graph | Schema-free entities, events and assertions, each anchored to an exact text span (immutable) | `week2_*`, `week5_schemafree_extraction_v6.py`, `week5_grounding_*`, `week9_evidence_graph_loader_nulsafe.py` |
| 2. Emergent schema | Deterministic predicate normalisation + EDC-style canonicalisation of predicates and entity types | `week4b_v2_*`, `week9_extend_predicate_map_full.py`, `week11_types_*` |
| 3. Canonical knowledge | Cross-report entity resolution cascade, `RESOLVES_TO`, `SAME_AS` / `POSSIBLY_SAME_AS` / `DISTINCT_FROM`, `OBSERVED_RELATION` | `week6_er_*`, `week9_layer3_build.py`, `week9_layer3_load.py` |
| 4. Discovery and retrieval | Report correlation, Leiden communities, Cypher queries, vector / graph / hybrid retrieval | `week10_*`, `week11_qa_retrieval.py` |

Non-contamination rule (option A): no external alias list (MITRE ATT&CK, Malpedia) is ever an input of the system;
they are used only on the evaluation side.

## Repository layout

| Path | Content |
|---|---|
| `src/` | All scripts, named `week<N>_<step>.py` after the week of the work plan in which they were written; `test_*.py` are their tests |
| `configs/` | Frozen run configurations (YAML/JSON) |
| `corpus/` | Source collections and metadata: CyberMonitor (635 reports), APTnotes (258), a curated collection `panza` (95) — 988 reports |
| `outputs/` | Frozen intermediate and final artefacts, one folder per week (`outputs/week5/gold25-v2_1/` holds the Gold set and all extraction results) |
| `docs/` | Protocols, runbooks and one results file per experiment (see below) |
| `thesis/` | LaTeX sources of the thesis |

## Setup

1. Environment, Neo4j and prerequisites: see `docs/README_WEEK0_SETUP.md` (Windows PowerShell, Python venv, Docker).
2. Create `.env` from `.env.example` and fill in: `NEO4J_PASSWORD`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`,
   `AZURE_OPENAI_DEPLOYMENT` (gpt-4.1-mini, standard), `AZURE_OPENAI_BATCH_DEPLOYMENT` (Global Batch),
   embedding deployment variables (`text-embedding-3-large`), `OPEN_WEIGHT_DEPLOYMENT_NAME` (Llama-3.3-70B-Instruct).
   **Never commit `.env`.**
3. Two Neo4j instances are used: the v5.2 graph (`docker-compose.yml`, ports 7474/7687) and the v6.1 graph
   (`neo4j-v61`, ports 7475/7688, `NEO4J_URI_V61`); see `docs/WEEK9_V6_1_RUNBOOK.md`.
4. spaCy model for normalisation: `python -m spacy download en_core_web_sm`.

All model calls use temperature 0 and seed 42; every step that calls a model is resumable from a checkpoint.

## Evaluation protocol

`docs/eval_spec_v2_1.md` (Gold relation unit with A/B alternatives, Exact / Partial / Strict / Pair Detection),
`docs/WEEK6_ER_EVALUATION_SPEC.md` (entity resolution, DEV/TEST split by SHA-256 parity of the reference cluster id).
Each later experiment has an amendment committed **before** its results:

| § | Amendment | Results |
|---|---|---|
| 6 | A2 — predicate canonicalisation (C0 / C1 / C2) | `docs/WEEK11_A2_RESULTS.md` |
| 7 | A4 — open-weight model (Llama-3.3-70B) and GLiNER | `docs/WEEK11_A4_RESULTS.md` |
| 8 | J — different-family LLM judge | `docs/WEEK11_JUDGE_RESULTS.md` |
| 9 | A1 — closed STIX 2.1 schema vs open | `docs/WEEK11_A1_RESULTS.md` |
| 10 | T — emergent entity types, stability, STIX/ATT&CK alignment | `docs/WEEK11_TYPES_RESULTS.md` |
| 11 | Q — QA retrieval: vector vs graph vs hybrid | `docs/WEEK11_QA_RESULTS.md` |

## Reproducing the results of chapter 6

| Thesis result | Script(s) | Output | Notes |
|---|---|---|---|
| Gold set agreement (tab. IAA) | `week4_*` annotation tools | `outputs/week4/`, `outputs/week5/gold25-v2_1/inputs/` | κ before arbitration, per batch |
| RQ1 extraction, Gate 4 | `week5_schemafree_extraction_v6.py` + `week5_grounding_r2_occurrence_split.py` + `week5_grounding_r1_nulsafe.py` + `week5_export_pipeline_predictions_v2_1.py --dedup` + `week5_evaluation_harness_v2_1.py` | `outputs/week5/gold25-v2_1/results/<SYSTEM>__A_OR_B/metrics.json` | `docs/WEEK5_GATE4_RESULTS.md`; baseline: `docs/README_WEEK5_BASELINES_V2.md` |
| Full-corpus v6.1 (Batch API) | `week5_extraction_v6_batch.py` (prepare / submit / watch / collect) | `outputs/week5/extraction_v6/full/` | ~105M tokens, ≈ 31 USD |
| RQ2 predicates, A2 | `week4b_v2_step0_1.py` … `week4b_v2_step7_*`; `week11_ablation_a2.py` | `outputs/week4/week4b/`, `outputs/week11/a2/` | |
| RQ2 entity types | `week11_types_step01_2.py`, `_step3_define.py`, `_step4_canon.py`, `_bootstrap_prepare.py`, `_analysis.py`, `_align.py` | `outputs/week11/types/` | human sheets: `fusion_sample_annotated.csv`, `alignment_sheet_annotated.csv` |
| RQ3 entity resolution, A3, Gate 5 | `week6_er_build_mentions.py`, `_text_aliases.py`, `_candidates.py`, `_llm_adjudication.py`, `_decide.py`, `_score_split.py`, `_test_ioc_guard.py`, `_false_merge_split.py`, `_plot_curve.py`, `_baseline_graphrag_resolvers.py`, `_precision_sample.py` / `_finalize.py` | `outputs/week6/v6_1/` (main), `outputs/week6/v5_2/` | `docs/WEEK6_ER_RESULTS.md` |
| Layer 3 | `week9_layer3_build.py --policy conservative\|protocol`, `week9_layer3_load.py` | `outputs/week9/layer3_v6_1_*` | |
| RQ4 correlation, communities | `week10_report_correlation.py`, `week10_communities.py` | `outputs/week10/v6_1/` | `docs/WEEK10_REPORT_CORRELATION.md` |
| RQ4 Gate 6 (20 queries) | `week10_queries_gate6.py`, `week10_gate6_human_sheet.py`, `week10_gate6_score.py` | `outputs/week10/v6_1/queries/` | human grading: `human_full_gate6_annotated.csv` |
| LLM judges | `week10_gate6_judge.py`, `week11_judge_llama_validate.py` | `outputs/week11/judge/` | both fail validation |
| RQ4 QA retrieval | `week10_embed_chunks.py`, `week11_build_qa.py`, `week11_prepare_questions.py`, `week11_qa_retrieval.py` | `outputs/week11/qa/` | |
| A1 closed schema | `week11_a1_closed_schema.py` + the same downstream as RQ1 | `outputs/week11/a1/closed_r1/` | |
| A4 open-weight | `week11_a4_openweight_runner.py` + the same downstream as RQ1 | `outputs/week11/a4/llama33/` | |
| Paired bootstrap (A1, A4) | `week11_paired_bootstrap.py` | `outputs/week11/a1/`, `outputs/week11/a4/` | 2,000 draws, seed 42 |

Configurations for each run are in `configs/` (e.g. `week5_extraction_v6_gold25.yaml`, `week11_a4_llama33_gold25.yaml`,
`week11_a1_closed_gold25.yaml`).

## Large artefacts (thesis freeze)

Files that produce thesis numbers but are too large for Git (full-corpus extractions, chunks, entity-resolution data,
layer-3 CSVs, embeddings) are distributed as `.tar.gz` assets of the GitHub Release `thesis-freeze-2026-12-01`, built by
`src/week12_freeze.py`. `docs/FREEZE_MANIFEST.csv` lists the SHA-256 of every archived file and `docs/FREEZE_SUMMARY.json`
the SHA-256 of every archive. To restore: download the assets, check their hashes, extract them at the repository root.
Excluded on purpose (regenerable or duplicated): Batch request files (`week5_extraction_v6_batch.py prepare` rebuilds them)
and runner checkpoints (duplicates of `raw_chunk_extractions.jsonl`). Note: chunks and evidence columns contain text
of the source reports; check the reuse terms of each collection before making the repository or the Release public.

## Reading the results honestly

Gates 4, 5 and 6 of the work plan are **not passed**, and several components give negative results (semantic
canonicalisation of predicates and types, embedding-based merges, LLM judges). They are reported as such in the
`docs/*_RESULTS.md` files and in chapter 6 of the thesis.
