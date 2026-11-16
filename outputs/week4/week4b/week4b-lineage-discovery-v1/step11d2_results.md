# Week 4b â€” STEP 11D.2: lineage discovery

**Stato:** discovery deterministica. Nessuna provenance certificata e nessun merge.

## Input embedding

- `entity_relations`: **12690** righe, SHA256 `495387e26fefd5c0...`
- `event_arguments`: **20356** righe, SHA256 `87fddb5c571357a0...`

## Codice che cita i campi/file della Week 4b

- Riferimenti trovati in `src/`: **62**.

## CSV con predicati/evidenze

- Schemi candidati trovati: **170**.

## Ponti testuali esatti (solo candidati)

| Scope | File | Colonna | Exact predicate IDs | Casefold IDs |
|---|---|---|---:|---:|
| event_arguments | `outputs\week2\extraction_test20_v5_2_authoritative_combined\event_arguments.csv` | `role_label` | 364 | 373 |
| event_arguments | `outputs\week2\extraction_test20_v5_2_grounding_r1\event_arguments.csv` | `role_label` | 348 | 357 |
| event_arguments | `outputs\week2\extraction_test20_v5_2\event_arguments.csv` | `role_label` | 272 | 280 |
| entity_relations | `outputs\week2\extraction_test20_v4_grounding_r1\relation_assertions.csv` | `relation_label` | 257 | 271 |
| entity_relations | `outputs\week2\extraction_test20_v4\relation_assertions.csv` | `relation_label` | 204 | 216 |
| entity_relations | `outputs\week2\extraction_test20_v5_2_authoritative_combined\entity_relations.csv` | `relation_label` | 174 | 185 |
| entity_relations | `outputs\week2\extraction_test20_v5_2_grounding_r1\entity_relations.csv` | `relation_label` | 169 | 180 |
| entity_relations | `outputs\week2\extraction_test20_v5_2\entity_relations.csv` | `relation_label` | 105 | 113 |
| event_arguments | `outputs\week2\extraction_test20_v4_grounding_r1\relation_assertions.csv` | `relation_label` | 65 | 65 |
| entity_relations | `outputs\week4\week4a\annotations\week4-pilot3-comparative-audit-v1\relation_disagreements.csv` | `predicate` | 60 | 64 |
| event_arguments | `outputs\week2\extraction_v5_2_grounding_r1\event_arguments.csv` | `role_label` | 56 | 59 |
| event_arguments | `outputs\week2\extraction_test20_v4\relation_assertions.csv` | `relation_label` | 56 | 56 |
| entity_relations | `outputs\week2\extraction_test20_v5_2_authoritative_combined\event_arguments.csv` | `role_label` | 44 | 49 |
| entity_relations | `outputs\week2\extraction_test20_v5_2_grounding_r1\event_arguments.csv` | `role_label` | 44 | 48 |
| event_arguments | `outputs\week2\extraction_v5_2_challenge\event_arguments.csv` | `role_label` | 40 | 43 |

## Interpretazione

- Un match testuale esatto **non certifica provenance** se manca una chiave di asserzione/report.
- I match one-to-many vengono mantenuti tali: non viene scelta arbitrariamente una frase.
- Nessun fuzzy matching, embedding similarity o sinonimia viene usato per collegare le evidenze.
- La finalitÃ  Ã¨ individuare il **producer script** o una tabella intermedia che conservi `report_id`/assertion ID.

## Prossima decisione

1. Aprire `lineage_code_references.csv` e identificare lo script che ha creato `embedding_input_*`.
2. Controllare se quello script legge una tabella sorgente con `report_id`, `relation_candidate_id`, `local_id` o equivalente.
3. Usare `exact_text_bridge_candidates.csv` solo come diagnostica, mai come gold/provenance definitiva.
4. Se il producer ha scartato gli ID, rigenerare **solo la tabella di lineage** dagli input congelati, senza rifare embedding o clustering.
