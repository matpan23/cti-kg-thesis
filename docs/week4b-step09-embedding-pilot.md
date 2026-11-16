# Week 4b â€” Step 09: Pilot degli embedding

**Progetto:** `cti-kg-thesis-starter`
**Data documento:** 2026-11-08
**Stato:** pronto per essere eseguito localmente; **pilot non ancora certificato PASS**.

## Scopo

Verificare l'integrazione tra i CSV di input congelati e Azure Foundry `text-embedding-3-large` su **5 record di `ENTITY_RELATION` e 5 di `EVENT_ARGUMENT`**, prima di eseguire il batch completo. I due universi devono rimanere separati durante l'embedding e le successive fasi di canonicalizzazione.

## Input (read-only)

Cartella relativa alla root:

`outputs/week4/week4b/week4b-embedding-input-v1/`

| CSV | Righe attese | Colonna di input al modello |
|---|---:|---|
| `embedding_requests_entity_relations_v1.csv` | 12.689 | `embedding_text` |
| `embedding_requests_event_arguments_v1.csv` | 20.355 | `embedding_text` |
| **Totale** | **33.044** | |

**Correzione importante:** la colonna da inviare al modello Ã¨ `embedding_text`, non `predicate_normalized`. La prima versione del pilot cercava erroneamente `predicate_normalized` ed Ã¨ stata fermata dalla validazione, **prima** di chiamare Azure. Non modificare i CSV per far funzionare lo script.

## Configurazione Azure utilizzata

- Deployment: `text-embedding-3-large`
- Endpoint: `https://mpanza13-8786-resource.services.ai.azure.com/openai/v1/`
- Dimensioni: `3072`
- `encoding_format="float"`; output locale memorizzato come `float32`
- Deployment Standard, confermato `Succeeded`
- Quote osservate in Foundry: `120.000 TPM` e `720 RPM`
- L'autenticazione legge `AZURE_EMBEDDING_API_KEY` dall'ambiente, **oppure** chiede la chiave con `getpass` senza mostrarla/salvarla.

Non cambiare `AZURE_OPENAI_DEPLOYMENT=cti-gpt41mini-standard`, usato altrove. Se desideri registrare il deployment embedding nel tuo `.env` aggiungi **senza sostituire**: `AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-large`. Lo script di questo pacchetto usa direttamente il nome deployment e non richiede la nuova variabile.

## Installazione e comandi (PowerShell)

Partendo da:

`D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter`

Con `.venv` attivo:

```powershell
python -m pip install -r requirements-week4b-embedding.txt
python src/week4b_embedding_pilot.py --check-only
```

Il comando `--check-only` verifica **entrambi** i CSV, righe, valori non vuoti, checksum SHA256, senza chiamate a Azure e senza generare output. Dopo il check PASS:

```powershell
python src/week4b_embedding_pilot.py
```

La chiave API va inserita **solo nel terminale**, quando richiesta. Non inviarla via chat, nÃ© committarla su Git.

> Su questo PC usare `python`, non `py`, perchÃ© il launcher `py` non Ã¨ riconosciuto. La presenza di `(.venv)` nel prompt indica che l'ambiente virtuale Ã¨ attivo.

## Output (creati al termine del pilot)

Cartella:

`outputs/week4/week4b/week4b-embedding-pilot-v1/`

Per ciascuno degli universi `entity_relations` ed `event_arguments`:

- `embeddings_<universo>_pilot_v1.npz`: matrice `embeddings`, attesa forma `(5, 3072)`;
- `embedding_metadata_<universo>_pilot_v1.csv`: metadati originali, indice, riga sorgente e digest del testo;
- `manifest_<universo>_pilot_v1.json`: configurazione, SHA256 sorgente/output, dimensioni, token.

L'output di fine esecuzione atteso Ã¨:

```text
PASS entity_relations: shape=(5, 3072)
PASS event_arguments: shape=(5, 3072)
PILOT COMPLETATO: 10 embedding validati e salvati.
```

## Controlli e vincoli di non contaminazione

- Non toccare `corpus/`, gli input Week 4b congelati, il Gold Standard o i risultati delle settimane precedenti.
- Gli input sono letti in sola lettura e controllati con SHA256; il file di origine Ã¨ verificato di nuovo prima del salvataggio.
- L'output vive in una **nuova** directory del pilot.
- Questo pacchetto **non** include il full-run nÃ© attiva 33.044 chiamate.
- Un test con risposta di successo verifica la connessione e la forma dei vettori, **non** ancora la qualitÃ  della canonicalizzazione.

## Dopo il pilot PASS

1. Verificare `manifest`, metadati e matrici di entrambi gli universi.
2. Registrare l'esito nel diario della Week 4b, mantenendo i risultati precedenti.
3. Preparare **separatamente** il full-run con checkpoint, retry/rate limiting e resume; la firma dell'input va conservata per riproducibilitÃ .
4. Proseguire con clustering e valutazione della canonicalizzazione, senza considerare l'embedding come validazione semantica.
