# V5.2 VALID_EMPTY Recovery R3.2 â€” entity verbatim

Single target:
`AN:42917d2bb4535fc6369cdd68bf82b7e7d28ebadf::chunk-00001`

Observed R3.1 state:
- Event `FOCUSING ON` grounded correctly.
- Entity semantics were correct, but the model case-normalized evidence strings:
  - `APT-to-be Attack` instead of `APT-TO-BE ATTACK`
  - `China's Government Agency` instead of `CHINA'S GOVERNMENT AGENCY`
- strict grounding correctly rejected both entities and the dependent EventArgument.

R3.2 changes ONLY the recovery prompt:
- every EntityMention surface must preserve exact source case, punctuation and hyphenation;
- interpretation remains in semantic_type;
- if an entity cannot be copied verbatim, omit it rather than approximate it.

Unchanged:
- V5.2 schema
- V5.2 raw localizer
- Grounding R1
- fuzzy matching = false
- spelling repair = false
- token insertion/deletion = false
- whole-chunk search = false
- ambiguous matches rejected = true
- no ontology
- no entity resolution

## Controlled execution

Step 1, zero Azure:
```powershell
python src\week2_prepare_v5_2_valid_empty_recovery_r3_2_entity_verbatim.py
```

Expected:
- `WEEK2_V5_2_VALID_EMPTY_RECOVERY_R3_2_ENTITY_PREPARE_OK`
- `selected_chunk_count = 1`
- `azure_calls_made = 0`

Stop after preparation and verify before the single Azure extraction call.
