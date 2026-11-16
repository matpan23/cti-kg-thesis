# Week 4b â€” STEP 10 â€” Embedding completi e checkpoint riprendibili

**Progetto:** Knowledge Graph CTI, costruzione schema-free da report testuali.
**Fase:** canonicalizzazione dei predicati, dopo la costruzione e il congelamento del Gold Standard.
**Stato:** procedura pronta; elaborazione completa da eseguire nel progetto locale.

## 1. Obiettivo scientifico

La Week 4b applica la canonicalizzazione a predicati liberi emersi dal corpus, preservando le asserzioni originali. Secondo il piano, il flusso logico Ã¨:

1. ottenere un embedding per ciascun predicato normalizzato/rappresentazione `embedding_text`;
2. applicare clustering (HDBSCAN e agglomerativo);
3. usare un LLM per nominare e definire i cluster;
4. misurare la compressione (numero di predicati prima/dopo) e ispezionare i falsi accorpamenti.

**Questa STEP 10 implementa esclusivamente il punto 1** e non considera conclusi clustering, label LLM o compression ratio.

## 2. Evidenze giÃ  confermate al 2026-11-08

- Azure Microsoft Foundry (utenza universitaria), deployment `text-embedding-3-large`, provisioning `Succeeded`.
- Quota mostrata: 120.000 TPM, 720 RPM; tipo `Standard`.
- Test di connessione riuscito: output a 3072 dimensioni; consumo test 12 token.
- `--check-only` pilot: 2 CSV validati, zero chiamate Azure.
- Pilot: 5 `entity_relations` + 5 `event_arguments` embedding riusciti a 3072 dimensioni; token 7 + 6 = 13.
- Pilot salvato in `outputs/week4/week4b/week4b-embedding-pilot-v1/`.

## 3. Dati di input (V1 congelata)

Directory:

`outputs/week4/week4b/week4b-embedding-input-v1/`

| Universo | File | Righe attese |
|---|---|---:|
| Entity relations | `embedding_requests_entity_relations_v1.csv` | 12.689 |
| Event arguments | `embedding_requests_event_arguments_v1.csv` | 20.355 |
| **Totale** | | **33.044** |

**Campi osservati nei CSV:** `embedding_request_id`, `assertion_kind`, `embedding_text`, `raw_predicate_count`, `frequency_sum`, `predicate_ids`.

**Campo da inviare al modello:** `embedding_text` (NON `predicate_normalized`, che in questi CSV non esiste).

L'ordine delle righe Ã¨ conservato. Ogni riga del file di metadati finale corrisponde all'embedding avente lo stesso `embedding_index`, a partire da zero.

## 4. Configurazione software

- Script completo: `src/week4b_embedding_full.py`
- Requirements dedicati: `requirements-week4b-embedding.txt`
- Azure base URL v1 preconfigurato nel programma: endpoint `/openai/v1/` della risorsa universitaria verificata dal test.
- Deployment: `text-embedding-3-large`.
- `dimensions=3072`, `encoding_format=float`, persistenza `float32`.
- Default: `--batch-size 64` testi per chiamata; i 33.044 **testi non corrispondono a 33.044 chiamate API**.
- 120.000 TPM/720 RPM sono i limiti osservati. Lo script applica un budget prudente locale di 100.000 token/min stimati e una cadenza minima di 0,35 secondi/chiamata. I limiti reali lato Azure prevalgono sempre.
- Retry con attesa crescente su 429, timeout e 5xx; interruzione su 400/401/403/404 e altri errori permanenti.
- Un singolo input che superi il limite token del modello puÃ² causare HTTP 400: in tal caso lo script si arresta senza alterare i checkpoint validi. Il limite ufficiale Ã¨ 8192 token/input, 2048 input/richiesta, 300.000 token aggregati/richiesta. Non viene dichiarata una verifica esatta dei token prima dell'invio: per quella servirebbe una tokenizzazione specifica.

**Costo:** il deployment a consumo fattura i token effettivamente elaborati. Il pilot Ã¨ troppo piccolo per stimare con sicurezza il costo totale. I token e le chiamate vengono registrati nei manifest senza registrare credenziali.

## 5. Sequenza di esecuzione

Da PowerShell nella directory `cti-kg-thesis-starter/` con `.venv` attivo:

```powershell
python -m pip install -r requirements-week4b-embedding.txt
python src/week4b_embedding_full.py --check-only
python src/week4b_embedding_full.py --max-new-batches 1
python src/week4b_embedding_full.py
python src/week4b_embedding_full.py --verify-only
```

Per completare un solo universo:

```powershell
python src/week4b_embedding_full.py --universe entity_relations
python src/week4b_embedding_full.py --universe event_arguments
```

Non variare `--batch-size` durante la ripresa di una stessa esecuzione: la dimensione del batch fa parte del contratto di checkpoint e viene verificata.

