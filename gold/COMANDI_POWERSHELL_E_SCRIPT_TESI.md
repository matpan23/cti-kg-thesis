# Diario operativo — Comandi PowerShell e script eseguiti
## Tesi Magistrale — Knowledge Graph CTI text-first, LLM-native

**Stato del documento:** aggiornato fino a **Week 1 — Finale**.  
**Scopo:** avere un unico file riproducibile con:
- i comandi PowerShell usati nel progetto;
- gli script Python eseguiti;
- il comando corretto per rieseguirli;
- lo scopo di ogni script;
- input, output e marker di successo;
- le correzioni/versioni intermedie che hanno portato alla pipeline attuale.

> Questo file descrive il lavoro effettivamente svolto nel progetto fino a questo punto.  
> Gli script superati da versioni successive sono mantenuti nella cronologia, ma viene indicato chiaramente quale output è oggi autorevole.

---

# 0. Convenzioni

## 0.1 Root del progetto

Tutti i comandi riportati di seguito vanno eseguiti dalla root del repository:
- Nel mio caso:
```powershell
D:
cd "D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter"
```

Controllo rapido:

```powershell
Get-Location
```

La struttura principale del progetto è:

```text
cti-kg-thesis-starter/
├── corpus/
├── src/
├── configs/
├── outputs/
├── gold/
├── notebooks/
├── docs/
├── scripts/
├── .env
├── .env.example
├── docker-compose.yml
├── requirements.txt 
└── requirements-lock.txt
```

## 0.2 Attivazione ambiente virtuale

Quando si apre una nuova PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

Per controllare quale Python è attivo:

```powershell
python --version
Get-Command python
```

## 0.3 Regola di riproducibilità

Dopo l'installazione o modifica delle dipendenze:

```powershell
pip freeze > requirements-lock.txt
```

Controllo Git:

```powershell
git status
```

La regola metodologica del progetto è:

```text
ogni esperimento -> config versionata + seed fisso + output persistente
```

Il seed usato negli esperimenti della Week 1 è:

```text
42
```

---

# 1. WEEK 0 — Ambiente e repository

## 1.1 Creazione del file `.env`

Comandi:

```powershell
Copy-Item .env.example .env
notepad .env
```

Nel file `.env` vengono configurati:

```text
NEO4J_URI
NEO4J_USER
NEO4J_PASSWORD

AZURE_OPENAI_ENDPOINT
AZURE_OPENAI_API_KEY
AZURE_OPENAI_DEPLOYMENT

AZURE_OPENAI_BATCH_DEPLOYMENT

OPEN_WEIGHT_MODEL_NAME
OPEN_WEIGHT_DEPLOYMENT_NAME
```

**Importante:** `.env` contiene segreti e non deve entrare in Git.

---

## 1.2 Controllo prerequisiti

Script:

```text
scripts/check_prereqs.ps1
```

Esecuzione:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\check_prereqs.ps1
```

Lo script esegue internamente:

```powershell
python --version
git --version
docker --version
docker info --format "Server Version: {{.ServerVersion}}"
```

### A cosa serve

Controlla che siano disponibili:

- Python;
- Git;
- Docker CLI;
- Docker Engine.

Marker atteso:

```text
PREREQUISITES_OK
```

---

## 1.3 Bootstrap dell'ambiente Python

Script:

```text
scripts/bootstrap_python.ps1
```

Esecuzione:

```powershell
.\scripts\bootstrap_python.ps1
```

Lo script esegue:

```powershell
python -m venv .venv
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python src/check_environment.py
```

### A cosa serve

Crea l'ambiente virtuale, installa le dipendenze della Week 0 e verifica le versioni.

Marker atteso:

```text
ENVIRONMENT_VERSION_CHECK_OK
```

---

## 1.4 Neo4j Community in Docker

Avvio:

```powershell
docker compose up -d neo4j
docker compose ps
```

Il file `docker-compose.yml` usa:

```text
image: neo4j:2026.07.1
container_name: cti-kg-neo4j
HTTP: 7474
Bolt: 7687
```

Browser Neo4j:

```text
http://localhost:7474
```

URI Bolt:

```text
bolt://localhost:7687
```

### Query Cypher manuale usata come smoke test

Nel Neo4j Browser:

```cypher
MERGE (n:Week0ManualTest {id: 'week0'})
SET n.message = 'Cypher OK'
RETURN n;
```

Comandi utili successivi:

```powershell
docker compose ps
docker compose logs neo4j
docker compose stop neo4j
docker compose start neo4j
```

---

## 1.5 Smoke test Python -> Neo4j

Script:

```text
src/neo4j_smoke.py
```

Esecuzione:

```powershell
.\.venv\Scripts\Activate.ps1
python src\neo4j_smoke.py
```

### A cosa serve

Verifica:

1. caricamento credenziali da `.env`;
2. connessione Bolt;
3. `MERGE` idempotente del nodo `Week0Smoke`;
4. query di ritorno dal database.

Marker atteso:

```text
NEO4J_SMOKE_OK
```

---

## 1.6 Smoke test Azure Structured Outputs

Script:

```text
src/structured_output_smoke.py
```

Esecuzione:

```powershell
python src\structured_output_smoke.py
```

### A cosa serve

Invia una frase CTI a un deployment Azure OpenAI e forza l'output in una struttura Pydantic:

```text
nome
tipo
```

Il campo `tipo` rimane libero e non usa un'ontologia imposta.

Frase di prova:

```text
APT28 deployed the HeadLace backdoor against European government organizations.
```

Marker atteso:

```text
STRUCTURED_OUTPUT_SMOKE_OK
```

### Stato Azure raggiunto

Nella Week 0 sono stati verificati deployment Standard e accesso Structured Outputs.  
Il Global Batch previsto dal piano non era disponibile con la quota della sottoscrizione e quindi non va descritto come configurato.

---

## 1.7 Freeze e primo commit Git

Comandi:

```powershell
pip freeze > requirements-lock.txt

