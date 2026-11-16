# Diario operativo â€” Comandi PowerShell e script eseguiti
## Tesi Magistrale â€” Knowledge Graph CTI text-first, LLM-native

**Stato del documento:** ricostruzione della **Week 4 (pilot gold) e Week 4b (predicate canonicalization)**, con risultati fino al **13 novembre 2026** e verifica del perimetro al **14 novembre 2026**.
**Scopo:** documentare in maniera riproducibile il lavoro effettuato dopo la Week 3, mantenendo lo stesso approccio del diario `COMANDI_POWERSHELL_E_SCRIPT_TESI_WEEK1.md`:

- comandi PowerShell noti dalle conversazioni;
- script Python e file di configurazione identificati;
- input e output effettivi;
- marker e risultati numerici disponibili;
- versioni pilota, correzioni e decisioni metodologiche;
- distinzione fra **comandi eseguiti/documentati**, **comandi suggeriti per riprodurre/verificare** e **passaggi non ricostruibili**.

---

# 0. Convenzioni

## 0.1 Root del progetto

Come nel diario della Week 1, i comandi sono riferiti alla root:

```powershell
D:
cd "D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter"
Get-Location
```

Struttura di riferimento (le directory possono avere contenuti aggiuntivi):

```text
cti-kg-thesis-starter/
â”œâ”€â”€ corpus/
â”œâ”€â”€ src/
â”œâ”€â”€ configs/
â”œâ”€â”€ outputs/
â”‚   â””â”€â”€ week4/
â”‚       â”œâ”€â”€ annotations/
â”‚       â””â”€â”€ week4b/
â”œâ”€â”€ gold/
â”œâ”€â”€ docs/
â”œâ”€â”€ scripts/
â”œâ”€â”€ tests/
â”œâ”€â”€ .env
â”œâ”€â”€ requirements.txt
â””â”€â”€ requirements-lock.txt
```

## 0.2 Ambiente virtuale e controllo versioni

Comandi operativi giÃ  adottati nel repository:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
python --version
Get-Command python
```

Controlli Git e dipendenze:

```powershell
git status
python -m pip --version
```

**Da eseguire solo se le dipendenze sono state effettivamente modificate e si vuole aggiornare il lock:**

```powershell
python -m pip freeze > requirements-lock.txt
```

## 0.3 Regole operative

```text
- Conservare il corpus e le evidenze congelate.
- Preservare gli input/output dei diversi run.
- Non considerare le proposte LLM come merge approvati.
- Non modificare Neo4j durante i soli esperimenti di annotation,
  embedding, clustering, review e canonicalization.
