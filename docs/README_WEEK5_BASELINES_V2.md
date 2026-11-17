# Week 5 v2 — extraction baselines

This package prepares the two frozen Week 5 extraction baselines:

1. **Neo4j GraphRAG** `SimpleKGPipeline(schema="FREE")`
2. **LlamaIndex** `DynamicLLMPathExtractor` with no allowed entity/relation lists

Both exporters produce the neutral CSV schema already accepted by
`src/week5_evaluation_harness_v2.py`.

## Methodological freeze

The comparison uses:

- the **same report manifest**;
- the **same deterministic chunking** for both baselines:
  - 4000 characters
  - 200 character overlap
  - approximate word-boundary adjustment;
- the same Azure chat deployment where possible;
- no Gold labels or Gold matches during conversion;
- the same Week 4b v2 predicate map and the same Week 5 v2 scorer.

Neo4j entity resolution is disabled for this Week 5 extraction baseline.
Entity-resolution baselines belong to Weeks 6–8, not to the extraction gate.

LlamaIndex uses `embed_kg_nodes=False`: embeddings are irrelevant to triplet
extraction and are not used to improve the baseline.

## Verified package/API versions (17 Nov 2026)

```text
neo4j-graphrag[openai] == 1.24.0
llama-index-core == 0.14.25
llama-index-llms-azure-openai == 0.6.0
```

Install:

```powershell
pip install -r requirements-week5-baselines-v2.txt
```

## Environment

Reuse the Azure resource already used by the thesis:

```powershell
$env:AZURE_OPENAI_ENDPOINT="<your endpoint>"
$env:AZURE_OPENAI_API_KEY="<your key>"
$env:AZURE_OPENAI_API_VERSION="<the API version already used by the thesis>"
$env:AZURE_OPENAI_CHAT_DEPLOYMENT="cti-gpt41mini-standard"
$env:AZURE_OPENAI_CHAT_MODEL="gpt-4.1-mini"
$env:AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-3-large"
```

Neo4j GraphRAG additionally needs:

```powershell
$env:NEO4J_URI="bolt://localhost:7687"
$env:NEO4J_USERNAME="neo4j"
$env:NEO4J_PASSWORD="<password>"
$env:NEO4J_BASELINE_DATABASE="neo4j"
```

**Important:** run the Neo4j baseline on a scratch/dedicated Neo4j database or
instance. The KG Builder writes Document, Chunk and Entity nodes. Do not run it
against the thesis production graph.

## Report manifest

Create:

```text
outputs/week5/baseline_inputs/full_gold_reports.csv
```

with:

```csv
report_id,path
G01,D:\...\report.txt
G02,D:\...\report.txt
...
```

A template is included in `templates/week5_baseline_reports_TEMPLATE.csv`.

The manifest is the only list of report texts used by both baselines.

## Preflight

```powershell
python src/week5_baseline_neo4j_graphrag_v2.py `
  --manifest outputs/week5/baseline_inputs/full_gold_reports.csv `
  --check-only

python src/week5_baseline_llamaindex_v2.py `
  --manifest outputs/week5/baseline_inputs/full_gold_reports.csv `
  --check-only
```

No API call is made in `--check-only`.

## Neo4j GraphRAG baseline

```powershell
python src/week5_baseline_neo4j_graphrag_v2.py `
  --manifest outputs/week5/baseline_inputs/full_gold_reports.csv
```

Frozen settings:

```text
SimpleKGPipeline
schema = "FREE"
perform_entity_resolution = False
FixedSizeSplitter(4000 chars, overlap 200, approximate=True)
```

Outputs:

```text
outputs/week5/baseline-neo4j-graphrag-free-v2/
├── pred_relations.csv
├── pred_entities.csv
├── localization_failures.csv
├── per_report_counts.csv
└── run_config.json
```

## LlamaIndex baseline

```powershell
python src/week5_baseline_llamaindex_v2.py `
  --manifest outputs/week5/baseline_inputs/full_gold_reports.csv
```

Frozen settings:

```text
DynamicLLMPathExtractor
allowed_entity_types = None
allowed_relation_types = None
max_triplets_per_chunk = 20
embed_kg_nodes = False
```

Outputs:

```text
outputs/week5/baseline-llamaindex-dynamic-v2/
├── pred_relations.csv
├── pred_entities.csv
├── localization_failures.csv
├── per_report_counts.csv
└── run_config.json
```

## Score with the frozen Week 5 v2 harness

Use exactly the same Gold, reports, predicate map and scorer for both systems.

Neo4j:

```powershell
python src/week5_evaluation_harness_v2.py `
  --scope FULL_GOLD `
  --system-name NEO4J_GRAPHRAG_FREE `
  --gold-entities <FULL_GOLD_ENTITY_INVENTORY.csv> `
  --gold-relations <FULL_GOLD_RELATION_ASSERTIONS.csv> `
  --pred-relations outputs/week5/baseline-neo4j-graphrag-free-v2/pred_relations.csv `
  --pred-entities outputs/week5/baseline-neo4j-graphrag-free-v2/pred_entities.csv `
  --reports-dir <FULL_GOLD_REPORT_TEXT_DIR> `
  --predicate-map outputs/week4/week4b/week4b-v2-step4-qa/raw_to_canonical_v2_validated.csv `
  --output-dir outputs/week5/baseline-neo4j-graphrag-free-v2/evaluation
```

LlamaIndex:

```powershell
python src/week5_evaluation_harness_v2.py `
  --scope FULL_GOLD `
  --system-name LLAMAINDEX_DYNAMIC_LLM_PATH `
  --gold-entities <FULL_GOLD_ENTITY_INVENTORY.csv> `
  --gold-relations <FULL_GOLD_RELATION_ASSERTIONS.csv> `
  --pred-relations outputs/week5/baseline-llamaindex-dynamic-v2/pred_relations.csv `
  --pred-entities outputs/week5/baseline-llamaindex-dynamic-v2/pred_entities.csv `
  --reports-dir <FULL_GOLD_REPORT_TEXT_DIR> `
  --predicate-map outputs/week4/week4b/week4b-v2-step4-qa/raw_to_canonical_v2_validated.csv `
  --output-dir outputs/week5/baseline-llamaindex-dynamic-v2/evaluation
```

## Important predicate-map point

The frozen Week 5 contract requires the predicate map to cover the complete
evaluated predicate universe on both Gold and prediction sides. Baselines can
emit new predicates not present in the thesis pipeline.

Therefore, **before official scoring**, audit map coverage for both baseline
`pred_relations.csv` files. Missing baseline predicates must be passed through
the same frozen Week 4b v2 normalization/canonicalization procedure; do not map
them by looking at Gold matches.

If coverage is incomplete, the scorer must leave relation metrics
`NOT_ASSESSED`; do not bypass this guard.

## Tests

```powershell
python src/test_week5_baselines_v2.py
```

These tests validate deterministic chunking and neutral-schema conversion.
They do not call Azure, Neo4j or LlamaIndex.

## Git

```powershell
git add src/week5_baseline_common_v2.py
git add src/week5_baseline_neo4j_graphrag_v2.py
git add src/week5_baseline_llamaindex_v2.py
git add src/test_week5_baselines_v2.py
git add configs/week5_baselines_v2.json
git add docs/README_WEEK5_BASELINES_V2.md
git add templates/week5_baseline_reports_TEMPLATE.csv
git add requirements-week5-baselines-v2.txt

git commit -m "week5: add reproducible schema-free extraction baselines"
```
