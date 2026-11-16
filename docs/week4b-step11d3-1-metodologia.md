# Week 4b â€” STEP 11D.3.1: metodologia

Il primo Context Bridge non aveva prodotto contesti perchÃ© le sorgenti dei predicati e le sorgenti con
evidenza erano file diversi. La correzione usa due join deterministici:

1. `predicate_raw` = `relation_label` oppure `role_label` (uguaglianza esatta, solo trim);
2. la riga cosÃ¬ trovata viene collegata a una sorgente con `evidence_text` usando almeno due chiavi
   strutturali comuni, privilegiando `report_id + chunk_id + local_id`.

Nessuna somiglianza testuale o semantica Ã¨ usata nel join.

Questa strategia migliora la tracciabilitÃ  diagnostica ma non certifica la provenance, perchÃ© le chiavi
possono provenire da versioni diverse della pipeline. Per questo ogni record mantiene
`provenance_certified=NO`.