- Non confondere 'cohesive cluster' con 'canonicalizzazione approvata'.
- Distinguere sempre dati GOLD, PROPOSAL, REVIEWED e FROZEN.
```

**Legenda dei comandi in questo diario:**

| Etichetta | Significato |
|---|---|
| **ESEGUITO / RISULTATO DOCUMENTATO** | La conversazione conserva l'esecuzione o il relativo output. |
| **COMANDO DOCUMENTATO** | La sintassi del comando Ã¨ presente nel lavoro precedente, ma qui non sempre Ã¨ disponibile il log completo della console. |
| **VERIFICA / REPLAY** | Comando utile per controllare o riprodurre; non viene dichiarato come giÃ  eseguito. |
| **NON RECUPERABILE** | Il dettaglio non Ã¨ disponibile: non Ã¨ sostituito con un nome inventato. |

---

# 1. WEEK 4 â€” Preparazione del pilot gold G09, G11, G24

## 1.1 Scelta dei report pilota

Sono stati selezionati tre report identificati come:

```text
G09
G11
G24
```

Obiettivo: predisporre un *gold standard* su un campione controllato, con annotazione umana indipendente, evidenze testuali tracciabili e protocollo di accordo inter-annotatore.

La sorgente autorevole Ã¨ stata ricostruita usando il `Report.text` derivato dai **chunk congelati della Week 3**, nel layer `week3-evidence-graph-v1`.

Vincoli applicati:

- non usare snapshot derivati come sostituti dell'evidenza autorevole;
- preservare report, testo e riferimenti necessari alla provenance;
- **zero** chiamate Azure in questa fase di setup;
- **zero** scritture nel grafo Neo4j.

## 1.2 Script per il setup del pilot

Script identificato:

```text
src/week4_setup_pilot3_v1.py
```

Config identificata:

```text
configs/week4_pilot3_v1.yaml
```

**Comando di replay da controllare rispetto all'argparse locale:**

```powershell
python src\week4_setup_pilot3_v1.py --help
```

### A cosa serve

- costruisce il pilot dei tre report;
- usa il testo autorevole ottenuto dai chunk frozen;
- predispone le evidenze per preannotazione e successiva revisione umana;
- non esegue ancora il riconoscimento automatico GLiNER.

**Marker documentato:**

```text
WEEK4_PILOT3_V1_READY
```

**Esito:** pilot G09/G11/G24 pronto.

---

# 2. WEEK 4 â€” Preannotazione con GLiNER

## 2.1 Script, configurazione, modello

Script:

```text
src/week4_gliner_pilot_preannotate_v1.py
```

Config:

```text
configs/week4_gliner_pilot_preannotation_v1.yaml
```

Modello e parametri effettivamente registrati:

```text
model           = urchade/gliner_medium-v2.1
threshold       = 0.30
window_chars    = 1800
overlap_chars   = 250
```

**Comando documentato:**

```powershell
python src\week4_gliner_pilot_preannotate_v1.py --config configs\week4_gliner_pilot_preannotation_v1.yaml
```

### A cosa serve

Individua menzioni candidate da sottoporre agli annotatori umani. GLiNER agisce come generatore di **proposte**, non come annotatore autorevole.

**Regole fondamentali:**

1. Nessuna menzione viene accettata automaticamente solo perchÃ© riconosciuta dal modello.
2. Nessuna relazione viene preannotata automaticamente in questa fase.
3. I label semantici interni non vengono mostrati agli annotatori.
4. I file di audit interni non vengono inclusi nei pacchetti consegnati agli annotatori.
5. Gli annotatori possono introdurre menzioni aggiuntive non segnalate da GLiNER.

## 2.2 Output

Directory:

```text
outputs/week4/annotations/pilot_v1/gliner_preannotations_v1/
```

File principali:

```text
G09_proposals_untyped.json
G11_proposals_untyped.json
G24_proposals_untyped.json
```

Sono stati generati anche file di audit interni, distinti dagli output annotator-facing.

### Risultato ottenuto

| Report | Proposte GLiNER |
|---|---:|
| G09 | 126 |
| G11 | 107 |
| G24 | 159 |
| **Totale** | **392** |

**Marker documentato:**

```text
WEEK4_GLINER_PILOT3_PREANNOTATION_OK
```

> I 392 elementi sono **proposte**, non il numero di entitÃ  gold approvate.

---

# 3. WEEK 4 â€” Protocollo di annotazione umana A/B

## 3.1 Separazione delle postazioni

Il pilot Ã¨ stato progettato per **due annotatori indipendenti**, A e B:

```text
Annotator_A/
Annotator_B/
```

I due annotatori ricevono lo stesso materiale candidato, ma producono revisioni separate. Non devono vedere prima della consegna le decisioni dell'altro annotatore, nÃ© gli audit semantici interni del sistema.

Obiettivi:

- validare o rifiutare le proposte;
- aggiungere menzioni mancanti;
- misurare l'accordo sulle decisioni;
- eseguire arbitraggio solo dopo la raccolta indipendente.

## 3.2 Revisione v1 â†’ v1.1 delle guidelines

Nel corso della Week 4 Ã¨ stata necessaria una correzione del protocollo iniziale per definire **esattamente** gli universi di candidati su cui calcolare l'accordo.

Il protocollo v1.1 ha introdotto due fasi per le entitÃ :

```text
E1 = revisione delle proposte di base GLiNER
E2 = revisione dei supplementi inseriti dagli esseri umani
```

Universo finale delle entitÃ :

```text
U_E = GLINER_BASE âˆª HUMAN_SUPPLEMENT
```

Le decisioni, sulle candidate congelate, devono usare stati coerenti:

```text
UNREVIEWED  -> PRESENT
UNREVIEWED  -> ABSENT
```

La completezza dell'annotazione viene confermata esplicitamente, per esempio con il flag documentato:

```text
entity_review_complete = true
```

La v1.1 ha inoltre previsto:

- esclusione delle menzioni generiche o di scaffolding in base a regole condivise;
- deduplicazione secondo span esatti;
- correzione di aspetti del JSON Schema;
- salvataggio degli hash degli universi candidati;
- separazione netta tra annotazione di entitÃ  e annotazione delle relazioni;
- nessun Îº calcolato su universi diversi per i due annotatori.

## 3.3 Creazione pacchetti Entity E1

Script noto:

```text
src/week4_build_entity_e1_packages_v1_1.py
```

**Comando documentato per la costruzione dei pacchetti:**

```powershell
python src\week4_build_entity_e1_packages_v1_1.py
```

**Marker previsto/documentato nel workflow:**

```text
WEEK4_PILOT_V1_1_ENTITY_E1_PACKAGES_READY
```

Output:

```text
outputs/week4/annotations/pilot_v1_1/packages/entity_E1/
```

Artefatti:

```text
ZIP distinto per Annotator A
ZIP distinto per Annotator B
package_receipt.json
```

I nomi letterali dei due ZIP A/B non sono recuperabili in modo sufficientemente affidabile: **non sono inventati**.

### A cosa serve

Creare postazioni indipendenti con materiale di base condiviso, senza importare automaticamente giudizi, tipi semantici interni o relazioni.

---

# 4. WEEK 4 â€” Misurazione dell'accordo Entity, fallimento iniziale e correzione

## 4.1 Prima misura dell'accordo

Una prima tornata Entity E1/E2 ha prodotto:

```text
N = 446 candidate
both PRESENT = 254
A-only PRESENT = 6
B-only PRESENT = 164
both ABSENT = 22
Îº_entity pooled â‰ˆ 0.108
```

**Esito:** Gate 3 Entity **FAIL** rispetto alla soglia prevista:

```text
Îº_entity >= 0.70
```

La situazione non era da considerare un gold set giÃ  affidabile. In particolare i 170 disaccordi (6 + 164) richiedevano analisi e riallineamento.

## 4.2 Diagnostica dei disaccordi

Categorie considerate nella revisione delle guidelines:

- scaffolding / framing testuale;
- concetti generici;
- anafore;
- organizzazioni sorgente / publisher;
- artefatti tecnici;
- entitÃ  nominate;
- policy sui confini degli span.

Questa correzione **non** corrisponde a una modifica del modello GLiNER: riguarda il criterio umano e la definizione dell'universo valutato.

## 4.3 Risultato della revisione finale

Nelle attivitÃ  successive la qualitÃ  dell'accordo Ã¨ migliorata:

```text
N = 448 candidate
Îº_entity pooled = 0.8992
Disaccordi pre-arbitraggio = 22
Gate 3 Entity = PASS
```

Dopo arbitraggio e freeze del gold Entity:

```text
PRESENT = 259
ABSENT  = 189
TOTALE  = 448
```

Hash del gold Entity congelato:

```text
bf6a62ec5b441dfa4039d84fc378e325fd2ca4d5290fa089a6c39f3c60698056
```

**Attenzione:** Îº Ã¨ una misura dell'accordo fra annotazioni indipendenti, mentre 259/189 Ã¨ la composizione del dataset **dopo** la risoluzione finale dei casi. Non ricavare Îº dai soli conteggi post-arbitraggio.

## 4.4 Script e comandi della fase di arbitraggio

La traccia disponibile conferma risultati, pacchetti e freeze, ma **non** permette di riportare con certezza i nomi letterali di tutti gli script di import E2, calcolo Îº, arbitraggio e freeze Entity.

**Controlli di replay utili (non attribuiti all'esecuzione storica):**

```powershell
Get-ChildItem .\src\ -File -Filter "week4*" | Sort-Object Name | Select-Object Name
Get-ChildItem .\outputs\week4\annotations\ -Recurse -File |
  Where-Object { $_.Name -match 'entity|gold|agreement|adjudication|receipt' } |
  Select-Object FullName
```

Non utilizzare i risultati v1 (Îºâ‰ˆ0.108) come il gold Entity autorevole.

---

# 5. WEEK 4 â€” Relazioni R1, accordo e freeze gold

## 5.1 Sequenza metodologica

La fase Relation R1 Ã¨ stata avviata **dopo** la stabilizzazione delle menzioni Entity.

Universo delle relazioni:

```text
U_R = insieme congelato di candidate relation
      su coppie non ordinate di mention condivise
      nella stessa unitÃ  di evidenza