git init
git add .
git status
git commit -m "week0: initialize reproducible thesis environment"
git rev-parse HEAD
```

Controllare sempre che `.env` non sia staged:

```powershell
git status
```

---

# 2. WEEK 1 — Corpus Panza: inventario ed exact dedup

## 2.1 Posizionamento del corpus raw

Archivio originale:

```text
corpus/source/reports-Panza.zip
```

Il file raw viene trattato come read-only.

Controllo:

```powershell
Test-Path corpus\source\reports-Panza.zip
```

---

## 2.2 Inventario corpus Panza

Script:

```text
src/week1_inventory.py
```

Config:

```text
configs/week1_inventory.yaml
```

Esecuzione:

```powershell
python src\week1_inventory.py --config configs\week1_inventory.yaml
```

Il parametro `--config` ha già come default lo stesso file, quindi funzionerebbe anche:

```powershell
python src\week1_inventory.py
```

### A cosa serve

Esegue:

- scansione di `reports-Panza.zip`;
- conteggio report;
- estrazione metadata disponibili;
- lunghezze;
- vendor;
- data;
- titolo;
- hash esatti;
- gruppi di duplicati byte-identici;
- selezione deterministica di 20 righe per revisione manuale metadata.

Output principale:

```text
outputs/week1/inventory/
```

Marker:

```text
WEEK1_INVENTORY_OK
```

### Risultato ottenuto

```text
99 directory report
98 report raw primari
1 report primario mancante
56 vendor
2 gruppi di exact duplicate
2 copie extra duplicate
96 report dopo exact dedup
```

Report senza primary raw:

```text
Aikido 982bed19-...
```

Decisione:

```text
non sostituire con artefatti derivati
```

---

## 2.3 Revisione manuale metadata — 20 report

File:

```text
outputs/week1/inventory/manual_metadata_review_20.csv
```

Colonne manuali:

```text
vendor_ok
title_ok
date_ok
```

Valori usati:

```text
YES
NO
UNCERTAIN
```

Risultato:

```text
vendor_ok = 20/20
title_ok = 9/20 
date_ok = 19/20
```

Questa attività è manuale e non richiede uno script aggiuntivo.

---

# 3. WEEK 1 — Panza near-duplicate detection

## 3.1 Script near duplicate

Script:

```text
src/week1_near_duplicates.py
```

Config:

```text
configs/week1_near_duplicates.yaml
```

Esecuzione:

```powershell
python src\week1_near_duplicates.py --config configs\week1_near_duplicates.yaml
```

Anche in questo caso il config è il default:

```powershell
python src\week1_near_duplicates.py
```

### A cosa serve

Dopo aver rimosso logicamente gli exact duplicate:

- normalizza il testo in memoria;
- NFKC;
- lowercase;
- tokenizzazione;
- costruisce shingle di 5 parole;
- usa MinHash con 128 permutazioni;
- seed 42;
- calcola anche Jaccard esatto tra le coppie;
- crea una coda manuale per i possibili near duplicate.

Soglie:

```text
candidate >= 0.60
likely    >= 0.80
strong    >= 0.90
```

Marker:

```text
WEEK1_NEAR_DUPLICATES_OK
```

Output:

```text
outputs/week1/near_duplicates/
```

### Risultato ottenuto

```text
96 report confrontati
4560 coppie
1 sola coppia candidata
max Jaccard ≈ 0.6819645733
0 likely
0 strong
```

La singola coppia è stata revisionata manualmente come duplicato.

Corpus Panza finale:

```text
95 report utilizzabili
```

---

# 4. Script IoC iniziale sul solo Panza — versione storica

Script preparato nella prima versione della Week 1:

```text
src/week1_ioc_extraction.py
```

Config:

```text
configs/week1_ioc_extraction.yaml
```

Esecuzione prevista:

```powershell
python src\week1_ioc_extraction.py
```

### A cosa serve

Applica `iocsearcher` al corpus Panza già ripulito da exact e near duplicate.

Produceva:

```text
cleaned_corpus_manifest.csv
duplicate_resolution_log.csv
ioc_matches.csv
ioc_unique.csv
ioc_type_counts.csv
report_ioc_counts.csv
manual_ioc_review_30.csv
summary.json
```

### Stato

Questa pipeline è stata **superata** dall'estrazione IoC successiva sul corpus combinato Panza + APTnotes.

L'output autorevole oggi è quello di:

```text
src/week1_combined_ioc_extraction.py
```

---

# 5. Gate 1 — necessità di espandere il corpus

Dopo la deduplica Panza:

```text
95 report
```

Il requisito del Gate 1 è:

```text
>= 300 report utilizzabili
```

Quindi è stata avviata l'espansione con APTnotes.

---

# 6. APTnotes — Step A V1: snapshot metadata e selezione

## 6.1 Script

```text
src/week1_aptnotes_prepare.py
```

Config:

```text
configs/week1_aptnotes.yaml
```

Esecuzione:

```powershell
python src\week1_aptnotes_prepare.py
```

### A cosa serve

- scarica `APTnotes.csv`;
- scarica `APTnotes.json`;
- salva e hash-a lo snapshot metadata;
- filtra artefatti chiaramente non-report;
- crea una selezione deterministica di 260 candidati;
- round-robin per source;
- priorità ai report recenti all'interno della stessa source;
- crea un sample manuale da 20 metadata.

Marker:

```text
WEEK1_APTNOTES_PREPARE_OK
```

Output:

```text
outputs/week1/aptnotes/
```

### Problema emerso

La prima versione trattava come fonti diverse varianti di case:

```text
Ahnlab / AhnLab
CISA / cisa
checkpoint / Checkpoint
```

Per questo la V1 è stata mantenuta ma non usata come selezione finale.

---

# 7. APTnotes — Step A2 V2: normalizzazione source

## 7.1 Script

```text
src/week1_aptnotes_prepare_v2.py
```

Config:

```text
configs/week1_aptnotes_v2.yaml
```

Esecuzione:

```powershell
python src\week1_aptnotes_prepare_v2.py
```

### A cosa serve

Corregge la selezione senza fare merge semantici aggressivi.

Normalizzazione:

```text
strip
collapse whitespace
casefold
```

Mantiene il valore raw originale.

Nuovo output:

```text
outputs/week1/aptnotes_v2/
```

Nuovo audit:

```text
aptnotes_source_variants.csv
```

Marker:

```text
WEEK1_APTNOTES_PREPARE_V2_OK
```

### Risultato ottenuto

```text
689 entry indice
688 eleggibili
1 esclusa
260 selezionate
185 source raw
168 source normalizzate
15 gruppi case-variant
tutte le 168 source rappresentate
anni 2006-2024
```

---

# 8. APTnotes — revisione manuale metadata V2

File autorevole:

```text
outputs/week1/aptnotes_v2/manual_aptnotes_metadata_review_20.csv
```

Colonne:

```text
source_ok
date_ok
title_ok
```

Valori:

```text
YES
NO
UNCERTAIN
```

Risultato:

```text
20/20 YES per source
20/20 YES per date
20/20 YES per title
```

---

# 9. APTnotes — Step B: download raw verificato SHA-1

## 9.1 Installazione dipendenze

```powershell
pip install -r requirements-week1-aptnotes-download.txt
pip freeze > requirements-lock.txt
```

Dipendenze principali:

```text
requests
beautifulsoup4
lxml
PyYAML
```

---

## 9.2 Smoke download — 5 report

Script:

```text
src/week1_aptnotes_download.py
```

Config smoke:

```text
configs/week1_aptnotes_download_smoke.yaml
```

Esecuzione:

```powershell
python src\week1_aptnotes_download.py --config configs\week1_aptnotes_download_smoke.yaml
```

### A cosa serve

Verifica prima su soli 5 file:

- accesso ai link Box;
- risoluzione download;
- download bytes;
- confronto SHA-1 con hash ufficiale APTnotes;
- salvataggio raw solo se l'hash coincide.

Marker:

```text
MANUAL_REVIEW_PREFLIGHT_OK
WEEK1_APTNOTES_DOWNLOAD_OK
```

Risultato:

```text
5/5 verificati
```

---

## 9.3 Full download — 260 report

Config:

```text
configs/week1_aptnotes_download_full.yaml
```

Esecuzione:

```powershell
python src\week1_aptnotes_download.py --config configs\week1_aptnotes_download_full.yaml
```

### A cosa serve

Scarica l'intera selezione dopo il successo dello smoke.

Raw:

```text
corpus/source/aptnotes/raw/<year>/
```

Output:

```text
outputs/week1/aptnotes_download/
```

File principali:

```text
download_manifest.csv
successful_reports.csv
failures.csv
summary.json
```

### Risultato ottenuto

```text
260 richiesti
260 successi verificati
0 fallimenti

