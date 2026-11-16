# Week 5 evaluation harness v2 — uso operativo

Questo pacchetto aggiunge il contratto di valutazione congelato e il nuovo scorer. Non modifica il vecchio pilot v1.

## 1. Copia nella root del repository

Copia le cartelle `docs/` e `src/` nella root di `cti-kg-thesis-starter`.

## 2. Congela subito la specifica

```powershell
git add docs/eval_spec.md docs/README_WEEK5_EVAL_V2.md src/week5_evaluation_harness_v2.py src/test_week5_evaluation_harness_v2.py
git commit -m "week5: freeze evaluation spec and add v2 harness"
```

Questo commit deve precedere l'uso dei risultati full-Gold.

## 3. Test

```powershell
python src/test_week5_evaluation_harness_v2.py
```

## 4. Pilot diagnostico G09/G11/G24

Con gli input già presenti nel repo:

```powershell
python src/week5_evaluation_harness_v2.py --check-only
python src/week5_evaluation_harness_v2.py
```

Finché `raw_to_canonical_v2.csv` della Week4b v2 non esiste, il programma calcola Pair Detection e, se disponibile `outputs/week2/extraction_test20_v4/entity_mentions.csv`, le metriche entity; Relation Exact/Partial/Strict restano intenzionalmente `NOT_ASSESSED`.

Quando la mappa 4b v2 è pronta:

```powershell
python src/week5_evaluation_harness_v2.py `
  --predicate-map outputs/week4/week4b/<cartella-v2>/raw_to_canonical_v2.csv
```

Il pilot rimane sempre `Gate4=NOT_ASSESSED_PILOT`.

## 5. Output

Default:

`outputs/week5/pilot3-evaluation-v2/results/`

Contiene `metrics.json`, `evaluation_report.md`, metriche per report, ledgers dei match/errori, failure di localizzazione degli endpoint e diagnostica NEGATED.

## 6. Full Gold

Dopo la chiusura dei 25 report, si useranno gli stessi file e lo stesso scorer cambiando soltanto i path degli input e:

```powershell
--scope FULL_GOLD
```

Il Gate 4 sarà valutato esclusivamente in questa modalità e solo se Relation Partial è realmente calcolabile con la mappa Week4b v2.
