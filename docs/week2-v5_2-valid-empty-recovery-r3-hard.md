# V5.2 VALID_EMPTY Recovery R3 â€” hard residual smoke

This package targets ONLY three human-confirmed hard residual VALID_EMPTY chunks that remained empty after R2 + Grounding R1:

1. APT-related attack title targeting China's Government Agency.
2. Weaponization/malware development sentence containing dropper, industrial payloads, backdoor, wiper, C&C server.
3. Attack Scenario #2: Unsafe Physical State against SIS equipment.

R3 changes ONLY the recovery prompt.

Unchanged:
- V5.2 structured schema
- V5.2 raw localizer
- occurrence-local mention rule from R2
- Grounding R1
- no fuzzy matching
- no spelling repair
- no token insertion/deletion
- no whole-chunk grounding rescue
- no ontology
- no entity resolution

R3 adds explicit handling for:
- title/front-matter facts;
- concrete technical referents that are common nouns rather than proper names;
- explicitly named attack scenarios in prose.

It also adds an anti-overextraction guard so generic cybersecurity advice and concepts are not promoted to observed CTI facts.

## Controlled execution

### Step 1 â€” prepare the 3-chunk smoke, zero Azure

```powershell
python src\week2_prepare_v5_2_valid_empty_recovery_r3_hard.py
```

Expected:
- WEEK2_V5_2_VALID_EMPTY_RECOVERY_R3_HARD_PREPARE_OK
- selected_chunk_count = 3
- azure_calls_made = 0

STOP and verify before extraction.

### Step 2 â€” raw R3 smoke, 3 Azure calls

```powershell
python src\week2_schemafree_extraction_v5_2_valid_empty_recovery_r3_hard.py `
  --config configs\week2_v5_2_valid_empty_recovery_r3_hard_smoke.yaml
```

### Step 3 â€” unchanged Grounding R1, zero Azure

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py `
  --config configs\week2_v5_2_valid_empty_recovery_r3_hard_smoke_grounding_r1.yaml
```

Do NOT merge R3 into the authoritative Test20 results before manual semantic QA.
