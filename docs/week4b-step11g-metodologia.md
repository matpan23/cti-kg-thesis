# STEP 11G â€” Calibrazione preliminare offline del clustering

## Obiettivo e confini

La Week 4b prevede embedding, HDBSCAN + agglomerativo, definizione semantica LLM, ispezione dei cluster e compression ratio. Si distingue dal Gold Standard Week 4a: i due annotatori umani non vengono replicati qui.

**Dati osservati STEP 11F.2:** 15 gruppi prioritari, 261 predicati, 15 flag `SPLIT_REQUIRED`; 27 EQUIVALENT (15 identici, 12 non identici); 229 DIFFERENT; 1 INVERSE; 4 UNCERTAIN.

La scelta di 15 gruppi prioritari Ã¨ selettiva: i risultati non stimano il tasso di errore sull'intero corpus.

## Errore da evitare

Il parametro `--min-cosine 0.97` dello STEP11B riguarda l'agglomerazione **dei centroidi HDBSCAN**. Un coseno elevato tra centroidi non vincola il coseno delle coppie dei predicati membri. Inoltre un'etichetta `EQUIVALENT` dell'LLM sul solo predicato non dimostra l'intercambiabilitÃ  in un'asserzione concreta.

## Metodo sperimentale qui adottato

1. Verificare i checksum delle matrici STEP10, la corrispondenza tra `embedding_request_id`, indice originale e testo nel CSV di metadati.
2. Per ogni gruppo prioritario ricostruire i vettori `text-embedding-3-large` esistenti dalla matrice congelata a 3072 dimensioni.
3. Calcolare la similaritÃ  coseno membro-membro di ciascun gruppo.
4. Eseguire una **simulazione di suddivisione** con complete-linkage a quattro soglie fra membri `[0.70, 0.80, 0.90, 0.97]`.
5. Quantificare numero di sottogruppi, singleton e quante coppie originali restano unite; evidenziare i `DIFFERENT` che restano nello stesso sottogruppo del rappresentante e le `EQUIVALENT` non identiche ancora unite. Sono soltanto proxy diagnostici, non precision o recall.
6. Esportare decisioni e indici senza modificare i 49 gruppi originali. Non attribuire etichette canoniche ai sottogruppi.

## Limiti e controlli

- Lo STEP 11G non confronta configurazioni HDBSCAN diverse: fa *post-splitting* conservativo sui 15 gruppi giÃ  esistenti.
- Il controllo dei giudizi LLM non Ã¨ gold nÃ© una misura imparziale: evitare di scegliere soglie che massimizzino il loro accordo.
- Nessuna soglia produce automaticamente un predicato canonico; i casi `EQUIVALENT` non identici restano in revisione.
- Il Gold Standard Week4a e il Layer1 restano immutabili.
- Il requisito di provenance originaria al 100% (Cancello 2) va verificato separatamente prima di rivendicare il grafo finale come grounded.

## Decisione dopo gli output

Usare la diagnosi per proporre una vera variante HDBSCAN/agglomerativo su **pilot originale completo** (non sul full corpus), valutare gruppi e rumore anche con un piccolo controllo umano mirato, e solo successivamente pianificare il full. Il compression ratio finale Ã¨ rinviato alla versione stabilizzata della canonicalizzazione.
