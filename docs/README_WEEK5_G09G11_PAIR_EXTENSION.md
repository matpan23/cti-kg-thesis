# Week 5 â€” Estensione del matching semantico: G09 e G11 (11 relazioni)

## Scopo e stato

Questo pacchetto riprende **esattamente** il file compilato dall'annotatore `human_review_template_12-export.csv`: 12 righe, 11 `YES`, 1 `NO` (G11 `chunk-00003`, `R4`, *APT15 uses Kerberos golden tickets*). Non altera nÃ© sostituisce l'estrazione originale, nÃ© il Gold, nÃ© le precedenti 29 decisioni e la F1 pilota 0,202020.

La revisione `YES/NO` riguarda **la correttezza della predizione rispetto alla fonte**. Questo pacchetto aggiunge una seconda, distinta revisione: **corrispondenza uno-a-uno con le 169 annotazioni Gold**. Un `YES` **non** implica automaticamente `MATCH`.

## Dove estrarre

Estrarre lo ZIP nella **root del progetto** `cti-kg-thesis-starter`, senza cancellare cartelle. Vengono aggiunti solo `src/`, `docs/` e `outputs/week5/`. Nessun file preesistente viene sostituito. Non creare cartelle `data/` o cartelle aggiuntive in root.

Il file originale firmato Ã¨ stato copiato **senza correggere nÃ© inventare le motivazioni** in:

`outputs/week5/pilot3-g09g11-pair-extension-v1/inputs/human_review_template_12_signed.csv`

Tre decisioni `YES` nel file originale hanno `reviewer_reason` vuoto: `G11 chunk-00002 R1` (batch scripts), `G11 chunk-00003 R3` (Mimikatz) e `G11 chunk-00003 R5` (DNS based backdoor). Questa mancanza Ã¨ indicata come lacuna documentale e **non** viene colmata automaticamente. Quando compili la motivazione del matching, spiega anche il significato del fatto se pertinente.

## Comandi esatti (PowerShell con .venv attivo)

```powershell
python src/test_week5_g09g11_pair_extension.py
python src/week5_g09g11_pair_extension.py --check-only
python src/week5_g09g11_pair_extension.py --run
```

`--check-only` non scrive nulla. `--run` crea **solo se manca** il file di revisione sotto indicato e **non lo sovrascrive** dopo la compilazione. Non Ã¨ necessario chiamare Azure nÃ© Neo4j.

## Quale file compilare

`outputs/week5/pilot3-g09g11-pair-extension-v1/reviews/pair_decisions_11.csv`

Ãˆ un CSV UTF-8, virgole come delimitatori. Comprende 11 righe (tutti i `YES` della revisione sulla fonte); il `NO` dei Kerberos tickets Ã¨ escluso.

Contiene **25 colonne**, Aâ€“Y. **Da A a S: NON modificare**. Queste colonne contengono rispettivamente identificativi della predizione, report, chunk, relation ID, giudizio sulla fonte, soggetto/predicato/oggetto, evidenza del modello, motivazione precedente, suggerimenti ID/indice Gold, soggetto/predicato/oggetto del Gold, modalitÃ  Gold, evidenza Gold e avvertenze. **Modifica solo Tâ€“Y**, descritte nella tabella:

| Col. | Nome esatto | Compilazione |
|---|---|---|
| T | `pair_decision` | `MATCH` se lo stesso fatto corrisponde al Gold indicato; `NO_MATCH` se nessuna annotazione Gold Ã¨ equivalente; `UNCERTAIN` se non sai decidere (blocca lo score) |
| U | `gold_relation_candidate_id` | In caso di `MATCH`, copia l'ID Gold **verificato** dalla colonna K; altrimenti lascia vuoto |
| V | `gold_assertion_index` | In caso di `MATCH`, copia **l'indice della stessa riga Gold** dalla colonna L (spesso `1`); altrimenti vuoto |
| W | `modality_review` | Compila **solo se** `MATCH` e la colonna P del Gold dice `HEDGED`: `SOURCE_HEDGE_PRESERVED` o `MODALITY_NOT_REPRESENTED`. Per `ASSERTED` lascia vuoto |
| X | `reviewer_identifier` | Il tuo identificativo, per esempio `Matteo` |
| Y | `reviewer_reason` | Motivo in italiano, specifico, che spieghi cosa Ã¨ uguale o perchÃ© non esiste match |

### Provenienza degli ID

- Le colonne K (`suggested_gold_relation_candidate_id`) e L (`suggested_gold_assertion_index`) sono **proposte**, non approvazioni.
- Le colonne M, N, O sono soggetto, predicato, oggetto ricostruiti direttamente dal Gold definitivo della Week 4a usando gli ID delle entitÃ .
- La colonna P Ã¨ lo `assertion_status` (`ASSERTED` / `HEDGED` / `NEGATED`) della **stessa annotazione Gold**.
- La colonna Q riporta la **frase originale del Gold**. La colonna I contiene la **frase del modello**.
- Le colonne Râ€“S contengono il tipo di suggerimento e il motivo per cui serve cautela.
- I dati Gold sono letti dai file giÃ  installati in `outputs/week5/pilot3-event-coverage-v1/inputs/`, senza editarli.
- Se K e L sono vuote, questo Ã¨ un suggerimento `NO_MATCH`, **non un obbligo**: controlla i fatti e, se trovi un'alternativa valida nel Gold, puoi scegliere un altro ID con lo stesso report. Il programma verifica la validitÃ .

