# Week 2 â€” Schema-free extraction Test20 V3

## Why V3

V1 failed because the LLM was asked to calculate character offsets.

V2 removed model-generated offsets, but still required the model's `evidence_text`
to be byte-for-byte identical to the PDF-extracted chunk. The one-chunk smoke
showed that GPT-4.1-mini preserved the semantic wording while normalizing layout
whitespace such as line breaks.

V3 keeps deterministic provenance without fuzzy repair.

## Grounding policy

For every evidence span:

1. try unique exact substring matching;
2. if exact matching fails, collapse whitespace runs in both strings and try
   unique exact matching again;
3. map the matched normalized span back to the original chunk offsets.

Only whitespace is normalized.

V3 does NOT:

- fuzzy-match words;
- change punctuation;
- correct spelling;
- normalize aliases;
- use semantic similarity to invent a location;
- silently repair unsupported content.

If lexical content differs, the item is rejected.

## Per-item acceptance

A single rejected entity/event no longer invalidates all otherwise-grounded
information in the chunk.

Chunk statuses:

- `VALID`: every returned item grounded;
- `VALID_WITH_REJECTIONS`: at least one item grounded, some items rejected;
- `INVALID`: structured response parsed, but no returned item grounded;
- `FAILED`: API/parsing exception.

Relations are accepted only when both referenced local mentions were accepted.

All rejected items are stored in:

`item_rejections.csv`

## Mandatory run order

Prepare the same deterministic 20-report / 310-chunk sample:

```powershell
python src/week2_schemafree_extraction_test20_v3.py `
  --config configs/week2_extraction_test20_v3.yaml `
  --prepare-only
```

One-chunk smoke:

```powershell
python src/week2_schemafree_extraction_test20_v3.py `
  --config configs/week2_extraction_test20_v3.yaml `
  --run `
  --max-chunks 1
```

Do not start the full 310-chunk run until the smoke produces grounded mentions.

After the one-chunk smoke, a 10-chunk smoke is recommended:

```powershell
python src/week2_schemafree_extraction_test20_v3.py `
  --config configs/week2_extraction_test20_v3.yaml `
  --run `
  --max-chunks 10
```

Only then run the full test20.

## Outputs

`outputs/week2/extraction_test20_v3/`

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
