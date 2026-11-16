# Week4b v2 — Step 3: DEFINE (EDC)

## Protocollo

Lo Step 3 opera **solo sulle 400 chiavi della testa selezionate nello Step 2**.

Per ogni `norm_key`:

1. recupera esattamente **3 frasi sorgente reali** da `predicate_counts.csv`;
2. chiama l'LLM con:
   - la `norm_key`;
   - le tre frasi;
3. usa **Structured Outputs / Pydantic**;
4. temperatura `0`;
5. salva:
   - `definition`;
   - `subject_role`;
   - `object_role`.

Non viene fatta alcuna canonicalizzazione in questo step.

## Input

```text
outputs/week4/week4b/week4b-v2-step2/head_norm_keys.csv
outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv
outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv
```

## Azure

Il codice legge `.env` se presente.

Variabili:

```text
AZURE_OPENAI_ENDPOINT
AZURE_OPENAI_API_KEY
AZURE_OPENAI_DEPLOYMENT
```

`AZURE_OPENAI_DEPLOYMENT` è opzionale se il deployment Azure si chiama esattamente
`gpt-4.1-mini`, che è il default della config. Se in Azure il deployment ha un
nome diverso, impostare la variabile con **il nome del deployment**, non con il
nome commerciale del modello.

Sono accettati endpoint del tipo:

```text
https://RESOURCE.openai.azure.com
```

Il codice costruisce il base URL `/openai/v1/`.

## Installazione

```powershell
pip install -r requirements-week4b-v2-step3.txt
```

## Test e preflight

```powershell
python src/test_week4b_v2_step3.py
python src/week4b_v2_step3.py --check-only
```

`--check-only`:

- verifica che la testa contenga 400 chiavi;
- riconcilia conteggi Step 2 vs Step 0–1;
- verifica 3 esempi di assertion per chiave; quando il CSV non contiene 3 frasi distinte, tenta un backfill read-only da Neo4j;
- verifica dipendenze e variabili Azure;
- **non effettua chiamate API**.

## Freeze prima dei risultati

Prima di vedere output LLM:

```powershell
git add src/week4b_v2_step3.py
git add src/test_week4b_v2_step3.py
git add configs/week4b_v2_step3.json
git add docs/README_WEEK4B_V2_STEP3.md
git add requirements-week4b-v2-step3.txt

git commit -m "week4b-v2: implement EDC define stage"
```

## Smoke test consigliato

Eseguire 3 definizioni:

```powershell
python src/week4b_v2_step3.py --limit 3
```

Il comando salva checkpoint. La successiva esecuzione completa riprende
automaticamente dal punto raggiunto.

Per vedere le tre definizioni:

```powershell
Import-Csv outputs/week4/week4b/week4b-v2-step3/definitions.csv |
    Select-Object rank,norm_key,definition,subject_role,object_role |
    Format-List
```

Se il prompt viene cambiato dopo il smoke test, non riutilizzare il vecchio
checkpoint: spostare/eliminare l'intera directory `week4b-v2-step3` e ripartire
con prompt/config congelati.

## Run completo

```powershell
python src/week4b_v2_step3.py
```

Se il processo viene interrotto, rilanciare lo stesso comando: riprende da:

```text
outputs/week4/week4b/week4b-v2-step3/_checkpoints/definitions.jsonl
```

Lo script non miscela mai nello stesso run ufficiale:

- prompt diversi;
- deployment diversi.

## Output

```text
outputs/week4/week4b/week4b-v2-step3/
├── definitions.csv
├── manual_review_20.csv
├── metrics_step3.json
├── run_config.json
└── _checkpoints/
    └── definitions.jsonl
```

`manual_review_20.csv` viene creato solo quando tutte le 400 definizioni sono
complete. Il campione usa `seed=42`.

Compilare per le 20 righe:

```text
manual_ok      YES / NO
manual_issue   breve categoria del problema, se presente
manual_notes   nota libera
```

Il controllo richiesto dal protocollo è qualitativo: se le definizioni sono
vaghe (ad esempio "relationship between two entities"), il prompt va corretto
**prima dello Step 4** e Step 3 va rieseguito in modo coerente.

## Output ufficiale minimo

`definitions.csv` contiene:

```text
rank
norm_key
n_assertions
n_raw_predicates
definition
subject_role
object_role
auto_vague_flag
3 assertion_id di esempio
3 frasi sorgente
deployment
prompt_version
prompt_sha256
```

`auto_vague_flag` è solo un controllo automatico di supporto e **non sostituisce**
la revisione manuale delle 20 definizioni.


## Evidenza: backfill Neo4j

`predicate_counts.csv` contiene tre assertion example per raw predicate, ma alcune
di queste assertion possono condividere la stessa identica frase sorgente.

Step 3 v2 usa questa policy:

1. usa gli esempi già presenti nel CSV;
2. se mancano tre **frasi distinte**, interroga Neo4j in sola lettura per i soli
   raw predicate interessati e cerca altre frasi reali;
3. se il corpus stesso riusa la stessa frase e non esistono tre testi distinti,
   completa i tre esempi con `assertion_id` differenti, senza inventare testo.

Il file `definitions.csv` registra `example_selection_mode` per rendere auditabile
se una definizione ha usato solo il CSV o un backfill.

Il backfill usa le stesse variabili Neo4j dello Step 0–1:

```text
NEO4J_URI
NEO4J_USER
NEO4J_PASSWORD
NEO4J_DATABASE
```

`NEO4J_PASSWORD` deve essere presente nel `.env` quando il backfill è necessario.


## Patch v3 — Azure Structured Outputs transport

La chiamata LLM ufficiale usa:

```python
client.beta.chat.completions.parse(
    model=deployment,
    messages=[...],
    response_format=PredicateDefinition,
    temperature=0.0,
)
```

Il prompt, `PROMPT_VERSION` e `PROMPT_SHA256` non cambiano: questa patch modifica
solo il trasporto API.

Gli errori HTTP 400 non vengono ritentati. Sono ritentati solo errori transitori
come 429, 5xx e problemi di rete/timeout.