### Riepilogo delle 11 righe giÃ  precompilate con riferimenti leggibili

| N. | Predizione estratta | Suggerimento Gold | Avvertenza |
|---:|---|---|---|
| 1 | G09 `APT36 â€” delivers â€” Crimson RAT` | Nessun match diretto individuato | PuÃ² essere supportata dalla fonte e avere comunque `NO_MATCH` nel Gold |
| 2 | G09 `Crimson RAT â€” connects to â€” hardcoded C&C IP addresses` | Nessun match diretto | Non confondere con le relazioni Gold su altri payload/IoC |
| 3 | G11 `APT15 â€” also known as â€” Ke3chang` | `G11-RC0001`, indice `1` | Controlla la frase della fonte |
| 4 | G11 `APT15 â€” also known as â€” Mirage` | `G11-RC0002`, indice `1` | Controlla la frase della fonte |
| 5 | G11 `APT15 â€” also known as â€” Vixen Panda` | `G11-RC0003`, indice `1` **solo per confronto** | Il Gold ha **un'unica entitÃ  â€œVixen Panda GREFâ€**, non â€œVixen Pandaâ€ isolato |
| 6 | G11 `APT15 â€” also known as â€” GREF` | `G11-RC0003`, indice `1` **solo per confronto** | Stessa annotazione Gold della riga 5; **non assegnarla due volte** |
| 7 | G11 `APT15 â€” also known as â€” Playful Dragon` | `G11-RC0004`, indice `1` | Corrispondenza diretta proposta |
| 8 | G11 `RoyalCli â€” evolution of â€” BS2005` | `G11-RC0017`, indice `1` | Gold `HEDGED`: *appears to be*. Per la tripla senza hedge, generalmente `MODALITY_NOT_REPRESENTED` |
| 9 | G11 `APT15 â€” required to create â€” batch scripts` | Nessun match diretto | Il Gold `G11-RC0042` Ã¨ una **negazione riferita a RoyalDNS**: non copiarlo per questa tripla |
| 10 | G11 `APT15 â€” uses â€” Mimikatz` | `G11-RC0046`, indice `1` | Corrispondenza diretta proposta |
| 11 | G11 `APT15 â€” uses â€” DNS based backdoor` | `G11-RC0047`, indice `1` **da verificare** | Nel testo l'espressione rimanda a RoyalDNS. Attenzione: `G11-RC0112` (uso di RoyalDNS) Ã¨ **giÃ  associato a una delle 20 predizioni precedenti**. Evita duplicazioni della stessa unitÃ  di valutazione |

**Nota metodologica:** il Gold puÃ² contenere piÃ¹ asserzioni sul medesimo fatto in evidenze diverse. Il matcher impedisce il riuso dello stesso **ID+indice** e segnala le corrispondenze potenzialmente duplicate. Questo Ã¨ un confronto *closed-world* tra asserzioni, non una deduplicazione semantica di fatti nÃ© una F1 â€œstrictâ€ ufficiale.

### Esempio completo

Per la riga `APT15 â€” also known as â€” Ke3chang`, confronta la colonna I (predizione) con le colonne Mâ€“Q (Gold). Se confermi:

- T: `MATCH`
- U: `G11-RC0001`
- V: `1`
- W: **vuoto** (`ASSERTED`)
- X: `Matteo`
- Y: `L'entitÃ  APT15 Ã¨ presentata con l'alias Ke3chang sia nella predizione sia nell'asserzione Gold, con lo stesso verso.`

Per `APT36 â€” delivers â€” Crimson RAT`, se non individui un Gold comparabile:

- T: `NO_MATCH`
- U, V e W: **vuote**
- X: `Matteo`
- Y: `La fonte sostiene l'estrazione, ma il Gold G09 non presenta una relazione equivalente per questo soggetto, predicato e oggetto.`

Se non sei certo di una riga, scegli `UNCERTAIN` e motivala: il programma non calcolerÃ  una F1 provvisoria come se la decisione fosse definitiva.

## Solo quando hai terminato la revisione

Salva **lo stesso CSV** nel percorso originale, senza cambiare intestazioni, colonne Aâ€“S, separatore o codifica, quindi esegui **soltanto**:

```powershell
python src/week5_g09g11_pair_extension.py --score
```

Non rieseguire `--run` per rigenerare o sostituire il CSV: lo script comunque lo protegge e non lo sovrascrive, ma non serve.

Se le 11 decisioni sono definitive, lo script verifica tutti gli abbinamenti uno-a-uno, il report, i duplicati rispetto ai 20 match precedenti e la modalitÃ  `HEDGED`. Solo allora esporta:

- `outputs/week5/pilot3-g09g11-pair-extension-v1/results/scores_after_11_pair_decisions.json`
- `outputs/week5/pilot3-g09g11-pair-extension-v1/results/new_approved_gold_pairs_11_scope.csv`

La metrica mantiene invariato il confronto precedente (`17`, `29` predizioni) e aggiunge la terza versione sperimentale (`40` predizioni: 29 precedenti piÃ¹ 11 approvate rispetto alla fonte). **Il Cancello 4 resta `NOT_ASSESSED`**: 3 report, 169 Gold, soli `ENTITY_RELATION`, non le 57 argomentazioni evento, e nessun benchmark indipendente sui 25 report.

Se lo script segnala un errore, invia l'output PowerShell; se lo score riesce, invia il JSON.
