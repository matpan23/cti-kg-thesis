# Diario operativo â€” Week 3
## Tesi Magistrale â€” Knowledge Graph CTI text-first, LLM-native

**Settimana:** Week 3 â€” Evidence Graph in Neo4j
**Stato finale:** **COMPLETATA E CONGELATA**
**Cancello:** **GATE 2 PASS â€” 100% provenance delle assertion**
**Experiment ID:** `week3-evidence-graph-v1`
**Schema version:** `week3-evidence-graph-v1`
**Freeze finale:** `WEEK3_EVIDENCE_GRAPH_V1_FROZEN`

---

# 0. Scopo del documento

Questo file documenta in modo riproducibile tutto il lavoro effettivamente svolto nella **Week 3** della tesi:

- obiettivo della settimana;
- baseline in ingresso dalla Week 2;
- modello dati dell'Evidence Graph;
- script Python creati ed eseguiti;
- file di configurazione;
- comandi PowerShell;
- output;
- marker di successo;
- errori incontrati;
- diagnosi;
- patch applicate;
- controlli di idempotenza;
- verifica della provenance;
- superamento del Gate 2;
- freeze finale degli artefatti.

L'obiettivo metodologico della Week 3 Ã¨ costruire il **Layer 1 â€” Evidence Graph**, cioÃ¨ un grafo che registra in modo immutabile e verificabile ciÃ² che Ã¨ stato effettivamente estratto dai report.

Questo layer **non esegue entity resolution**, **non fonde entitÃ **, **non crea `SAME_AS`**, **non canonicalizza tipi o relazioni** e **non aggiunge inferenze cross-report**.

Il suo unico compito Ã¨ conservare:

```text
report
-> chunk
-> mention / assertion
-> evidenza testuale
```

in modo che ogni informazione caricata nel grafo possa essere ricondotta al testo sorgente.

---

# 1. Root del progetto

Tutti i comandi riportati nel documento vengono eseguiti dalla root:

```powershell
D:
cd "D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter"
```

Controllo:

```powershell
Get-Location
```

Attivazione dell'ambiente virtuale:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

Controllo Python:

```powershell
python --version
Get-Command python
```

---

# 2. Obiettivo ufficiale della Week 3

La Week 3 del piano esecutivo ha come obiettivo:

```text
Evidence graph in Neo4j
Layer 1 immutabile e verificabile
```

Le attivitÃ  previste sono:

1. costruire il modello dati Neo4j;
2. realizzare un loader idempotente;
3. creare constraint e index;
4. verificare la provenance di ogni assertion;
5. produrre statistiche descrittive;
6. superare il Cancello 2.

Il requisito del Gate 2 Ã¨:

```text
100% delle assertion osservate deve poter risalire
alla propria evidenza testuale sorgente.
```

Se il Gate 2 non passa, non si puÃ² procedere con i layer successivi.

---

# 3. Baseline autorevole in ingresso â€” Week 2

La Week 3 usa come input congelato:

```text
outputs/week2/extraction_full_v5_2_grounding_r1
```

Freeze upstream:

```text
WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN
```

Hash autorevole dei chunk:

```text
38a06fc4d308eccd06f6fee84bf538a6ca44cbbb53279a1f4db17c37c7944d63
```

Hash del manifest Grounding R1:

```text
29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9
```

Informazioni di provenance dell'estrazione:

```text
source_experiment:
week2-schemafree-extraction-full-v5-2

prompt_version:
week2-schemafree-cti-v5-2-multiline-mentions

prompt_sha256:
8b0425f6f14a0e9f11440052a5c257c506131b8d0dcc3719d0f0e6734c2f39f4

deployment:
cti-gpt41mini-standard

grounding_experiment:
week2-v5-2-grounding-r1-full-corpus
```

Conteggi Grounding R1 utilizzati dalla Week 3:

```text
Chunk revalidati             24.536
Chunk failed upstream            34
Chunk totali                  24.570

EntityMention               256.960
EventMention                 66.856
EntityRelation               32.079
EventArgument                55.771

RelationAssertion totali     87.850

Accepted item totali        411.666
```

I 34 chunk falliti upstream devono essere rappresentati nel grafo come chunk esistenti, ma senza inventare mention, eventi o assertion.

---

# 4. Modello dati dell'Evidence Graph

Durante l'implementazione il modello Ã¨ stato reso piÃ¹ esplicito rispetto allo schema concettuale iniziale.

## 4.1 Nodi

```text
Report
Chunk
EvidenceSpan
EntityMention
EventMention
RelationAssertion
```

## 4.2 Relazioni

```text
(:Report)-[:HAS_CHUNK]->(:Chunk)

(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)
(:Chunk)-[:HAS_EVENT_MENTION]->(:EventMention)
(:Chunk)-[:HAS_ASSERTION]->(:RelationAssertion)

(:Chunk)-[:HAS_EVIDENCE_SPAN]->(:EvidenceSpan)

(:EntityMention)-[:EVIDENCED_BY]->(:EvidenceSpan)
(:EventMention)-[:EVIDENCED_BY]->(:EvidenceSpan)
(:RelationAssertion)-[:EVIDENCED_BY]->(:EvidenceSpan)

(:RelationAssertion)-[:SUBJECT]->(...)
(:RelationAssertion)-[:OBJECT]->(...)
```

Le `RelationAssertion` vengono quindi **reificate come nodi**.

Questo consente di collegare direttamente ogni assertion alla propria evidenza e di mantenere separati:

```text
ENTITY_RELATION
EVENT_ARGUMENT
```

## 4.3 Tipi degli endpoint

Per le entity relation:

```text
RelationAssertion
  SUBJECT -> EntityMention
  OBJECT  -> EntityMention
```

Per gli event argument:

```text
RelationAssertion
  SUBJECT -> EventMention
  OBJECT  -> EntityMention
```

---

# 5. Identificatori deterministici

Gli ID sono deterministici per garantire il caricamento idempotente.

## Report

```text
report_id
```

## Chunk

```text
chunk_id
```

## EntityMention

```text
<chunk_id>::ENTITY::<local_id>
```

## EventMention

```text
<chunk_id>::EVENT::<local_id>
```

## Entity Relation

```text
<chunk_id>::ENTITY_RELATION::<local_id>
```

## Event Argument

```text
<chunk_id>::EVENT_ARGUMENT::<local_id>
```

## EvidenceSpan

Lo span fisico Ã¨ identificato tramite:

```text
<report_id>::SPAN::<absolute_start>:<absolute_end_exclusive>
```

Questo significa che lo stesso intervallo assoluto del report corrisponde allo stesso `EvidenceSpan`.

