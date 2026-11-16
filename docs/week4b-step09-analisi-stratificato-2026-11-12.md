# Week4b â€” Analisi finale dei 16 gruppi campionati

- 1843 gruppi candidati nel clustering full, 9622 embedding assegnati, 23422 rumore.
- 16 gruppi giudicati nel campione (4 originali, 12 stratificati), 219 membri.
- Tutti `SPLIT_REQUIRED` secondo il giudice su sole etichette.
- Giudizi membro: `DIFFERENT=150`, `EQUIVALENT=58`, `UNCERTAIN=9`, `INVERSE=2`.
- Equivalenze: 16 self-match; **42** confronti di etichette non identiche, non certificati.
- Nessuna duplicazione di chiavi `universe,candidate_group_id,embedding_request_id`.
- Esempi di errori potenziali: `separated from` considerato equivalente a `is isolated from`, pur con motivo che ne distingue il significato; `originated in` rispetto a `originated from` (preposizione potenzialmente distintiva); `malware deployed and executed` rispetto a `malware downloaded and executed` (distribuzione non implica download).

## Interpretazione

Il giudice confronta ogni membro con il rappresentante, non valuta equivalenza completa fra tutti i membri. `SPLIT_REQUIRED` indica solo che l'intero gruppo non e' coeso. Non dimostra assenza di sottogruppi buoni. Un cluster interamente `SPLIT_REQUIRED` non e' una ragione per promuovere automaticamente a canonici i suoi membri `EQUIVALENT`.

Il piano dell'ingegnere prevede *embedding, clustering, naming+definition tramite LLM, ispezione a mano, mapping e compression ratio*. Lo strumento di proposta di sottogruppi e' parte integrante dello STEP 9, non una nuova fase di tesi. Dopo le proposte serve validazione, eventuale mapping conservativo dei soli nuclei approvati e gestione esplicita dei non risolti.

## Riproducibilita'

Restano immutati tutti i 33.044 embedding, i manifest del clustering completo e i checkpoint precedenti. Il nuovo output e' in cartella distinta e non modifica Gold, Neo4j o layer1. I limiti metodologici sono da riportare nella tesi: senza report e provenance non e' possibile confermare tutte le equivalenze di significato nel contesto.