```

I due annotatori valutano le stesse candidate e non devono generare universi diversi da usare direttamente in Îº.

## 5.2 Candidati Relation per report

```text
G09 = 108
G11 = 230
G24 = 153
-----------
N   = 491 candidate relation
```

Misura registrata:

```text
Îº_relation pooled = 0.8160395962
Disaccordi = 38
Gate 3 Relation = PASS
```

La soglia di riferimento era:

```text
Îº_relation >= 0.70
```

## 5.3 Arbitraggio e freeze delle relazioni

Dopo la revisione dei casi controversi, il gold Relation finale Ã¨ stato congelato con:

```text
Relation candidates = 491
PRESENT             = 166
ABSENT              = 325
Final assertions    = 169
Distinct predicates = 77
```

Hash del gold Relation congelato:

```text
0e2ee83e7cdb3557634b9c96283bfd5574371597f926cc4ba54737f02741929b
```

**Marker documentato:**

```text
WEEK4_FINAL_GOLD_RELATION_V1_2_FROZEN
```

L'artefatto analitico di R1 menzionato nelle conversazioni era:

```text
week4-relation-r1-final-analysis.zip
```

> **Non confondere** i 166 candidati PRESENT con le 169 assertion finali: sono conteggi di unitÃ  differenti. La conversione in assertion puÃ² produrre piÃ¹ elementi da una stessa decisione annotativa.

## 5.4 Cronologia delle decisioni

- E1/E2 iniziale: accordo insufficiente.
- Protocollo rivisto; accordo Entity misurato nuovamente e approvato.
- Gold Entity congelato.
- Universo R1 costruito e consegnato per revisione indipendente.
- Îº Relation soddisfacente (0.8160), con 38 disaccordi.
- Arbitraggio e gold Relation finale congelato.

**NON RECUPERABILE:** l'elenco completo degli script shell effettivamente lanciati per R1 e per il suo freeze. La sequenza sopra Ã¨ documentata dai risultati, non ricostruita mediante comandi immaginari.

---

# 6. WEEK 4b â€” Nuovo perimetro: predicate canonicalization

## 6.1 Obiettivo della fase

La Week 4b tratta i **predicati estratti liberamente**, cioÃ¨ le espressioni linguistiche delle relazioni prodotte dalla pipeline text-first, cercando **candidate di equivalenza** senza imporre un'ontologia STIX a priori.

I due universi elaborati sono distinti:

```text
ENTITY_RELATIONS
EVENT_ARGUMENTS
```

Esempi del tipo di problema da affrontare:

```text
uses
is used by
leverages
includes technique
```

Espressioni apparentemente simili non sono necessariamente semanticamente equivalenti: possono differire per direzione, argomenti, livello di generalitÃ  o contesto.

**Regola invariabile:** l'embedding, il clustering, un responso `EQUIVALENT` o una label `COHESIVE` **non autorizzano da soli** la fusione di predicati nel grafo.

## 6.2 Input congelati STEP 1â€“3

Directory:

```text
outputs/week4/week4b/week4b-embedding-input-v1/
```

File:

```text
embedding_requests_entity_relations_v1.csv
embedding_requests_event_arguments_v1.csv
```

Conteggi:

```text
Raw predicates                  = 33046
Embedding requests              = 33044
  - entity_relations            = 12689
  - event_arguments             = 20355
```

**Marker documentato:**

```text
WEEK4B_EMBEDDING_INPUT_V1_FROZEN
```

Hash registrato per l'input congelato:

```text
39d6dac984742186bda6c1a0ab9f71ca93f72edb6960ab5bcebf825db0f2c729
```

---

# 7. WEEK 4b â€” Embedding pilot Azure

## 7.1 Deployment

Configurazione del modello registrata:

```text
Azure deployment/model = text-embedding-3-large
Vector dimensions      = 3072
Deployment type        = Standard
Deployment status      = Succeeded
```

La configurazione di quota discussa era:

```text
120000 TPM
720 RPM
```

## 7.2 Script

```text
src/week4b_embedding_pilot.py
```

**Comando di ispezione disponibile:**

```powershell
python src\week4b_embedding_pilot.py --help
```

Il pilot prevedeva il controllo `--check-only`; la stringa completa del run pilota non Ã¨ recuperabile letteralmente.

### Problema corretto

Il pilot ha richiesto una correzione dell'input da `predicate_normalized` al campo **`embedding_text`**. I vettori finali devono essere coerenti con il testo effettivamente selezionato per il task.

### Risultati

```text
ENTITY_RELATIONS: 5 vettori
EVENT_ARGUMENTS:  5 vettori
Totale:          10 vettori
Dimensioni:      3072
Token pilot:     13
Esito:           PASS
```

Output:

```text
outputs/week4/week4b/week4b-embedding-pilot-v1/
```

---

# 8. WEEK 4b â€” Embedding full con checkpoint e resume

## 8.1 Script

```text
src/week4b_embedding_full.py
```

Output:

```text
outputs/week4/week4b/week4b-embedding-full-v1/
```

Config tecnica registrata:

```text
batch size = 64 per universo
model      = text-embedding-3-large
dimension  = 3072
```

Il nome di un eventuale YAML per questo script non Ã¨ documentato con certezza.

## 8.2 Comandi documentati per la sequenza di esecuzione

Controllo preliminare:

```powershell
python src/week4b_embedding_full.py --check-only
```

Primo batch e verifica della possibilitÃ  di resume:

```powershell
python src/week4b_embedding_full.py --max-new-batches 1
```

Run completo/ripresa:

```powershell
python src/week4b_embedding_full.py
```

Verifica finale:

```powershell
python src/week4b_embedding_full.py --verify-only
```

### A cosa serve

- esegue gli embedding in batch;
- evita di perdere avanzamento in caso di interruzione;
- consente un resume usando checkpoint;
- verifica dimensione, copertura e integritÃ  dei vettori;
- mantiene gli universi Entity Relations ed Event Arguments separati.

## 8.3 Risultato ottenuto

```text
entity_relations = 12689 embedding
 event_arguments = 20355 embedding
                ---------------
