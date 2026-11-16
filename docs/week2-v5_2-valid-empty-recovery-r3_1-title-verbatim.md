# V5.2 VALID_EMPTY Recovery R3.1 â€” title verbatim grounding

Target: `AN:42917d2bb4535fc6369cdd68bf82b7e7d28ebadf::chunk-00001` only.

Observed R3 failure:
- semantic intent was found;
- model rewrote uppercase title evidence (`APT-TO-BE...`) into mixed/title case (`APT-to-be...`);
- strict exact/whitespace grounding correctly rejected both EntityMention and EventMention.

R3.1 changes only the prompt:
- `surface_form` and `trigger_surface` must be copied verbatim, including case and punctuation;
- interpretation belongs in semantic/event type fields;
- `ANALYSIS ON` is treated as document framing rather than the attack trigger;
- no grounding-policy relaxation.

Unchanged:
- V5.2 schema and localizer
- Grounding R1
- fuzzy matching = false
- spelling repair = false
- whole-chunk search = false
- ambiguous matches rejected
- no ontology / no entity resolution

Controlled execution:
1. `python src\week2_prepare_v5_2_valid_empty_recovery_r3_1_title_verbatim.py`
2. stop and verify selected_chunk_count = 1, azure_calls_made = 0
3. raw extraction only after approval
