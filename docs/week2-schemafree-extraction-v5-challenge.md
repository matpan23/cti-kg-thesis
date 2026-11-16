# Week 2 â€” Schema-free Extraction V5 Semantic Challenge

V5 changes only the semantic extraction contract. The existing chunking and immutable
evidence-unit design remain unchanged.

## Why V5

Human-confirmed Week-2 engineering QA showed that the main remaining problem was semantic
faithfulness, especially relation assertions and unsupported narrative descriptions.

V5 therefore:

1. removes `description` from entity/event output;
2. keeps entity/event types free-form but explicitly discourages overspecific typing;
3. discourages bare predicates/grammatical fragments as entity endpoints;
4. requires relations to be explicitly supported rather than inferred from co-occurrence;
5. requires both accepted relation endpoints to fall inside the relation evidence span;
6. retains conservative R1-style exact grounding within model-cited evidence only;
7. performs no fuzzy matching, lexical repair, alias resolution, or chunk-wide rescue.

## Challenge set

The challenge set is deterministic (seed 42) and contains exactly 30 unique chunks:

- all unique chunks containing human-confirmed `NO` or `UNCERTAIN` QA items;
- all 3 chunks that remained INVALID under V4+R1;
- 5 human-confirmed positive-control chunks sampled with seed 42.

This is an engineering challenge set, not a representative benchmark and not the Week-4 gold set.

## Step 1 â€” prepare the challenge

The confirmed QA files must exist at:

```text
outputs/week2/manual_semantic_qa_r1/manual_semantic_qa_60_human_confirmed.csv
outputs/week2/manual_semantic_qa_r1/manual_invalid_chunks_3_human_confirmed.csv
```

Run:

```powershell
python src/week2_prepare_v5_challenge.py `
  --config configs/week2_v5_challenge_prepare.yaml
```

Expected:

```text
WEEK2_V5_CHALLENGE_PREPARE_OK
challenge_chunks = 30
```

## Step 2 â€” one-chunk smoke

```powershell
python src/week2_schemafree_extraction_v5.py `
  --config configs/week2_extraction_v5_challenge.yaml `
  --max-chunks 1
```

Inspect the JSON before continuing.

## Step 3 â€” 10-chunk smoke

Only after the one-chunk smoke is technically valid:

```powershell
python src/week2_schemafree_extraction_v5.py `
  --config configs/week2_extraction_v5_challenge.yaml `
  --max-chunks 10
```

## Step 4 â€” full 30-chunk challenge

Only after smoke inspection:

```powershell
python src/week2_schemafree_extraction_v5.py `
  --config configs/week2_extraction_v5_challenge.yaml
```

Do NOT run the 310-chunk V5 config until the 30-chunk challenge has been manually assessed.

## Later: full Test20 config

A ready config is included:

```text
configs/week2_extraction_test20_v5.yaml
```

It must not be used until V5 passes the challenge-set review.

## Outputs

Challenge preparation:

```text
outputs/week2/v5_challenge/
```

V5 challenge extraction:

```text
outputs/week2/extraction_v5_challenge/
```

Full Test20, later:

```text
outputs/week2/extraction_test20_v5/
```