TOTALE           = 33044 embedding
Dimensioni       = 3072
Esito full       = completato e verificato
```

**Non** confondere un embedding riuscito con un predicato canonico accettato: questa fase produce rappresentazioni numeriche e non decisioni di merge.

---
# 9. WEEK 4b â€” Preflight degli embedding prima del clustering

## 9.1 Dipendenze

File installazione noto:

```text
requirements-week4b-clustering.txt
```

**Comando documentato:**

```powershell
python -m pip install -r requirements-week4b-clustering.txt
```

## 9.2 Script

```text
src/week4b_clustering_preflight.py
```

**Comandi documentati:**

```powershell
python src/week4b_clustering_preflight.py --check-only
python src/week4b_clustering_preflight.py
```

Output:

```text
outputs/week4/week4b/week4b-clustering-preflight-v1/
```

### A cosa serve

Verifica gli artefatti full del passaggio precedente **prima** di applicare il clustering:

- conteggi delle righe nei due universi;
- numero di dimensioni dei vettori;
- dati per la ricerca dei vicini;
- unicitÃ  dei testi normalizzati/casefold;
- corrispondenza e integritÃ  degli SHA-256;
- assenza di richieste Azure nella fase locale di validazione.

## 9.3 Risultato documentato

```text
ENTITY_RELATIONS = 12689 embedding
EVENT_ARGUMENTS  = 20355 embedding
Dimensioni       = 3072
Neighbors        = 192
Distinct casefold entity_relations = 12637
Distinct casefold event_arguments  = 20319
SHA-256          = PASS
Azure calls      = 0 in preflight
```

La differenza fra numero di embedding e numero di testi casefold distinti non deve essere risolta con merge automatici: indica solo la presenza di possibili ripetizioni nelle forme testuali normalizzate.

---

# 10. WEEK 4b â€” Clustering candidates: installazione e test

## 10.1 Dipendenze dello STEP 11B

File noto:

```text
requirements-week4b-clustering-step11b.txt
```

**Comandi documentati:**

```powershell
python -m pip install -r requirements-week4b-clustering-step11b.txt
python -m unittest discover -s tests -p "test_week4b_clustering_candidates.py" -v
```

## 10.2 Script

```text
src/week4b_clustering_candidates.py
```

**Comandi documentati:**

```powershell
python src/week4b_clustering_candidates.py --check-only
python src/week4b_clustering_candidates.py --pilot
```

Output pilota:

```text
outputs/week4/week4b/week4b-clustering-candidates-v1/pilot/
```

### A cosa serve

Produce **gruppi di candidati** usando similaritÃ  vettoriale e clustering, senza decidere che i predicati appartengano effettivamente allo stesso significato.

I gruppi sono un meccanismo per ridurre il numero di confronti da affidare alle successive valutazioni semantiche.

---

# 11. WEEK 4b â€” Pilot del clustering e audit semantico

## 11.1 Configurazione e volumi del pilot

```text
Pilot input: 800 record ENTITY_RELATIONS
Pilot input: 800 record EVENT_ARGUMENTS
Totale:       1600 record
```

Risultati:

| Universo | Gruppi candidati | Non assegnati |
|---|---:|---:|
| Entity Relations | 25 | 569 (71,1%) |
| Event Arguments | 24 | 493 (61,6%) |
| **Totale** | **49** | **1.062** |

Assegnati a gruppi:

```text
ENTITY_RELATIONS = 231
EVENT_ARGUMENTS  = 307
TOTALE           = 538
```

## 11.2 Esame qualitativo

L'audit ha mostrato che gruppi con elevata similaritÃ  potevano contenere **predicati non equivalenti**. Esempi discussi:

```text
used by            != includes technique
object replaced    != phase
```

Ãˆ stato rilevato il limite metodologico di un controllo basato sulla sola similaritÃ  dei centroidi (nel pilot era stato discusso un valore 0.97): alta vicinanza del centro di due insiemi **non** garantisce equivalenza semantica di tutti i membri.

### Decisione

**Non approvare immediatamente il `--full`** con la configurazione pilota; prima eseguire controlli di significato, verso della relazione e omogeneitÃ  interna.

---

# 12. WEEK 4b â€” STEP 11F: prima revisione LLM-assisted

## 12.1 Script e configurazione

Script:

```text
src/week4b_step11f_llm_assisted.py
```

Config:

```text
configs/week4b_step11f_llm_review_v1.yaml
```

Deployment Azure utilizzato:

```text
cti-gpt41mini-standard
```

**Comando documentato:**

```powershell
python src/week4b_step11f_llm_assisted.py --pilot
```

Output:

```text
outputs/week4/week4b/week4b-llm-assisted-review-v1/
```

### A cosa serve

Valuta se i predicati candidati rappresentano davvero lo stesso concetto oppure differiscono per contenuto, verso o grado di specificitÃ .

Le possibili decisioni semantiche sono:

```text
EQUIVALENT
DIFFERENT
INVERSE
UNCERTAIN
```

Una valutazione di gruppo puÃ² restituire:

```text
SPLIT_REQUIRED
```

Nessuna classificazione produce un merge automatico.

## 12.2 Pilot STEP 11F v1

Risultati:

```text
Gruppi processati = 3 / 49
Membri esaminati  = 45 / 538
Group status      = SPLIT_REQUIRED (3/3)
```

Distribuzione delle decisioni sui 45 elementi:

```text
EQUIVALENT = 6
DIFFERENT  = 30
INVERSE    = 1
UNCERTAIN  = 8
```

Di 6 equivalenze segnalate, 3 erano autocorrispondenze; diverse equivalenze non identiche avevano bisogno di riesame.

### Problemi emersi

- un predicato puÃ² essere sottotipo o caso particolare di un altro, senza esserne sinonimo;
- l'inversione di verso non equivale a un'etichetta sinonima;
- predicati multilingui richiedono verifica specifica;
- cluster eterogenei non possono ricevere un unico nome canonico;
- il medesimo testo puÃ² essere confrontato con sÃ© stesso, gonfiando il conteggio delle equivalenze.

Casi di controllo discussi:

```text
ERQ-06645 : has ownership stakes in  -> owned by
ERQ-07985 : is owned and controlled by -> owned by
EAQ-20236: testo cinese
EAQ-00752: accessed network
```

Questi identificativi sono **casi di revisione**, non merge convalidati.

---

# 13. WEEK 4b â€” STEP 11F.1: calibrazione delle decisioni

## 13.1 Obiettivo

Correggere la tendenza della v1 a classificare come sinonimi predicati semanticamente diversi.

La revisione ha richiesto una definizione piÃ¹ restrittiva di `EQUIVALENT`:

```text
EQUIVALENT richiede equivalenza bidirezionale di significato,
non solo pertinenza tematica o somiglianza lessicale.
```

Aspetti introdotti nella calibrazione:

- distinzione fra sinonimia e generalizzazione/specializzazione;
- controllo della direzione soggetto-oggetto;
- cautela con predicati in lingue diverse;
- nessuna proposta di canonical name unico per cluster misti;
- valutazione di casi di test prioritari (16 test di calibrazione documentati).

## 13.2 Confronto v1 / v2

Lo stesso insieme di 45 predicati Ã¨ stato riesaminato.

| Decisione | v1 | v2 |
|---|---:|---:|
| EQUIVALENT | 6 | 5 |
| DIFFERENT | 30 | 39 |
| INVERSE | 1 | 0 |
| UNCERTAIN | 8 | 1 |
| **Totale** | **45** | **45** |

```text
10/45 decisioni cambiate
- 8 UNCERTAIN -> DIFFERENT
- 1 EQUIVALENT -> DIFFERENT
- 1 INVERSE   -> UNCERTAIN
```

I tre gruppi risultano ancora:

```text
SPLIT_REQUIRED = 3 / 3
```

Restavano due equivalenze non-identiche particolarmente importanti da verificare:

```text
ERQ-06645
ERQ-07985
```

### Stato dei comandi

Ãˆ documentato il confronto v1/v2 e il risultato, ma **non** il comando letterale di lancio della calibrazione v2. Non si assume che `--pilot` includa automaticamente la selezione della configurazione v2: controllare lo script/versione usati nel repository.

---

# 14. WEEK 4b â€” STEP 11F.2: espansione sui gruppi prioritari

Ãˆ stato poi valutato un insieme di 15 gruppi prioritari.

### Risultati documentati

```text
Gruppi completati = 15 / 15
Membri valutati   = 261 / 538