In seguito Ã¨ stato necessario distinguere:

```text
unicitÃ  del nodo EvidenceSpan
```

da:

```text
appartenenza dello stesso EvidenceSpan a uno o piÃ¹ Chunk sovrapposti
```

Questa distinzione Ã¨ diventata importante nel bug di provenance descritto piÃ¹ avanti.

---

# 6. Input principali della Week 3

## Chunk autorevoli

```text
outputs/week2/chunking_v1/chunks.jsonl
```

## Document manifest

```text
outputs/week2/chunking_v1/document_manifest.csv
```

## Grounded chunk validation

```text
outputs/week2/extraction_full_v5_2_grounding_r1/chunk_validation.csv
```

## Entity mentions

```text
outputs/week2/extraction_full_v5_2_grounding_r1/entity_mentions.csv
```

## Event mentions

```text
outputs/week2/extraction_full_v5_2_grounding_r1/event_mentions.csv
```

## Entity relations

```text
outputs/week2/extraction_full_v5_2_grounding_r1/entity_relations.csv
```

## Event arguments

```text
outputs/week2/extraction_full_v5_2_grounding_r1/event_arguments.csv
```

## Grounding summary

```text
outputs/week2/extraction_full_v5_2_grounding_r1/summary.json
```

## Extraction summary reale

Il loader inizialmente cercava erroneamente:

```text
outputs/week2/extraction_full_v5_2/summary.json
```

ma il file corretto Ã¨:

```text
outputs/week2/extraction_full_v5_2/run_summary.json
```

## Upstream failures

```text
outputs/week2/extraction_full_v5_2/failures.csv
```

---

# 7. Config principale Week 3

File:

```text
configs/week3_evidence_graph_v1.yaml
```

### A cosa serve

Centralizza i path e i parametri usati dal loader.

Fra i path importanti:

```text
chunks.jsonl
document_manifest.csv
grounding output
run_summary.json
freeze receipt Week 2
artifact hashes Week 2
```

Il config identifica inoltre:

```text
experiment_id: week3-evidence-graph-v1
schema_version: week3-evidence-graph-v1
```

---

# 8. Primo controllo integritÃ  input â€” preflight V1

Script:

```text
src/week3_input_integrity_preflight.py
```

### A cosa serve

La prima versione del preflight cercava di verificare:

- hash dei documenti;
- presenza snapshot testuali;
- slicing chunk;
- hash chunk;
- offset delle mention;
- evidence delle relation;
- endpoint relation;
- conteggi Grounding.

### Problema rilevato

Il preflight V1 produsse falsi problemi perchÃ© trattava gli snapshot:

```text
outputs/week2/chunking_v1/document_text/
```

come autoritÃ  primaria.

Risultati rilevati:

```text
reports                           988
document_hash_failures             15
document_validation_failures        0

chunks                          24.570
chunk_slice_failures               281
chunk_sha_failures                   0

grounded                        24.536
failure chunks                      34

entity mentions                 256.960
entity span failures               898
unknown chunk/report               381

event mentions                   66.856
event span failures                 189
unknown chunk/report                96

entity relations                32.079
endpoint failures                    0
evidence mismatches                215

event arguments                 55.771
endpoint failures                    0
evidence mismatches                341
```

Fu inoltre trovato uno snapshot mancante:

```text
CM:a4f055f4aa7f38e5a81e9d28e6a1d929d2f6842a
```

Il punto importante Ã¨ che questi problemi non indicavano una corruzione dei chunk Grounding.

La Week 2 aveva giÃ  congelato `chunks.jsonl` e verificato la consistenza delle slice.

Decisione:

```text
document_text snapshot != evidence authority
chunks.jsonl frozen = evidence authority
```

---

# 9. Diagnostico corretto â€” Chunk Authority

Script:

```text
src/week3_chunk_authority_diagnostic.py
```

### A cosa serve

Verifica gli span Grounding usando direttamente:

```text
outputs/week2/chunking_v1/chunks.jsonl
```

come autoritÃ .

Per ogni span Grounding calcola:

```text
relative_start = absolute_start - chunk_start
relative_end   = absolute_end - chunk_start
```

e controlla:

```text
chunk_text[relative_start:relative_end] == evidence_text
```

### Marker ottenuto

```text
WEEK3_CHUNK_AUTHORITY_DIAGNOSTIC_OK
```

### Risultato

```text
chunks_loaded = 24.570

chunks_jsonl_frozen_match = true

EntityMention:
256.960 PASS / 256.960

EventMention:
66.856 PASS / 66.856

EntityRelation:
32.079 PASS / 32.079

EventArgument:
55.771 PASS / 55.771

Assertion totali:
87.850

assertion_chunk_evidence_failures:
0

gate2_input_evidence_ready:
true
```

Conclusione:

```text
la baseline Grounding R1 Ã¨ pronta per essere caricata nel grafo
```

Le anomalie degli snapshot `document_text` vengono documentate ma non usate per invalidare la provenance.

---

# 10. Schema documentale Week 3

File:

```text
WEEK3_EVIDENCE_GRAPH_SCHEMA_V1.md
```

### A cosa serve

Documenta:

- nodi;
- relazioni;
- ID deterministici;
- proprietÃ ;
- distinzione fra relation osservate ed eventuali future inferenze;
- regole di provenance;
- scelta di reificare le assertion.

Ãˆ il riferimento concettuale per il loader `week3-evidence-graph-v1`.

---

# 11. Loader Evidence Graph

Script autorevole finale:

```text
src/week3_evidence_graph_loader.py
```

Config:

```text
configs/week3_evidence_graph_v1.yaml
```

Esecuzione smoke:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml `
  --max-reports 2
```

Esecuzione full:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

### A cosa serve

Il loader:

1. verifica gli input congelati;
2. controlla gli hash upstream;
3. carica i report;
4. carica tutti i chunk;
5. mantiene i 34 chunk failed upstream;
6. crea EvidenceSpan;
7. crea EntityMention;
8. crea EventMention;
9. crea RelationAssertion;
10. crea SUBJECT;
11. crea OBJECT;
12. crea EVIDENCED_BY;
13. crea HAS_EVIDENCE_SPAN;
14. crea constraint e index;
15. usa ID deterministici;
16. usa `MERGE`;
17. puÃ² essere rieseguito senza duplicare il grafo;
18. non chiama Azure.

