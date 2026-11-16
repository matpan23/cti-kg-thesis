# Week 2 â€” Schema-free Extraction Test20 V4

## Why V4

The V3 10-chunk audit showed that the remaining grounding failures were mostly
not semantic extraction errors.

Observed failure families:

1. repeated mention strings inside long model-copied evidence spans;
2. PDF page-break artifacts inserted inside a phrase;
3. table-layout compression by the model;
4. line-wrap / hyphenation normalization by the model;
5. relation failures cascading from rejected mentions.

V4 removes the fragile requirement that the LLM reproduce an evidence sentence.

## Evidence-unit grounding

Before each Azure call, Python losslessly splits the immutable chunk into
numbered newline-bounded evidence units:

```text
U001: "..."
U002: "..."
U003: "..."
```

Python already knows the exact original start/end offset for every unit.

The LLM returns only:

- the semantic extraction;
- an exact `surface_form` or `trigger_surface` from one unit;
- `mention_unit_id`;
- one or more contiguous `evidence_unit_ids`.

The LLM never computes offsets and never reproduces `evidence_text`.

Python reconstructs the original evidence span directly from the immutable chunk
and calculates both chunk-relative and absolute document offsets.

## Conservative rules

V4 does not use:

- fuzzy matching;
- semantic text repair;
- PDF cleanup;
- alias normalization;
- inferred entity resolution;
- guessed offsets.

For entity/event mentions, the surface must occur exactly once in the declared
`mention_unit_id`.

If a PDF artifact splits a name across units, the model is explicitly instructed
not to reconstruct it across the artifact. It should use another exact occurrence
or omit the mention.

Relations are accepted only when both endpoints were accepted.

## Prepare

```powershell
pip install -r requirements-week2-extraction-test20-v4.txt
pip freeze > requirements-lock.txt

python src\week2_schemafree_extraction_test20_v4.py `
  --config configs\week2_extraction_test20_v4.yaml `
  --prepare-only
```

Expected selection: 20 reports / 310 chunks.

## Smoke 1

```powershell
python src\week2_schemafree_extraction_test20_v4.py `
  --config configs\week2_extraction_test20_v4.yaml `
  --run `
  --max-chunks 1
```

## Smoke 10

Only after Smoke 1 produces grounded output:

```powershell
python src\week2_schemafree_extraction_test20_v4.py `
  --config configs\week2_extraction_test20_v4.yaml `
  --run `
  --max-chunks 10
```

Audit `item_rejections.csv` before the 310-chunk run.

## Outputs

`outputs/week2/extraction_test20_v4/`

- `test20_reports.csv`
- `test20_chunks.jsonl`
- `raw_chunk_extractions.jsonl`
- `entity_mentions.csv`
- `event_mentions.csv`
- `relation_assertions.csv`
- `item_rejections.csv`
- `failures.csv`
- `prepare_summary.json`
- `run_summary.json`

## Methodological interpretation

Evidence-unit IDs are provenance pointers, not ontology labels.

The structured output remains schema-free: `semantic_type`, `event_type`, and
`relation_label` remain free-form and are induced from the corpus.

The immutable original chunk remains the source of truth for every accepted
span and offset.