DIFFERENT         = 229
EQUIVALENT        = 27
INVERSE           = 1
UNCERTAIN         = 4
```

Tra i risultati erano presenti **12 equivalenze non identiche da verificare**, non utilizzabili come autorizzazione a fondere immediatamente i nodi.

### Decisione

La revisione LLM si mantiene come **supporto al giudizio**, non come operazione irreversibile di canonicalizzazione.

**NON RECUPERABILE:** la command line esatta del run completo dello STEP 11F.2 e il nome letterale di ogni suo CSV. Sono invece certi script-base, area output e statistiche sopra riportate.

---

# 15. WEEK 4b â€” Clustering full: configurazione finale congelata

## 15.1 Decisione metodologica

Dopo l'audit semantico si Ã¨ consolidata una configurazione di clustering piÃ¹ prudente:

```text
Clustering algorithm = HDBSCAN
cluster_selection_method = leaf
min_cluster_size = 3
min_samples = 3
PCA components = 24
Centroid linkage = complete
Centroid similarity = cosine
Centroid threshold = 0.995
```

La similaritÃ  0.995 Ã¨ associata al criterio di collegamento dei centroidi in quella configurazione: **non** rappresenta una soglia di equivalenza semantica accettata.

## 15.2 Script e output

Script di clustering giÃ  identificato:

```text
src/week4b_clustering_candidates.py
```

Directory full:

```text
outputs/week4/week4b/week4b-clustering-candidates-v1/full/
```

**Comando di replay da confermare sull'interfaccia della versione locale:**

```powershell
python src/week4b_clustering_candidates.py --help
```

L'esecuzione full Ã¨ documentata dai risultati; non Ã¨ possibile garantire che la riga letterale contenesse esattamente `--full` senza controllare la revisione dello script.

## 15.3 Risultato full

| Universo | Embedding | Gruppi candidati | Assegnati | Noise/non assegnati |
|---|---:|---:|---:|---:|
| Entity Relations | 12.689 | 768 | 3.942 | 8.747 |
| Event Arguments | 20.355 | 1.075 | 5.680 | 14.675 |
| **Totale** | **33.044** | **1.843** | **9.622** | **23.422** |

Copertura:

```text
9622 / 33044 = 29.12%
```

### Interpretazione corretta

- **1.843** Ã¨ il numero di gruppi candidati, non di predicati canonici approvati.
- **9.622** Ã¨ il numero di elementi assegnati a gruppi.
- **23.422** elementi sono rimasti noise, senza accettazione in un gruppo candidato.
- Nessun merge automatico Ã¨ approvato a questo punto.

---

# 16. WEEK 4b â€” Workspace di canonicalizzazione e preparazione definizioni

## 16.1 Cartella di lavoro

Output documentato:

```text
outputs/week4/week4b/week4b-canonicalization-workspace-v1/
```

Obiettivo: esaminare i **1.843** cluster, mantenendo disponibili proposte, membri, evidenze e possibilitÃ  di correzione prima di qualsiasi freeze.

## 16.2 Preparazione definizioni

Ãˆ documentato un controllo:

```text
--prepare-definitions -> PASS
```

**NON RECUPERABILE:** il nome letterale dello script di quel comando `--prepare-definitions`. Non si deve attribuire il flag a uno script arbitrario.

Numero di elementi del workspace:

```text
Gruppi = 1843
Membri = 9622
```

Il workspace non sostituisce gli input raw, gli embedding o il clustering full; conserva una **vista di lavoro** per le revisioni.

---

# 17. WEEK 4b â€” STEP 09: primo pilot LLM delle definizioni

## 17.1 Script

```text
src/week4b_step09_llm_definitions.py
```

Contesto del pilot:

```text
1843 gruppi totali disponibili
9622 membri assegnati
33044 embedding
4 gruppi fissati per la prima prova
```

## 17.2 Errore incontrato

Il gruppo:

```text
entity_relations / P000038
30 membri
```

ha restituito:

```text
SPLIT_REQUIRED
```

Il validatore ha poi interrotto l'esecuzione perchÃ© richiedeva un valore/indicatore coerente con il gruppo non unificabile:

```text
NO_UNIFIED_CANONICAL_PREDICATE
```

### Stato dell'esecuzione fallita

Erano disponibili:

```text
checkpoints/
file JSON intermedi
```

**Non** erano stati prodotti i CSV finali di quella esecuzione, quindi l'assenza dei CSV non andava interpretata come un risultato zero.

## 17.3 Hotfix e ripresa da checkpoint

Il pilot Ã¨ stato ripreso senza ripetere inutilmente il lavoro giÃ  fatto. Sono documentate tre nuove chiamate per:

```text
P000155 -> SPLIT_REQUIRED
P000044 -> SPLIT_REQUIRED
P000209 -> SPLIT_REQUIRED
```

Dopo la correzione:

```text
Gruppi elaborati = 4 / 1843
Membri           = 120 / 9622
Tutti i 4 gruppi = SPLIT_REQUIRED
```

**Lettura metodologica:** Ã¨ necessario preservare il risultato negativo dell'LLM. Se il gruppo va spezzato, il formato validato non deve forzare l'invenzione di un nome canonico condiviso.

## 17.4 Cronologia script

Questo STEP 09 Ã¨ un pilot/approccio precedente, da mantenere nello storico. L'elaborazione full successiva viene documentata separatamente con lo script `week4b_full_canonicalization.py`.

---

# 18. WEEK 4b â€” Canonicalizzazione full con raccolta delle evidenze

## 18.1 Script autorevole del run full

```text
src/week4b_full_canonicalization.py
```

Deployment Azure documentato:

```text
cti-gpt41mini-standard
```

Output:

```text
outputs/week4/week4b/week4b-full-canonicalization-v1/
```

## 18.2 Sequenza CLI del workflow

I comandi documentati per l'interfaccia dello script sono:

**Check-only (verifica/replay):**

```powershell
python src/week4b_full_canonicalization.py --check-only
```

**Preparazione (verifica/replay):**

```powershell
python src/week4b_full_canonicalization.py --prepare
```

**Recupero evidenze â€” esecuzione confermata:**

```powershell
python src/week4b_full_canonicalization.py --fetch-evidence
```

**Primo test LLM limitato â€” esecuzione confermata:**

```powershell
python src/week4b_full_canonicalization.py --run-llm --limit 10
```

**Report (interfaccia documentata):**

```powershell
python src/week4b_full_canonicalization.py --report
```

**Run su tutti i gruppi â€” completamento confermato:**

```powershell
python src/week4b_full_canonicalization.py --run-llm --all
```

## 18.3 Risultato di `--fetch-evidence`

```text
Raw predicates            = 33046
Embedded predicates       = 33044
Candidate groups          = 1843
Members resolved          = 9622 / 9622
Evidence sentences        = 12254
Evidence assertions       = 87850
Gate 2                    = PASS
```

### A cosa serve

Lo script recupera evidenze collegate ai predicati candidati, necessarie per chiedere all'LLM un giudizio **contestualizzato**. Il solo testo del predicato o la sola distanza degli embedding non sono sufficienti a dimostrare equivalenza.

**Vincolo:** questa fase Ã¨ di lettura e preparazione; non aggiorna Neo4j.

## 18.4 Primo run LLM limitato: errore

Durante:

```powershell
python src/week4b_full_canonicalization.py --run-llm --limit 10
```

si Ã¨ presentato nuovamente un errore di validazione su una risposta `SPLIT_REQUIRED`. In quel run non era confermato un checkpoint valido per il punto di arresto.

### Correzione

Il validatore/payload Ã¨ stato corretto per rappresentare in maniera coerente un cluster che **non** ammette un predicato canonico unitario. Dopo la correzione la pipeline Ã¨ stata ripresa e completata.

**Non** si deve descrivere il primo tentativo fallito come un run full completato.

---

# 19. WEEK 4b â€” Esito di tutte le valutazioni LLM

## 19.1 Completamento

Il full run delle valutazioni su 1.843 gruppi Ã¨ documentato come completato:

```text
Gruppi elaborati = 1843 / 1843
```

Distribuzione:

| Valutazione gruppo | Numero |
|---|---:|
| SPLIT_REQUIRED | 1.429 |
| COHESIVE | 372 |
| UNRESOLVED | 42 |
| **Totale** | **1.843** |

### Significato

- `SPLIT_REQUIRED`: il gruppo di candidati non rappresenta un'unica relazione omogenea.
- `COHESIVE`: il gruppo appare coerente al giudizio LLM, ma **non** Ã¨ un merge giÃ  approvato.
- `UNRESOLVED`: evidenza insufficiente o decisione non affidabile, da lasciare aperta.

## 19.2 Registro iniziale delle proposte

Sono stati prodotti:

```text
Proposed units = 29522
Raw predicates = 33046
Raw / proposed â‰ˆ 1.1194x
```

QA-held:

```text
Subgroups in hold = 41
Members in hold   = 139
```

**Importante:** questo valore di compressione Ã¨ **un conteggio di proposte** e non corrisponde a una riduzione del database Neo4j giÃ  applicata.

---

# 20. WEEK 4b â€” Revisione umana delle proposte prioritarie

## 20.1 Decisioni firmate

Ãˆ stata eseguita una revisione di 35 decisioni su proposte prioritarie.

File di export citato nelle conversazioni:

```text
priority_review_decisions-export.csv
```

Classi di decisione:

```text
REJECT_AS_PROPOSED  = 20
HOLD_TYPED_REVIEW   = 6
CANDIDATE_FOR_MERGE = 9
------------------------
TOTAL               = 35
```

Interpretazione:

- **20** proposte respinte nella forma corrente;
- **6** proposte sospese per revisione tipizzata;
- **9** proposte considerate **candidate**, non fusioni autorizzate.

In totale:

```text
REJECT + HOLD = 26
Approved semantic merges = 0
```

## 20.2 Principio di tracciabilitÃ

Il registro deve conservare le decisioni esplicite, comprese quelle negative e sospese. In particolare, una proposta `CANDIDATE_FOR_MERGE` **non** deve essere tradotta automaticamente in una modifica dei nodi o delle relazioni di Neo4j.

---

# 21. WEEK 4b â€” Consolidamento delle proposte revisionate

## 21.1 Script

```text
src/week4b_consolidate_reviewed_proposals.py
```

Test individuato:

```text
src/test_week4b_consolidate_reviewed_proposals.py
```

**Comandi eseguiti/documentati:**

```powershell
python src/test_week4b_consolidate_reviewed_proposals.py
python src/week4b_consolidate_reviewed_proposals.py --check-only
```

## 21.2 Risultato dei test

```text
Tests = 16 / 16 OK
```

## 21.3 Risultato del controllo di consolidamento

```text
Raw predicates       = 33046
Review decisions     = 35
Proposals examined   = 1814
Units before review  = 29522
Units after review   = 29654
Difference           = +132 units
New ratio            = 1.11438592x
Approved merges      = 0
```

### PerchÃ© aumentano le unitÃ ?

Dopo il rifiuto o lo scorporo di proposte di raggruppamento, alcune candidate prima considerate insieme tornano a essere rappresentate separatamente. Ãˆ quindi possibile che il numero di unitÃ  **aumenti** da 29.522 a 29.654.

**Nota:** l'esecuzione `--check-only` non produce scritture applicative al grafo.

---

# 22. WEEK 4b â€” Freeze del registro di proposte revisionate

## 22.1 Baseline congelata

Directory:

```text
outputs/week4/week4b/week4b-reviewed-freeze-v1/
```

Archivio di consegna menzionato:

```text
Week4b_Freeze_Registro_Proposte_Revisionate_2026-11-13.zip
```

Contenuto del package descritto nelle conversazioni:

```text
freeze_receipt.json
freeze_report.md
manifest con hash SHA-256
reviewed mapping
reviewed proposal register
review decisions
metriche di consolidamento
```

**Stato:** pacchetto di freeze preparato come baseline sperimentale; non Ã¨ un set di merge semanticamente approvati.

## 22.2 Script di verifica

```text
src/test_week4b_freeze_reviewed_proposals.py
src/week4b_freeze_reviewed_proposals.py
```

**Comandi documentati per la verifica, da rieseguire in locale:**

```powershell
python src/test_week4b_freeze_reviewed_proposals.py
python src/week4b_freeze_reviewed_proposals.py --verify
```

Marker di verifica atteso:

```text
FREEZE VERIFY PASS
```

> Il package risulta predisposto e i comandi di verifica sono stati indicati nella conversazione. Non Ã¨ recuperato un log conclusivo sufficiente a garantire che **questi due specifici comandi** siano stati entrambi eseguiti e abbiano prodotto il marker. La verifica va quindi ripetuta prima di considerarla attestata da questo diario.

## 22.3 Distinzione fondamentale

```text
GOLD Entity / GOLD Relation:
    riferimento umano validato per la valutazione

