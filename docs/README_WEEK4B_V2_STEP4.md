# Week4b v2 — Step 4: Canonicalize (EDC)

## Input ufficiale

Lo Step 4 usa il layer validato dello Step 3:

```text
outputs/week4/week4b/week4b-v2-step3-qa/definitions_validated.csv
```

e non il `definitions.csv` originale.

Il protocollo segue il piano v2:

1. ordine di frequenza (`rank=1..400`);
2. embedding della **definition**, non della stringa del predicato;
3. top-5 canonici già esistenti per similarità coseno;
4. decisione LLM `MERGE` oppure `CREATE`;
5. over-merge trattato come errore peggiore dell'under-merge.

## Protezioni QA

Queste chiavi sono obbligatoriamente self-canonical e non sono mai presentate
come candidate per fusioni successive:

```text
from
see
use to with
```

Non vengono eliminate dal grafo.

## Regola di equivalenza

`MERGE` è consentito solo se:

- la relazione semantica è la stessa;
- `subject_role` e `object_role` sono compatibili;
- l'orientamento semantico soggetto→oggetto è lo stesso.

Non bastano:

- similarità embedding;
- stesso topic;
- relazioni causalmente o temporalmente collegate;
- relazione più generale/più specifica.

Modalità, status, negazione e tempo verbale restano attributi upstream e non
causano separazione.

## Azure

Chat:

```text
AZURE_OPENAI_ENDPOINT
AZURE_OPENAI_API_KEY
AZURE_OPENAI_DEPLOYMENT
```

Embedding deployment, uno dei due:

```text
AZURE_OPENAI_EMBEDDING_DEPLOYMENT
AZURE_OPENAI_EMBEDDING_MODEL
```

Se gli embedding stanno su una resource diversa, sono supportati anche:

```text
AZURE_OPENAI_EMBEDDING_ENDPOINT
AZURE_OPENAI_EMBEDDING_API_KEY
```

Altrimenti endpoint e API key della chat vengono riutilizzati.

Il valore del deployment embedding deve essere il **nome del deployment Azure**.

## Installazione

```powershell
pip install -r requirements-week4b-v2-step4.txt
```

## Test e preflight

```powershell
python src/test_week4b_v2_step4.py
python src/week4b_v2_step4.py --check-only
```

`--check-only` non effettua chiamate API.

## Freeze prima dei risultati

```powershell
git add src/week4b_v2_step4.py
git add src/test_week4b_v2_step4.py
git add configs/week4b_v2_step4.json
git add docs/README_WEEK4B_V2_STEP4.md
git add requirements-week4b-v2-step4.txt

git commit -m "week4b-v2: implement EDC predicate canonicalization"
```

## Embedding smoke test

Per verificare prima solo il deployment embedding:

```powershell
python src/week4b_v2_step4.py --embed-only
```

Genera gli embedding delle 400 definizioni e li conserva in checkpoint, senza
fare chiamate di canonicalizzazione.

## Smoke test canonicalizzazione

Consigliato:

```powershell
python src/week4b_v2_step4.py --limit 10
```

Poi:

```powershell
Import-Csv outputs/week4/week4b/week4b-v2-step4/head_assignments_partial.csv |
    Select-Object rank,norm_key,action,canonical_id,canonical_name,reason |
    Format-List
```

Se il prompt va cambiato dopo aver osservato lo smoke test, non riutilizzare il
checkpoint Step 4: spostare/eliminare la directory `week4b-v2-step4` e
ricominciare con il nuovo prompt congelato.

## Run completo / resume

```powershell
python src/week4b_v2_step4.py
```

Il run è strettamente sequenziale in ordine di frequenza. Se viene interrotto,
rilanciare lo stesso comando: riparte dal rank successivo.

## Checkpoint

```text
outputs/week4/week4b/week4b-v2-step4/_checkpoints/
├── definition_embeddings.npz
├── embedding_manifest.json
└── canonical_decisions.jsonl
```

Gli hash impediscono di mischiare:

- `definitions_validated.csv` diversi;
- prompt diversi;
- chat deployment diversi;
- embedding deployment diversi.

## Output durante un run parziale

```text
head_assignments_partial.csv
canonical_register_head_partial.csv
metrics_step4.json
run_config.json
```

## Output finale

A 400/400:

```text
canonical_register_v2.csv
raw_to_canonical_v2.csv
head_assignments_partial.csv
canonical_register_head_partial.csv
metrics_step4.json
run_config.json
```

`canonical_register_v2.csv` contiene sia i canonici della testa sia le chiavi
della coda come self-canonical.

`raw_to_canonical_v2.csv` copre tutti i raw predicate dello Step 0-1 e conserva:

```text
predicate_raw
norm_key
canonical_id
canonical_name
modality
status
polarity
direction
```

## Nota sulla coda

La coda non viene sottoposta all'LLM. Ogni `norm_key` della coda mantiene sé
stessa come canonico, come richiesto dal protocollo v2.
