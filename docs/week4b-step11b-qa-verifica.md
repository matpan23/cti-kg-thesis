# Week 4b â€” Verifica del pilot HDBSCAN/Agglomerativo (STEP 11B-QA)

## Fonte e stato

Dall'esecuzione locale dell'utente dell'8 novembre 2026, su un **campione deterministico di 800 vettori per universo**:

| Metrica | entity_relations | event_arguments |
|---|---:|---:|
| Vettori | 800 | 800 |
| Sottocluster HDBSCAN | 25 | 24 |
| Gruppi candidati | 25 | 24 |
| Rumore/non assegnati | 569 | 493 |
| Percentuale non assegnata | 71,1% | 61,6% |
| IntegritÃ  SHA256 | PASS | PASS |

Il `FutureWarning` di scikit-learn sul parametro `copy` riguarda una modifica di default prevista in una versione futura; il pilot ha comunque terminato. Non cambiare l'algoritmo senza tracciare una nuova configurazione/versione degli output.

## Problema ai test

Il comando iniziale ha prodotto `Ran 0 tests / OK`. Non significa che lo script sia testato: Ã¨ compatibile con un file non estratto o un pattern che non trova test. Il file di test originale include **5 test**; questo pacchetto lo ripristina e aggiunge **3 test** per il report di revisione.

## Controlli di STEP 11B-QA

- SHA256 di `candidate_assignments.csv`, `candidate_review_queue.csv`, `statistics.json` in base al `manifest.json` originale.
- Correttezza del conteggio delle 800 righe per universo e della numerositÃ  dei gruppi.
- Coerenza di `assertion_kind` all'interno di ciascun gruppo.
- Stato `review_status=PENDING`, senza assegnare etichette canoniche.
- Report dei gruppi piÃ¹ numerosi: testo rappresentativo, outlier di esempio, coseno minimo del membro rispetto al centroide.

**Limite:** la prossimitÃ  coseno e i risultati HDBSCAN non dimostrano sinonimia dei predicati. La revisione manuale deve considerare direzione, argomenti, negazioni e contesto CTI. I record marcati noise non devono essere persi.

## Output

`outputs/week4/week4b/week4b-clustering-review-v1/`: riepilogo Markdown, shortlist CSV e metriche JSON. Gli output originali e il Gold Standard rimangono immutati. Zero chiamate Azure.

## Gate per il prossimo step

Lo STEP 11B non Ã¨ ancora concluso sull'intero corpus: i gruppi restano candidati e dobbiamo prima verificare i test e ispezionare i gruppi del pilot. La percentuale di rumore va riportata senza affermare che sia un errore, nÃ© che la qualitÃ  semantica sia stata dimostrata.