WEEK4b REVIEWED FREEZE:
    registro sperimentale delle proposte e delle review

NEO4J CANONICAL MERGE:
    NON APPLICATO
```

Nessuna parte del freeze va presentata come una riscrittura giÃ  effettuata del Knowledge Graph.

---

# 23. Stato di Neo4j e confini della Week 4

Alla chiusura del lavoro ricostruito:

```text
Neo4j: baseline Week 3 / Week 4a invariata
Week 4b: artefatti sperimentali prodotti e congelati
Merged predicates applicati nel grafo: 0
```

La Week 4b non ha eseguito una canonicalizzazione distruttiva del database; ha generato **proposte candidate**, le ha sottoposte a controlli LLM e a revisione umana ed ha prodotto un registro di freeze.

**Non includere nello stato finale Week 4** test e valutazioni successivi della Week 5: sono un ciclo di lavoro distinto e richiedono un proprio diario.

---

# 24. Tabella riassuntiva degli script Week 4 e Week 4b

| Script / file | Fase | Funzione | Stato della traccia |
|---|---|---|---|
| `src/week4_setup_pilot3_v1.py` | Week 4 | Setup G09/G11/G24 da evidence frozen | Esecuzione e marker noti; CLI completa non recuperata |
| `configs/week4_pilot3_v1.yaml` | Week 4 | Config pilot | File identificato |
| `src/week4_gliner_pilot_preannotate_v1.py` | Week 4 | Preannotazione GLiNER | Comando ed esito noti |
| `configs/week4_gliner_pilot_preannotation_v1.yaml` | Week 4 | Parametri GLiNER | File identificato |
| `src/week4_build_entity_e1_packages_v1_1.py` | Week 4 | Pacchetti Entity E1 A/B | Comando documentato |
| `src/week4b_embedding_pilot.py` | Week 4b | Pilot embedding Azure | Script e risultato noti |
| `src/week4b_embedding_full.py` | Week 4b | Embedding full, checkpoint e verify | Sequenza CLI nota |
| `src/week4b_clustering_preflight.py` | Week 4b | Verifica integritÃ  embedding | Comandi ed esiti noti |
| `src/week4b_clustering_candidates.py` | Week 4b | Candidati HDBSCAN pilot/full | Pilot CLI e risultati full noti |
| `src/week4b_step11f_llm_assisted.py` | Week 4b | Giudizio semantico pilot | CLI del pilot nota |
| `configs/week4b_step11f_llm_review_v1.yaml` | Week 4b | Config review LLM | File identificato |
| `src/week4b_step09_llm_definitions.py` | Week 4b | Pilot definizioni | Script e bug noti |
| `src/week4b_full_canonicalization.py` | Week 4b | Full evidence + LLM decisions | Sequenza CLI nota, run completato |
| `src/week4b_consolidate_reviewed_proposals.py` | Week 4b | Applica review al registro delle proposte | `--check-only` e metriche noti |
| `src/test_week4b_consolidate_reviewed_proposals.py` | Week 4b | Test consolidamento | 16/16 OK |
| `src/week4b_freeze_reviewed_proposals.py` | Week 4b | Verifica freeze | Comando di verifica documentato, log finale da confermare |
| `src/test_week4b_freeze_reviewed_proposals.py` | Week 4b | Test freeze | Comando di verifica documentato, log finale da confermare |

---

# 25. Output autorevoli da conservare

## 25.1 Pilot annotazioni

```text
outputs/week4/annotations/pilot_v1/gliner_preannotations_v1/
outputs/week4/annotations/pilot_v1_1/packages/entity_E1/
```

## 25.2 Gold Entity e Relation

Conservare **gli effettivi file di freeze presenti nel repository**, verificandone gli hash prima di procedere con valutazioni successive:

```text
Entity gold: 448 candidate; 259 PRESENT / 189 ABSENT
SHA-256: bf6a62ec5b441dfa4039d84fc378e325fd2ca4d5290fa089a6c39f3c60698056

