# Protocollo operativo STEP 9 â€” Gate di QA semantica

Il pilot LLM ha prodotto **7 nuclei candidati** su **55 membri** di **4 gruppi HDBSCAN**. Questi nuclei sono una *proposta di raggruppamento*; non indicano equivalenze verificate in contesto.

L'audit del 12 novembre ha classificato 4 nuclei (11 membri) come `PLAUSIBLE_NOT_VALIDATED` e 3 (9 membri) come `REJECT_AS_PROPOSED`; 35 membri erano `UNRESOLVED`.

Lo script `src/week4b_step09_semantic_qa_gate.py` rende i risultati verificabili tramite chiavi esatte, nomi, lista etichette e SHA del manifest di origine. Non modifica gli output originali.

**Requisiti per il futuro mapping STEP 10:** mappare ogni `embedding_request_id` senza distruggere l'asserzione originale; evitare di trattare le etichette isolate come prove delle relazioni; mantenere `NO_MERGE` per casi dubbi; separare ruoli eventi dalle relazioni; definire uno stato esplicito per tutti i 23.422 elementi noise/non assegnati; versionare ogni eventuale accettazione e documentare come Ã¨ stata verificata. La QA non Ã¨ un Gold Standard.
