# Registro avanzamento â€” Week 4b (08/11/2026)

| Fase | Esito | Evidenza |
|---|---|---|
| STEP 09 pilot embedding | COMPLETATO | 10/10 vettori, 3072 dimensioni |
| STEP 10 full embedding | COMPLETATO | 33.044 vettori, 518/518 checkpoint validati, SHA-256 OK |
| STEP 11A preflight | COMPLETATO | 12.689 + 20.355 vettori, statistiche calcolate |
| STEP 11B pilot HDBSCAN + agglomerativo | COMPLETATO TECNICAMENTE | 25 + 24 gruppi candidati, nessuna canonicalizzazione |
| STEP 11B-QA | COMPLETATO | 8/8 test, revisione CSV e checksum PASS |
| STEP 11C revisione semantica | DA ESEGUIRE | Script di export preparato, decisioni umane non ancora raccolte |
| STEP 11B full | BLOCCATO | Richiede riesame semantico del pilot |
| Definizione LLM dei cluster e compression ratio | FUTURO | Non ancora svolti |

## Note metodologiche

Il pilot presenta il 71,12% di record non assegnati per Entity Relations e il 61,62% per Event Arguments. Non Ã¨ una misura di precisione; alcuni gruppi mostrano eterogeneitÃ  semantica (vedere `week4b-step11c-revisione-semantica.md`). Nessun risultato del Gold Standard o degli embedding viene modificato dallo STEP 11C.

## Azione successiva

Eseguire `--check-only` e `--export` dello STEP 11C, poi condividere in chat le schede prioritarie e i membri per l'analisi dei potenziali falsi merge.
