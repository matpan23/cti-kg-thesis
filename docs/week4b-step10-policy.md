# Week4b STEP 10 â€” policy conservativa di preparazione del mapping

## Scopo

Consolidare i risultati degli STEP 1â€“9 in **un inventario per `predicate_id` raw**, senza dichiarare equivalenze ancora non dimostrate.

Gli input provengono dagli inventari `embedding_input_*` (33.046 righe raw), dalle richieste `embedding_requests_*` (33.044 embedding), dalle assegnazioni HDBSCAN full, e dal QA semantico su 55 membri del pilot.

## Regole

1. **Ogni riga raw rimane presente** nel registro. Il collegamento esatto usa `predicate_ids` nelle richieste di embedding, quindi il numero di record raw puÃ² differire dal numero di vettori. Non attribuire a priori la differenza a righe escluse: il report ne calcolerÃ  la causa effettiva.
2. **Gruppo candidato != predicato canonico**. Il `candidate_group_id` si usa solo insieme a `universe`.
3. `PLAUSIBLE_NOT_VALIDATED_NO_MERGE` non Ã¨ una fusione autorizzata; `REJECTED_AS_PROPOSED_NO_MERGE` respinge il nucleo nella forma originale; `UNRESOLVED_NO_MERGE` conserva l'incertezza.
4. `GROUP_PENDING_SEMANTIC_VALIDATION`: richiesta embedding assegnata a un gruppo non coperto dal QA approvativo. Anche se Ã¨ stata esaminata da altri giudici LLM, la sua equivalenza non Ã¨ approvata.
5. `NOISE_OR_UNASSIGNED`: la richiesta non ha gruppo HDBSCAN; non forzare un canonical ID.
6. `RAW_NOT_IN_EMBEDDING_REQUESTS`: nessuna richiesta embedding linkabile per ID; preservare il raw e investigare separatamente. **Non assumere** che siano esattamente due.
7. In questa versione `canonical_predicate_id` e `canonical_predicate_name` restano **vuoti in tutte le righe**. Non c'Ã¨ compression ratio canonico.
8. Lo STEP 10 definitivo richiederÃ  un criterio di approvazione versionato con evidenza sufficiente, politiche di identitÃ  lessicale verificabili e provenance; non utilizzare il giudice LLM solo come ground truth.
9. I dati Layer 1, il gold set e Neo4j sono immutabili e fuori ambito.

## Controlli

- SHA-256 dei risultati cluster e del QA, coerenza dei riepiloghi precedenti;
- univocitÃ  `(universe,predicate_id)` e `(universe,embedding_request_id)`;
- validazione join `predicate_id â†’ predicate_ids â†’ embedding_request_id â†’ source_embedding_index â†’ candidate_group_id`;
- mapping QA con identificativi esatti e nessuna autorizzazione a merge;
- export idempotente (stessi input = stesso output; input mutati = STOP).

**Non Ã¨ un nuovo STEP di tesi**: Ã¨ l'inizio conservativo dello STEP 10 dei 13 originali.
