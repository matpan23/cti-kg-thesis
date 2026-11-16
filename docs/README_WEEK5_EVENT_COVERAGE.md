# WEEK 5 â€” Analisi EVENT_ARGUMENT e copertura del Gold (G09 / G11 / G24)

## 1. Obiettivo esatto

Questo **non Ã¨** un nuovo calcolo della F1 e **non chiude Gate4**. Il calcolo giÃ  firmato dall'utente resta:

| Metrica (solo ENTITY_RELATION vs Gold) | Modello originale | Esperimento con recupero G24 |
|---|---:|---:|
| Predizioni | 17 | 29 |
| TP | 10 | 20 |
| Precision | 0.5882 | 0.6897 |
| Recall | 0.0592 | 0.1183 |
| F1 | 0.1075 | 0.2020 |

Ora esaminiamo le **57 EVENT_ARGUMENT** del grafo originale e le **149 relazioni Gold** rimaste senza associazione fra le 20 `MATCH` approvate. Le strutture non sono direttamente intercambiabili: un argomento di evento, isolato, non Ã¨ una relazione binaria tra entitÃ .

## 2. Installazione senza modifiche ai dati congelati

Estrarre l'archivio **nella root** `cti-kg-thesis-starter`, mantenendo le directory. L'archivio aggiunge solo:

- `src/week5_pilot3_event_coverage.py`
- `src/test_week5_pilot3_event_coverage.py`
- `docs/README_WEEK5_EVENT_COVERAGE.md`
- `outputs/week5/pilot3-event-coverage-v1/inputs/` e `/results/`

Nessun file va in `configs/`; non si crea `data/` e non si modifica la Week 2/3/4. Nessuna chiamata Azure o a Neo4j.

## 3. Comandi ESATTI â€” PowerShell dalla root del progetto

Accertarsi che nel prompt PowerShell compaia `(.venv)`; in caso contrario attivare l'ambiente abituale. Eseguire, nell'ordine:

```powershell
python src/test_week5_pilot3_event_coverage.py
python src/week5_pilot3_event_coverage.py --check-only
python src/week5_pilot3_event_coverage.py --run
```

**Non serve `--source`. Non usare gli script di Week 2; non rieseguire `--run` sul vecchio registro `pair_decisions_29.csv`.**

`--check-only` ricalcola tutti i controlli in memoria e non scrive file. `--run` genera/verifica i file del nuovo esperimento. Se hai giÃ  modificato uno dei file in `/results/`, `--run` si ferma invece di sovrascriverlo.

Output atteso, a grandi linee:

```text
Ran 22 tests
OK
INPUT PASS: Gold=169 | reviewed_pairs=29 | signed_matches=20 | 74 Neo4j assertions | SHA + evidence offsets PASS
DIAGNOSTIC: EVENT_ARGUMENT=57 | event_frames=41 | unmatched_gold=149 | raw_G24_relations=30
EXISTING F1: baseline=0.1075 | improved=0.2020 | Gate4=NOT_ASSESSED
CHECK-ONLY PASS: zero writes, zero Azure/Neo4j, no new semantic scores
EXPORT PASS: ...\outputs\week5\pilot3-event-coverage-v1\results
```

## 4. File prodotti: a cosa serve **ogni** file

Directory: `outputs/week5/pilot3-event-coverage-v1/results/`

| Nome | Righe di dati | Significato | Devi modificarlo ora? |
|---|---:|---|---|
| `event_arguments_57.csv` | 57 | Ogni EVENT_ARGUMENT salvato in Neo4j, con ruolo, entitÃ , evento, ID, evidence, offset | **No** |
| `event_frames_41.csv` | 41 | Raggruppamenti in possibili frame: trigger evento, tutti i ruoli, evidenza, metodo di identificazione | **No** |
| `event_frame_gold_hints_top3.csv` | Variabile | Fino a tre **suggerimenti di ricerca**, non abbinamenti accettati, per ciascun frame | **No** |
| `event_frame_review_41.csv` | 41 | Registro per futura review, tutte le decisioni inizialmente `UNREVIEWED` | **Non ancora** |
| `unmatched_gold_149.csv` | 149 | Relazioni Gold senza match, soggetto/predicato/oggetto leggibili, segnali di sovrapposizione delle evidenze | **Non ancora** |
| `summary.json` | â€” | Conteggi, policy, SHA e dichiarazione esplicita di F1 **non ricalcolata** | **No** |
| `DIAGNOSTIC_README.md` | â€” | Spiegazione dei limiti del diagnostico | **No** |
| `results_sha256.json` | â€” | Impronte dei file risultati per verifiche future | **No** |

Tutte le snapshot in `inputs/` sono **copie in sola consultazione** degli input verificati. L'archivio include l'ultima revisione `pair_decisions_29.csv` da **20 MATCH e 9 NO_MATCH**, con SHA verificato rispetto al file `scores_after_human_pair_review.json` consegnato dall'utente.