Marker:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
```

---

# 12. Primo blocco loader â€” extraction summary errato

Al primo smoke il loader si fermÃ² con:

```text
FileNotFoundError:
Missing input extraction_summary:
outputs/week2/extraction_full_v5_2/summary.json
```

Controllo dei file:

```powershell
Get-ChildItem outputs\week2\extraction_full_v5_2 -File |
Select-Object Name, Length |
Sort-Object Name |
Format-Table -AutoSize
```

Fra i file risultava:

```text
run_summary.json
```

e non:

```text
summary.json
```

## Fix config

Path corretto:

```text
outputs/week2/extraction_full_v5_2/run_summary.json
```

Il fix riguarda solo il file di configurazione e non modifica la Week 2.

---

# 13. Smoke load â€” 2 report

Comando:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml `
  --max-reports 2
```

Marker:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
```

Scope:

```text
smoke_2_reports
```

Conteggi input:

```text
Report                 2
Chunk                  13
EntityMention         150
EventMention           46
EntityRelation         17
EventArgument          42
Assertion totali       59
EvidenceSpan          238
```

Conteggi Neo4j:

```text
Report                 2
Chunk                  13
EvidenceSpan          238
EntityMention         150
EventMention           46
RelationAssertion      59
```

Relazioni:

```text
HAS_CHUNK              13
HAS_EVIDENCE_SPAN     238
HAS_ENTITY_MENTION    150
HAS_EVENT_MENTION      46
HAS_ASSERTION          59
SUBJECT                59
OBJECT                 59
EVIDENCED_BY          255
```

Controllo:

```text
150 EntityMention
+ 46 EventMention
+ 59 RelationAssertion
= 255 EVIDENCED_BY
```

Lo smoke ha quindi confermato il caricamento strutturale.

---

# 14. Test idempotenza smoke

Ãˆ stato rilanciato lo stesso comando senza cancellare Neo4j:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml `
  --max-reports 2
```

I conteggi sono rimasti identici.

Marker logico registrato:

```text
WEEK3_SMOKE_LOAD_PASS
WEEK3_LOADER_IDEMPOTENCE_PASS
```

Questo ha dimostrato che i `MERGE` e gli ID deterministici non generano duplicati sullo stesso scope.

---

# 15. Primo full load â€” errore page_count

Comando:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

Errore:

```text
ValueError: invalid literal for int() with base 10: ''
```

Punto del loader:

```python
"page_count": int(r["page_count"]),
```

## Diagnosi campi numerici

Comando:

```powershell
$rows = Import-Csv outputs\week2\chunking_v1\document_manifest.csv

@(
    "document_chars",
    "page_count",
    "chunk_count",
    "first_chunk_start",
    "last_chunk_end"
) | ForEach-Object {
    $field = $_
    $missing = @($rows | Where-Object {
        [string]::IsNullOrWhiteSpace($_.$field)
    })

    [PSCustomObject]@{
        Field = $field
        Missing = $missing.Count
    }
} | Format-Table -AutoSize
```

Risultato:

```text
Field             Missing
-----             -------
document_chars          0
page_count             95
chunk_count             0
first_chunk_start       0
last_chunk_end          0
```

## Individuazione dei report

Comando:

```powershell
$rows |
Where-Object { [string]::IsNullOrWhiteSpace($_.page_count) } |
Select-Object report_id, collection, publisher_raw, title, page_count, chunk_count |
Format-Table -AutoSize
```

Risultato:

```text
95 report
tutti collection = panza
```

Conclusione:

```text
page_count non Ã¨ disponibile per i 95 report Panza
```

Non viene inventato un valore.

## Patch

Da:

```python
"page_count": int(r["page_count"]),
```

A:

```python
"page_count": as_int(r["page_count"]),
```

Quindi:

```text
APTnotes/CyberMonitor -> page_count intero se disponibile
Panza                 -> page_count null
```

---

# 16. Primo full load completato

Dopo la patch `page_count` il full load Ã¨ terminato correttamente.

Marker:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
```

Scope:

```text
full
```

## Conteggi input

```text
reports                  988
chunks                24.570
entity_mentions      256.960
event_mentions        66.856
entity_relations      32.079
event_arguments       55.771
assertions_total      87.850
evidence_spans_unique 368.902
```

## Conteggi Neo4j

```text
Report               988
Chunk              24.570
EvidenceSpan       368.902
EntityMention      256.960
EventMention        66.856
RelationAssertion   87.850
```

## Relazioni Neo4j

Prima della patch sugli overlap:

```text
HAS_CHUNK             24.570
HAS_EVIDENCE_SPAN    368.902
HAS_ENTITY_MENTION   256.960
HAS_EVENT_MENTION     66.856
HAS_ASSERTION          87.850
SUBJECT                87.850
OBJECT                 87.850
EVIDENCED_BY          411.666
```

Controllo:

```text
256.960
+ 66.856
+ 87.850
= 411.666
```

---

# 17. Full loader idempotence â€” prima versione

Il full loader Ã¨ stato rilanciato senza cancellare Neo4j:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

Tutti i conteggi sono rimasti invariati.

Questo ha confermato l'idempotenza della prima versione del loader.

Successivamente il loader Ã¨ stato modificato per correggere un problema semantico di `HAS_EVIDENCE_SPAN`, quindi l'idempotenza Ã¨ stata nuovamente testata dopo la patch.

---

# 18. Script Gate 2

Script:

```text
src/week3_gate2_evidence_provenance_audit.py
```

Output:

```text
outputs/week3/evidence_graph_v1/gate2_audit.json
```

Comando:

```powershell
python src\week3_gate2_evidence_provenance_audit.py
```

### A cosa serve

Ãˆ un audit **read-only** sul grafo Neo4j.

Verifica:

```text
conteggio Report
conteggio Chunk
conteggio EntityMention
conteggio EventMention
conteggio RelationAssertion

ogni assertion ha esattamente 1 source Chunk
ogni assertion ha esattamente 1 SUBJECT
ogni assertion ha esattamente 1 OBJECT
ogni assertion ha esattamente 1 EvidenceSpan

path completo:
Report -> Chunk -> Assertion -> EvidenceSpan

lo stesso source Chunk possiede EvidenceSpan

evidence_text_original coincide con
la slice esatta del testo del Chunk

offset assertion == offset EvidenceSpan

ENTITY_RELATION:
EntityMention -> EntityMention

EVENT_ARGUMENT:
EventMention -> EntityMention

tutti gli accepted item hanno esattamente 1 EVIDENCED_BY

i 34 chunk FAILED_UPSTREAM non contengono
mention/event/assertion inventati
```

Lo script non usa Azure:

```text
azure_calls_made = 0
```

e non modifica il grafo:

```text
graph_writes_made = 0
```

---

# 19. Primo Gate 2 â€” FAIL

Prima esecuzione:

```powershell
python src\week3_gate2_evidence_provenance_audit.py
```

Marker:

```text
WEEK3_GATE2_EVIDENCE_PROVENANCE_FAIL
```

Coverage:

```text
98.11838360842346%
```

Risultati:

```text
assertions                         87.850