6 EXISTING_VERIFIED
254 DOWNLOADED_VERIFIED
```

Regola:

```text
SHA1(downloaded bytes) == SHA1 pubblicato da APTnotes
```

---

# 10. APTnotes — Step C: PDF -> text snapshot

## 10.1 Installazione

```powershell
pip install -r requirements-week1-aptnotes-text.txt
pip freeze > requirements-lock.txt
```

Dipendenza principale:

```text
PyMuPDF
```

---

## 10.2 Script

```text
src/week1_aptnotes_text_extract.py
```

Config:

```text
configs/week1_aptnotes_text_extract.yaml
```

Esecuzione:

```powershell
python src\week1_aptnotes_text_extract.py --config configs\week1_aptnotes_text_extract.yaml
```

### A cosa serve

Per ogni documento APTnotes:

- deduplica preliminare per SHA-1 ufficiale;
- estrae il testo PDF con PyMuPDF;
- salva snapshot `.txt`;
- calcola SHA-256 del testo derivato;
- salva page count;
- salva offset di pagina;
- non applica OCR automaticamente;
- segnala PDF a basso contenuto testuale.

Separatore tra pagine:

```text
\n\f\n
```

Output:

```text
outputs/week1/aptnotes_text/
```

File principali:

```text
aptnotes_unique_document_manifest.csv
aptnotes_entry_text_manifest.csv
aptnotes_duplicate_sha1_groups.csv
aptnotes_page_offsets.csv
manual_text_quality_review.csv
summary.json
text/
```

### Risultato iniziale

```text
260 entry
259 documenti SHA-1 unici
1 gruppo exact duplicate
256 EXTRACTED_OK
2 UNSUPPORTED_FORMAT
1 REVIEW_REQUIRED_LOW_TEXT
```

---

# 11. APTnotes — Step C2: repair dei 3 casi problematici

## 11.1 Script

```text
src/week1_aptnotes_text_repair.py
```

Config:

```text
configs/week1_aptnotes_text_repair.yaml
```

Esecuzione:

```powershell
python src\week1_aptnotes_text_repair.py --config configs\week1_aptnotes_text_repair.yaml
```

### A cosa serve

Gestisce i tre documenti problematici:

1. file con nome che termina in `.0`, ma bytes realmente PDF;
2. secondo file `.0`, anch'esso PDF reale;
3. PDF Senate con pochissimo testo incorporato.

Per i `.0` viene controllata la firma PDF nei bytes.

Per il PDF Senate vengono prodotti diagnostici pagina per pagina senza OCR automatico.

Marker:

```text
WEEK1_APTNOTES_TEXT_REPAIR_OK
```

Output:

```text
outputs/week1/aptnotes_text_repair/
```

File:

```text
repair_manifest.csv
page_diagnostics.csv
recovered_page_offsets.csv
summary.json
text/
```

### Decisioni manuali

Due documenti recuperati:

```text
human_usable = YES
```

Documento Senate scannerizzato:

```text
human_usable = NO
```

Motivo:

```text
scanned PDF / OCR required
```

### Corpus APTnotes utilizzabile

```text
258 documenti testuali utilizzabili
```

---

# 12. Deduplica combinata Panza + APTnotes

Pre-dedup:

```text
Panza    95
APTnotes 258
Totale   353
```

## 12.1 Dipendenze

```powershell
pip install -r requirements-week1-combined-dedup.txt
pip freeze > requirements-lock.txt
```

Dipendenze:

```text
PyYAML
datasketch
numpy
PyMuPDF
```

---

## 12.2 Script principale

```text
src/week1_combined_dedup.py
```

Config:

```text
configs/week1_combined_dedup.yaml
```

Comando usato in tutte le iterazioni:

```powershell
python src\week1_combined_dedup.py --config configs\week1_combined_dedup.yaml
```

### A cosa serve

Combina i due corpora e rifà un controllo globale:

- exact duplicate cross-corpus;
- shingle 5 parole;
- MinHash 128;
- Jaccard;
- candidate >= 0.60;
- likely >= 0.80;
- strong >= 0.90;
- seed 42;
- nessun near duplicate rimosso senza revisione.

---

## 12.3 Cronologia V1 -> V6

Lo stesso comando è stato rieseguito dopo la sostituzione dello script/config con versioni corrette.

### V1

Prima implementazione della deduplica combinata.

### V2

Correzione di path Windows.

### V3

Ulteriore recupero/normalizzazione dei path storici.

### V4

Rigenerazione uniforme del testo APTnotes dai raw PDF.

### V5

Gestione di un PDF storico NERC con bytes HTML prima dell'header `%PDF`.

### V6 — versione autorevole

Il testo viene mantenuto in memoria per tutta la fase analitica, evitando di riaprire snapshot `.txt` con path problematici su Windows.

Config autorevole:

```text
experiment.id = week1-combined-dedup-v6
```

Regole V6:

```text
Panza: testo letto dal ZIP e mantenuto in memoria
APTnotes: testo rigenerato dal raw verificato e mantenuto in memoria
snapshot: comunque salvati e hashati per provenance
```

Marker:

```text
WEEK1_COMBINED_DEDUP_PREPARE_OK
```

### Risultato V6

```text
combined_pre_exact_reports = 353
combined_exact_duplicate_groups = 0
combined_exact_duplicate_extra_reports = 0
reports_after_combined_exact_dedup = 353

pairwise_comparisons = 62128
near_duplicate_candidate_pairs = 0
likely = 0
strong = 0

max Jaccard ≈ 0.5563703025
```

---

# 13. Finalizzazione deduplica combinata

Script:

```text
src/week1_combined_dedup_finalize.py
```

Esecuzione:

```powershell
python src\week1_combined_dedup_finalize.py --config configs\week1_combined_dedup.yaml
```

### A cosa serve

Legge:

```text
combined_exact_deduplicated_manifest.csv
manual_combined_near_duplicate_review.csv
```

e produce il corpus finale autorizzato per le fasi successive.

Marker:

```text
WEEK1_COMBINED_DEDUP_FINALIZE_OK
```

Output autorevole:

```text
outputs/week1/combined_dedup/final_cleaned_corpus_manifest.csv
```

Risultato:

```text
final_usable_reports_after_dedup = 353
report_count_pass = true
```

---

# 14. IoC deterministici sul corpus finale da 353 report

## 14.1 Installazione

```powershell
pip install -r requirements-week1-combined-ioc.txt
pip freeze > requirements-lock.txt
```

Dipendenze:

```text
iocsearcher==3.1.0
PyMuPDF>=1.28,<2
PyYAML
```

---

## 14.2 Smoke run — 6 report

Script:

```text
src/week1_combined_ioc_extraction.py
```

Config smoke:

```text
configs/week1_combined_ioc_smoke.yaml
```

Esecuzione:

```powershell
python src\week1_combined_ioc_extraction.py --config configs\week1_combined_ioc_smoke.yaml
```

### A cosa serve

Verifica la pipeline su:

```text
3 APTnotes
3 Panza
```

prima del full run.

Per ogni match salva:

```text
raw_value
normalized_value
start_offset
end_offset
defanged
context
```

Controllo fondamentale:

```text
text[start_offset:end_offset] == raw_value
```

Marker:

```text
WEEK1_COMBINED_IOC_EXTRACTION_OK
```

Risultato smoke:

```text
6 report
424 match totali
421 match CTI selezionati
299 type/value unici
offset failures = 0
```

---

## 14.3 Full run — 353 report

Config:

```text
configs/week1_combined_ioc_full.yaml
```

Esecuzione:

```powershell
python src\week1_combined_ioc_extraction.py --config configs\week1_combined_ioc_full.yaml
```

### A cosa serve

Esegue `iocsearcher` su tutto il corpus finale.

Tipi selezionati:

```text
url
fqdn
ip4
ip6
ip4Net
md5
sha1
sha256
email
cve
onionAddress
packageName
ttp
registry
arn
```

Output autorevole:

```text
outputs/week1/iocs/
```

File:

```text
ioc_matches.csv
ioc_unique_values.csv
ioc_type_counts.csv
report_ioc_counts.csv
manual_ioc_review_30.csv
summary.json
```

### Risultato full

```text
353/353 report processati
43155 match totali iocsearcher
41829 occorrenze CTI selezionate
26985 type/value distinti
345 report con almeno un match selezionato
offset_validation_failures = 0
```

---

# 15. Revisione manuale IoC — 30 campioni

File:

```text
outputs/week1/iocs/manual_ioc_review_30.csv
```

Colonne manuali:

```text
is_correct_type
is_correct_value
is_relevant_cti_observable
notes
```

Valori ammessi:

```text
YES
NO
UNCERTAIN
```

Interpretazione:

```text
is_correct_type
-> il tipo sintattico estratto è corretto?

