# V5.2 VALID_EMPTY Recovery R2 â€” occurrence-local mentions

R2 changes only the recovery prompt/runner. The V5.2 schema, raw localizer and Grounding R1 remain unchanged.

The change is motivated by the TRISIS strong smoke:
- `TRISIS` appeared four times in U005-U010;
- the recovery model emitted one EntityMention with mention_unit_ids U005-U010;
- strict grounding correctly rejected it as `ambiguous exact match: 4 occurrences`;
- the model also emitted the malformed self-relation `E1 --is a--> E1`.

R2 therefore makes the mention semantics explicit:
- EntityMention = one textual occurrence, not a canonical entity;
- use the minimal contiguous mention window identifying exactly one occurrence;
- if the same surface participates in different local assertions at different positions, create separate mentions;
- event arguments must use the local occurrence in the same event evidence;
- no self-relations;
- type statements such as `TRISIS is a Stage 2 ICS Attack capability` belong in `semantic_type` unless a distinct object entity is explicitly present.

No fuzzy matching, spelling repair, whole-chunk grounding search, ontology, or entity resolution is added.

## Strong smoke

```powershell
python src\week2_schemafree_extraction_v5_2_valid_empty_recovery_r2.py `
  --config configs\week2_v5_2_valid_empty_recovery_r2_smoke_strong.yaml
```

Then, if raw extraction is non-empty, apply the unchanged Grounding R1:

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py `
  --config configs\week2_v5_2_valid_empty_recovery_r2_smoke_strong_grounding_r1.yaml
```

Do not run the 29-target config until this strong smoke is accepted.
