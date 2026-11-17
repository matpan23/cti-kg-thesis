# Week4b v2 — Step 5: canonicalization metrics

Questo passo implementa il Passo 5 del piano v2 senza nuove chiamate LLM/API.

## Input ufficiali

```text
outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv
outputs/week4/week4b/week4b-v2-step4-qa/canonical_register_v2_validated.csv
outputs/week4/week4b/week4b-v2-step4-qa/raw_to_canonical_v2_validated.csv
```

## Tre livelli

1. **Normalization only**  
   raw predicate → normalized key.
2. **Canonicalization increment**  
   normalized key → validated canonical ID.
3. **Total raw → canonical**  
   raw predicate → validated canonical ID.

Per ogni livello:
- compression ratio sulle stringhe/unità distinte;
- quota di assertion che finisce su una unità condivisa (>=2 membri);
- numero minimo di unità che copre almeno l'80% e il 90% delle assertion.

### Definizione operativa di "membro"

Per evitare di mescolare i contributi:
- livello 1: membri = raw predicate per normalized key;
- livello 2: membri = normalized key per canonical ID;
- livello 3: membri = raw predicate per canonical ID.

`canonical_id` è l'identità. `name` è una label leggibile e non è richiesto che sia globalmente unico,
in particolare perché la coda resta self-canonical.

## Comandi

```powershell
python src/test_week4b_v2_step5.py
python src/week4b_v2_step5.py --check-only
python src/week4b_v2_step5.py
```

## Output

```text
outputs/week4/week4b/week4b-v2-step5/
├── metrics_v2.json
├── coverage_curve_step5.csv
├── step5_summary.md
└── run_config.json
```

## Freeze Git

Dopo aver verificato l'output:

```powershell
git add src/week4b_v2_step5.py
git add src/test_week4b_v2_step5.py
git add configs/week4b_v2_step5.json
git add docs/README_WEEK4B_V2_STEP5.md
git add outputs/week4/week4b/week4b-v2-step5/

git commit -m "week4b-v2: add validated canonicalization metrics"
```

Dopo Step 5 si passa al Passo 6: campione cieco da 300 coppie (200 fuse + 100 vicine non fuse).