is_correct_value
-> il valore è completo e correttamente delimitato?

is_relevant_cti_observable
-> è realmente rilevante nel contesto CTI del report?
```

Nota:

```text
offset_validation = PASS
```

significa solo che la substring coincide con gli offset, non che il valore sia semanticamente completo.

---

# 16. Summary automatico della revisione IoC

Script:

```text
src/week1_ioc_review_summary.py
```

Config:

```text
configs/week1_ioc_review_summary.yaml
```

Esecuzione:

```powershell
python src\week1_ioc_review_summary.py --config configs\week1_ioc_review_summary.yaml
```

### A cosa serve

Controlla:

- esattamente 30 righe;
- solo `YES / NO / UNCERTAIN`;
- calcola precision audit di tipo e valore;
- separa correttezza sintattica da rilevanza CTI;
- non interpreta questo audit come recall.

Marker:

```text
WEEK1_IOC_REVIEW_SUMMARY_OK
```

Output:

```text
outputs/week1/iocs_review/
├── summary.json
└── manual_ioc_review_by_type.csv
```

### Risultato ottenuto

```text
reviewed_rows = 30

is_correct_type:
YES 30
NO 0
UNCERTAIN 0

is_correct_value:
YES 28
NO 2
UNCERTAIN 0

is_relevant_cti_observable:
YES 26
NO 3
UNCERTAIN 1
```

Metriche principali:

```text
type precision = 100%
value precision = 93.33%
joint type + value correct = 93.33%
relevant CTI overall = 86.67%
joint all-three YES = 83.33%
```

---

# 17. Alias sources — MITRE ATT&CK + Malpedia — Step A

## 17.1 Installazione

```powershell
pip install -r requirements-week1-alias-sources.txt
pip freeze > requirements-lock.txt
```

Dipendenze:

```text
requests
PyYAML
```

---

## 17.2 Controlli input/script

Comandi usati:

```powershell
Test-Path src\week1_alias_sources_prepare.py
Test-Path configs\week1_alias_sources.yaml
Test-Path outputs\week1\combined_dedup\final_cleaned_corpus_manifest.csv
```

Atteso:

```text
True
True
True
```

---

## 17.3 Script

```text
src/week1_alias_sources_prepare.py
```

Config:

```text
configs/week1_alias_sources.yaml
```

Esecuzione:

```powershell
python src\week1_alias_sources_prepare.py --config configs\week1_alias_sources.yaml
```

### A cosa serve

Congela le due fonti esterne usate esclusivamente per verifica/ground truth:

### MITRE ATT&CK

Snapshot pin:

```text
Enterprise ATT&CK 19.1
```

Scarica:

```text
enterprise-attack-19.1.json
```

Tiene solo:

```text
intrusion-set attivi
non revoked
non deprecated
```

### Malpedia

Usa API pubblica:

```text
/api/get/version
/api/get/actors
```

Fallback previsto:

```text
/api/list/actors
/api/get/actor/<actor_id>
```

Salva i raw reference snapshot in:

```text
corpus/source/reference_aliases/
```

Output:

```text
outputs/week1/alias_sources/
├── mitre_actor_clusters.csv
├── malpedia_actor_clusters.csv
├── alias_inventory.csv
├── cross_source_exact_overlap.csv
└── summary.json
```

Marker:

```text
WEEK1_ALIAS_SOURCES_PREPARE_OK
```

### Risultato ottenuto

```text
MITRE:
174 active intrusion-set clusters
592 name alias rows

Malpedia:
version 26104
date 2026-08-24T09:04:50Z
1044 actor clusters
2527 alias rows totali
2440 name alias rows
87 MITRE identifier aliases

cross-source exact overlap rows = 542
```

---

# 18. Regola di non-contaminazione

Documento:

```text
docs/week1-non-contamination.md
```

Decisione fissata:

```text
OPTION A
```

Regola:

```text
MITRE/Malpedia alias lists
-> evaluation/reference only

NON
-> resolver input features
```

Questo evita di usare la stessa lista sia per aiutare il resolver sia per valutarlo.

---

# 19. Cross-vendor exact alias matching — Step B

## 19.1 Installazione

```powershell
pip install -r requirements-week1-cross-vendor.txt
pip freeze > requirements-lock.txt
```

Dipendenze:

```text
PyMuPDF
PyYAML
rapidfuzz
```

---

## 19.2 Controlli pre-run

Comandi:

```powershell
Test-Path outputs\week1\combined_dedup\final_cleaned_corpus_manifest.csv
Test-Path outputs\week1\alias_sources\alias_inventory.csv
Test-Path corpus\source\reports-Panza.zip
Test-Path src\week1_cross_vendor_exact_match.py
Test-Path configs\week1_cross_vendor.yaml
```

Tutti devono risultare:

```text
True
```

---

## 19.3 Script

```text
src/week1_cross_vendor_exact_match.py
```

Config:

```text
configs/week1_cross_vendor.yaml
```

Esecuzione:

```powershell
python src\week1_cross_vendor_exact_match.py --config configs\week1_cross_vendor.yaml
```

### A cosa serve

Costruisce una ground truth cross-source conservativa e poi cerca gli alias nei 353 report.

Pipeline:

```text
MITRE + Malpedia
      |
      v
reference clusters conservativi
      |
      v
alias umani eleggibili
      |
      v
exact case-insensitive matching
      |
      +--> coverage
      +--> cross-vendor density
      +--> entity x vendor matrix
      +--> trap cases
