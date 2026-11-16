# Gap di provenance: stato del registro STEP 10

**Risultato del controllo:** 0/33046 righe di questo mapping hanno `provenance_certified=YES`.
Questo campo non costituisce un audit indipendente del database e non prova che le evidenze non esistano nei file originali.

Il registro che abbiamo analizzato contiene identificativi di predicato, richiesta embedding, gruppo candidato e stato QA, ma **non certifica** il join assertion â†’ report â†’ chunk â†’ evidence span â†’ offset originale.

## Verifica separata necessaria (Cancello 2)

Per ogni asserzione originale servono almeno: `assertion_id`, `report_id`, `chunk_id`, `evidence_sentence` o `evidence_span_id`, offset assoluti validati nel report sorgente, versione del modello/prompt, soggetto/oggetto o ruoli.

Calcolare sul **Layer 1** il numero di archi osservati e quanti hanno riferimenti verificabili fino alla frase sorgente. Il requisito del piano e **100%**; non inferire tale percentuale dai 33046 predicati raw, che sono un'unita diversa dalle asserzioni.

Fino al superamento del gate, mantenere `canonical_predicate_id` e `canonical_predicate_name` vuoti. Questa vista permette soltanto di confrontare forme tipograficamente normalizzate.