Relation gold: 491 candidate; 166 PRESENT / 325 ABSENT
SHA-256: 0e2ee83e7cdb3557634b9c96283bfd5574371597f926cc4ba54737f02741929b
```

I path esatti dei **singoli** file gold finali non sono stati recuperati in questa ricostruzione; non vengono sostituiti con nomi immaginati.

## 25.3 Week 4b â€” input, vettori, clustering

```text
outputs/week4/week4b/week4b-embedding-input-v1/
outputs/week4/week4b/week4b-embedding-pilot-v1/
outputs/week4/week4b/week4b-embedding-full-v1/
outputs/week4/week4b/week4b-clustering-preflight-v1/
outputs/week4/week4b/week4b-clustering-candidates-v1/pilot/
outputs/week4/week4b/week4b-clustering-candidates-v1/full/
```

## 25.4 Week 4b â€” review e freeze

```text
outputs/week4/week4b/week4b-llm-assisted-review-v1/
outputs/week4/week4b/week4b-canonicalization-workspace-v1/
outputs/week4/week4b/week4b-full-canonicalization-v1/
outputs/week4/week4b/week4b-reviewed-freeze-v1/
```

---

# 26. Comandi PowerShell utili per controllare il repository

> **Questa sezione contiene controlli di verifica e replay**, non una dichiarazione che siano stati tutti digitati nelle chat originali.

## 26.1 Controllo della root

```powershell
Get-Location
Test-Path .\src
Test-Path .\configs
Test-Path .\outputs\week4
```

## 26.2 Lista degli script coinvolti

```powershell
Get-ChildItem .\src\ -File -Filter "week4*.py" |
  Sort-Object Name |
  Select-Object Name
```

## 26.3 Lista delle cartelle Week 4b

```powershell
Get-ChildItem .\outputs\week4\week4b -Directory |
  Sort-Object Name |
  Select-Object Name
```

## 26.4 Verificare che gli input frozen esistano

```powershell
Test-Path .\outputs\week4\week4b\week4b-embedding-input-v1\embedding_requests_entity_relations_v1.csv
Test-Path .\outputs\week4\week4b\week4b-embedding-input-v1\embedding_requests_event_arguments_v1.csv
```

## 26.5 Contare le righe degli embedding requests

```powershell
$base = ".\outputs\week4\week4b\week4b-embedding-input-v1"
$er = Import-Csv (Join-Path $base "embedding_requests_entity_relations_v1.csv")
$ea = Import-Csv (Join-Path $base "embedding_requests_event_arguments_v1.csv")
"entity_relations=$($er.Count)"
"event_arguments=$($ea.Count)"
"totale=$($er.Count + $ea.Count)"
```

Valori attesi:

```text
entity_relations=12689
event_arguments=20355
totale=33044
```

## 26.6 Individuare output recenti

```powershell
Get-ChildItem .\outputs\week4 -Recurse -File |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 30 FullName, LastWriteTime, Length
```

## 26.7 Individuare receipt e report di freeze

```powershell
Get-ChildItem .\outputs\week4 -Recurse -File |
  Where-Object { $_.Name -match 'freeze|receipt|report|manifest|decision' } |
  Select-Object FullName
```

## 26.8 Calcolare hash di un artefatto effettivo

```powershell
# Sostituire con il PERCORSO REALE dell'artefatto da controllare.
# Non calcolare l'hash dell'intera directory come se fosse un singolo file.
Get-FileHash -Algorithm SHA256 -LiteralPath "PERCORSO_REALE_DEL_FILE"
```

## 26.9 Controllo checkpoint JSON

```powershell
Get-ChildItem .\outputs\week4\week4b -Recurse -File -Include *.json |
  Where-Object { $_.FullName -match 'checkpoint' } |
  Select-Object FullName
