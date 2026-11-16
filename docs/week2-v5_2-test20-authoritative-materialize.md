# Week2 V5.2 â€” materialize authoritative combined Test20

OFFLINE only. Zero Azure calls.

This step materializes the frozen 310-chunk Test20:

- 281 chunks stay exactly on the baseline `V5.2 + Grounding R1`;
- exactly 29 HUMAN_CONFIRMED first-pass semantic-omission `VALID_EMPTY` chunks are
  replaced with the frozen recovery candidate:
  - default `R2 + Grounding R1`;
  - weaponization + SIS unsafe-state overrides `R3 hard + Grounding R1`;
  - title/front-matter override `R3.1 + Grounding R1`;
  - R3.2 is never used.

Safety gate:
all 29 baseline chunks being replaced must still be `VALID_EMPTY` with `accepted_items=0`.

Expected combined output:
- 310 chunks;
- status:
  - VALID = 46
  - VALID_WITH_REJECTIONS = 243
  - VALID_EMPTY = 12
  - INVALID = 9
- accepted:
  - entities = 2977
  - events = 1128
  - entity_relations = 394
  - event_arguments = 953
  - total = 5452
- item rejections = 1892
- zero Azure calls.

The HUMAN_CONFIRMED QA remains a non-mutating overlay. NO/UNCERTAIN sampled
items are not selectively deleted or rewritten.

The 9 baseline INVALID chunks remain unchanged; this step does not repair the two
previously identified semantic INVALID Test20 cases.

## Controlled run

```powershell
python src\week2_materialize_v5_2_test20_authoritative_combined.py `
  --config configs\week2_v5_2_test20_authoritative_materialize.yaml
```

Expected marker:

`WEEK2_V5_2_TEST20_AUTHORITATIVE_MATERIALIZE_OK`

Stop after the JSON summary. Do not start full-corpus extraction yet.