## 5. Come leggere i dati (esempio concretamente presente nel corpus)

- In G11 l'evento con trigger `used` presenta ruoli `actor = APT15`, `tool used = RemoteExec` e `artifacts executed = ...`.
- Nel Gold esiste `G11-RC0071`, indice `1`, `APT15 â€” uses â€” RemoteExec`.
- **Quella relazione Gold Ã¨ giÃ  abbinata alle 20 ENTITY_RELATION accettate**: il frame evento non puÃ² costituire un secondo TP per la stessa relazione.
- In generale un ruolo `tool used=RemoteExec` **non** dimostra, da solo, chi abbia utilizzato lo strumento: Ã¨ necessario esaminare l'intero frame, le entitÃ , la direzione del rapporto e le evidenze.

## 6. Esattezza delle attribuzioni e limiti

- G24: i 4 `EVENT_ARGUMENT` sono riconducibili ai `event_local_id` presenti nell'estrazione grezza originale della Week 2; il sistema ne forma 2 frame identificati a livello di ID. Non significa che siano giÃ  equivalenti a due relazioni Gold.
- G09/G11: l'export Neo4j disponibile non espone l'ID dell'evento originario. I restanti 39 frame sono un raggruppamento **euristico** (stesso trigger e stesso chunk); potrebbero contenere piÃ¹ eventi distinti.
- Gli ID Gold suggeriti sono una **classifica di ricerca**, ottenuta da identitÃ  di superfici e sovrapposizione degli span; non dimostrano equivalenza semantica.
- Nel file `unmatched_gold_149.csv` l'overlap riguarda **frammenti di evidenza**, non relazioni approvate. Non va letto come `vero positivo`.
- Per distinguere rigorosamente `LLM_NON_HA_ESTRATTO` da `GROUNDING_HA_SCARTATO` nei report G09/G11 servono anche le loro estrazioni grezze **della versione full v5.2 originale**. Non sono comprese in questo archivio.
- `NO_MATCH` nel confronto con Gold non implica necessariamente che l'affermazione sia falsa nella fonte; il Gold puÃ² essere selettivo.

## 7. Cosa fare e cosa NON fare dopo il test

**Adesso:** eseguire i tre comandi e comunicare l'output. **Non compilare 41+149 decisioni manuali in questa fase**: prima va stabilito il criterio di conversione di un frame in una relazione Gold. Non aprire o modificare Neo4j. Non inserire direttamente `EVENT_ARGUMENT` nella tabella dei TP.

**Poi:** recupereremo le 10 estrazioni raw di G09/G11 dal tuo `outputs/week2/extraction_full_v5_2/raw_chunk_extractions.jsonl` (senza chiamate Azure) per consolidare la diagnosi degli errori di estrazione e validazione. Questo passaggio richiederÃ  soltanto un estratto del corpus, non il file intero.

## 8. Metodologia per la tesi

Questa fase Ã¨ una `coverage analysis` *post hoc* sul campione di sviluppo G09/G11/G24. I numeri mostrati sono descrittivi; non costituiscono una misura unbiased di generalizzazione della pipeline. Prima di verificare Gate4 bisogna definire uno scope uniforme per i sistemi confrontati, eseguire le baseline e valutare anche report Gold indipendenti, senza utilizzare i report di sviluppo per ottimizzare la metrica finale.

## 9. Esportazione mirata successiva, senza caricare l'intero corpus

Dopo il passaggio diagnostico, per individuare la causa dei Gold mancanti in G09 e G11, eseguire dalla root del progetto:

```powershell
python src/test_week5_export_g09_g11_raw.py
python src/week5_export_g09_g11_raw.py --check-only
python src/week5_export_g09_g11_raw.py --run
```

Lo script `week5_export_g09_g11_raw.py` legge in sola consultazione questi percorsi **sul tuo PC**, giÃ  creati nelle Week 2:

1. `outputs/week2/extraction_full_v5_2/raw_chunk_extractions.jsonl` â€” 5 estrazioni G09 + 5 G11;
2. `outputs/week2/chunking_v1/chunks.jsonl` â€” 5 chunk testuali G09 + 5 G11;
3. Se disponibili, CSV originali di rifiuti e accettazione nelle directory `extraction_full_v5_2` e `extraction_full_v5_2_grounding_r1`.

Produce **un solo ZIP** in:

`outputs/week5/pilot3-event-coverage-v1/raw_g09_g11_original_week2.zip`

Carica **quello ZIP** nella conversazione. Non inviare l'intero `raw_chunk_extractions.jsonl`: puÃ² contenere tutti i report ed essere molto grande. Lo script verifica il contenuto tramite SHA-256 e fallisce in modo esplicito se un chunk manca o Ã¨ diverso. Le sorgenti congelate non vengono modificate e non vengono effettuate chiamate Azure o Neo4j.

Nota: l'esportazione consente la diagnosi, non modifica la F1 e non approva nuovi abbinamenti Gold.