exactly one source chunk           87.850
exactly one subject                87.850
exactly one object                 87.850
exactly one evidence span          87.850

complete provenance path           86.197
exact chunk-slice evidence         86.197
```

Differenza:

```text
87.850 - 86.197 = 1.653 assertion
```

Tutti gli altri controlli passavano.

Quindi il problema non era:

```text
mancanza di EvidenceSpan
mancanza di EVIDENCED_BY
mancanza di SUBJECT/OBJECT
errore degli endpoint
errore dell'estrazione Week 2
```

Il problema era il collegamento:

```text
source Chunk
  -> HAS_EVIDENCE_SPAN
  -> EvidenceSpan
```

per una parte degli span.

---

# 20. Diagnostico ownership degli EvidenceSpan

Comando eseguito:

```powershell
@'
import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv(".env")

uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
user = os.getenv("NEO4J_USER", "neo4j")
password = os.getenv("NEO4J_PASSWORD")

query = """
MATCH (c:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)-[:EVIDENCED_BY]->(e:EvidenceSpan)
WHERE a.graph_schema_version = 'week3-evidence-graph-v1'
  AND NOT (c)-[:HAS_EVIDENCE_SPAN]->(e)
RETURN
    count(DISTINCT a) AS assertions_missing_source_chunk_span_edge,
    count(DISTINCT [c.chunk_id, e.span_id]) AS missing_chunk_span_pairs
"""

sample = """
MATCH (c:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)-[:EVIDENCED_BY]->(e:EvidenceSpan)
WHERE a.graph_schema_version = 'week3-evidence-graph-v1'
  AND NOT (c)-[:HAS_EVIDENCE_SPAN]->(e)
RETURN
    a.assertion_id AS assertion_id,
    a.assertion_kind AS assertion_kind,
    c.chunk_id AS source_chunk,
    e.span_id AS evidence_span,
    e.start_char AS start_char,
    e.end_char_exclusive AS end_char
LIMIT 10
"""

with GraphDatabase.driver(uri, auth=(user, password)) as driver:
    driver.verify_connectivity()

    r = driver.execute_query(query, database_="neo4j").records[0]

    print("WEEK3_SPAN_OWNERSHIP_DIAGNOSTIC")
    print(dict(r))

    print()
    print("SAMPLE:")
    for row in driver.execute_query(sample, database_="neo4j").records:
        print(dict(row))
'@ | python -
```

Marker:

```text
WEEK3_SPAN_OWNERSHIP_DIAGNOSTIC
```

Risultato:

```text
assertions_missing_source_chunk_span_edge = 1.653
missing_chunk_span_pairs                  = 1.252
```

Questo ha confermato definitivamente il bug.

---

# 21. Causa del bug â€” chunk overlap

I chunk della Week 2 sono sovrapposti.

Quindi lo stesso intervallo assoluto del report puÃ² essere presente in due chunk adiacenti.

Esempio concettuale:

```text
Chunk 10
-------------------------

                [EvidenceSpan]
                <------------>

                      Chunk 11
                      -------------------------
```

Il nodo:

```text
EvidenceSpan(report_id, absolute_start, absolute_end)
```

deve rimanere unico.

Tuttavia entrambi i chunk possono contenere lo stesso span.

La prima versione del loader usava concettualmente:

```python
spans[span_id] = span
```

Questo deduplicava correttamente il nodo `EvidenceSpan`, ma conservava un solo `chunk_id` per quello span.

Di conseguenza:

```text
EvidenceSpan unico = corretto

un solo HAS_EVIDENCE_SPAN per EvidenceSpan = errato
```

La semantica corretta Ã¨:

```text
1 EvidenceSpan unico
+
N HAS_EVIDENCE_SPAN
per tutte le coppie (chunk_id, span_id)
```

---

# 22. Patch definitiva del loader â€” span ownership

Backup creato:

```text
src/week3_evidence_graph_loader.py.pre_span_ownership_patch.bak
```

Loader autorevole dopo la patch:

```text
src/week3_evidence_graph_loader.py
```

## Modifica concettuale

Il loader mantiene:

```python
spans = {}
```

per l'unicitÃ  dei nodi.

In piÃ¹ mantiene:

```python
span_chunk_pairs = {}
```

per le coppie:

```text
(chunk_id, span_id)
```

La query di creazione del nodo e quella di ownership sono state separate.

Concettualmente:

```cypher
MERGE (s:EvidenceSpan {span_id: row.span_id})
```

e separatamente:

```cypher
MATCH (c:Chunk {chunk_id: row.chunk_id})
MATCH (s:EvidenceSpan {span_id: row.span_id})
MERGE (c)-[:HAS_EVIDENCE_SPAN]->(s)
```

Questo conserva:

```text
EvidenceSpan unici
```

e contemporaneamente materializza:

```text
tutte le ownership Chunk -> EvidenceSpan
```

senza duplicazioni.

---

# 23. Full load dopo la patch span ownership

Comando:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

Marker:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
```

## Nuovo conteggio input

```text
evidence_spans_unique                 368.902
chunk_evidence_span_pairs_unique      386.132
```

## Conteggi nodi

Invariati:

```text
Report               988
Chunk              24.570
EvidenceSpan       368.902
EntityMention      256.960
EventMention        66.856
RelationAssertion   87.850
```

## Relazioni dopo la patch

```text
HAS_CHUNK             24.570
HAS_EVIDENCE_SPAN    386.132
HAS_ENTITY_MENTION   256.960
HAS_EVENT_MENTION     66.856
HAS_ASSERTION          87.850
SUBJECT                87.850
OBJECT                 87.850
EVIDENCED_BY          411.666
```

Controllo fondamentale:

```text
chunk_evidence_span_pairs_unique
= 386.132

HAS_EVIDENCE_SPAN
= 386.132
```

Nuovi archi ownership rispetto alla versione precedente:

```text
386.132 - 368.902 = 17.230
```

Non sono duplicati: rappresentano casi in cui lo stesso span assoluto appartiene a piÃ¹ chunk sovrapposti.

---

# 24. Gate 2 finale â€” PASS

Dopo la patch Ã¨ stato rilanciato:

```powershell
python src\week3_gate2_evidence_provenance_audit.py
```

Marker:

```text
WEEK3_GATE2_EVIDENCE_PROVENANCE_PASS
```

Output:

```text
status = PASS
assertion_evidence_coverage = 1.0
assertion_evidence_coverage_percent = 100.0
problems = []
```

## Verifiche finali

