# Week 2 â€” V5.2 Grounding R1

Offline revalidation of the already-produced V5.2 raw outputs.

**Zero Azure/OpenAI calls.**

## Why

The 10-chunk V5.2 diagnostic showed three different classes of primary mention failure:

1. the model cited a mention window one line too narrow, e.g. `BRONZE UNION` but only cited the
   line containing `UNION`;
2. PDF presentation ligatures such as `ï¬` and `ï¬€` caused otherwise identical strings such as
   `kldconfig.exe`, `XML file`, and SHA1 hashes to fail literal comparison;
3. genuinely ambiguous or lexically incorrect surfaces also occurred and should remain rejected.

This R1 is intentionally narrow.

## Allowed deterministic recovery

Mention resolution tries, in order:

1. exact match;
2. whitespace-run normalization;
3. explicit PDF presentation-ligature normalization (`ï¬€`, `ï¬`, `ï¬‚`, `ï¬ƒ`, `ï¬„`, `ï¬…`, `ï¬†`)
   plus whitespace-run normalization.

If the model-provided mention window fails, the validator may inspect **at most one adjacent
evidence unit** around that window.

The match must be unique.

No whole-chunk search is performed.

## Not allowed

- fuzzy matching;
- edit distance;
- semantic similarity;
- spelling repair;
- token insertion/deletion;
- alias normalization;
- accepting ambiguous repeated surfaces;
- repairing non-contiguous model mention windows.

For example:

`kldconï¬g.exe` -> `kldconfig.exe`

is an allowed PDF-ligature normalization.

But:

`klgconï¬g.plug` -> `kldconfig.plug`

is **not** allowed because it changes lexical content.

## Assertion evidence closure

For an EntityRelation or EventArgument, the model-cited evidence can be enlarged only to the
minimal contiguous original-text span that includes the already-grounded endpoints.

At most **two additional evidence units** may be introduced.

This means a row-local assertion can recover a missing adjacent line, while a relation pointing
to a distant repeated occurrence remains rejected.

Every such change is recorded as `LOCAL_ENDPOINT_CLOSURE`.

## VALID_EMPTY

This validator cannot repair a semantic omission where the model proposed no items at all.
`VALID_EMPTY` chunks remain visible for separate prompt-level inspection.

## Run

```powershell
python src/week2_revalidate_v5_2_grounding_r1.py `
  --config configs/week2_v5_2_grounding_r1.yaml
```

Expected:

`WEEK2_V5_2_GROUNDING_R1_OK`

Do not run the 30-chunk V5.2 challenge again before inspecting this offline result.
