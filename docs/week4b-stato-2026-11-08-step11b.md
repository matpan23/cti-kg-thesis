# Diario tesi â€” Week 4b â€” Aggiornamento 8 novembre 2026 (preparazione STEP 11B)

**Progetto:** Knowledge Graph CTI schema-free, predicate canonicalization.

## Evidenza ricevuta dall'utente

| AttivitÃ  | Stato | Verifica |
|---|---|---|
| Gate 3 gold set | PASS (da conversazione precedente) | Nessuna modifica in questi STEP |
| STEP 09 â€” pilot embedding | PASS | 5 + 5 embedding, shape 3072, 13 token |
| STEP 10 â€” full embedding | PASS | 33.044 vettori, 199/199 + 319/319 checkpoint, `--verify-only` riuscito |
| STEP 11A â€” check-only | **PASS** | 2 universi, SHA256 matrici/metadati/input OK |
| STEP 11A â€” clustering preflight | **PASS** | Entity Relations 12.689Ã—3072, 192 vicini, 12.637 testi distinti (casefold); Event Arguments 20.355Ã—3072, 192 vicini, 20.319 testi distinti (casefold) |
| STEP 11B â€” HDBSCAN + agglomerativo | **DA ESEGUIRE** | Codice, test sintetici e documentazione consegnati; pilot da eseguire sul PC dell'utente |
| STEP 12 â€” definizione cluster con LLM | NON AVVIATO | Richiede revisione cluster |
| STEP 13 â€” compression ratio | NON AVVIATO | Richiede registro canonico versionato |

### Nota sulle cardinalitÃ

33.044 = numero di **righe di embedding** nei due universi, non automaticamente 33.044 predicati distinti per superficie. Il preflight ha trovato 12.637 e 20.319 stringhe distinte con `casefold`. NÃ© i gruppi proposti nÃ© i loro conteggi possono essere chiamati predicati canonici fino a revisione e definizione.

## File consegnati per STEP 11B

- `src/week4b_clustering_candidates.py`: verifica hash, pilot 800 per universo, HDBSCAN per kind, agglomerativo complete-linkage su centroidi.
- `requirements-week4b-clustering-step11b.txt`.
- `tests/test_week4b_clustering_candidates.py`.
- `docs/week4b-step11b-clustering-candidati.md`.
- `README_WEEK4B_STEP11B.md`.

## Azione immediata

1. Estrarre il pacchetto nella root del progetto **senza eliminare file precedenti**.
2. Installare requirements.
3. Test Python sintetici.
4. `--check-only` e quindi `--pilot`.
5. Trasmettere output PowerShell e, se possibile, `statistics.json` + prime righe della review queue (senza chiavi API).
6. Revisionare il pilot prima di eseguire `--full`.

## Garanzie e limiti

- Nessuna modifica a input congelati, Gold Standard, `.env`, output STEP 09â€“11A o dati Neo4j.
- Nessuna chiamata Azure.
- Solo proposte diagnostiche; obbligo di annotazione manuale prima di canonizzare.
- Le misure quantitative finali saranno registrate solo dopo esecuzione reale e review; non inventare risultati.
