# Week 4b â€” STEP 11D.3.2: riparazione del collegamento dei membri

**Stato:** ponte ID verificato verso gli input dei predicati; provenance dei report NON certificata.

- File dei membri usato: `D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter\outputs\week4\week4b\week4b-semantic-review-v1\review_members.csv`
- Membri: **538** (entity_relations=231, event_arguments=307).
- Gruppi: **49**.
- Collegamenti `embedding_request_id â†’ predicate_ids â†’ predicate_raw`: **538**.
- Membri con contesti candidati non certificati: **0**.
- Membri senza contesti: **538**.

## Interpretazione

Questa riparazione non recupera magicamente le frasi originali. Il precedente bridge aveva soltanto 2 contesti diagnostici su 33.046 predicati raw; non vanno presentati come provenance.
Il file `cluster_context_review.csv` conserva i 538 membri e gli ID raw collegati con uguaglianza esatta, non per similaritÃ .
Nessun merge, nessuna canonicalizzazione, nessuna chiamata Azure.

## Prossima decisione

La qualitÃ  dei gruppi va valutata con frasi originali tracciabili oppure con annotazioni umane esplicitamente limitate al testo del predicato. Non eseguire il clustering full finchÃ© non viene definita una strategia di validazione.