```

### Matching

Il Gate usa solo:

```text
exact case-insensitive
```

Non usa fuzzy matching per la copertura.

Boundary guard:

```text
APT1 non deve matchare dentro APT10
```

Alias troppo corti esclusi:

```text
minimum_alias_characters = 3
```

### Trap cases

Solo per regressione futura, non per il Gate:

```text
RapidFuzz ratio >= 85
```

Massimo:

```text
100 casi
```

Expected label:

```text
DISTINCT_FROM
```

Output:

```text
outputs/week1/cross_vendor/
├── reference_clusters.csv
├── reference_cluster_aliases.csv
├── reference_union_bridges.csv
├── ambiguous_reference_bridges.csv
├── ambiguous_final_aliases.csv
├── alias_matches.csv
├── cluster_attestation.csv
├── entity_vendor_matrix_long.csv
├── entity_vendor_matrix_wide.csv
├── publisher_normalization_audit.csv
├── trap_cases.csv
└── summary.json
```

Marker:

```text
WEEK1_CROSS_VENDOR_MATCH_OK
```

---

# 20. Risultato cross-vendor attuale

Risultato ottenuto:

```text
final_corpus_reports = 353

reference_clusters_total = 1040
eligible_name_aliases_for_matching = 2396
cross_source_union_bridges = 459
ambiguous_cross_source_bridges_not_unioned = 38
ambiguous_final_aliases_excluded = 63

exact_case_insensitive_occurrences = 9528
attested_reference_clusters = 292
multi_alias_attested_clusters = 118

coverage_multi_alias_over_all_reference_clusters ≈ 11.35%
coverage_multi_alias_over_attested_clusters ≈ 40.41%

clusters_with_at_least_2_canonical_vendors = 126

median_raw_publishers_per_attested_cluster = 1.0
median_canonical_vendors_per_attested_cluster = 1.0

median_canonical_vendors_per_multi_alias_cluster = 2.5

trap_cases = 100
```

Gate 1:

```text
report count:
353 >= 300
PASS

median vendor per attested cluster:
1.0 >= 2
FAIL / REVIEW REQUIRED
```

Stato stampato dallo script:

```text
FAIL_OR_REVIEW_REQUIRED
```

---

# 21. Controllo Vendor

Prima di dichiarare definitivamente fallito il secondo requisito del Gate 1 bisogna ispezionare:

```text
outputs/week1/cross_vendor/publisher_normalization_audit.csv
```

e, per controllo completo:

```text
outputs/week1/cross_vendor/cluster_attestation.csv
```

Scopo:

- verificare che due aziende diverse non siano state fuse come stesso vendor;
- verificare che lo stesso vendor non sia stato contato due volte con spelling/domain differenti;
- confermare che la mediana `1.0` sia reale.

Solo dopo questo audit:

```text
se mediana resta < 2
-> espandere ancora il corpus
-> CyberMonitor APT Campaign Collection oppure ORKL
-> ripetere dedup + cross-vendor Gate
```

Output:


```text
- il file publisher_normalization_audit.csv
- contiene 208 righe con i publisher
- ma ci sono sotto-normalizzazioni
- ovvero publisher scritti in modo diverso (Cyble/cyble, Mandiant/mandiant, Palo Alto/PaloAlto) ecc.
- Questo però non può salvare il Gate 1 e tende a gonfiare il numero di vendor

- GATE 1 — report count
- 353 >= 300
- PASS

- GATE 1 — cross-vendor density
- median distinct vendors = 1.0
- required >= 2
- FAIL

```
---

# 22. Espansione corpus con CyberMonitor - Step C

## 22.1 Installazione

```powershell
pip install -r requirements-week1-cross-vendor.txt
pip freeze > requirements-lock.txt
```

Dipendenze:

```text
PyYAML
```

---

## 22.2 Controlli pre-run

Comandi:

```powershell
Test-Path src\week1_cybermonitor_prepare.py
Test-Path configs\week1_cybermonitor_prepare.yaml
```

Tutti devono risultare:

```text
True
```

---

## 22.3 Script

```text
src/week1_cybermonitor_prepare.py
```

Config:

```text
configs/week1_cybermonitor_prepare.yaml
```

Esecuzione:

```powershell
python src\week1_cybermonitor_prepare.py --config configs\week1_cybermonitor_prepare.yaml
```

### A cosa serve

Non esegue il download di centinaia di PDF ma fa la preparazione del **corpus**

**Scarica e congela**
```text
corpus\source\cybermonitor\metadata\
├── index.csv
└── README.md
```
- legge tutti i report CyberMonitor;
- associa vendor e titolo dal README;
- elimina già prima del download i documenti identici ad APTnotes tramite SHA-1;
- elimina duplicati SHA-1 interni a CyberMonitor;
- scarta metadata ambigui;
- prepara una selezione fino a 700 report;
- usa round-robin per vendor, seed 42, senza usare MITRE/Malpedia per scegliere i documenti;
- crea di nuovo un campione manuale da 20 metadata.

Output:

```text
outputs\week1\cybermonitor_prepare\
├── cybermonitor_inventory.csv
├── cybermonitor_selected.csv
├── manual_cybermonitor_metadata_review_20.csv
├── vendor_distribution.csv
└── summary.json
```

Marker:

```text
WEEK1_CYBERMONITOR_PREPARE_OK
```

### Risultato ottenuto

```text
1582 righe CyberMonitor
1581 SHA-1 unici
1 duplicati interni
98 duplicate in APnotes per SHA-1
700 report selezionati
243 vendor
```

---

## 22.4 Revisione manuale metadata — 20 report

File:

```text
outputs/week1/cybermonitor_prepare/manual_cybermonitor_metadata_review_20.csv
```

Colonne manuali:

```text
vendor_ok
date_ok
title_ok
```

Valori usati:

```text
YES
NO
UNCERTAIN
```

Risultato:

```text
20/20 YES per vendor
19/20 YES per date
20/20 YES per title
```

---

## 22.5 Smoke download - 5 report

Script:

```text
src/week1_cybermonitor_download.py
```

Config:

```text
configs/week1_cybermonitor_download_smoke.yaml
```

Esecuzione:

```powershell
python src\week1_cybermonitor_download.py --config configs\week1_cybermonitor_download_smoke.yaml
```

### A cosa serve

Verifica prima su soli 5 file:

- accesso ai link Box;
- risoluzione download;
- download bytes;
- confronto SHA-1 con hash ufficiale CyberMonitor;
- salvataggio solo se hash coincide.

Marker:

```text
WEEK1_CYBERMONITOR_METADATA_REVIEW_OK
WEEK1_CYBERMONITOR_DOWNLOAD_OK
```

Risultato:

```text
5/5 verificati
```

## 22.6 Full download - 700 report

Config:

```text
configs\week1_cybermonitor_download_full.yaml
```

Esecuzione:

```text
python src\week1_cybermonitor_download.py --config configs\week1_cybermonitor_download_full.yaml
```

### A cosa serve 

Scarica l'intera selezione dopo il successo dello smoke.

Raw:

```text
corpus/source/cybermonitor/raw/<year>/
```

Output:

```text
outputs/week1/cybermonitor_download/
```

File principali:

```text
download_manifest.csv
successful_reports.csv
failures.csv
summary.json
```

### Risultato ottenuto

```text
700 richiesti
700 successi verificati
0 fallimenti

