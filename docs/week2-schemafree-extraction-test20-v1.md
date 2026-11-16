# Week 2 â€” Schema-free Structured Output extraction, Standard test20 V1

## Purpose

Validate the extraction prompt and Structured Output schema on 20 CTI reports
before any full-corpus extraction.

This implements the Week-2 requirement:

1. schema-free extraction format;
2. explicit evidence only;
3. Structured Output;
4. Standard deployment test on 20 documents;
5. no ontology or predefined entity/relation vocabulary.

## Important distinction

The Pydantic classes are a serialization contract, not an ontology.

The following values remain fully free-form:

- `semantic_type`
- `event_type`
- `relation_label`

No STIX, ATT&CK, malware taxonomy, actor taxonomy, or hand-written semantic
category list is supplied to the model.

## Evidence provenance

All model spans are relative to the chunk.

The runner validates them deterministically and converts valid spans to
absolute document offsets using the chunk's immutable absolute start offset.

A model output is accepted only if:

```python
chunk[start:end] == surface_form
```

for entity/event mentions and:

```python
chunk[evidence_start:evidence_end] == evidence_text
```

for relation evidence.

Invalid spans are never silently repaired.

## No inference

The system prompt requires:

- explicit text support only;
- no external knowledge;
- no alias normalization;
- no identity resolution;
- no merging;
- no plausible-but-unstated relations;
- omission when evidence is insufficient.

## Test20 selection

The 20-report set is an engineering validation sample, not the gold evaluation
set used later in the thesis.

It is deterministic with seed 42 and balanced across collections:

- 7 APTnotes
- 8 CyberMonitor
- 5 Panza

Reports with more than 40 chunks are excluded from this engineering test so
that the Standard-deployment validation remains bounded.

This selection rule must not be reused as the thesis evaluation sampling rule.

## Phase A â€” prepare only

```powershell
pip install -r requirements-week2-extraction-test20-v1.txt
pip freeze > requirements-lock.txt

python src/week2_schemafree_extraction_test20_v1.py `
  --config configs/week2_extraction_test20_v1.yaml `
  --prepare-only
```

Expected marker:

`WEEK2_EXTRACTION_TEST20_PREPARE_OK`

Outputs:

`outputs/week2/extraction_test20_v1/test20_reports.csv`

`outputs/week2/extraction_test20_v1/test20_chunks.jsonl`

Inspect `test20_reports.csv` before making API calls.

## Phase B â€” run on Standard deployment

The runner reuses the Azure variables already configured in `.env`:

- `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_DEPLOYMENT`

Run:

```powershell
python src/week2_schemafree_extraction_test20_v1.py `
  --config configs/week2_extraction_test20_v1.yaml `
  --run
```

Expected marker:

`WEEK2_EXTRACTION_TEST20_RUN_OK`

## Outputs

`outputs/week2/extraction_test20_v1/`

- `test20_reports.csv`
- `test20_chunks.jsonl`
- `raw_chunk_extractions.jsonl`
- `entity_mentions.csv`
- `event_mentions.csv`
- `relation_assertions.csv`
- `failures.csv`
- `prepare_summary.json`
- `run_summary.json`

## What to inspect before scaling

At minimum:

- valid chunk rate;
- span validation failures;
- relation-reference failures;
- hallucinated or unsupported mentions;
- over-specific semantic types;
- relation labels that introduce unstated interpretation;
- duplicated evidence caused by chunk overlap;
- prompt/completion token usage.

Do not start schema induction until extraction quality is acceptable.
