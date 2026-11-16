# Guidelines per gli annotatori â€” STEP 11E

## Compito

Valutare l'**equivalenza di significato apparente del solo predicato**, confrontando `embedding_text` con `group_representative`. Gli input non contengono frase sorgente, soggetto e oggetto affidabili, nÃ© provenance certificata: nessuna decisione in questo step prova equivalenza *nel contesto di un report CTI*.

Gli annotatori A e B devono compilare **in modo indipendente** i rispettivi file. Le schede presentano gli stessi 538 membri, con prima i **261 membri dei 15 gruppi prioritari**. Compilare adesso questi 261 record; lasciare vuoti gli altri per poter estendere il campione successivamente.

## Etichette

- `EQUIVALENT`: le due espressioni sembrano indicare lo stesso tipo di relazione, stessa direzione, stessa polaritÃ  e stessa interpretazione dei ruoli, anche con una parafrasi.
- `DIFFERENT`: differiscono per significato, direzione, negazione, ruolo argomentale o livello ontologico. Esempi: `owned by` vs `chief executive officer at`; `associated with` vs `unrelated to`.
- `UNCERTAIN`: il predicato Ã¨ troppo ambiguo o occorrono soggetto/oggetto/frase originale per decidere. Ãˆ una risposta valida, non un errore dell'annotatore.

Se una coppia Ã¨ soltanto tematicamente simile, scegliere `DIFFERENT` oppure `UNCERTAIN`, **mai** forzare `EQUIVALENT`.

## Campi

- `meaning_decision`: una delle tre etichette esatte in maiuscolo.
- `confidence`: `HIGH`, `MEDIUM` o `LOW`.
- `review_notes`: motivare i `DIFFERENT` e gli `UNCERTAIN`, descrivendo cosa cambia/manca; non includere dati sensibili.
- `proposed_subgroup`: opzionale per `DIFFERENT`. Le lettere B/C sono semplici ipotesi locali al gruppo, non nomi canonici.

Non modificare le colonne di input, `reviewer_id` o `record_fingerprint`. Evitare di discutere tra annotatori fino alla consegna di entrambi i CSV, per preservare indipendenza.

## QC e limiti

Il QA verifica compilazione, campi bloccati, accordo e disaccordi; NON calcola precision o recall. L'accordo osservato fra annotatori, anche elevato, non equivale a correttezza semantica contestuale. I disaccordi vanno sottoposti a un terzo giudizio o arbitraggio.

## Esiti

- Un gruppo puÃ² essere `plausibile sul testo`, `da suddividere` o `non valutabile senza contesto`.
- Tutte le decisioni restano sperimentali, senza modificare dati congelati, embedding o KG.
- Per una valutazione contestuale futura Ã¨ necessario riprogettare la pipeline affinchÃ© porti `report_id`, `chunk_id`, ID di asserzione, soggetto, oggetto e evidence fino alla richiesta di embedding.
