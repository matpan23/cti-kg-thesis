# Week 4b â€” STEP 11D.3.1: keyed context bridge

**Stato:** contesti candidati ricostruiti tramite chiavi strutturali; NON provenance certificata; nessun merge.

## PerchÃ© questo step

Lo STEP 11D.3 diretto ha prodotto zero contesti perchÃ© i file con i predicati autorevoli non contengono `evidence_text`.
Questi file conservano perÃ² `report_id`, `chunk_id`, `local_id` o chiavi equivalenti. Questo step usa un secondo join verso CSV con evidenza.

## Vincoli

- `predicate_raw` deve coincidere esattamente con il label della sorgente (solo trim).
- Il secondo join richiede almeno una coppia di chiavi strutturali compatibili.
- Nessun fuzzy matching, casefold, embedding similarity o LLM.
- Tutti i collegamenti restano `provenance_certified=NO`.

## Input

- `entity_relations`: **12690** predicati.
- `event_arguments`: **20356** predicati.
- Sorgenti predicato trovate: **10**.
- Sorgenti con evidenza + chiavi trovate: **12**.
- File membri STEP11C: NON trovato.

## Risultati

- `UNIQUE_KEYED_CONTEXT_CANDIDATE`: **0**.
- `MULTI_KEYED_CONTEXT_CANDIDATES`: **1**.
- `NO_KEYED_CONTEXT`: **33045**.
- Righe di contesto candidate esportate: **2**.
- Righe in `cluster_context_review.csv`: **0**.

## Interpretazione

Il file `cluster_context_review.csv` serve a mostrare ai revisori i membri dei cluster insieme a esempi di frasi reali.
Non autorizza canonicalizzazione automatica: le chiavi potrebbero provenire da versioni diverse della pipeline e vanno trattate come ponte diagnostico.

## Prossimo passo

Revisionare prima i 15 gruppi prioritari e i 24 controesempi giÃ  individuati. In base all'esito si decide se modificare il clustering o procedere alla definizione/canonicalizzazione dei predicati.
