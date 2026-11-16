# Week 4b â€” Canonicalizzazione proposta, non approvata

- Gruppi LLM completati: **1843/1.843**
- Etichette: **33.046 raw**, **33.044 forme ortografiche NFKC**
- Unita lessicali dopo CASE_ONLY firmati: **33043**
- UnitaÌ€ candidate nella vista corrente: **29522**
- Compression ratio proposto (solo a copertura completa): **1.11936861**
- Compression ratio semantico validato: **non disponibile** (nessun merge approvato).
- Decisioni umane giÃ  firmate: {'HOLD_TYPED_REVIEW': 3, 'REJECT_AS_PROPOSED': 3, 'ORTHOGRAPHIC_CASE_ONLY': 1}
- ModalitÃ  di generazione, inclusi fallback conservativi: {'METADATA_SPLIT_TITLE_ONLY': 1218, 'LLM_VALIDATED': 583, 'FALLBACK_UNRESOLVED_AFTER_2_INVALID': 42}
- Sottogruppi LLM sospesi dal QA deterministico: **41** (nessun merge).
- Consultare qa_held_subgroups.csv prima di interpretare la compressione proposta.
- Il QA deterministico e selettivo: assenza di flags NON prova equivalenza.
- Separare sempre PROPOSED_UNVALIDATED da canonico approvato.

## Interpretazione

I cluster sono stati suddivisi da LLM con etichette, frequenze e campioni di evidenza del Layer 1.
Il join Ã¨ per tipo e label esatti, non per predicate_idâ†’assertion_id.
Le proposte sono candidate: il registro canonico finale richiede revisione delle fusioni ad alto rischio.
Gli outlier sono rimasti singoli. Non sono stati modificati Neo4j, i Gold o i predicati raw.

## QA e freeze

Controllare le fusioni che cambiano modalitÃ , negazione, direzione, ruolo, agentivitÃ  o temporalitÃ .
Il rapporto completo Ã¨ presentabile solo a 1.843/1.843 gruppi con checkpoint verificati.