```text
reports                                      988
chunks                                    24.570

entity_mentions                          256.960
event_mentions                            66.856

assertions                                87.850
entity_relations                          32.079
event_arguments                           55.771

assertions_with_exactly_one_source_chunk  87.850
assertions_with_exactly_one_subject       87.850
assertions_with_exactly_one_object        87.850
assertions_with_exactly_one_evidence_span 87.850

assertions_with_complete_provenance_path  87.850
assertions_with_exact_chunk_slice_evidence
                                           87.850

entity_relations_with_correct_endpoint_types
                                           32.079

event_arguments_with_correct_endpoint_types
                                           55.771

accepted_items_with_exactly_one_evidence 411.666
evidenced_by_relationships              411.666

chunks_grounded                           24.536
chunks_failed_upstream                        34

failed_upstream_with_no_accepted_items        34
```

Quindi:

```text
87.850 / 87.850 assertion
```

sono completamente tracciabili.

---

# 25. Significato del Gate 2

Il Gate 2 Ã¨ considerato superato perchÃ©:

```text
assertion_evidence_coverage_percent = 100.0
```

Per ogni assertion Ã¨ possibile ricostruire il percorso:

```text
Report
  |
  HAS_CHUNK
  v
Chunk
  |
  HAS_ASSERTION
  v
RelationAssertion
  |
  EVIDENCED_BY
  v
EvidenceSpan
```

e verificare che:

```text
EvidenceSpan.text
==
slice esatta di Chunk.text
```

Il risultato finale viene registrato come:

```text
WEEK3_GATE2_PASS
100_PERCENT_OBSERVED_ASSERTION_TRACEABILITY
```

---

# 26. Idempotenza del loader patchato

PoichÃ© il loader era stato modificato dopo il primo test di idempotenza, Ã¨ stato nuovamente rilanciato sul full corpus:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

I conteggi sono rimasti esattamente:

```text
Report                     988
Chunk                   24.570
EvidenceSpan            368.902
EntityMention           256.960
EventMention             66.856
RelationAssertion        87.850

HAS_CHUNK                24.570
HAS_EVIDENCE_SPAN       386.132
HAS_ENTITY_MENTION      256.960
HAS_EVENT_MENTION        66.856
HAS_ASSERTION             87.850
SUBJECT                   87.850
OBJECT                    87.850
EVIDENCED_BY             411.666
```

Quindi:

```text
WEEK3_PATCHED_FULL_LOADER_IDEMPOTENCE_PASS
```

---

# 27. Freeze finale Week 3

Script:

```text
src/week3_freeze_evidence_graph_v1.py
```

Comando:

```powershell
python src\week3_freeze_evidence_graph_v1.py
```

### A cosa serve

Lo script di freeze:

- legge il Gate 2;
- ricontrolla i conteggi Neo4j;
- controlla constraint;
- controlla index;
- verifica che gli index siano `ONLINE`;
- produce statistiche;
- documenta l'incidente EvidenceSpan/overlap;
- calcola hash SHA-256;
- crea il manifest degli artefatti;
- crea la receipt finale;
- non usa Azure;
- non modifica il grafo.

---

# 28. Problema freeze â€” compatibilitÃ  SHOW INDEXES

La prima esecuzione del freeze fallÃ¬ con:

```text
neo4j.exceptions.CypherSyntaxError

Trying to YIELD non-existing column: uniqueness
```

Query incompatibile:

```cypher
SHOW INDEXES
YIELD name, type, entityType, labelsOrTypes,
      properties, state, populationPercent, uniqueness
```

La versione Neo4j in uso non espone:

```text
uniqueness
```

nella `SHOW INDEXES`.

## Patch

Ãˆ stato rimosso il campo:

```text
uniqueness
```

La query compatibile diventa:

```cypher
SHOW INDEXES
YIELD name, type, entityType, labelsOrTypes,
      properties, state, populationPercent
```

Questo errore riguardava solo la lettura dei metadati degli index.

Non ha modificato:

```text
grafo
Gate 2
provenance
conteggi
```

---

# 29. Freeze finale completato

Dopo la patch:

```powershell
python src\week3_freeze_evidence_graph_v1.py
```

Marker:

```text
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

Timestamp:

```text
2026-09-06T13:01:00.902927+00:00
```

## Gate 2 registrato nel freeze

```text
status = PASS
assertion_evidence_coverage = 1.0
assertion_evidence_coverage_percent = 100.0

assertions_with_complete_provenance_path
= 87.850

assertions_with_exact_chunk_slice_evidence
= 87.850
```

## Idempotenza registrata nel freeze

```text
status = PASS
```

Nodi:

```text
Report               988
Chunk              24.570
EvidenceSpan       368.902
EntityMention      256.960
EventMention        66.856
RelationAssertion   87.850
```

Relazioni:

```text
HAS_CHUNK             24.570
HAS_EVIDENCE_SPAN    386.132
HAS_ENTITY_MENTION   256.960
HAS_EVENT_MENTION     66.856
HAS_ASSERTION          87.850
SUBJECT                87.850
OBJECT                 87.850
EVIDENCED_BY          411.666
```

---

# 30. Artefatti finali Week 3

Directory autorevole:

```text
outputs/week3/evidence_graph_v1/
```

File principali:

```text
gate2_audit.json
graph_stats.json
evidence_span_overlap_incident.md
artifact_hashes_sha256.csv
freeze_receipt.json
```

## `gate2_audit.json`

Contiene il risultato del Gate 2:

```text
PASS
100% assertion evidence coverage
```

## `graph_stats.json`

Contiene:

- conteggi finali dei nodi;
- conteggi delle relazioni;
- constraint;
- index;
- stato degli index;
- risultato Gate 2.

## `evidence_span_overlap_incident.md`

Documenta:

- Gate 2 iniziale al 98,118%;
- 1.653 assertion coinvolte;
- 1.252 coppie `(chunk_id, span_id)` mancanti;
- causa nel dedup del loader;
- patch;
- risultato finale al 100%.

Questo file Ã¨ importante perchÃ© conserva la storia tecnica dell'incidente anzichÃ© cancellarla.

## `artifact_hashes_sha256.csv`

Manifest SHA-256 degli artefatti Week 3.

## `freeze_receipt.json`

Ricevuta finale che certifica:

```text
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

e lega il grafo agli hash della Week 2.

---

# 31. Hash finale del manifest Week 3

Hash:

```text
82a895db7811d8a619ab19fde60487e975dc9f0bdb54ef2d4182a1fcd88d29e8
```

File:

```text
outputs/week3/evidence_graph_v1/artifact_hashes_sha256.csv
```

Questo hash identifica il manifest congelato della Week 3.

