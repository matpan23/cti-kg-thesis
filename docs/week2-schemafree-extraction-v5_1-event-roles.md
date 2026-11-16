# Week 2 â€” V5.1 Event/Relation Separation

V5 challenge QA was human-confirmed and showed that the main remaining failure mode was
not provenance grounding. It was relation representation: an EventMention trigger such as
`drops`, `executes`, `registers`, or `downloads` was often used as if it were the semantic
agent/subject of another relation.

V5.1 fixes this structurally.

## Output shapes

### EntityRelation

Only:

`EntityMention -> free-form relation_label -> EntityMention`

Event mentions are not valid endpoints.

### EventArgument

Only:

`EventMention -> free-form role_label -> EntityMention`

The role vocabulary is still schema-free. The schema separates assertion SHAPES, not
ontology categories.

Examples such as `actor`, `object`, `target`, `destination`, or `instrument` are prompt
illustrations only, not a closed vocabulary.

## Grounding

The V5/R1 grounding rules are preserved:

- exact surface matching;
- deterministic recovery only inside model-cited evidence units;
- offsets derived from immutable chunk text;
- no fuzzy matching;
- no lexical/PDF repair.

Python additionally requires:

- both EntityRelation endpoints to lie inside the cited evidence span;
- EventArgument trigger and entity argument to lie inside the cited evidence span.

## Challenge

Reuse the exact same 30-chunk challenge:

`outputs/week2/v5_challenge/challenge_chunks.jsonl`

### Smoke 1

```powershell
python src/week2_schemafree_extraction_v5_1.py `
  --config configs/week2_extraction_v5_1_challenge.yaml `
  --max-chunks 1
```

### Smoke 10

Only after Smoke 1 is technically valid:

```powershell
python src/week2_schemafree_extraction_v5_1.py `
  --config configs/week2_extraction_v5_1_challenge.yaml `
  --max-chunks 10
```

### Full challenge 30

Only after the smoke:

```powershell
python src/week2_schemafree_extraction_v5_1.py `
  --config configs/week2_extraction_v5_1_challenge.yaml
```

Do NOT run the included 310-chunk Test20 config until V5.1 passes manual challenge QA.

## Outputs

`outputs/week2/extraction_v5_1_challenge/`

- `entity_mentions.csv`
- `event_mentions.csv`
- `entity_relations.csv`
- `event_arguments.csv`
- `item_rejections.csv`
- `raw_chunk_extractions.jsonl`
- `run_summary.json`