## 6. Organizzazione dei risultati

```
outputs/week4/week4b/
â”œâ”€â”€ week4b-embedding-input-v1/                # INVARIATO
â”‚   â”œâ”€â”€ embedding_requests_entity_relations_v1.csv
â”‚   â””â”€â”€ embedding_requests_event_arguments_v1.csv
â”œâ”€â”€ week4b-embedding-pilot-v1/                # INVARIATO
â””â”€â”€ week4b-embedding-full-v1/                 # NUOVO
    â”œâ”€â”€ _checkpoints/
    â”‚   â”œâ”€â”€ entity_relations/
    â”‚   â”‚   â”œâ”€â”€ _run_config.json
    â”‚   â”‚   â”œâ”€â”€ batch_000000_000063.npz
    â”‚   â”‚   â”œâ”€â”€ batch_000000_000063.json
    â”‚   â”‚   â””â”€â”€ ...
    â”‚   â””â”€â”€ event_arguments/
    â”‚       â”œâ”€â”€ _run_config.json
    â”‚       â””â”€â”€ ...
    â”œâ”€â”€ embeddings_entity_relations_v1.npz
    â”œâ”€â”€ embedding_metadata_entity_relations_v1.csv
    â”œâ”€â”€ manifest_entity_relations_v1.json
    â”œâ”€â”€ embeddings_event_arguments_v1.npz
    â”œâ”€â”€ embedding_metadata_event_arguments_v1.csv
    â””â”€â”€ manifest_event_arguments_v1.json
```

I file `.npz` contengono la chiave `embeddings`, cosÃ¬ come quelli del pilot. La dimensione teorica delle due matrici float32 non compresse Ã¨ complessivamente circa 406 MB; prevedere spazio aggiuntivo per i checkpoint, la compressione e il file temporaneo di assemblaggio. Lo spazio effettivo dei file compressi puÃ² variare.

## 7. Meccanismo di ripresa e integritÃ

Per ogni batch viene scritto prima un file `.npz` con la matrice, poi un file `.json` come attestazione di completamento. Il file JSON include:

- SHA256 dei CSV congelati e dei singoli blocchi;
- intervallo di indici di riga, SHA256 degli ID e dei testi;
- deployment, dimensioni, numero di token restituito dall'API;
- checksum SHA256 del file `.npz`.

Al riavvio lo script verifica integritÃ  e compatibilitÃ  di ogni checkpoint prima di riutilizzarlo. Se una matrice o il relativo manifest Ã¨ mancante/alterato, si arresta con indicazioni invece di mescolare risultati incompatibili. Dopo l'ultimo batch le matrici vengono assemblate nell'ordine delle righe originali, i metadata vengono serializzati e il manifest finale Ã¨ scritto per ultimo.

### Condizioni di accettazione

1. Input SHA256 invariati per tutta l'elaborazione.
2. Numero di righe corrispondente a 12.689 e 20.355.
3. Tutti i checkpoint validi, senza batch mancanti o duplicati.
4. Matrici `(12689, 3072)` e `(20355, 3072)` senza NaN/inf.
5. Metadata e manifest finali verificabili tramite checksum.
6. `--verify-only` con `VERIFY PASS` su entrambi gli universi.

Il successo del pilot **non implica** ancora che queste condizioni siano soddisfatte. Conservarne la verifica nell'output di PowerShell per il diario tecnico.

## 8. Eccezioni e sicurezza

- Credenziali: `getpass` a runtime, oppure variabile d'ambiente dedicata `AZURE_EMBEDDING_API_KEY`. Il programma **non modifica** il `.env` esistente, in particolare non cambia `AZURE_OPENAI_DEPLOYMENT=cti-gpt41mini-standard`.
- Interruzione con `Ctrl+C`: ripeti il comando completo e i batch conclusi vengono saltati.
- HTTP 429: backoff con retry; eventuali checkpoint giÃ  salvati si conservano.
- Checkpoint non coerente: non eliminare indiscriminatamente la directory; archiviare i file e investigare l'incompatibilitÃ .
- Nessuna scrittura ai CSV sorgenti, al Gold Standard, al grafo Neo4j o ai risultati del pilot.

## 9. Fonte tecnica API

- Microsoft Learn, **Create an embedding**: `https://learn.microsoft.com/en-us/azure/foundry/reference/rest/embeddings-create-embedding`
- Microsoft Learn, **Generate embeddings with Azure OpenAI**: `https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/embeddings`

## 10. Passo successivo (solo dopo PASS)

Analisi della distribuzione di similaritÃ  degli embedding, definizione dei metodi di clustering (HDBSCAN + agglomerativo), analisi manuale degli accorpamenti sospetti e successivo naming/definition tramite LLM, senza fondere dati testuali originali.
