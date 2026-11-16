# Week 2 â€” V5.2 Multiline Mention Grounding

V5.1 correctly separated:

- Entity -> Entity relations
- Event -> Entity arguments

but its one-chunk smoke exposed a different structural problem: PDF line wrapping could split a
single entity across multiple evidence units. Because V5.1 required one-unit mentions, the model
sometimes emitted line fragments such as:

- `SysUpdate installer (self-extracting`
- `RAR file) associated with BRONZE`
- `UNION`

instead of complete mentions such as:

- `SysUpdate installer (self-extracting RAR file)`
- `BRONZE UNION`

V5.2 preserves the V5.1 assertion model and fixes only mention grounding.

## V5.2 rules

A mention now has `mention_unit_ids`, a list of one or more adjacent evidence units.

Python:

1. validates that the mention units are adjacent and in document order;
2. first tries an exact surface match inside that bounded mention window;
3. if exact fails, permits **whitespace-run normalization only** inside that same window;
4. maps the normalized match back to immutable original character offsets;
5. records both the readable `surface_form` and original `surface_text_original`.

No fuzzy matching, spelling repair, punctuation repair, token deletion, alias matching, or
whole-chunk rescue is allowed.

The model is explicitly instructed not to create line-fragment entities and not to create
long-distance relations between repeated table values.

## One-chunk smoke

Reuse the exact same 30-chunk challenge:

```powershell
python src/week2_schemafree_extraction_v5_2.py `
  --config configs/week2_extraction_v5_2_challenge.yaml `
  --max-chunks 1
```

Expected marker:

`WEEK2_EXTRACTION_V5_2_RUN_OK`

Before moving to 10 chunks, inspect:

- accepted entities;
- mention match modes;
- accepted entity relations;
- item rejection reasons.

For the known first challenge chunk, specifically verify whether complete mentions such as
`SysUpdate installer (self-extracting RAR file)` and `BRONZE UNION` are now produced, instead
of line fragments.

Do not run the included 310-chunk config until the 30-chunk V5.2 challenge and manual QA pass.
