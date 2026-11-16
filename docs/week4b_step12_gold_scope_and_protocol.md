# Protocollo e interpretazione STEP 12

## Cosa Ã¨ misurabile ora

- QualitÃ  dell'annotazione umana con Cohen Îº pre-arbitraggio per entitÃ  e presenza di relazioni (Gate 3 v1.2, giÃ  congelato).
- IntegritÃ  degli artefatti GOLD tramite hash receipt.
- Sovrapposizione **esatta** delle stringhe dei predicati Gold con l'inventario raw Week 4b (diagnostica di vocabolario, non performance).
- Esempi contestuali a supporto di rischi di overmerge dei cluster candidati.

## Cosa non Ã¨ misurabile da questi dati

- Precision, recall, F1 di equivalenza/canonicalizzazione di predicati: il Gold non annota SAME/DIFFERENT tra predicati.
- Precision, recall, F1 estrazione Week 3: manca un export completo **per asserzione** dei tre report Gold per allineamento con i candidati (il label bridge aggregato non Ã¨ sufficiente).
- Generalizzazione ai 25 report selezionati: solo G09/G11/G24 sono annotati nel pilot v1.2.

## Per un successivo audit di estrazione (se richiesto)

Esportare in lettura le RelationAssertion del Layer 1 solo per i report G09/G11/G24, includendo `assertion_id`, `report_id`, `chunk_id`, `assertion_kind`, `predicate`, `subject_surface`, `object_surface`, `evidence_absolute_start_char`, `evidence_absolute_end_char_exclusive`, `evidence_text_original`. Allineare candidati Gold con gli endpoint e le evidenze, distinguendo match esatti, parziali e non abbinati. Non calcolare F1 se il matching non Ã¨ definito e verificato.

## Non alterare

- Nessun Gold, freeze receipt o annotazione A/B.
- Nessuna decisione umana STEP 10 e nessuna mappatura canonica Week 4b.
- Nessun nuovo path `data/`, nessun CSV in `configs/`, nessuna modifica Neo4j/Azure.
