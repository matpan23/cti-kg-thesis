# v6.1 full corpus — from Batch output to layers 1 and 3 (runbook)

All commands from the repo root, `.venv` active. [W] = Windows (network/spaCy/Neo4j), [C] = can also run in the Claude VM.

## A. Extraction output
1. [W] `python src/week5_extraction_v6_batch.py collect --config configs/week5_extraction_v6_full.yaml`
2. [W] `python src/week5_schemafree_extraction_v6.py --config configs/week5_extraction_v6_full.yaml`
   (resumes from the checkpoint; calls the standard deployment only for chunks missing from the Batch output)
3. [W] `python src/week5_grounding_r2_occurrence_split.py --raw outputs/week5/extraction_v6/full/raw/raw_chunk_extractions.jsonl --chunks outputs/week2/chunking_v1/chunks.jsonl --out outputs/week5/extraction_v6/full/r2/raw_chunk_extractions_r2.jsonl`
4. [W] `python src/week5_grounding_r1_nulsafe.py --config configs/week5_extraction_v6_full_grounding_r2.yaml`
5. [W] `python src/week9_freeze_v6_1_full.py` → manifest + freeze receipt + `configs/week3_evidence_graph_v6_1.yaml`

## B. Second Neo4j instance (v6.1), same image as v5.2
6. [W] `docker run -d --name neo4j-v61 -p 7475:7474 -p 7688:7687 -e NEO4J_AUTH=neo4j/<same password> -v neo4j_v61_data:/data neo4j:2026.07.1`
7. [W] add to `.env`: `NEO4J_URI_V61=bolt://localhost:7688`
8. [W] `python src/week9_evidence_graph_loader_nulsafe.py --config configs/week3_evidence_graph_v6_1.yaml` (frozen loader; maps U+2400 back to NUL written by the Python 3.10 grounding wrapper)

## C. Entity resolution v6.1 (same DEV/TEST split: it depends only on the reference cluster id)
9.  [C] `python src/week6_er_build_mentions.py --source outputs/week5/extraction_v6/full/grounding_r2 --tag v6_1`
10. [C] `python src/week6_er_baseline_exact.py --tag v6_1`
11. [W] `python src/week6_er_candidates.py --tag v6_1 --relations outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv`
12. [C] `python src/week6_er_text_aliases.py --tag v6_1 --relations outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv`
13. [C] `python src/week6_er_decide.py --tag v6_1 --configs STRING,ALIAS_TEXT,EMB,EMB_GRAPH,EMB_GRAPH_T`
14. [W] `python src/week6_er_llm_adjudication.py --tag v6_1`
15. [C] `python src/week6_er_decide.py --tag v6_1` (all configs incl. FULL_LLM)
16. [W] `python src/week6_er_baseline_graphrag_resolvers.py --tag v6_1` ; [C] `python src/week6_er_score_split.py --tag v6_1 --systems GRAPHRAG_EXACT,GRAPHRAG_FUZZY,GRAPHRAG_SPACY`
17. [C] `python src/week6_er_test_ioc_guard.py --tag v6_1`

## D. Layer 3 v6.1
18. [W] `python src/week9_extend_predicate_map_full.py --relations outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv --tag v6_1`
19. [C] `python src/week9_layer3_build.py --tag v6_1 --policy conservative --relations outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv --predicate-map outputs/week9/predicate_map/raw_to_canonical_v6_1_full.csv` (same for `--policy protocol`)
20. [W] `python src/week9_layer3_load.py --dir outputs/week9/layer3_v6_1_conservative --uri-env NEO4J_URI_V61`

## E. RQ4 on v6.1
21. [C] `python src/week10_report_correlation.py --tag v6_1`
22. [W] `python src/week10_communities.py --tag v6_1 --policy protocol`
