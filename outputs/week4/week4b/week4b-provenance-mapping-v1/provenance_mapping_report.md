# Week 4b â€” STEP 11D.1: mappatura della provenance

**Stato:** inventario strutturale offline. NON certifica equivalenze o provenance semantica.

## Dati base

- Review STEP11C: **538 predicati**, **49 gruppi candidati**.
- Identificativi raw presenti nel campo `predicate_ids`: **538** distinti.
- CSV rilevanti trovati: **34**.

## Esito della discovery

| Stato | CSV |
|---|---:|
| EVIDENCE_NO_DIRECT_ID | 17 |
| EXACT_ID_WITHOUT_EVIDENCE | 12 |
| NO_EXACT_ID_OVERLAP | 5 |

## File sorgenti da esaminare

- `outputs/week2/extraction_test20_v2/relation_assertions.csv`: **EVIDENCE_NO_DIRECT_ID**, colonne ID=`NESSUNA`, evidenze=`evidence_text`, righe ID sovrapposte=0.
- `outputs/week4/week4a/annotations/week4-final-gold-relation-v1_2/week4_final_gold_relation_assertions_v1_2.csv`: **EVIDENCE_NO_DIRECT_ID**, colonne ID=`NESSUNA`, evidenze=`evidence_text`, righe ID sovrapposte=0.

## Possibili collegamenti diretti rilevati

Nessun CSV ha mostrato, contemporaneamente, ID uguali e un campo di frase originale. **Non forzare `--provenance-csv` su file privi di chiavi comuni.**

## Prossima decisione

1. Verificare le colonne e le eventuali chiavi intermedie degli output di estrazione della Week 2/3 e del Gold Standard Week 4a.
2. Se gli ID raw `predicate_ids` non esistono negli output con `evidence_text`, individuare la tabella di derivazione **assertion â†’ raw predicate â†’ normalized predicate â†’ embedding request**.
3. Richiedere alla pipeline un **mapping deterministico con ID di asserzione e riferimenti report**, invece di utilizzare fuzzy matching su `embedding_text`.
4. Solo in seguito associare frasi e ruoli, con revisione umana dei cluster.

### Garanzie

- Nessun merge; nessuna modifica ai dati congelati/Gold; nessuna chiamata Azure.
- Nessuna comparazione per sinonimia o somiglianza di frasi durante il join.
- `EXACT_ID_EVIDENCE_CANDIDATE` indica solo sovrapposizione strutturale.

## Come condividere risultati

Invia `provenance_mapping_report.md` e `provenance_schema_inventory.csv`; **non sono necessarie chiavi API, nÃ© il corpus integrale**.