5 EXISTING_VERIFIED
695 DOWNLOADED_VERIFIED
```

Regola:

```text
SHA1(downloaded bytes) == SHA1 CyberMonitor
```
---

# 23. CyberMonitor: PDF -> text snapshot

Script

```text
src/week1_cybermonitor_text_extract.py
```

Config:

```text
configs/week1_cybermonitor_text_extract.yaml
```

Esecuzione:

```powershell
python src\week1_cybermonitor_text_extract.py --config configs\week1_cybermonitor_text_extract.yaml
```

## A cosa serve

Per ogni documento CyberMonitor:

- deduplica preliminare per SHA-1 ufficiale;
- estrae il testo PDF con PyMuPDF;
- salva snapshot `.txt`;
- calcola SHA-256 del testo derivato;
- salva page count;
- salva offset di pagina;
- non applica OCR automaticamente;
- segnala PDF a basso contenuto testuale.

Separatore tra pagine:

```text
\n\f\n
```

Output:

```text
outputs/week1/cybermonitor_text/
```

File principali:

```text
cybermonitor_text_manifest.csv
cybermonitor_page_offsets.csv
manual_text_quality_review.csv
summary.json
text/
```

## Risultato iniziale

```text
700 entry
692 EXTRACTED_OK
2 REVIEW_REQUIRED_SPARSE_TEXT
6 REVIEW_REQUIRED_LOW_TEXT
0 EXTRACTION ERROR
```
---

## 23.1 Revisione manuale qualità testo

I documenti CyberMonitor segnalati automaticamente sono stati sottoposti a
revisione manuale:

```text
EXTRACTED_OK                = 692
REVIEW_REQUIRED_SPARSE_TEXT = 2
REVIEW_REQUIRED_LOW_TEXT    = 6
```
Gli 8 documenti segnalati non sono stati inclusi nel corpus testuale utilizzabile per la deduplica espansa.

---

# 24. Deduplica combinata Panza + APTnotes + CyberMonitor

Pre-dedup:

```text
Panza    95
APTnotes 258
CyberMonitor 700
Totale   1053
```

Nota:

```text
1053 = report disponibili prima del controllo di qualità testuale
1045 = report realmente utilizzabili in input alla deduplica espansa

differenza = 8 report CyberMonitor esclusi dopo la text-quality review
```


## 24.1 Script principale

```text
src/week1_expanded_combined_dedup.py
```

Config:

```text
configs/week1_expanded_combined_dedup.yaml
```

Comando usato in tutte le iterazioni:

```powershell
python src\week1_expanded_combined_dedup.py --config configs\week1_expanded_combined_dedup.yaml
```

### A cosa serve

Combina i tre corpora e rifà un controllo globale:

- exact duplicate cross-corpus;
- shingle 5 parole;
- MinHash 128;
- Jaccard;
- candidate >= 0.60;
- likely >= 0.80;
- strong >= 0.90;
- seed 42;
- nessun near duplicate rimosso senza revisione.

---

## 24.2 Cronologia V1 -> V2

Lo stesso comando è stato rieseguito dopo la sostituzione dello script/config con versioni corrette.

### V1

Prima implementazione della deduplica combinata.

### V2

Il testo viene mantenuto in memoria per tutta la fase analitica, evitando di riaprire snapshot `.txt` con path problematici su Windows. e ricostruisce tutto da raw immutabili

Config autorevole:

```text
experiment.id = week1-expanded-combined-dedup-v2
```

Regole V2:

```text
Panza: testo letto dal ZIP e mantenuto in memoria
APTnotes: testo rigenerato dal raw verificato e mantenuto in memoria
CyberMonitor: testo rigenerato dal raw verificato e mantenuto in memoria
snapshot: comunque salvati e hashati per provenance
```

Marker:

```text
WEEK1_EXPANDED_DEDUP_PREPARE_OK
```

### Risultato V2

```text
combined_pre_exact_reports = 1045
combined_exact_duplicate_groups = 5
combined_exact_duplicate_extra_reports = 5
reports_after_combined_exact_dedup = 1040

pairwise_comparisons = 540280
near_duplicate_candidate_pairs = 52
likely = 28
strong = 15

max Jaccard ≈ 0.9958793781607043
```

---

## 24.3 Revisione near-duplicate e finalizzazione

Script:

```text
src/week1_expanded_combined_dedup_finalize.py
```

Config:

```text
configs/week1_expanded_combined_dedup.yaml
```

Esecuzione:

```powershell
python src\week1_expanded_combined_dedup_finalize.py --config configs\week1_expanded_combined_dedup.yaml
```

### A cosa serve

Legge il manifest dopo l'exact dedup e la revisione manuale delle coppie
near-duplicate e produce il manifest finale utilizzabile dalla pipeline.

Input principali:

```text
reports_after_combined_exact_dedup = 1040
near_duplicate_candidate_pairs = 52
```

Output: 

```text
outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv
```

Risultato: 

```text
final_usable_reports_after_dedup = 988
```

Marker:
```text
WEEK1_EXPANDED_DEDUP_FINALIZE_OK
```

---

# 25. Cross-vendor exact alias matching expanded

## 25.1 Script

```text
src\week1_cross_vendor_exact_match_expanded_v2.py
```

Config:

```text
configs\week1_cross_vendor_expanded_v2.yaml
```

Esecuzione:

```text
python src\week1_cross_vendor_exact_match_expanded_v2.py --config configs\week1_cross_vendor_expanded_v2.yaml
```

### A cosa serve

Ripete la verifica cross-vendor sul corpus finale espanso e deduplicato di 988 report.

Utilizza la stessa ground truth cross-source conservativa costruita precedentemente a partire da MITRE ATT&CK e Malpedia, senza aggiornare le reference aliases, in modo da rendere confrontabili il primo esperimento sui 353 report e il nuovo esperimento sui 988 report.

Pipeline:

```text
MITRE + Malpedia
      |
      v
reference clusters conservativi
      |
      v
alias umani eleggibili
      |
      v
988 report finali
      |
      v
exact case-insensitive matching
      |
      +--> coverage
      +--> cross-vendor density
      +--> entity x vendor matrix
      +--> trap cases
      +--> Gate 1
```

### Matching

Per il calcolo della coverage e della cross-vendor density viene utilizzato esclusivamente:

```text
exact case-insensitive matching
```

Il fuzzy matching non viene utilizzato per stabilire la presenza degli alias nel corpus.

Boundary guard:

```text
APT1 non deve matchare dentro APT10
```

Alias troppo corti esclusi:

```text
minimum_alias_characters = 3
```

### Publisher normalization

Prima del calcolo della cross-vendor density viene applicata una normalizzazione conservativa dei publisher.

Esempi di varianti equivalenti:

```text
Mandiant / mandiant
FireEye / Fireeye
MalwareBytes / malwarebytes
PaloAlto / Palo Alto / Palo Alto Networks
Kaspersky / Kaspersky Lab
```

La normalizzazione serve esclusivamente a evitare che lo stesso publisher venga contato più volte a causa di differenze di maiuscole, abbreviazioni o varianti evidenti del nome.

### Trap cases

Solo per regressione futura, non per il Gate:

```text
RapidFuzz ratio >= 85
```

Massimo:

```text
100 casi
```

Expected label:

```text
DISTINCT_FROM
```

Output:

```text
outputs/week1/cross_vendor_expanded_v2/

├── reference_clusters.csv
├── reference_cluster_aliases.csv
├── reference_union_bridges.csv
├── ambiguous_reference_bridges.csv
├── ambiguous_final_aliases.csv
├── alias_matches.csv
├── cluster_attestation.csv
├── entity_vendor_matrix_long.csv
├── entity_vendor_matrix_wide.csv
├── publisher_normalization_audit.csv
├── trap_cases.csv
└── summary.json
```

Marker:

```text
WEEK1_CROSS_VENDOR_MATCH_OK
```

---

## 25.2 Risultato cross-vendor expanded

Risultato ottenuto:

```text
final_corpus_reports: 988

