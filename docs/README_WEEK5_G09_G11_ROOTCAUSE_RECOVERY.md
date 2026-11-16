# Week 5 â€” G09/G11: diagnosi degli scarti, recupero conservativo e identitÃ  degli eventi

**Versione:** `week5-pilot3-raw-rootcause-v1` â€” esperimento offline, non modifica la pipeline ufficiale.

## 1. Cosa Ã¨ stato verificato, senza nuove chiamate Azure

L'input Ã¨ l'archivio `raw_g09_g11_original_week2.zip`, creato dal precedente esportatore, ora incluso in:

`outputs/week5/pilot3-raw-rootcause-v1/inputs/raw_g09_g11_original_week2.zip`

L'archivio contiene 5 chunk del report G09 e 5 chunk del report G11, estrazioni LLM originali, `item_rejections` prima e dopo grounding, asserzioni accettate, testo immutabile dei chunk e `receipt.json` con SHA-256.

Le 45 relazioni tra entitÃ  **proposte** dall'LLM sono:

| Report | Proposte | Accettate | Rifiutate | Endpoint non accettati | Evidenza troppo estesa |
|---|---:|---:|---:|---:|---:|
| G09 | 10 | 2 | 8 | 5 | 3 |
| G11 | 35 | 15 | 20 | 15 | 5 |
| **Totale** | **45** | **17** | **28** | **20** | **8** |

Applicando offline lo stesso risolutore conservativo usato per G24 (modulo `src/week5_g24_grounding_recovery.py`), **12/28** relazioni rifiutate superano i controlli strutturali; **16/28** rimangono irrisolte. Le 12 non sono automaticamente corrette nel significato, nÃ© automaticamente corrispondenti al Gold.

L'estrazione grezza originale conteneva 109 rifiuti di tutti i tipi; il grounding ne conserva 64. Sono conteggi complessivi (non 109 relazioni).

Sono stati verificati anche tutti i 53 argomenti di evento di G09/G11: `assertion_id`, ruolo, trigger, argomento, evidenza e offset corrispondono esattamente al precedente export Neo4j. Usando `(report_id, chunk_id, event_local_id)` per l'identitÃ , i 57 argomenti dei tre report formano **42** gruppi evento anzichÃ© i 41 **provvisori** del precedente diagnostico. Il gruppo precedente `G11-EF0020` era infatti la fusione scorretta di `EV1` e `EV4`, che condividevano lo stesso trigger testuale.

Le 149 relazioni Gold senza match rimangono tali. Il file dedicato a G09/G11 ne include 72 (G09: 24; G11: 48), con indizi **meccanici** di sovrapposizione delle evidenze, non classificazioni semantiche di cause.

## 2. Dove estrarre lo ZIP

1. Apri il file ZIP ricevuto da ChatGPT.
2. Estrai nella **root del tuo progetto** `D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter`.
3. Mantieni la struttura contenuta nell'archivio, che ha solo `src/`, `docs/`, `outputs/week5/`.
4. Non creare una cartella `data/`; non spostare a mano gli input nei risultati Week 2.
5. Non sostituire il validatore originale Week 2, il pacchetto di G24 o il Gold.

### Dipendenze locali

I file seguenti **devono giÃ  esistere** dalla fase precedente:

