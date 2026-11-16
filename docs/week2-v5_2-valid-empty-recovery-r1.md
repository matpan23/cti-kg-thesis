# Week 2 â€” V5.2 VALID_EMPTY Recovery R1

Targeted second-pass experiment for the human-confirmed Test20 semantic omissions.

## Frozen audit

The Test20 V5.2+Grounding-R1 problem audit contains 47 problematic chunks:

- 9 INVALID:
  - 7 dense Panza defanged-URL/IOC lists: conservative LLM-layer rejection accepted;
  - 2 APTnotes semantic failures: kept as a separate known issue.
- 38 VALID_EMPTY:
  - 9 human-confirmed as reasonable empty results;
  - 29 human-confirmed as semantic omissions.

This recovery experiment targets **only those 29 VALID_EMPTY semantic omissions**.

## What changes

Only the extraction prompt changes.

The recovery prompt explicitly requires a full evidence-unit scan before an empty response and calls attention
to concrete CTI entities/actions that were often omitted in the first pass.

## What does NOT change

- same V5.2 Pydantic output schema;
- same EntityMention / EventMention / EntityRelation / EventArgument shapes;
- same raw deterministic localizer;
- same immutable evidence units and offsets;
- same Grounding R1 algorithm;
- no fuzzy matching;
- no spelling repair;
- no token insertion/deletion;
- no whole-chunk grounding rescue;
- no ontology;
- no entity resolution;
- dense IOC-only lists are excluded from this recovery experiment.

## Controlled execution

### Step 1 â€” Prepare the 29 targets (zero Azure calls)

```powershell
python src\week2_prepare_v5_2_valid_empty_recovery.py `
  --config configs\week2_v5_2_valid_empty_recovery_prepare.yaml
```

Expected:

`WEEK2_V5_2_VALID_EMPTY_RECOVERY_PREPARE_OK`

and:

`recovery_target_count = 29`

Stop here and inspect the summary before making Azure calls.

### Step 2 â€” Recovery extraction

Only after Step 1 is accepted:

```powershell
python src\week2_schemafree_extraction_v5_2_valid_empty_recovery.py `
  --config configs\week2_v5_2_valid_empty_recovery.yaml
```

Expected:

`WEEK2_V5_2_VALID_EMPTY_RECOVERY_RUN_OK`

This makes 29 Azure calls if all complete successfully.

### Step 3 â€” Grounding R1 offline

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py `
  --config configs\week2_v5_2_valid_empty_recovery_grounding_r1.yaml
```

Expected:

`WEEK2_V5_2_GROUNDING_R1_OK`

## Gate

Do NOT merge the recovery output into the authoritative Test20 evidence layer yet.

First compare:

- how many of 29 remain VALID_EMPTY;
- how many become INVALID;
- accepted Entity/Event/EntityRelation/EventArgument counts;
- Grounding R1 recovery;
- manual QA of recovered items.

The 2 human-confirmed semantic INVALID chunks remain a separate known issue and are not silently mixed into
this VALID_EMPTY experiment.
