# Week 2 â€” V4 grounding revalidation R1

This is an OFFLINE revalidation of the already-completed V4 Standard Test20 run.

It makes **zero Azure/OpenAI calls** and does not change the LLM output.

## Why this exists

The full V4 run showed:

- 310/310 API calls completed;
- 307/310 chunks usable under the strict validator;
- 1,724 rejected items;
- 872 rejected entity/event mentions;
- 852 rejected relations.

The rejection audit showed that all 872 mention/event rejections were grounding-contract
failures, dominated by:

- surface not exact in the *declared* mention unit;
- non-contiguous evidence unit lists;
- repeated surface within one unit.

Many relation rejections were downstream cascades from rejected endpoints.

R1 asks whether a less brittle but still deterministic validator can recover items without
fuzzy matching or semantic repair.

## R1 rules

1. Preserve the V4 raw LLM response unchanged.
2. Character offsets are never supplied by the model.
3. Evidence unit IDs are treated as citations. Their list order is canonicalized to original
   document order; duplicate IDs are removed.
4. Non-contiguous cited units are represented by the **bounding span in the immutable
   original chunk**. The number of skipped units is logged as `evidence_gap_count`.
5. A surface/trigger is first checked in `mention_unit_id`.
6. If that pointer is wrong, R1 may recover the mention only when the exact surface occurs
   **exactly once inside the evidence units already cited by the model**.
7. R1 never searches the whole chunk to rescue a mention.
8. No fuzzy matching, Unicode/lexical correction, hyphen repair, alias normalization, or
   semantic similarity is used.
9. All corrections are explicit in output columns such as `mention_resolution_mode` and
   `evidence_resolution_mode`.

This is validation/canonicalization of provenance pointers, not a new extraction run.

## Run

```powershell
python src/week2_revalidate_v4_grounding_r1.py `
  --config configs/week2_v4_grounding_r1.yaml
```

Expected marker:

`WEEK2_V4_GROUNDING_R1_OK`

## Outputs

`outputs/week2/extraction_test20_v4_grounding_r1/`

- `entity_mentions.csv`
- `event_mentions.csv`
- `relation_assertions.csv`
- `item_rejections.csv`
- `chunk_validation.csv`
- `summary.json`

Inspect the summary before deciding whether V4+R1 becomes the frozen Week-2 extraction
pipeline.
