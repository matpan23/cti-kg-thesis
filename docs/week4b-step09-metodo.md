# STEP 9 â€” LLM naming e definition: metodo di lavoro

## Scopo

La Week 4b prevede clustering HDBSCAN + agglomerativo e successivo LLM naming/definition. Il clustering full ha prodotto **1.843 gruppi candidati**; il naming non e' una validazione di qualita' della relazione in report originale.

## Protocollo

- Input congelati: `candidate_definition_queue.csv` (1.843 gruppi) e `candidate_assignments.csv` dei due universi (33.044 assegnazioni: 9.622 raggruppate e 23.422 noise).
- Un universo alla volta concettualmente: `entity_relations` esprime relazioni, `event_arguments` etichette di ruoli/argomenti di eventi. Non unificare i due spazi.
- Modello: deployment `AZURE_OPENAI_DEPLOYMENT`, temperatura 0, structured output JSON schema con output valido o fallimento esplicito.
- Tutti i membri di ogni gruppo vengono presentati con il loro `embedding_request_id`, non soltanto i tre esempi della queue.
- Label individuale: `EQUIVALENT`, `DIFFERENT`, `INVERSE`, `UNCERTAIN` rispetto a un medoid/rappresentante. Solo equivalenza bidirezionale con stessa direzione e implicazioni.
- Flag di gruppo: `COHESIVE` solo se tutti EQUIVALENT; `SPLIT_REQUIRED` se qualcuno DIFFERENT/INVERSE; altrimenti `UNCERTAIN` se esiste almeno un caso UNCERTAIN.
- Per `SPLIT_REQUIRED` o `UNCERTAIN` il nome proposto deve essere `NO_UNIFIED_CANONICAL_PREDICATE`.
- Nessun merge automatico, nemmeno per `COHESIVE`. Il report include le equivalenze non-identiche per revisione, e non promuove nomi canonici definitivi.

## Limiti da riportare

- Giudizi esclusivamente lexical/semantic labels: assenza di report/chunk/evidence_span e direzione reale degli argomenti.
- I 15 gruppi originali della diagnostica 11F.2 non sono lo stesso campione dei gruppi full e i loro ID non sono trasferibili per inferenza.
- Self-matches non sono prove di qualitÃ . Nessuna F1/precision puÃ² essere calcolata su questi giudizi LLM come Gold.
- I 23.422 predicati non assegnati richiederanno una politica di mapping non distruttiva nello STEP 10 (stato unresolved o mapping identitario distinto), senza attribuire equivalenze.
- Il compression ratio canonico e il freeze richiedono mapping versionato, validazione rispetto al Gold applicabile e verifica della provenance; non usare 1.843 come numero di predicati canonici.