reference_clusters_total: 1040
eligible_name_aliases_for_matching: 2396
cross_source_union_bridges: 459
ambiguous_cross_source_bridges_not_unioned: 38
ambiguous_final_aliases_excluded_from_gate_matching: 63

exact_case_insensitive_occurrences: 27697
attested_reference_clusters: 384
multi_alias_attested_clusters: 156

coverage_multi_alias_over_all_reference_clusters: 0.15
coverage_multi_alias_over_attested_clusters: 0.40625

clusters_with_at_least_2_canonical_vendors: 244

median_raw_publishers_per_attested_cluster: 2.0
median_canonical_vendors_per_attested_cluster: 2.0

median_canonical_vendors_per_multi_alias_cluster": 6.0

trap_cases = 100
```

Stato stampato dallo script:

```text
PROVISIONAL_PASS_PENDING_PUBLISHER_AUDIT
```

Gate 1:

```text
report count:
988 >= 300
PASS

median vendor per attested cluster:
2.0 >= 2
PASS
```

---

# 26. Controllo Vendor expanded

Prima di dichiarare definitivamente il superamento del secondo requisito del Gate 1 bisogna ispezionare:

```text
outputs/week1/cross_vendor_expanded_v2/publisher_normalization_audit.csv
```

e, per controllo completo:

```text
outputs/week1/cross_vendor_expanded_v2/cluster_attestation.csv
```

Scopo:

- verificare che due aziende diverse non siano state fuse come stesso vendor;
- verificare che lo stesso vendor non sia stato contato due volte con spelling/domain differenti;
- confermare che la mediana `2.0` sia reale.

Solo dopo questo audit:

```text
se mediana resta >= 2
-> Gate 1 superato
-> passaggio week2 con estrazione aperta
```

Output:


```text
- il file publisher_normalization_audit.csv
- contiene 431 righe con i publisher
- sono rimaste delle sotto-normalizzazioni
- (recorded future / recordedfuture trend micro / trendmicro ncc group / nccgroup)
- ma questo non influisce più poichè abbiamo 384 cluster attestati
- cluster con >= 2 vendor 244 e cluster con 1 solo vendor 140
- per far scendere la mediana sotto il 2 dovremmo trovare altri 52 cluster
- che in questo momento sono conteggiati con >= 2 vendor ma sarebbero single-vendor
- anche considerando le sotto-normalizzazioni citate sopra siamo a circa 13 cluster
- che non influenzano la mediana quindi il vincolo del Gate continuerebbe a passare

- GATE 1 — report count
- 988 >= 300
- PASS

- GATE 1 — cross-vendor density
- median distinct vendors = 2.0
- required >= 2
- PASS

```
---

# 27. Inizio Week 2 Chunking

## 27.1 Script

```text
src/week2_chunking.py
```

Config:

```text
configs/week2_chunking.yaml
```

Esecuzione:

```powershell
python src\week2_chunking.py --config configs\week2_chunking.yaml 
```

### A cosa serve

Esegue il chunking dei 988 report con i seguenti parametri:

```text
target_chars = 1500
overlap_chars = 200
min_chars = 900
max_chars = 1800
seed = 42
```

La priorità del boundary è:

```text
page boundary
    |
    v
paragraph boundary
    |
    v
sentence boundary
    |
    v
line boundary
    |
    v
whitespace boundary
    |
    v
hard character fallback
```

Gli offset vengono mantenuti come:

```text
[start_char, end_char_exclusive]
```

Lo script controlla in automatico che:

```python
chunk_text == document_text[start_char:end_char_exclusive]
```

Output:
```text
outputs/week2/chunking_v1/

├── chunks.jsonl
├── chunk_manifest.csv
├── document_manifest.csv
├── page_offsets.csv
├── manual_chunk_review_20.csv
├── summary.json
└── document_text/
```

Marker:
```text
WEEK2_CHUNKING_OK
```

---

## 27.2 Risultato chunking

Risultato:
```text
input_reports = 988
total_chunks = 24570

raw_or_text_hash_failures = 0
chunk_slice_failures = 0
chunk_coverage_failures = 0
reports_with_full_coverage = 988
```

---

# 28. Schema output Pydantic — Campione deterministico 20 report

## 28.1 Installazione

```powershell
pip install -r requirements-week2-extraction-test20-v1.txt
pip freeze > requirements-lock.txt
```

Dipendenze:

```text
openai
pydantic
python-dotenv
PyYAML
```

---

## 28.2 Script

```text
src/week2_schemafree_extraction_test20_v1.py
```

Config:

```text
configs\week2_extraction_test20_v1.yaml
```

Esecusione:

```powershell
python src\week2_schemafree_extraction_test20_v1.py --config configs\week2_extraction_test20_v1.yaml --prepare-only
```

### A cosa serve

Crea il campione deterministico di 20 report:

```text
7 APTnotes
8 CyberMonitor
5 Panza
seed = 42
```

Output:

```text
outputs/week2/extraction_test20_v1/

├── test20_reports.csv
├── test20_chunks.jsonl
└── prepare_summary.json
```

Marker:

```text
WEEK2_EXTRACTION_TEST20_PREPARE_OK
```

---

## 28.3 Risultato generazione campione

Risultato ottenuto:

```text
selected_reports 20

"aptnotes": 7
"cybermonitor": 8
"panza": 5