---

# 32. Provenance upstream registrata nel freeze

Il `freeze_receipt.json` conserva:

```text
week2_chunks_jsonl_sha256:
38a06fc4d308eccd06f6fee84bf538a6ca44cbbb53279a1f4db17c37c7944d63

week2_grounding_manifest_sha256:
29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9

week2_freeze_status:
WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN

source_experiment:
week2-schemafree-extraction-full-v5-2

prompt_version:
week2-schemafree-cti-v5-2-multiline-mentions

prompt_sha256:
8b0425f6f14a0e9f11440052a5c257c506131b8d0dcc3719d0f0e6734c2f39f4

deployment:
cti-gpt41mini-standard

grounding_experiment:
week2-v5-2-grounding-r1-full-corpus
```

Quindi la Week 3 Ã¨ riproducibilmente legata alla baseline congelata della Week 2.

---

# 33. Azure nella Week 3

La Week 3 Ã¨ stata eseguita completamente in locale per le operazioni Neo4j.

Nel loader:

```text
azure_calls_made = 0
```

Nel Gate 2:

```text
azure_calls_made = 0
```

Nel freeze:

```text
azure_calls_made = 0
```

Questa settimana non richiede nuova estrazione LLM.

---

# 34. Chunk failed upstream

Il grafo contiene tutti i:

```text
24.570 Chunk
```

anche se la Week 2 aveva:

```text
34 FAILED_UPSTREAM
```

Il Gate 2 ha verificato:

```text
chunks_failed_upstream = 34

failed_upstream_with_no_accepted_items = 34
```

Quindi quei chunk sono presenti per completezza strutturale e auditabilitÃ , ma non contengono dati inventati.

---

# 35. PerchÃ© RelationAssertion Ã¨ un nodo

In un modello piÃ¹ semplice si potrebbe usare direttamente:

```text
(EntityMention)-[:RELATION]->(EntityMention)
```

Nella tesi Ã¨ stato scelto invece:

```text
EntityMention/EventMention
        ^
        |
     SUBJECT
        |
RelationAssertion
        |
      OBJECT
        v
EntityMention
```

perchÃ© l'assertion deve avere proprietÃ  proprie:

```text
local_id
assertion_kind
relation_label / role_label
confidence
report_id
chunk_id
evidence text
evidence offsets
prompt version
source experiment
```

e soprattutto:

```text
RelationAssertion
  -> EVIDENCED_BY
  -> EvidenceSpan
```

Questo rende la provenance molto piÃ¹ esplicita.

---

# 36. EvidenceSpan e chunk overlap â€” decisione finale

La decisione finale della Week 3 Ã¨:

```text
EvidenceSpan identity:
report + absolute offsets

Chunk ownership:
relazione separata HAS_EVIDENCE_SPAN
```

Quindi:

```text
368.902 EvidenceSpan unici
```

ma:

```text
386.132 coppie uniche Chunk/EvidenceSpan
```

La differenza:

```text
17.230
```

rappresenta ownership aggiuntive dovute principalmente all'overlap dei chunk.

Questa Ã¨ una proprietÃ  corretta del grafo, non una duplicazione.

---

# 37. Invarianti finali Week 3

## Nodo Report

```text
988
```

deve coincidere con il corpus finale.

## Nodo Chunk

```text
24.570
```

deve coincidere con `chunks.jsonl`.

## Accepted item

```text
256.960 EntityMention
+ 66.856 EventMention
+ 87.850 RelationAssertion
= 411.666
```

deve coincidere con:

```text
411.666 EVIDENCED_BY
```

## Assertion

```text
32.079 EntityRelation
+ 55.771 EventArgument
= 87.850 RelationAssertion
```

## Provenance

```text
87.850 / 87.850
```

assertion con path completo.

## Evidence slice

```text
87.850 / 87.850
```

assertion con evidence text coincidente con la slice del chunk.

---

# 38. Marker Week 3

Marker rilevanti ottenuti durante la settimana:

```text
WEEK3_CHUNK_AUTHORITY_DIAGNOSTIC_OK

WEEK3_EVIDENCE_GRAPH_LOAD_OK

WEEK3_SMOKE_LOAD_PASS
WEEK3_LOADER_IDEMPOTENCE_PASS

WEEK3_SPAN_OWNERSHIP_DIAGNOSTIC

WEEK3_GATE2_EVIDENCE_PROVENANCE_FAIL
```

Il FAIL sopra Ã¨ **storico** e appartiene alla prima versione del loader.

Dopo la correzione:

```text
WEEK3_GATE2_EVIDENCE_PROVENANCE_PASS

WEEK3_PATCHED_FULL_LOADER_IDEMPOTENCE_PASS

WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

Marker finale autorevole:

```text
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

---

# 39. Stato degli script

## Autorevoli / da mantenere

```text
src/week3_evidence_graph_loader.py
src/week3_gate2_evidence_provenance_audit.py
src/week3_freeze_evidence_graph_v1.py
configs/week3_evidence_graph_v1.yaml
WEEK3_EVIDENCE_GRAPH_SCHEMA_V1.md
```

## Diagnostici utili

```text
src/week3_input_integrity_preflight.py
src/week3_chunk_authority_diagnostic.py
```

## Backup storico

```text
src/week3_evidence_graph_loader.py.pre_span_ownership_patch.bak
```

Il backup serve solo a conservare la versione precedente alla patch.

Non Ã¨ il loader da usare per i run futuri.

---

# 40. Quale loader usare in futuro

Usare esclusivamente:

```text
src/week3_evidence_graph_loader.py
```

La versione autorevole deve contenere entrambe le correzioni:

```python
"page_count": as_int(r["page_count"])
```

e la gestione separata:

```text
EvidenceSpan unici
+
span_chunk_pairs
```

con:

```text
CHUNK_SPAN_QUERY
```

---

# 41. Comando autorevole per ricostruire il grafo Week 3

Con Neo4j avviato:

```powershell
docker compose up -d neo4j
```

poi:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

Output atteso:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
```

---

# 42. Comando autorevole Gate 2

```powershell
python src\week3_gate2_evidence_provenance_audit.py
```

Output atteso:

```text
WEEK3_GATE2_EVIDENCE_PROVENANCE_PASS
```

e:

```text
assertion_evidence_coverage_percent = 100.0
```

---

# 43. Comando autorevole freeze

```powershell
python src\week3_freeze_evidence_graph_v1.py
```

Output atteso:

```text
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

---

# 44. Sequenza minima di riproduzione della Week 3

In una nuova sessione:

```powershell
D:
cd "D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter"

Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1

docker compose up -d neo4j
```

Caricamento:

