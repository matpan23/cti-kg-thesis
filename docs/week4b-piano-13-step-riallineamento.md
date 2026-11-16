# Week 4b â€” Allineamento alla scaletta dei 13 STEP (10 novembre 2026)

## Dove siamo

- STEP 1â€“5: inventari, normalizzazione, freeze input, 33.044 embedding completi, QA SHA256 superata.
- STEP 6: HDBSCAN completo **non ancora eseguito**. Si passa ora dal pilot al corpus con una configurazione congelata e ancora sperimentale.
- STEP 7: diagnostica degli outlier sul pilot conclusa; sul full va calcolata di nuovo.
- STEP 8: agglomerative complete-linkage fra centroidi HDBSCAN, soglia minima coseno 0.995, nella pipeline originale. Questa operazione non garantisce equivalenza tra tutti i membri del cluster; i risultati non sono merge semantici.
- STEP 9: naming + definition LLM **da eseguire**, dopo aver prodotto e controllato la `candidate_definition_queue.csv` full.
- STEP 10: mapping raw â†’ canonical **non eseguito**.
- STEP 11: coverage e noise candidati prodotti prima del mapping; il **compression ratio canonico** richiede le canonical accettate e non Ã¨ calcolabile in questa fase.
- STEP 12: valutazione gold **non eseguita per la Week4b**; non riutilizzare come Gold i 261 giudizi LLM.
- STEP 13: freeze Week4b non eseguito.

## PerchÃ© leaf3/PCA24, e con quale cautela

Il pilot STEP11H ha confrontato la baseline e altri quattro assetti sugli stessi 1.600 embedding; `leaf3/pca24` ha ridotto i giudizi `DIFFERENT` co-raggruppati da 229 a 78, ma il controllo STEP11I ha mostrato che 92/151 delle separazioni apparenti derivavano da rumore e sono emerse 769 nuove coppie. Non Ã¨ un ottimo dimostrato: Ã¨ **una configurazione candidata di discovery**, da congelare per poter avanzare senza iperparametri ritoccati ad ogni run. Non se ne deve dedurre qualitÃ  misurata sul Gold.

## Pipeline di questo pacchetto

1. Verifica SHA256 matrices/metadati/input originali per entrambi gli universi; freeze config JSON.
2. Full HDBSCAN + agglomerative complete-linkage del codice STEP11B, separatamente per universo; output nel suo spazio `full/` senza sovrascrivere il pilot.
3. Verifica SHA degli output, conteggi completi di ID e dimensioni di ogni cluster.
4. Preparazione della coda di naming/definition (solo gruppi candidati, nessun nome canonico approvato).
5. STEP 9: il naming richiederÃ  modello LLM, esempi membro-per-cluster e controlli `SPLIT_REQUIRED`, direzione, negazione, ruolo. Un gruppo eterogeneo si sospende o si spezza, non si etichetta genericamente per farlo passare.
6. STEP 10â€“13: solo dopo STEP 9 e validazione semantica, mapping/versioning, metriche, gold, freeze.

## Vincoli invarianti

- Nessun update Neo4j, nessuna modifica Gold o Layer1.
- Non rinominare un `candidate_group_id` come `canonical_predicate_id`.
- `event_arguments` sono etichette di ruolo: non assumere equivalenza ad un predicato binario.
- Fino alla certificazione Layer 1, nessun claim di provenance 100%.
- Non calcolare compression ratio da gruppi HDBSCAN non approvati.
