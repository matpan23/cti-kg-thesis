# Week 4b â€” STEP 11D.3: context bridge conservativo

**Stato:** contesti candidati per revisione semantica; NON provenance certificata; nessun merge.

## Regole metodologiche

- Join SOLO per uguaglianza esatta di `predicate_raw` dopo trim.
- Nessun casefold, fuzzy matching, embedding similarity o sinonimia.
- Un match testuale serve solo a mostrare contesti reali in revisione.
- Anche `UNIQUE_EXACT_CONTEXT_CANDIDATE` resta NON certificato finchÃ© non esiste una chiave di asserzione/report derivata dalla pipeline.

## Input

- `entity_relations`: **12690** predicati.
- `event_arguments`: **20356** predicati.
- Sorgenti Week 2 effettivamente trovate: **10**.
- File membri STEP 11C: non trovato.

## Copertura dei contesti candidati

- `UNIQUE_EXACT_CONTEXT_CANDIDATE`: **0** predicati.
- `MULTI_EXACT_CONTEXT_CANDIDATES`: **0** predicati.
- `NO_EXACT_CONTEXT`: **33046** predicati.

- Righe di contesto candidate esportate: **0**.

## Interpretazione

Questo step non risolve la provenance. Rende perÃ² disponibile il testo reale degli output di estrazione per controllare se i gruppi HDBSCAN stanno unendo relazioni semanticamente equivalenti o solo tematicamente vicine.

## Prossimo passo

Usare `cluster_context_review.csv` per la revisione dei 538 membri del pilot. Prima si valutano i gruppi prioritari e i controesempi giÃ  individuati; solo dopo si decide se ritoccare i parametri del clustering o passare alla canonicalizzazione assistita.
