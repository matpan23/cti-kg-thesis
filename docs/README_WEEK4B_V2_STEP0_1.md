# Week4b v2 — Step 0–1

Questo pacchetto implementa **solo** i primi due passi della 4b v2:

- **Step 0:** esportazione dei conteggi dei predicati dal grafo delle evidenze;
- **Step 1:** normalizzazione deterministica dei predicati.

## Ambito

Vengono lette esclusivamente le assertion con:

```text
assertion_kind = ENTITY_RELATION
```

Gli `EVENT_ARGUMENT` sono esclusi e restano rimandati alla Week 9.

Lo script è **read-only** rispetto a Neo4j.

## Output

Cartella:

```text
outputs/week4/week4b/week4b-v2-step0-1/
```

File prodotti:

- `predicate_counts.csv`
- `predicate_normalized.csv`
- `metrics_step0_1.json`
- `run_config.json`

`predicate_counts.csv` contiene una riga per predicato raw con:

- `predicate_raw`
- `n_assertions`
- `n_reports`
- tre `assertion_id` di esempio
- tre frasi sorgente di esempio

`predicate_normalized.csv` contiene:

- `predicate_raw`
- `norm_key`
- `lemma`
- `preposition`
- `modality`
- `status`
- `polarity`
- `direction`
- `n_assertions`
- `n_reports`

## Regole di normalizzazione

1. lowercase e whitespace uniforme;
2. rimozione degli ausiliari previsti dal protocollo;
3. lemmatizzazione con `spaCy/en_core_web_sm`;
4. preposizione mantenuta;
5. modalità `attempted` estratta;
6. status `hedged` estratto;
7. polarity `negated` estratta;
8. passivo marcato `direction=inverse`.

## Controlli obbligatori

Prima di scrivere qualsiasi output lo script verifica:

```text
uses / used / has used / are using / may have used -> use
targets / targeted / target / Target / is targeting -> target
is hosted on -> host on + direction=inverse
```

Se uno dei controlli fallisce, lo script termina senza produrre risultati.

## Installazione del modello spaCy

Dalla venv del progetto:

```powershell
python -m spacy download en_core_web_sm
```

Se `neo4j`, `spacy` o `python-dotenv` non sono presenti:

```powershell
pip install neo4j spacy python-dotenv
python -m spacy download en_core_web_sm
```

## Esecuzione

Dalla root del repository:

```powershell
python src/test_week4b_v2_step0_1.py
python src/week4b_v2_step0_1.py --check-only
python src/week4b_v2_step0_1.py
```

`--check-only` controlla:

- modello spaCy;
- regole obbligatorie;
- connessione Neo4j;
- presenza di `ENTITY_RELATION`;

ma **non scrive output**.

## Verifica rapida

```powershell
Import-Csv outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv |
    Select-Object -First 15 |
    Format-Table predicate_raw,n_assertions,n_reports -AutoSize

Import-Csv outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv |
    Where-Object { $_.norm_key -in @("use","target","host on") } |
    Select-Object predicate_raw,norm_key,status,polarity,direction |
    Format-Table -AutoSize

Get-Content outputs/week4/week4b/week4b-v2-step0-1/metrics_step0_1.json
```

## Git

Prima dei risultati è consigliato congelare codice e config:

```powershell
git add src/week4b_v2_step0_1.py
git add src/test_week4b_v2_step0_1.py
git add configs/week4b_v2_step0_1.json
git add docs/README_WEEK4B_V2_STEP0_1.md
git commit -m "week4b-v2: implement predicate counting and deterministic normalization"
```

Dopo il run, i risultati possono essere versionati con un commit separato.