```powershell
python src\week3_evidence_graph_loader.py `
  --config configs\week3_evidence_graph_v1.yaml
```

Gate 2:

```powershell
python src\week3_gate2_evidence_provenance_audit.py
```

Freeze:

```powershell
python src\week3_freeze_evidence_graph_v1.py
```

Marker attesi:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
WEEK3_GATE2_EVIDENCE_PROVENANCE_PASS
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

---

# 45. Risultato finale Week 3

La Week 3 ha prodotto un Evidence Graph:

- completo rispetto alla baseline congelata della Week 2;
- idempotente;
- con provenance esplicita;
- con evidence span verificabili;
- con i failed chunk mantenuti senza dati inventati;
- senza entity resolution;
- senza inferenze cross-report;
- senza chiamate Azure;
- pronto come base immutabile per le settimane successive.

Numeri finali:

```text
988 Report
24.570 Chunk
368.902 EvidenceSpan
256.960 EntityMention
66.856 EventMention
87.850 RelationAssertion
386.132 HAS_EVIDENCE_SPAN
411.666 EVIDENCED_BY
```

Gate finale:

```text
87.850 / 87.850 assertion tracciabili
100.0%
```

Stato:

```text
GATE 2 = PASS
```

Freeze:

```text
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

---

# 46. Baseline ufficiale per la Week 4

Da questo momento la baseline ufficiale del Layer 1 Ã¨:

```text
experiment_id:
week3-evidence-graph-v1
```

Artefatti congelati:

```text
outputs/week3/evidence_graph_v1/
```

Receipt:

```text
outputs/week3/evidence_graph_v1/freeze_receipt.json
```

Hash manifest:

```text
82a895db7811d8a619ab19fde60487e975dc9f0bdb54ef2d4182a1fcd88d29e8
```

La Week 4 deve leggere questa baseline, senza modificare semanticamente il Layer 1.

---

# 47. Nota metodologica finale

La Week 3 ha evidenziato due problemi tecnici che Ã¨ utile conservare nella documentazione della tesi:

1. uno snapshot derivato non deve essere considerato automaticamente piÃ¹ autorevole del dato congelato da cui deriva;
2. in presenza di chunk overlap bisogna distinguere l'identitÃ  dell'evidenza dalla sua appartenenza ai chunk.

Il secondo punto Ã¨ stato verificato empiricamente dal Gate 2:

```text
prima della patch:
86.197 / 87.850
98,118%

dopo la patch:
87.850 / 87.850
100%
```

La correzione non ha modificato il contenuto delle evidence e non ha recuperato artificialmente assertion.

Ha corretto esclusivamente la modellazione della provenance nel grafo.

---

# 48. Stato conclusivo

```text
WEEK 3
Evidence Graph in Neo4j

INPUT:
Week2 V5.2 + Grounding R1 frozen

LOADER:
PASS

SMOKE:
PASS

IDEMPOTENCE:
PASS

FULL LOAD:
PASS

PROVENANCE:
PASS

GATE 2:
PASS â€” 100%

FREEZE:
PASS

FINAL STATUS:
WEEK3_EVIDENCE_GRAPH_V1_FROZEN
```

---

# 49. Tabella completa degli script eseguiti nella Week 3

Questa sezione riepiloga **tutti gli script Python effettivamente usati durante la Week 3**, includendo sia gli script autorevoli conservati nel repository sia i diagnostici eseguiti durante le fasi di verifica e correzione.

## 49.1 Script Python su file

| # | Script | Comando / modalitÃ  di esecuzione | A cosa serve | Input principali | Output / marker | Stato finale |
|---:|---|---|---|---|---|---|
| 1 | `src/week3_input_integrity_preflight.py` | `python src\week3_input_integrity_preflight.py ...` | Primo controllo di integritÃ  degli input Week 2 prima della costruzione del grafo. Verificava document manifest, snapshot testuali, chunk, mention e assertion. | `document_manifest.csv`, `chunks.jsonl`, output Grounding R1 | EvidenziÃ² 15 hash documentali anomali, 1 snapshot mancante e mismatch derivati dall'uso degli snapshot `document_text` come authority | **storico / diagnostico**, non usare come authority finale |
| 2 | `src/week3_chunk_authority_diagnostic.py` | `python src\week3_chunk_authority_diagnostic.py` | Sostituisce il criterio errato del preflight V1 e usa i `chunks.jsonl` congelati come evidence authority. Controlla ogni mention/assertion tramite offset assoluti e slice del chunk. | `outputs/week2/chunking_v1/chunks.jsonl`, CSV Grounding R1 | `WEEK3_CHUNK_AUTHORITY_DIAGNOSTIC_OK`; 256.960 entity, 66.856 event, 32.079 entity relation e 55.771 event argument tutti `PASS`; `assertion_chunk_evidence_failures=0` | **PASS / diagnostico autorevole per gli input** |
| 3 | `src/week3_evidence_graph_loader.py` | Smoke: `python src\week3_evidence_graph_loader.py --config configs\week3_evidence_graph_v1.yaml --max-reports 2`  Full: `python src\week3_evidence_graph_loader.py --config configs\week3_evidence_graph_v1.yaml` | Loader principale dell'Evidence Graph. Crea nodi, relazioni, constraint/index, conserva provenance, usa ID deterministici e `MERGE`, gestisce i 34 chunk failed upstream senza inventare dati. | Config Week 3, `chunks.jsonl`, `document_manifest.csv`, Grounding R1, `run_summary.json`, freeze Week 2 | `WEEK3_EVIDENCE_GRAPH_LOAD_OK` | **AUTOREVOLE / versione finale da mantenere** |
| 4 | `src/week3_gate2_evidence_provenance_audit.py` | `python src\week3_gate2_evidence_provenance_audit.py` | Audit read-only del Gate 2. Verifica conteggi, source chunk, SUBJECT, OBJECT, EvidenceSpan, path completo di provenance, exact chunk slice, endpoint type, EVIDENCED_BY e i 34 failed upstream. | Grafo Neo4j `week3-evidence-graph-v1` | Primo run: `WEEK3_GATE2_EVIDENCE_PROVENANCE_FAIL` al 98,118%; dopo patch: `WEEK3_GATE2_EVIDENCE_PROVENANCE_PASS` al 100% | **AUTOREVOLE / PASS finale** |
| 5 | `src/week3_freeze_evidence_graph_v1.py` | `python src\week3_freeze_evidence_graph_v1.py` | Freeze finale della Week 3. Ricontrolla conteggi, constraint/index, legge il Gate 2, produce statistiche, incident report, hash SHA-256, manifest e receipt finale. | Neo4j, `gate2_audit.json`, loader, config, artefatti Week 3 | Primo run bloccato dalla colonna Neo4j `uniqueness`; dopo patch: `WEEK3_EVIDENCE_GRAPH_V1_FROZEN` | **AUTOREVOLE / freeze finale PASS** |

