# Week4b v2 — Step 2

## Obiettivo

Aggregare le assertion per `norm_key`, ordinare le chiavi per frequenza e
selezionare la **testa della distribuzione**.

Protocollo:

- target di copertura: **85% delle `ENTITY_RELATION` assertion**;
- tetto: **400 chiavi normalizzate**;
- se servono più di 400 chiavi per raggiungere l'85%, il tetto è dichiarato
  come `cap_binding=true` e viene riportata la copertura realmente raggiunta;
- il resto costituisce la **coda** e non viene canonicalizzato nella 4b v2.

## Input

```text
outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv
```

## Output

```text
outputs/week4/week4b/week4b-v2-step2/
```

File:

- `coverage_by_norm_key.csv` — tutte le chiavi ordinate per frequenza;
- `head_norm_keys.csv` — chiavi selezionate per Step 3;
- `coverage_curve.svg` — figura vettoriale della copertura cumulativa;
- `metrics_step2.json`;
- `run_config.json`.

## Norm key vuote

Se Step 1 produce eccezionalmente una `norm_key` vuota, Step 2 **non elimina
l'assertion** e non effettua alcuna fusione semantica. Usa una identity key:

```text
raw::<predicate_raw>
```

Il numero di casi viene riportato esplicitamente nelle metriche.

## Comandi

```powershell
python src/test_week4b_v2_step2.py
python src/week4b_v2_step2.py --check-only
python src/week4b_v2_step2.py
```

Per vedere le prime 30 chiavi:

```powershell
Import-Csv outputs/week4/week4b/week4b-v2-step2/coverage_by_norm_key.csv |
    Select-Object -First 30 rank,norm_key,n_assertions,n_raw_predicates,coverage |
    Format-Table -AutoSize
```

Metriche:

```powershell
Get-Content outputs/week4/week4b/week4b-v2-step2/metrics_step2.json
```

## Git

Congelare codice/config prima del run:

```powershell
git add src/week4b_v2_step2.py
git add src/test_week4b_v2_step2.py
git add configs/week4b_v2_step2.json
git add docs/README_WEEK4B_V2_STEP2.md
git commit -m "week4b-v2: add assertion-weighted predicate head selection"
```