- `src/week5_g24_grounding_recovery.py` (versione dopo l'hotfix Windows).
- `src/week2_revalidate_v5_2_grounding_r1_generic.py` (validatore originale, **non modificarlo**).
- `outputs/week5/pilot3-event-coverage-v1/inputs/model_neo4j_pilot3_frozen.csv`.
- `outputs/week5/pilot3-event-coverage-v1/inputs/scores_after_human_pair_review_frozen.json`.
- `outputs/week5/pilot3-event-coverage-v1/results/event_frames_41.csv`.
- `outputs/week5/pilot3-event-coverage-v1/results/unmatched_gold_149.csv`.

Questi input appartengono ai pacchetti che hai giÃ  installato. Non richiede librerie nuove se la tua `.venv` supera i test precedenti.

## 3. Comandi PowerShell, nell'ordine

Apri PowerShell nella root del progetto, attiva `.venv` come al solito e usa:

```powershell
python src/test_week5_pilot3_raw_rootcause.py
python src/week5_pilot3_raw_rootcause.py --check-only
python src/week5_pilot3_raw_rootcause.py --run
```

**Atteso:** 22 test `OK`; `45 proposed, 17 accepted, 28 rejected`; 12 candidate e 16 irrisolte; 42 eventi verificati; export riuscito. `--check-only` non scrive nulla. `--run` rispetta i file preesistenti: se uno dei risultati Ã¨ stato modificato, si ferma e non lo sovrascrive.

**Non usare** `--score` (non Ã¨ previsto), non usare `--source`, non rieseguire i vecchi script di estrazione. Nessuna chiamata Azure o connessione Neo4j.

## 4. Dove trovare i risultati e che cosa significano

Cartella: `outputs/week5/pilot3-raw-rootcause-v1/results/`.

| File | Contenuto e utilizzo |
|---|---|
| `rootcause_summary.json` | Conteggi ufficiali del diagnostico; `gate4=NOT_ASSESSED` |
| `raw_entity_relations_45.csv` | Tutte le relazioni proposte, con stato del grounding e motivo del rifiuto |
| `rejected_entity_relations_28.csv` | Le sole 28 rifiutate, con le catene di errore degli endpoint |
| `recovered_structural_candidates_12.csv` | Le 12 relazioni localizzate con soggetto, oggetto e evidenza verificabili |
| **`human_review_template_12.csv`** | **L'unico CSV da compilare** per firmare la correttezza semantica delle 12 candidate |
| `unresolved_relations_16.csv` | 16 proposte che non superano il recupero conservativo |
| **`verified_event_frames_42.csv`** | Ricostruzione corretta degli eventi per i tre report; per ora **non compilarlo** |
| `old_to_verified_event_frames_41.csv` | Mappatura vecchie etichette provvisorie â†’ nuovi ID verificati; documenta `G11-EF0020` diviso in due |
| `unmatched_gold_g09_g11_72.csv` | 72 annotazioni Gold senza match con eventuali indizi di sovrapposizione testuale; per ora **non compilarlo** |
| `results_sha256.json` | SHA dei risultati esportati, controllo dell'integritÃ  |

**Attenzione:** le tabelle di analisi possono contenere estratti di report CTI. Non usare il conteggio delle intersezioni testuali come conteggio TP.

## 5. Come compilare `human_review_template_12.csv` (quando inizierai la revisione)

**Il file contiene 12 righe** (due G09, dieci G11). Ogni riga identifica una sola relazione proposta, tramite `report`, `chunk_id` e `relation_local_id` (es. `G09`, `...::chunk-00001`, `R1`). Non usare gli ID `Gxx-RCxxxx` del Gold: non stiamo ancora abbinando le relazioni Gold.

**Colonne da leggere, non modificare:**

- `report`: sigla G09 o G11.
- `chunk_id`: chunk origine.
- `relation_local_id`: ID generato dal modello **nel chunk** (ad es. `R1`).
- `subject_surface`: soggetto estratto dall'LLM.
- `predicate`: relazione espressa dall'LLM.
- `object_surface`: oggetto estratto dall'LLM.
- `recovered_evidence_text`: testo **originale**, localizzato e verificato per la relazione.
- `grounding_rejection_reason`: motivo per cui il grounding originale l'aveva rifiutata.
- `endpoint_rejection_chain`: motivo di rifiuto delle menzioni dalle quali dipende la relazione.
- `recovery_status`: per tutte le 12, `STRUCTURAL_CANDIDATE_REVIEW_REQUIRED`.
- `recovered_evidence_start`, `recovered_evidence_end`: offset assoluti, calcolati automaticamente e da **non modificare**.

**Soltanto tre colonne da compilare**:

| Colonna | Valori consentiti | Istruzione |
|---|---|---|
| `reviewer_decision` | `YES`, `NO`, `UNCERTAIN` | `YES` se la frase sostiene **esattamente** il fatto soggettoâ†’predicatoâ†’oggetto, senza ignorare negazioni, ambiguitÃ  o grado di certezza; `NO` se lo contraddice/non lo sostiene; `UNCERTAIN` se il significato non Ã¨ risolvibile |
| `reviewer_reason` | Testo libero | Spiega il motivo, facendo riferimento al fatto e alla frase concreta; non inventare prove o collegamenti |
| `reviewer_identifier` | Ad es. `Matteo` | Identificativo di chi ha effettuato la revisione |

**Esempio reale dal CSV:** `G09`, chunk `00001`, `R1`, `APT36 â€” delivers â€” Crimson RAT` e frase `APT36 jumps on the coronavirus bandwagon, delivers Crimson RAT`. La frase include esplicitamente soggetto, predicato e oggetto; un annotatore puÃ² valutare `YES` e annotare `La fonte afferma espressamente che APT36 distribuisce Crimson RAT.` **Questo non assegna ancora alcun ID Gold**.

Per casi come alias di APT15, il fatto che due nomi compaiano insieme non basta: controlla che il testo dichiari l'equivalenza. Le relazioni eventualmente espresse come probabilitÃ  o attribuzione devono mantenere quella qualificazione.

Conserva una copia di sicurezza del CSV prima di editarlo. Se apri in Excel usa UTF-8 e separatore virgola. Salva nel percorso originale senza modificare altre colonne. **Non rieseguire `--run` dopo aver completato manualmente il CSV**: il programma si fermerebbe per impedire la sovrascrittura; il passo successivo sarÃ  importare la revisione in una procedura distinta.

## 6. PerchÃ© non abbiamo una nuova F1?

Le **12 candidate** sono corrette rispetto agli offset e alla localizzazione del testo, ma non hanno ancora un giudizio semantico umano e non sono state allineate uno-a-uno al Gold. Non devono quindi essere sommate ai 20 TP giÃ  approvati.

Restano validi i risultati precedenti, calcolati sulle sole `ENTITY_RELATION` dei tre report Gold:

- F1 pipeline originale = **0,1075268817**.
- F1 variante con recupero G24 = **0,2020202020**.
- `EVENT_ARGUMENT` non ancora valutati semanticamente.
- Cancello 4 = **NOT_ASSESSED**.

Dopo la revisione delle 12 relazioni, il passaggio successivo sarÃ  determinare quali di esse trovano un abbinamento Gold unico **senza riutilizzare** quelli giÃ  approvati, per poi confrontare le tre varianti: originale, G24 migliorata, G24+G09/G11 sperimentale. Le metriche saranno etichettate come **pilot**, non come Cancello 4 completato.