### Numero di esecuzioni principali del loader

Lo script:

```text
src/week3_evidence_graph_loader.py
```

Ã¨ stato eseguito piÃ¹ volte durante la Week 3 per verificare progressivamente correttezza e idempotenza.

| Esecuzione | Scope | Risultato | Motivo / verifica |
|---:|---|---|---|
| 1 | smoke 2 report | **FAIL prima del load** | Config puntava a `outputs/week2/extraction_full_v5_2/summary.json`, ma il file reale era `run_summary.json` |
| 2 | smoke 2 report | **PASS** | Primo caricamento Neo4j su 2 report |
| 3 | smoke 2 report | **PASS** | Test di idempotenza smoke: conteggi invariati |
| 4 | full 988 report | **FAIL prima del write full** | `page_count=""` per 95 report Panza causava `int("")` |
| 5 | full 988 report | **PASS** | Primo full load dopo patch nullable `page_count` |
| 6 | full 988 report | **PASS** | Primo test di idempotenza full |
| 7 | full 988 report | **PASS** | Ricaricamento dopo patch `HAS_EVIDENCE_SPAN` per gli overlap |
| 8 | full 988 report | **PASS** | Test finale di idempotenza del loader patchato |

Marker finale del loader:

```text
WEEK3_EVIDENCE_GRAPH_LOAD_OK
```

Conteggi finali stabili dopo l'ottava esecuzione:

```text
Report                     988
Chunk                   24.570
EvidenceSpan            368.902
EntityMention           256.960
EventMention             66.856
RelationAssertion        87.850

HAS_CHUNK                24.570
HAS_EVIDENCE_SPAN       386.132
HAS_ENTITY_MENTION      256.960
HAS_EVENT_MENTION        66.856
HAS_ASSERTION             87.850
SUBJECT                   87.850
OBJECT                    87.850
EVIDENCED_BY             411.666
```

---

# 50. Script e diagnostici Python eseguiti inline da PowerShell

Oltre agli script salvati come file, durante la Week 3 sono stati eseguiti alcuni piccoli script Python inline tramite:

```powershell
@'
...
'@ | python -
```

Questi non costituiscono componenti permanenti della pipeline, ma sono stati importanti per la diagnosi e le patch.

| # | Script / operazione inline | Scopo | Risultato |
|---:|---|---|---|
| 1 | Diagnostico campi numerici del `document_manifest.csv` tramite `Import-Csv` | Contare i valori mancanti in `document_chars`, `page_count`, `chunk_count`, `first_chunk_start`, `last_chunk_end` | Trovati **95 `page_count` vuoti**, tutti nei 95 report Panza; gli altri campi numerici avevano 0 missing |
| 2 | Patch nullable `page_count` | Sostituire nel loader `"page_count": int(r["page_count"])` con `"page_count": as_int(r["page_count"])` | Permesso il full load senza inventare page count per Panza |
| 3 | Diagnostico `WEEK3_SPAN_OWNERSHIP_DIAGNOSTIC` | Cercare assertion con `EVIDENCED_BY` valido ma senza `source Chunk -> HAS_EVIDENCE_SPAN -> EvidenceSpan` | Trovate **1.653 assertion** interessate e **1.252 coppie uniche `(chunk_id, span_id)`** mancanti |
| 4 | Patch span ownership del loader | Separare l'unicitÃ  dei nodi `EvidenceSpan` dalle ownership dei chunk, mantenendo un edge per ogni coppia unica `(chunk_id, span_id)` | `HAS_EVIDENCE_SPAN` passa da **368.902** a **386.132** senza aumentare gli EvidenceSpan |
| 5 | Patch compatibilitÃ  Neo4j del freeze | Rimuovere `uniqueness` da `SHOW INDEXES YIELD ...` perchÃ© non disponibile nella versione Neo4j usata | Freeze finale completato con `WEEK3_EVIDENCE_GRAPH_V1_FROZEN` |

---

# 51. Tabella dei file di supporto usati dagli script

Per completezza, gli script sopra dipendono anche dai seguenti file di configurazione e documentazione.

| File | Tipo | A cosa serve | Stato |
|---|---|---|---|
| `configs/week3_evidence_graph_v1.yaml` | Config YAML | Path degli input, experiment ID, schema version e parametri del loader | **autorevole** |
| `WEEK3_EVIDENCE_GRAPH_SCHEMA_V1.md` | Documentazione schema | Specifica nodi, relazioni, ID deterministici e modello di provenance | **autorevole** |
| `src/week3_evidence_graph_loader.py.pre_span_ownership_patch.bak` | Backup Python | Snapshot del loader prima della patch definitiva sugli overlap | **storico, non usare per nuovi run** |
| `outputs/week3/evidence_graph_v1/gate2_audit.json` | Output JSON | Risultato ufficiale del Gate 2 | **PASS / congelato** |
| `outputs/week3/evidence_graph_v1/graph_stats.json` | Output JSON | Statistiche finali del grafo, constraint e index | **congelato** |
| `outputs/week3/evidence_graph_v1/evidence_span_overlap_incident.md` | Incident record | Documenta il Gate 2 iniziale al 98,118%, la causa e la patch finale | **congelato** |
| `outputs/week3/evidence_graph_v1/artifact_hashes_sha256.csv` | Manifest | Hash SHA-256 degli artefatti Week 3 | **congelato** |
| `outputs/week3/evidence_graph_v1/freeze_receipt.json` | Freeze receipt | Certifica `WEEK3_EVIDENCE_GRAPH_V1_FROZEN` | **congelato** |

---

# 52. Script autorevoli da usare da questo momento

La pipeline Week 3 da conservare e riutilizzare Ã¨ composta da:

```text
src/week3_evidence_graph_loader.py
src/week3_gate2_evidence_provenance_audit.py
src/week3_freeze_evidence_graph_v1.py
configs/week3_evidence_graph_v1.yaml
WEEK3_EVIDENCE_GRAPH_SCHEMA_V1.md
```

Il diagnostico:

```text
src/week3_chunk_authority_diagnostic.py
```

rimane utile per ricontrollare la validitÃ  degli input Week 2.

Il preflight:

```text
src/week3_input_integrity_preflight.py
```

rimane invece uno script **storico/diagnostico** perchÃ© la sua prima impostazione considerava gli snapshot `document_text` come evidence authority, scelta poi sostituita dal controllo diretto dei `chunks.jsonl` congelati.