```

## 26.10 Test e verifica baseline revisione

```powershell
python src/test_week4b_consolidate_reviewed_proposals.py
python src/week4b_consolidate_reviewed_proposals.py --check-only
python src/test_week4b_freeze_reviewed_proposals.py
python src/week4b_freeze_reviewed_proposals.py --verify
```

## 26.11 Git

```powershell
git status
git diff --stat
git log -5 --oneline
```

**Non** eseguire un `git add .` cieco: controllare che `.env`, token, API key, zip interni di annotatori e file esclusi dal versionamento non siano staged.

---

# 27. Marker e stati effettivamente incontrati

| Marker / stato | Significato |
|---|---|
| `WEEK4_PILOT3_V1_READY` | Pilot G09/G11/G24 predisposto |
| `WEEK4_GLINER_PILOT3_PREANNOTATION_OK` | Preannotazione GLiNER conclusa |
| `WEEK4_PILOT_V1_1_ENTITY_E1_PACKAGES_READY` | Pacchetti annotazione Entity E1 pronti nel workflow |
| `Gate 3 Entity = FAIL` | Prima tornata Îºâ‰ˆ0.108 |
| `Gate 3 Entity = PASS` | Îº_entity finale â‰ˆ0.8992 |
| `Gate 3 Relation = PASS` | Îº_relation â‰ˆ0.8160 |
| `WEEK4_FINAL_GOLD_RELATION_V1_2_FROZEN` | Gold Relation congelato |
| `WEEK4B_EMBEDDING_INPUT_V1_FROZEN` | Input embedding congelati |
| `--prepare-definitions = PASS` | Preparazione definizioni del workspace riuscita |
| `Gate 2 = PASS` | Evidenze full recuperate |
| `FREEZE VERIFY PASS` | Marker **atteso** per la verifica locale del freeze; non attestato da log di esecuzione recuperato |

---

# 28. Quadro riepilogativo dei risultati

| Passaggio | Dato finale | Stato |
|---|---|---|
| G09/G11/G24 | 3 report pilota | Pronti |
| GLiNER | 392 proposte | Preannotazione completata |
| Entity agreement prima prova | Îºâ‰ˆ0.108 su 446 candidati | FAIL storico |
| Entity agreement rivisto | Îºâ‰ˆ0.8992 su 448 candidati | PASS |
| Gold Entity | 259 PRESENT / 189 ABSENT | Congelato |
| Relation agreement | Îºâ‰ˆ0.8160 su 491 candidati | PASS |
| Gold Relation | 166 PRESENT / 325 ABSENT; 169 assertion | Congelato |
| Predicati raw | 33.046 | Input di riferimento |
| Embedding requests | 33.044 | Congelati |
| Embedding full | 33.044 Ã— 3.072 | Completati |
| Clustering full | 1.843 gruppi, 9.622 assegnati | Proposte, non merge |
| Review LLM full | 1.429 SPLIT; 372 COHESIVE; 42 UNRESOLVED | Completata |
| Registro prima revisione | 29.522 unitÃ  | Proposte |
| Review firmate | 35 (20 REJECT, 6 HOLD, 9 CANDIDATE) | Raccolte |
| Registro dopo revisione | 29.654 unitÃ ; ratio 1.11438592x | Consolidato in check-only |
| Merge semanticamente approvati | **0** | Non applicati |
| Neo4j | Baseline invariata | Nessuna canonicalizzazione scritta |

---

# 29. Decisioni scientifiche da mantenere nella tesi

1. **Schema-free, text-first:** le relazioni iniziali emergono dai report, senza imporre all'estrazione un'ontologia chiusa STIX.
2. **Provenance:** il testo autorevole della Week 3 rimane la fonte per il pilot; le proposte GLiNER non sostituiscono le evidenze.
3. **Human-in-the-loop:** due annotatori indipendenti e criteri condivisi prima dell'arbitraggio.
4. **Gold reproducible:** universo di annotazione congelato, hash registrati e Îº calcolato prima dell'arbitraggio.
5. **Candidate â‰  equivalence:** similaritÃ  embedding, assegnazione HDBSCAN e accordo apparente dei centroidi non dimostrano sinonimia.
6. **Direzione e granularitÃ  contano:** `INVERSE`, sottotipo e sinonimo devono restare concetti separati.
7. **No destructive merge:** i risultati LLM non devono modificare il layer delle evidenze o il grafo in modo irreversibile.
8. **Conservazione degli esiti negativi:** `SPLIT_REQUIRED`, `UNRESOLVED`, `REJECT_AS_PROPOSED` e `HOLD_TYPED_REVIEW` sono risultati importanti, non eccezioni da nascondere.
9. **Freeze non Ã¨ applicazione:** il registro revisionato di Week 4b Ã¨ una baseline sperimentale e non costituisce una nuova versione canonica del KG giÃ  installata su Neo4j.

---

# 30. Informazioni da verificare prima di considerare il diario un transcript completo

Questa ricostruzione Ã¨ fedele ai risultati recuperabili, ma alcune righe sono documentate dal risultato di esecuzione anzichÃ© dalla command line letterale. Per un audit definitivo del repository locale restano da recuperare:

- l'esatto comando iniziale di `week4_setup_pilot3_v1.py`;
- i nomi di tutti gli script intermedi di import E2, Îº Entity, arbitraggio e freeze Gold;
- i comandi e file precisi usati per R1 e il freeze delle relazioni;
- il comando letterale della calibrazione STEP 11F.1 e del run prioritario STEP 11F.2;
- il comando del full clustering nella revisione definitiva dello script;
- il file e lo script che esponevano `--prepare-definitions`;
- l'esecuzione testuale dei comandi finali `test_week4b_freeze_reviewed_proposals.py` e `week4b_freeze_reviewed_proposals.py --verify`;
- gli hash SHA-256 dei **singoli** file di freeze finali della Week 4b, da leggere dal manifest effettivo.

**Questi elementi sono lacune di tracciamento, non prove che le attivitÃ  corrispondenti non siano state fatte.** Per integrarli senza introdurre errori, usare `git log`, la cronologia PowerShell e i `receipt`/manifest presenti nel repository, mantenendo fissi i risultati giÃ  verificati.

---

# 31. Conclusione operativa

Al termine della Week 4 e Week 4b:

```text
PILOT GOLD
  G09 / G11 / G24
  Entity gold:   448 candidate, 259 PRESENT, 189 ABSENT
  Relation gold: 491 candidate, 166 PRESENT, 325 ABSENT
  Agreement:     Entity Îºâ‰ˆ0.8992; Relation Îºâ‰ˆ0.8160

FULL PREDICATE CANONICALIZATION STUDY
  Raw predicate strings:        33046
  Embedded request records:     33044
  Full candidate groups:        1843
  Elements assigned to groups:  9622
  LLM decisions:                1843/1843 complete
  Reviewed proposals:           1814
  Signed review decisions:      35
  Revised proposed units:       29654
  Approved semantic merges:     0
  Neo4j writes for merges:      0
```

**Output principale:** un gold set pilota affidabile e una procedura sperimentale di proposta, revisione e freeze dei raggruppamenti di predicati. La fase ha prodotto conoscenza valutabile e artefatti riproducibili, **non** un Knowledge Graph giÃ  ricostruito con tutti i predicati semanticamente fusi.

---

*Fine del diario Week 4 / Week 4b. Week 5 e le successive valutazioni devono essere documentate separatamente.*