selected_chunks 310
```

Distribuzione chunk:

```text
min     = 4
mediana = 13
media   = 15.5
max     = 35
```

---



[comment]: <> (23/10/02)


# . Tabella riassuntiva degli script Week0 + Week 1

| Script | Comando | Scopo | Stato |
|--------|---------|-------|-------|
| `scripts/check_prereqs.ps1` | `.\scripts\check_prereqs.ps1` | Verifica Python/Git/Docker | completato |
| `scripts/bootstrap_python.ps1` | `.\scripts\bootstrap_python.ps1` | Crea `.venv` e installa Week 0 | completato |
| `src/check_environment.py` | eseguito dal bootstrap | Verifica versioni ambiente | completato |
| `src/neo4j_smoke.py` | `python src\neo4j_smoke.py` | Test Python -> Neo4j | completato |
| `src/structured_output_smoke.py` | `python src\structured_output_smoke.py` | Test Azure Structured Outputs + Pydantic | completato |
| `src/week1_inventory.py` | `python src\week1_inventory.py --config configs\week1_inventory.yaml` | Inventario Panza + exact dedup + metadata sample | completato |
| `src/week1_near_duplicates.py` | `python src\week1_near_duplicates.py --config configs\week1_near_duplicates.yaml` | Near duplicate MinHash/Jaccard | completato |
| `src/week1_ioc_extraction.py` | `python src\week1_ioc_extraction.py` | IoC solo Panza | storico/superato |
| `src/week1_aptnotes_prepare.py` | `python src\week1_aptnotes_prepare.py` | Selezione APTnotes V1 | completato ma superato da V2 |
| `src/week1_aptnotes_prepare_v2.py` | `python src\week1_aptnotes_prepare_v2.py` | Selezione APTnotes corretta per source casefold | completato/autorevole |
| `src/week1_aptnotes_download.py` | `python ... --config ...smoke.yaml` | Download smoke 5 report | completato |
| `src/week1_aptnotes_download.py` | `python ... --config ...full.yaml` | Download full 260 report | completato |
| `src/week1_aptnotes_text_extract.py` | `python ... --config configs\week1_aptnotes_text_extract.yaml` | PDF -> text snapshot | completato |
| `src/week1_aptnotes_text_repair.py` | `python ... --config configs\week1_aptnotes_text_repair.yaml` | Repair 3 PDF problematici | completato |
| `src/week1_combined_dedup.py` | `python ... --config configs\week1_combined_dedup.yaml` | Dedup Panza + APTnotes | completato V6 |
| `src/week1_combined_dedup_finalize.py` | `python ... --config configs\week1_combined_dedup.yaml` | Produce manifest finale corpus | completato |
| `src/week1_combined_ioc_extraction.py` | `python ... --config ...smoke.yaml` | IoC smoke corpus combinato | completato |
| `src/week1_combined_ioc_extraction.py` | `python ... --config ...full.yaml` | IoC full 353 report | completato/autorevole |
| `src/week1_ioc_review_summary.py` | `python ... --config configs\week1_ioc_review_summary.yaml` | Riassunto QA manuale 30 IoC | completato |
| `src/week1_alias_sources_prepare.py` | `python ... --config configs\week1_alias_sources.yaml` | Snapshot MITRE/Malpedia + alias inventory | completato |
| `src/week1_cross_vendor_exact_match.py` | `python ... --config configs\week1_cross_vendor.yaml` | Exact alias match + vendor density + trap cases | completato, Gate da auditare |
| `src/week1_cybermonitor_prepare.py` | `python ... --config configs\week1_cybermonitor_prepare.yaml` | Preparazione del Corpus di CyberMonitor | completato |
| `src/week1_cybermonitor_download.py` | `python ... --config configs\week1_cybermonitor_download_smoke.yaml` | Download smoke 5 report | completato |
| `src/week1_cybermonitor_download.py` | `python ... --config configs\week1_cybermonitor_download_full.yaml` | Download full 700 report | completato |
| `src/week1_cybermonitor_text_extract.py`| `python ... --config configs\week1_cybermonitor_text_extract.yaml` | PDF -> text snapshot | completato |
| `src\week1_expanded_combined_dedup.py` | `python ... --config configs\week1_expanded_combined_dedup.yaml` | Dedup Panza + APTnotes + CyberMonitor | completato V2
| `src/week1_expanded_combined_dedup_finalize.py` | `python ... --config configs\week1_expanded_combined_dedup.yaml` | Produce manifest finale corpus | completato |
| `src\week1_cross_vendor_exact_match_expanded_v2.py` | `python ... --config configs\week1_cross_vendor_expanded_v2.yaml` | Exact alias match + vendor density + trap cases | completato |

---

# . Tabella script Week 2

| Script | Comando | Scopo | Stato |
|--------|---------|-------|-------|
| `src\week2_chunking.py` | `python ... --config configs\week2_chunking.yaml`| Chunking 988 report | completato |
| `src\week2_schemafree_extraction_test20_v1.py`| `python ... --config configs\week2_extraction_test20_v1.yaml --prepare-only` | Creazione campione 20 report | completato |
| ` ` | ` ` | | |

# . Output autorevoli da non perdere

## Corpus

```text
corpus/source/reports-Panza.zip
corpus/source/aptnotes/raw/
corpus/source/reference_aliases/
corpus/source/cybermonitor/raw/
```

## Manifest finale

```text
outputs/week1/combined_dedup/final_cleaned_corpus_manifest.csv
outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv
```

Conteggio:

```text
988
```

## IoC finali

```text
outputs/week1/iocs/
```

## IoC review

```text
outputs/week1/iocs_review/
```

## Alias reference

```text
outputs/week1/alias_sources/
```

## Cross-vendor

```text
outputs/week1/cross_vendor/
outputs/week1/cross_vendor_expanded_v2/
```

---

# . Comandi utili di controllo

## Contare file

```powershell
(Get-ChildItem -Recurse -File).Count
```

## Controllare esistenza di un file

```powershell
Test-Path <percorso>
```

Esempio:

```powershell
Test-Path outputs\week1\combined_dedup\final_cleaned_corpus_manifest.csv
```

## Vedere ultimi output

```powershell
Get-ChildItem outputs\week1 -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 30
```

## Cercare un marker in output salvato

```powershell
Select-String -Path <file> -Pattern "WEEK1_"
```

## Verificare ambiente Python

```powershell
python --version
pip --version
pip list
```

## Aggiornare lock

```powershell
pip freeze > requirements-lock.txt
```

## Git

```powershell
git status
git diff
git log --oneline --decorate -10
```

---

# . Marker di successo incontrati

```text
PREREQUISITES_OK
ENVIRONMENT_VERSION_CHECK_OK
NEO4J_SMOKE_OK
STRUCTURED_OUTPUT_SMOKE_OK

WEEK1_INVENTORY_OK
WEEK1_NEAR_DUPLICATES_OK

WEEK1_APTNOTES_PREPARE_OK
WEEK1_APTNOTES_PREPARE_V2_OK
MANUAL_REVIEW_PREFLIGHT_OK
WEEK1_APTNOTES_DOWNLOAD_OK
WEEK1_APTNOTES_TEXT_REPAIR_OK

WEEK1_COMBINED_DEDUP_PREPARE_OK
WEEK1_COMBINED_DEDUP_FINALIZE_OK

WEEK1_COMBINED_IOC_EXTRACTION_OK
WEEK1_IOC_REVIEW_SUMMARY_OK

WEEK1_ALIAS_SOURCES_PREPARE_OK
WEEK1_CROSS_VENDOR_MATCH_OK

WEEK1_CYBERMONITOR_PREPARE_OK

WEEK1_CYBERMONITOR_METADATA_REVIEW_OK
WEEK1_CYBERMONITOR_DOWNLOAD_OK

WEEK1_EXPANDED_DEDUP_PREPARE_OK
WEEK1_EXPANDED_DEDUP_FINALIZE_OK

WEEK1_CROSS_VENDOR_MATCH_OK
```

---

# . Stato finale al momento di questo documento

```text
WEEK 0
COMPLETE

WEEK 1
- Panza inventory/dedup: COMPLETE
- APTnotes expansion: COMPLETE
- CyberMonitor expansion: COMPLETE
- CyberMonitor usable text reports: 692
- expanded combined dedup: COMPLETE
- final usable corpus: 988
- MITRE/Malpedia reference snapshots: COMPLETE
- non-contamination rule: OPTION A
- cross-vendor exact matching expanded: COMPLETE
- publisher normalization audit: COMPLETE

GATE 1 — report count
988 >= 300
PASS

GATE 1 — cross-vendor density
median distinct canonical vendors = 2.0
required >= 2
PASS

WEEK 1 STATUS
COMPLETE
```

---

# . Riferimento del piano

Questo diario operativo segue il piano:

```text
tesi-cti-kg-piano-esecutivo.md
```

In particolare:

```text
Week 0 -> ambiente, Neo4j, Azure, Structured Outputs
Week 1 -> inventario, deduplica, IoC deterministici, cross-vendor verification, Gate 1, espansione corpus, deduplica espansa, cross-vendor expanded, Gate 1 superato.
Week 2 -> 
```

---