# STEP 11D.1 â€” Audit di fattibilitÃ  dei join verso le evidenze CTI

## Problema osservato

STEP 11D ha prodotto la coda di 1.286 coppie tra i 538 predicati assegnati ai 49 candidati del pilot. Il comando `--discover-provenance` ha mostrato 32 CSV potenzialmente rilevanti, ma nessuna sorgente con **sia** una chiave `embedding_request_id`/`predicate_id` **sia** un campo di evidenza nei risultati stampati. Il comando `--export` senza `--provenance-csv` ha prodotto zero evidenze ID-correlate, come previsto.

Non si deve interpretare `0` come assenza di supporto testuale nÃ© assegnare per somiglianza le evidenze del Gold Standard ai predicati del corpus intero.

## Catena minima richiesta

`embedding_request_id â†’ predicate_ids (raw) â†’ assertion_id (o altra entitÃ  sorgente) â†’ report/chunk/span â†’ evidence_text`

La prima freccia Ã¨ testata leggendo i **due file congelati** `embedding_requests_*_v1.csv`. Le frecce successive saranno considerate valide solo se esplicitate dagli output reali della pipeline precedente; `embedding_text` non Ã¨ una chiave di join sicura.

## Politica di classificazione dell'inventario

- `EXACT_ID_EVIDENCE_CANDIDATE`: sovrapposizione esatta di identificativo e campo di evidenza non vuoto; **non Ã¨ ancora un join convalidato**.
- `ID_OVERLAP_AMBIGUOUS_UNIVERSE`: stesso ID puÃ² riferirsi a universi distinti; richiede disambiguazione.
- `EXACT_ID_WITHOUT_EVIDENCE`: identificativo presente, ma il file non contiene frasi originali utili.
- `EVIDENCE_NO_DIRECT_ID`: evidenza disponibile, ma chiave richiesta assente.
- `NO_EXACT_ID_OVERLAP`: campo ID disponibile ma nessun valore in comune con i 538 elementi.
- `INDIRECT_ONLY_NO_JOIN`: identificativi diversi (`assertion_id`, ecc.) senza ponte dimostrato.
- `SKIPPED_LARGE_CSV`: file maggiore della soglia configurata, da esaminare separatamente.

Anche un candidato a join esatto dovrÃ  essere verificato per **univocitÃ , universo, ruolo dei due argomenti, negazione, verso della relazione, report e offset**.

## RiproducibilitÃ

- Python standard library soltanto (nessun token Azure, nessuna nuova dipendenza).
- File sorgenti letti, mai scritti. Output separati con blocco contro sovrascrittura.
- SHA-256 dei due CSV congelati e del `review_members.csv` nei manifest.
- Test sintetici comprendono ID ambigui, assenza di evidence, file privi di ID, no fuzzy join e completezza dei 538 membri.

## Passo successivo condizionale

**Se esiste un ponte ID reale:** aggiornare lo STEP 11D con un connettore dedicato e un export in una nuova cartella; mai attribuire validitÃ  semantica a una mera uguaglianza ID.

**Se non esiste:** individuare negli output di Week 2/3 il ledger delle assertion e la derivazione dei predicati. Se quella lineage non Ã¨ stata salvata, documentare la lacuna e valutare una ricostruzione riproducibile da materiali grezzi, senza fingere che sia un collegamento sorgente originale.
