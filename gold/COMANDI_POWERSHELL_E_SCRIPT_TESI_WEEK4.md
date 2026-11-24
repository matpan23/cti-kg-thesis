# Diario operativo — Comandi PowerShell, script e risultati Week 4
## Tesi Magistrale — Knowledge Graph CTI text-first, LLM-native

**Stato del documento:** chiusura finale della **Week 4 / Week 4b**, aggiornata al **24 novembre 2026**.

**Documento precedente di riferimento:** `COMANDI_POWERSHELL_E_SCRIPT_TESI_WEEK4(1).md`.

**Scopo:** raccogliere in un unico diario riproducibile:

- il pilot gold iniziale G09/G11/G24;
- l'estensione del gold ai remaining22 tramite i lotti L1–L4;
- il protocollo Entity E1/E2 e Relation R1;
- gli esiti di agreement, repair e arbitraggio;
- i freeze finali Entity e Relation-Presence;
- lo studio Week 4b sui predicati;
- embedding, clustering, review LLM e registro di proposte;
- la calibrazione semantica CAL2 V2.1 approvata dall'ingegnere;
- l'evaluation deterministica finale sui 200 pair;
- gli script e i comandi PowerShell effettivamente documentati;
- i confini dello stato finale: nessun merge semantico distruttivo applicato a Neo4j.

---

# 0. Convenzioni operative

## 0.1 Root del progetto

```powershell
D:
cd "D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter"
Get-Location
```

Struttura logica di riferimento:

```text
cti-kg-thesis-starter/
├── corpus/
├── src/
├── configs/
├── outputs/
│   └── week4/
│       ├── annotations/
│       ├── week4a/
│       └── week4b/
├── gold/
├── docs/
├── scripts/
├── tests/
├── requirements.txt
└── requirements-lock.txt
```

## 0.2 Ambiente virtuale

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
python --version
Get-Command python
```

Controlli generali:

```powershell
git status
python -m pip --version
```

Aggiornare il lock solo se le dipendenze sono state effettivamente modificate:

```powershell
python -m pip freeze > requirements-lock.txt
```

## 0.3 Regole metodologiche rimaste valide per tutta la Week 4

```text
- Il testo e le evidenze frozen rimangono autorevoli.
- GLiNER produce candidate, non gold.
- L'LLM produce proposte/review, non merge autorizzati.
- Gli embedding e il clustering producono candidate di similarità.
- Il Cohen κ viene calcolato PRIMA dell'arbitraggio.
- Un arbitraggio non modifica retroattivamente il κ storico.
- GOLD, PROPOSAL, REVIEWED e FROZEN sono stati distinti.
- Neo4j non viene riscritto durante le fasi di annotation/evaluation.
- SAME/EQUIVALENT non viene dedotto dalla sola similarità lessicale.
- Per la semantica contano relation sense, ruoli degli endpoint e direzione.
```

---

# 1. Week 4 — Pilot gold iniziale G09 / G11 / G24

Il pilot iniziale è stato costruito sui tre report:

```text
G09
G11
G24
```

Obiettivo:

- definire un protocollo di annotazione indipendente;
- validare menzioni Entity;
- costruire relation candidate R1;
- misurare agreement Entity e Relation;
- congelare un primo gold umano.

## 1.1 Setup del pilot

Script:

```text
src/week4_setup_pilot3_v1.py
```

Config:

```text
configs/week4_pilot3_v1.yaml
```

Controllo dell'interfaccia:

```powershell
python src\week4_setup_pilot3_v1.py --help
```

Marker documentato:

```text
WEEK4_PILOT3_V1_READY
```

## 1.2 Preannotazione GLiNER

Script:

```text
src/week4_gliner_pilot_preannotate_v1.py
```

Config:

```text
configs/week4_gliner_pilot_preannotation_v1.yaml
```

Parametri documentati:

```text
model         = urchade/gliner_medium-v2.1
threshold     = 0.30
window_chars  = 1800
overlap_chars = 250
```

Comando:

```powershell
python src\week4_gliner_pilot_preannotate_v1.py --config configs\week4_gliner_pilot_preannotation_v1.yaml
```

Proposte generate:

| Report | Proposte GLiNER |
|---|---:|
| G09 | 126 |
| G11 | 107 |
| G24 | 159 |
| **Totale** | **392** |

Marker:

```text
WEEK4_GLINER_PILOT3_PREANNOTATION_OK
```

Le 392 menzioni erano proposte annotator-facing, non entità automaticamente accettate.

## 1.3 Pacchetti Entity E1

Script:

```text
src/week4_build_entity_e1_packages_v1_1.py
```

Comando:

```powershell
python src\week4_build_entity_e1_packages_v1_1.py
```

Marker:

```text
WEEK4_PILOT_V1_1_ENTITY_E1_PACKAGES_READY
```

Il protocollo è stato successivamente stabilizzato nella forma E1/E2 usata anche per i remaining22.

## 1.4 Risultato pilot Entity

Prima prova storica:

```text
N = 446
κ_entity ≈ 0.108
Gate = FAIL
```

Dopo revisione del protocollo:

```text
N = 448
κ_entity pooled ≈ 0.8992
disaccordi pre-arbitraggio = 22
Gate κ >= 0.70 = PASS
```

Gold Entity finale del pilot:

```text
PRESENT = 259
ABSENT  = 189
TOTAL   = 448
```

SHA-256 documentato:

```text
bf6a62ec5b441dfa4039d84fc378e325fd2ca4d5290fa089a6c39f3c60698056
```

## 1.5 Risultato pilot Relation R1

Candidate Relation:

```text
G09 = 108
G11 = 230
G24 = 153
N   = 491
```

Agreement:

```text
κ_relation pooled = 0.8160395962
disaccordi = 38
Gate κ >= 0.70 = PASS
```

Freeze finale:

```text
Relation candidates = 491
PRESENT             = 166
ABSENT              = 325
Final assertions    = 169
Distinct predicates = 77
```

SHA-256:

```text
0e2ee83e7cdb3557634b9c96283bfd5574371597f926cc4ba54737f02741929b
```

Marker:

```text
WEEK4_FINAL_GOLD_RELATION_V1_2_FROZEN
```

---

# 2. Week 4A — Protocollo finale remaining22

Dopo il pilot, il protocollo è stato applicato ai restanti 22 report.

## 2.1 Sequenza vincolante

```text
E1
↓
E2
↓
Entity Cohen κ
↓
eventuale repair se κ < 0.70
↓
Entity arbitration
↓
freeze Entity
↓
R1
↓
Relation Cohen κ
↓
eventuale repair se κ < 0.70
↓
Relation arbitration
↓
freeze Relation-Presence
```

Regola fondamentale:

> R1 viene costruito solo dopo il freeze dell'inventario Entity del lotto.

## 2.2 Entity E1

Ogni annotatore:

- riceve lo stesso universo GLiNER;
- decide `PRESENT` o `ABSENT` su tutte le candidate;
- propone eventuali mention mancanti;
- non vede le proposte dell'altro annotatore.

## 2.3 Entity E2

Le proposte mancanti di A e B vengono:

1. unite;
2. private dell'identità del proponente;
3. deduplicate su exact span;
4. trasformate in candidate `HUMAN_ADDED` comuni;
5. consegnate ad A e B nello stesso universo.

Il κ Entity è calcolato sull'intero universo E2 congelato:

```text
GLINER + HUMAN_ADDED
```

I sottoinsiemi GLINER/HUMAN_ADDED sono diagnostici e non costituiscono gate separati.

## 2.4 Relation R1

Dopo il freeze Entity:

- ogni mention accettata è assegnata a una evidence unit deterministica;
- vengono enumerate coppie non ordinate di mention distinte e non sovrapposte nella stessa evidence unit;
- ogni coppia diventa una relation candidate;
- ogni candidate deve ricevere `PRESENT` o `ABSENT`.

Criterio `PRESENT`:

> almeno una relazione semantica esplicita tra gli esatti endpoint deve essere recuperabile interamente dalla evidence unit fornita.

`ABSENT` per:

- mera co-occorrenza;
- allineamento di lista/tabella senza relazione esplicita;
- relazione che richiede coreference;
- relazione che richiede un'altra evidence unit;
- inferenza tramite terza entità;
- conoscenza esterna;
- soggetto implicito non recuperabile.

Una candidate `PRESENT` contiene una o più assertion con:

```text
subject_candidate_id
predicate
object_candidate_id
assertion_status = ASSERTED | HEDGED | NEGATED
evidence offsets
evidence text
```

Il predicato rimane schema-free: breve frase verbale naturale, senza forzare un'ontologia chiusa.

---

# 3. Week 4A — L1

Report:

```text
G02
G05
G08
G18
G22
G23
```

## 3.1 Entity L1

Universo E2:

```text
n = 1689
```

Agreement:

```text
κ = 0.780703806961
Gate = PASS
disaccordi = 182
```

Freeze finale:

```text
PRESENT = 725
ABSENT  = 964
```

Per report:

| Report | PRESENT | ABSENT |
|---|---:|---:|
| G02 | 67 | 66 |
| G05 | 180 | 118 |
| G08 | 86 | 91 |
| G18 | 127 | 142 |
| G22 | 265 | 538 |
| G23 | 0 | 9 |

Script finalizer documentato:

```text
src/week4_finalize_remaining22_l1_entities_v1_2.py
```

SHA canonico inventario Entity:

```text
20aa747f420d072178ff18a0972a0118bcf3596ba9ff9ca9ec19ced0f410e1a1
```

## 3.2 Relation R1 L1

Universo originale:

```text
n = 4292
A: 293 PRESENT / 3999 ABSENT
B: 522 PRESENT / 3770 ABSENT
disaccordi = 231
raw agreement = 0.9461789
κ originale = 0.6894033
```

Il gate originale fallisce di poco:

```text
κ < 0.70 → FAIL
```

Repair indipendente su 60 candidate:

```text
agreement = 59 / 60
κ_repair = 0.88
Gate repair = PASS
```

L'originale `κ = 0.6894` rimane storico e non viene riscritto.

Arbitraggio dei 231 disaccordi:

```text
final PRESENT tra disaccordi = 2
final ABSENT  tra disaccordi = 229
```

Freeze Relation-Presence L1:

```text
PRESENT = 294
ABSENT  = 3998
TOTAL   = 4292
```

Per report PRESENT:

```text
G02 = 10
G05 = 107
G08 = 53
G18 = 76
G22 = 48
G23 = 0
```

Nota payload:

```text
292 agreed-PRESENT
65 payload assertion identici normalizzati
227 varianti A/B preservate
```

La presenza è gold; le varianti assertion non vengono silently canonicalized.

---

# 4. Week 4A — L2

Report:

```text
G03
G06
G07
G10
G16
G25
```

## 4.1 Entity L2

Universo:

```text
n = 1896
HUMAN_ADDED = 522
```

Agreement:

```text
A: 1116 PRESENT / 780 ABSENT
B: 1102 PRESENT / 794 ABSENT
agreement = 1762
disaccordi = 134
raw agreement = 0.9293248945
κ = 0.8544599648
Gate = PASS
```

Per report:

| Report | n | κ |
|---|---:|---:|
| G03 | 286 | 0.830418 |
| G06 | 102 | 0.862428 |
| G07 | 58 | 0.925354 |
| G10 | 389 | 0.856055 |
| G16 | 921 | 0.814852 |
| G25 | 140 | non definito per assenza di varianza |

Arbitraggio:

```text
134 casi
PRESENT = 83
ABSENT  = 51
```

Freeze finale:

```text
PRESENT = 1125
ABSENT  = 771
```

Per report:

| Report | PRESENT | ABSENT |
|---|---:|---:|
| G03 | 209 | 77 |
| G06 | 54 | 48 |
| G07 | 21 | 37 |
| G10 | 267 | 122 |
| G16 | 574 | 347 |
| G25 | 0 | 140 |

## 4.2 Relation R1 L2

Builder:

```text
accepted_mentions = 1125
relation_candidates = 4015
```

Per report:

| Report | Mentions | Evidence units | R1 |
|---|---:|---:|---:|
| G03 | 209 | 93 | 396 |
| G06 | 54 | 35 | 211 |
| G07 | 21 | 30 | 10 |
| G10 | 267 | 312 | 429 |
| G16 | 574 | 225 | 2969 |
| G25 | 0 | 89 | 0 |

Aggregate relation freeze SHA:

```text
88739734852851b428ca10a2494074ff64d78f514bc78fc2472bd26f34f51994
```

Agreement:

```text
n = 4015
A: 390 PRESENT / 3625 ABSENT
B: 431 PRESENT / 3584 ABSENT
agreement = 3908
disaccordi = 107
raw agreement = 0.9733499
κ = 0.8548697948
Gate = PASS
```

Arbitraggio:

```text
107 casi
PRESENT = 102
ABSENT  = 5
```

Freeze Relation-Presence:

```text
PRESENT = 459
ABSENT  = 3556
```

Per report PRESENT:

```text
G03 = 130
G06 = 10
G07 = 7
G10 = 116
G16 = 196
G25 = 0
```

Canonical Relation-Presence SHA:

```text
02fd...
```

> Nel materiale di tracciamento disponibile lo SHA L2 è conservato solo in forma abbreviata. Il valore completo va letto dal freeze/receipt effettivo presente nella repository prima di riportarlo in un audit formale.

Payload agreed-PRESENT:

```text
357 casi
8 identici
349 varianti preservate
```

---

# 5. Week 4A — L3

Report:

```text
G13
G14
G17
G19
G21
```

## 5.1 Entity L3

Universo:

```text
n = 1912
HUMAN_ADDED = 572
```

Agreement:

```text
A: 982 PRESENT / 930 ABSENT
B: 1038 PRESENT / 874 ABSENT
agreement = 1826
disaccordi = 86
raw agreement = 0.95502
κ = 0.9098314988747582
Gate = PASS
```

Arbitraggio:

```text
86 casi
final PRESENT = 15
final ABSENT  = 71
```

Freeze:

```text
PRESENT = 982
ABSENT  = 930
```

Per report:

| Report | PRESENT | ABSENT |
|---|---:|---:|
| G13 | 32 | 46 |
| G14 | 592 | 335 |
| G17 | 110 | 129 |
| G19 | 111 | 189 |
| G21 | 137 | 231 |

Canonical Entity SHA:

```text
4809d38612f6230e5e42ba9a1a12114c377ad58cb0d7c7ce03d3f6cb452eefb8
```

## 5.2 Relation R1 L3

Script builder documentato:

```text
src/week4_build_remaining22_l3_r1_packages_v1_2.py
```

Accepted mentions:

```text
982
```

Universo R1:

| Report | R1 |
|---|---:|
| G13 | 37 |
| G14 | 12688 |
| G17 | 196 |
| G19 | 72 |
| G21 | 234 |
| **Totale** | **13227** |

Agreement originale:

```text
A: 161 PRESENT / 13066 ABSENT
B: 466 PRESENT / 12761 ABSENT
agreement = 12896
disaccordi = 331
raw agreement = 0.9749754290
κ originale = 0.4623617740
Gate = FAIL
```

Diagnostica:

```text
LIST κ = 0.125134
NON-LIST κ = 0.618939
```

Il report G14 conteneva evidence unit/list molto grandi e ha dominato i disaccordi.

### Repair60 V1

```text
κ = 0.120879
Gate = FAIL
```

### Repair60 V2

Secondo sample disgiunto, con regole rese esplicite:

```text
row/column/table/IOC co-occurrence alone = ABSENT
headers are not predicates
field alignment alone is insufficient
```

Risultato:

```text
n = 60
A: 7 PRESENT / 53 ABSENT
B: 11 PRESENT / 49 ABSENT
agreement = 56
disaccordi = 4
raw agreement = 0.933333
κ = 0.7408207343
Gate repair = PASS
```

Quindi:

```text
original FAIL
→ repair V1 FAIL
→ repair V2 PASS
→ arbitraggio dei 331 disaccordi originali
```

Arbitraggio originale:

```text
331 casi
final PRESENT = 10
final ABSENT  = 321
```

Freeze finale:

```text
PRESENT = 158
ABSENT  = 13069
TOTAL   = 13227
```

Per report:

```text
G13 = 8 PRESENT
G14 = 64 PRESENT
G17 = 48 PRESENT
G19 = 16 PRESENT
G21 = 22 PRESENT
```

Canonical final Relation-Presence SHA:

```text
13d692fe372fb1308f8561a90bb5c436367924f2d3a69e83986325db3d8c7ea1
```

---

# 6. Week 4A — L4

Report:

```text
G01
G04
G12
G15
G20
```

## 6.1 Entity E1/E2

E1 base:

| Report | E1 |
|---|---:|
| G01 | 157 |
| G04 | 253 |
| G12 | 296 |
| G15 | 200 |
| G20 | 347 |
| **Totale** | **1253** |

Dopo union/dedup dei missing proposal:

| Report | HUMAN_ADDED | E2 totale |
|---|---:|---:|
| G01 | 69 | 226 |
| G04 | 14 | 267 |
| G12 | 60 | 356 |
| G15 | 76 | 276 |
| G20 | 97 | 444 |
| **Totale** | **316** | **1569** |

Agreement E2:

```text
A: 685 PRESENT / 884 ABSENT
B: 708 PRESENT / 861 ABSENT
agreement = 1456
disaccordi = 113
raw agreement = 0.9280
κ = 0.8541554073
Gate = PASS
```

Per report κ:

```text
G01 = 0.6949
G04 = 0.9399
G12 = 0.9155
G15 = 0.8219
G20 = 0.8378
```

I valori per report sono diagnostici; il gate ufficiale è pooled.

Arbitraggio Entity:

```text
113 casi
PRESENT = 52
ABSENT  = 61
```

Freeze finale Entity L4:

```text
PRESENT = 692
ABSENT  = 877
TOTAL   = 1569
```

Per report:

| Report | PRESENT | ABSENT |
|---|---:|---:|
| G01 | 130 | 96 |
| G04 | 142 | 125 |
| G12 | 131 | 225 |
| G15 | 75 | 201 |
| G20 | 214 | 230 |

Canonical Entity SHA:

```text
669ce611a614a0e02c45b926784aa3b610098840bcd67a42fa25ffbdabe06ffe
```

## 6.2 Builder R1 L4

Script:

```text
src/week4_build_remaining22_l4_r1_packages_v1_2.py
```

Check:

```powershell
python src/week4_build_remaining22_l4_r1_packages_v1_2.py --check-only
```

Output verificato:

```text
CHECK PASS
reports = 5
accepted_mentions = 692
relation_candidates = 1234
```

Dettaglio:

```text
G01 | mentions=130 | evidence_units=80  | R1=396
G04 | mentions=142 | evidence_units=134 | R1=127
G12 | mentions=131 | evidence_units=108 | R1=200
G15 | mentions=75  | evidence_units=27  | R1=118
G20 | mentions=214 | evidence_units=290 | R1=393
```

Aggregate relation freeze SHA:

```text
297bd487c3b5b2b10c54d5572869b9b7d259ee47fdb6694702796a9e4f4159a5
```

Run builder:

```powershell
python src/week4_build_remaining22_l4_r1_packages_v1_2.py
```

Pacchetti prodotti:

```text
ANNOTATORE_A_L4_R1.zip
ANNOTATORE_B_L4_R1.zip
```

## 6.3 Agreement Relation L4

```text
n = 1234

A: 205 PRESENT / 1029 ABSENT
B: 258 PRESENT / 976 ABSENT

agreement = 1171
disaccordi = 63
raw agreement = 0.9489
κ = 0.833014722
Gate = PASS
```

Per report:

```text
G01 κ = 0.9639
G04 κ = 0.8205
G12 κ = 0.7027
G15 κ = 0.5693
G20 κ = 0.8688
```

Il `κ` di G15 è diagnostico; il gate ufficiale pooled passa.

Arbitraggio:

```text
63 casi
PRESENT = 55
ABSENT  = 8
```

Freeze Relation-Presence L4:

```text
PRESENT = 255
ABSENT  = 979
TOTAL   = 1234
```

Per report:

| Report | PRESENT | ABSENT |
|---|---:|---:|
| G01 | 31 | 365 |
| G04 | 57 | 70 |
| G12 | 66 | 134 |
| G15 | 14 | 104 |
| G20 | 87 | 306 |

Canonical Relation-Presence SHA:

```text
f41670f426d3649e491437860460847750685fe4f877e83a773a1005fb33bb7a
```

Payload assertion agreed-PRESENT:

```text
agreed PRESENT = 200
payload identici = 0
varianti A/B preservate = 200
```

Le 55 Relation PRESENT arbitrate hanno invece una assertion canonica decisa in arbitraggio.

---

# 7. Chiusura quantitativa Week 4A remaining22

## 7.1 Entity

```text
L1 = 1689 candidate → 725 PRESENT
L2 = 1896 candidate → 1125 PRESENT
L3 = 1912 candidate → 982 PRESENT
L4 = 1569 candidate → 692 PRESENT
```

Totale remaining22:

```text
Entity candidate = 7066
PRESENT          = 3524
ABSENT           = 3542
```

## 7.2 Relation-Presence

```text
L1 = 4292  candidate → 294 PRESENT
L2 = 4015  candidate → 459 PRESENT
L3 = 13227 candidate → 158 PRESENT
L4 = 1234  candidate → 255 PRESENT
```

Totale remaining22:

```text
Relation candidate = 22768
PRESENT            = 1166
ABSENT             = 21602
```

## 7.3 Tutti i 25 report

Il pilot G09/G11/G24 e i remaining22 coprono complessivamente 25 report.

I conteggi pilot e remaining22 restano separati nei freeze perché derivano da cicli/protocolli storici distinti; eventuali aggregati complessivi vanno quindi usati solo come riepilogo, non per ricalcolare κ globali a posteriori.

---

# 8. Week 4b — Predicate canonicalization: embedding e clustering

La Week 4b affronta la variabilità dei predicati schema-free senza imporre una tassonomia STIX come ontologia di estrazione.

Universi:

```text
ENTITY_RELATIONS
EVENT_ARGUMENTS
```

Regola metodologica:

> similarità embedding o appartenenza allo stesso cluster non equivale a equivalenza semantica.

## 8.1 Input embedding

Output:

```text
outputs/week4/week4b/week4b-embedding-input-v1/
```

Conteggi:

```text
Raw predicates      = 33046
Embedding requests  = 33044
ENTITY_RELATIONS    = 12689
EVENT_ARGUMENTS     = 20355
```

Marker:

```text
WEEK4B_EMBEDDING_INPUT_V1_FROZEN
```

SHA input frozen:

```text
39d6dac984742186bda6c1a0ab9f71ca93f72edb6960ab5bcebf825db0f2c729
```

## 8.2 Embedding pilot

Script:

```text
src/week4b_embedding_pilot.py
```

Deployment:

```text
text-embedding-3-large
dimensions = 3072
```

Esito:

```text
10 vectors
13 tokens pilot
PASS
```

## 8.3 Embedding full

Script:

```text
src/week4b_embedding_full.py
```

Comandi:

```powershell
python src/week4b_embedding_full.py --check-only
python src/week4b_embedding_full.py --max-new-batches 1
python src/week4b_embedding_full.py
python src/week4b_embedding_full.py --verify-only
```

Risultato:

```text
ENTITY_RELATIONS = 12689
EVENT_ARGUMENTS  = 20355
TOTAL            = 33044
dimensions       = 3072
```

## 8.4 Preflight

Script:

```text
src/week4b_clustering_preflight.py
```

Comandi:

```powershell
python src/week4b_clustering_preflight.py --check-only
python src/week4b_clustering_preflight.py
```

Risultato:

```text
Neighbors = 192
Distinct casefold ER = 12637
Distinct casefold EA = 20319
SHA = PASS
Azure calls = 0
```

## 8.5 Clustering

Dipendenze:

```text
requirements-week4b-clustering.txt
requirements-week4b-clustering-step11b.txt
```

Script:

```text
src/week4b_clustering_candidates.py
```

Test/comandi:

```powershell
python -m pip install -r requirements-week4b-clustering.txt
python -m pip install -r requirements-week4b-clustering-step11b.txt
python -m unittest discover -s tests -p "test_week4b_clustering_candidates.py" -v

python src/week4b_clustering_candidates.py --check-only
python src/week4b_clustering_candidates.py --pilot
```

Configurazione full consolidata:

```text
HDBSCAN
cluster_selection_method = leaf
min_cluster_size = 3
min_samples = 3
PCA components = 24
complete linkage
cosine
centroid threshold = 0.995
```

Risultato full:

| Universo | Embedding | Gruppi | Assegnati | Noise |
|---|---:|---:|---:|---:|
| Entity Relations | 12689 | 768 | 3942 | 8747 |
| Event Arguments | 20355 | 1075 | 5680 | 14675 |
| **Totale** | **33044** | **1843** | **9622** | **23422** |

Copertura candidate groups:

```text
9622 / 33044 = 29.12%
```

Nessuno dei 1843 gruppi costituisce automaticamente un predicato canonico.

---

# 9. Week 4b — Review LLM e workspace di canonicalizzazione

## 9.1 STEP 11F

Script:

```text
src/week4b_step11f_llm_assisted.py
```

Config:

```text
configs/week4b_step11f_llm_review_v1.yaml
```

Deployment:

```text
cti-gpt41mini-standard
```

Comando pilot:

```powershell
python src/week4b_step11f_llm_assisted.py --pilot
```

Classi:

```text
EQUIVALENT
DIFFERENT
INVERSE
UNCERTAIN
SPLIT_REQUIRED
```

Il pilot iniziale ha mostrato cluster semanticamente eterogenei.

## 9.2 Calibration interna v1 → v2

45 predicati riesaminati:

| Decisione | v1 | v2 |
|---|---:|---:|
| EQUIVALENT | 6 | 5 |
| DIFFERENT | 30 | 39 |
| INVERSE | 1 | 0 |
| UNCERTAIN | 8 | 1 |

Cambi:

```text
10 / 45
```

Regola rafforzata:

> equivalenza bidirezionale di significato, non semplice somiglianza tematica o lessicale.

## 9.3 STEP 11F.2

15 gruppi prioritari:

```text
261 membri
229 DIFFERENT
27 EQUIVALENT
1 INVERSE
4 UNCERTAIN
```

Le equivalenze restavano candidate da verificare, non merge autorizzati.

---

# 10. Week 4b — Full canonicalization study

Workspace:

```text
outputs/week4/week4b/week4b-canonicalization-workspace-v1/
```

Gruppi:

```text
1843
```

Membri:

```text
9622
```

## 10.1 Pilot definizioni

Script:

```text
src/week4b_step09_llm_definitions.py
```

I primi gruppi hanno restituito `SPLIT_REQUIRED`, evidenziando la necessità di rappresentare esplicitamente il caso “nessun predicato canonico unitario”.

## 10.2 Script full

```text
src/week4b_full_canonicalization.py
```

Comandi documentati:

```powershell
python src/week4b_full_canonicalization.py --check-only
python src/week4b_full_canonicalization.py --prepare
python src/week4b_full_canonicalization.py --fetch-evidence
python src/week4b_full_canonicalization.py --run-llm --limit 10
python src/week4b_full_canonicalization.py --report
python src/week4b_full_canonicalization.py --run-llm --all
```

Evidence retrieval:

```text
Raw predicates       = 33046
Embedded predicates  = 33044
Candidate groups     = 1843
Members resolved     = 9622 / 9622
Evidence sentences   = 12254
Evidence assertions  = 87850
Gate 2               = PASS
```

Full LLM review:

```text
1843 / 1843 groups complete

SPLIT_REQUIRED = 1429
COHESIVE       = 372
UNRESOLVED     = 42
```

Interpretazione:

- `SPLIT_REQUIRED`: cluster non unificabile;
- `COHESIVE`: semanticamente plausibile, ma non merge automaticamente approvato;
- `UNRESOLVED`: evidenza insufficiente.

Registro iniziale:

```text
Proposed units = 29522
Raw predicates = 33046
```

QA hold:

```text
Subgroups = 41
Members   = 139
```

---

# 11. Week 4b — Review umana delle proposte e freeze storico

Decisioni firmate su 35 proposte:

```text
REJECT_AS_PROPOSED  = 20
HOLD_TYPED_REVIEW   = 6
CANDIDATE_FOR_MERGE = 9
TOTAL               = 35
```

Quindi:

```text
REJECT + HOLD = 26
Approved semantic merges = 0
```

Script consolidamento:

```text
src/week4b_consolidate_reviewed_proposals.py
```

Test:

```text
src/test_week4b_consolidate_reviewed_proposals.py
```

Comandi:

```powershell
python src/test_week4b_consolidate_reviewed_proposals.py
python src/week4b_consolidate_reviewed_proposals.py --check-only
```

Risultato:

```text
Tests = 16 / 16 OK

Raw predicates      = 33046
Review decisions    = 35
Proposals examined  = 1814
Units before review = 29522
Units after review  = 29654
Difference          = +132
Ratio               = 1.11438592x
Approved merges     = 0
```

Freeze storico:

```text
outputs/week4/week4b/week4b-reviewed-freeze-v1/
```

Script:

```text
src/week4b_freeze_reviewed_proposals.py
src/test_week4b_freeze_reviewed_proposals.py
```

Verifica:

```powershell
python src/test_week4b_freeze_reviewed_proposals.py
python src/week4b_freeze_reviewed_proposals.py --verify
```

Il registro revisionato resta una baseline sperimentale:

```text
reviewed proposal freeze != Neo4j canonical merge
```

---

# 12. Week 4b — CAL2 V2.1 come regola semantica finale

La fase di calibrazione deterministica successiva ha introdotto un criterio più preciso per stabilire se due predicati normalizzati appartengano veramente allo stesso relation schema.

L'ingegnere ha approvato l'uso della **CAL2 V2.1** come riferimento metodologico.

Di conseguenza:

```text
CAL3 non viene eseguita
CAL2 V2.1 viene usata come judgment rule
```

## 12.1 Oggetto di giudizio CAL2

Non si giudica il solo predicato.

Per ogni pair vengono mostrati due archi completi:

```text
subject_a → predicate_a → object_a
subject_b → predicate_b → object_b
```

con evidence testuale.

Domanda:

> I due archi esprimono lo stesso RELATION SCHEMA, con lo stesso ruolo semantico astratto del soggetto, lo stesso ruolo semantico astratto dell'oggetto e la stessa direzione?

Label:

```text
SAME
DIFFERENT
```

Ignorare come differenze sufficienti:

```text
tempo verbale
ausiliari
aspetto
modalità / attempt
hedging / uncertainty
negazione / polarità
frequenza
nomi o sottotipi concreti degli endpoint
```

Usare `DIFFERENT` se cambia almeno uno tra:

```text
relation sense
abstract subject role
abstract object role
semantic direction
```

## 12.2 Artefatti CAL2

```text
CAL2_expected_key_FROZEN.csv
CAL2_freeze_receipt.json
ANNOTATORE_A_CAL2_DETERMINISTIC_V2_1.zip
ANNOTATORE_B_CAL2_DETERMINISTIC_V2_1.zip
```

SHA expected key:

```text
70a64b2695083408d694b9a508094e1ddb9800728c07207b93f4c4165d2b84a8
```

Nota:

- il metodo CAL2 V2.1 è stato accettato dall'ingegnere;
- non viene dichiarato che CAL2 abbia “superato” una nuova soglia automatica;
- CAL2 serve come criterio autorevole per l'evaluation finale.

---

# 13. Week 4b — Endpoint bridge V2.1

Per applicare CAL2 ai 200 pair dell'evaluation era necessario recuperare subject/object completi delle assertion originarie.

Artefatto:

```text
outputs/week4/week4b/week4b-v2-endpoint-bridge-v1/assertion_endpoints_frozen.csv
```

Sorgente:

```text
Week3 frozen Neo4j RelationAssertion layer
```

Risultato:

```text
target_assertion_ids = 378
found_assertion_ids  = 378
missing_assertion_ids = 0
empty_subject   = 0
empty_object    = 0
empty_predicate = 0
empty_evidence  = 0
wrong_assertion_kind = 0
status = PASS
```

SHA:

```text
4bd011d8e05f4d63395ac8dcd8b64bd0d8b81ee90061e9f9a876183822f4bdbb
```

Private evaluation key:

```text
rows = 200
distinct_assertion_ids = 344
SHA = 75d5764d3c8c5149353c4ad2fee1caf505c4a3afd8504ba37a4f29909b43e1eb
```

---

# 14. Week 4b — Evaluation deterministica V2.1

Il precedente campione di evaluation da 200 pair è stato mantenuto identico:

```text
no resampling
same pair IDs
same hidden norm_key/direction selection
```

È cambiato soltanto l'oggetto presentato agli annotatori:

```text
V2   = predicate + evidence
V2.1 = complete arc + evidence
```

Pacchetti:

```text
ANNOTATORE_A_EVALUATION_DETERMINISTIC_V2_1.zip
ANNOTATORE_B_EVALUATION_DETERMINISTIC_V2_1.zip
```

I metadati di sistema rimangono nascosti:

```text
norm_key
direction
selection_method
```

## 14.1 Agreement indipendente A/B

Annotatore A:

```text
SAME      = 22
DIFFERENT = 178
```

Annotatore B:

```text
SAME      = 37
DIFFERENT = 163
```

Agreement:

```text
agreements    = 177 / 200
disagreements = 23 / 200
raw agreement = 0.885
Cohen κ       = 0.5477782147070391
```

Direzione disaccordi:

```text
A DIFFERENT / B SAME = 19
A SAME / B DIFFERENT = 4
```

Accordi:

```text
agreed SAME      = 18
agreed DIFFERENT = 159
```

Il κ rimane il dato di IAA pre-arbitraggio e non viene ricalcolato dopo l'adjudication.

---

# 15. Week 4b — Arbitraggio evaluation V2.1

File:

```text
EVALUATION_V2_1_ARBITRATION_23_COMPLETED.json
```

Il file contiene esattamente i 23 disaccordi:

```text
arbitration_complete = true
```

Risultato:

```text
SAME      = 8
DIFFERENT = 15
```

---

# 16. Week 4b — Freeze finale evaluation semantica

Unendo gli accordi A/B e l'arbitraggio:

```text
SAME      = 26 / 200
DIFFERENT = 174 / 200
```

Interpretazione del sample:

```text
SAME      = merge deterministico semanticamente valido
DIFFERENT = false merge della canonicalizzazione deterministica
```

Risultato:

```text
Valid-merge precision = 13%
False-merge rate      = 87%
```

Wilson 95% CI:

```text
Valid-merge precision = 9.03% – 18.37%
False-merge rate      = 81.63% – 90.97%
```

Canonical final-gold SHA:

```text
8fea86599aafa5e5c731de634cddd09533aa564541ea78e5197be14d5001c75b
```

Freeze package SHA:

```text
763faf21daeceae9918a3203ab478edc7441e6da04ef48082b166f1156e34f0e
```

Output consigliato:

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-v2/
└── evaluation_v2_1/
    ├── packages/
    ├── reviews/
    ├── arbitration/
    └── final/
```

## 16.1 Diagnostica per norm_key

Chiavi principali:

| norm_key | n | SAME | DIFFERENT | false-merge |
|---|---:|---:|---:|---:|
| `use` | 97 | 6 | 91 | 93.8% |
| `use to` | 27 | 1 | 26 | 96.3% |
| `include` | 7 | 0 | 7 | 100% |
| `contain` | 6 | 5 | 1 | 16.7% |
| `share with` | 5 | 1 | 4 | 80% |
| `target` | 5 | 2 | 3 | 60% |
| `send to` | 4 | 2 | 2 | 50% |

Conclusione:

> la riduzione lessicale/deterministica del predicato è troppo aggressiva per essere usata da sola come canonicalizzazione semantica.

In particolare, `use`, `use to` e altre chiavi molto generiche collassano relation schema con ruoli endpoint differenti.

---

# 17. Decisione scientifica finale della Week 4

La Week 4 produce due risultati distinti ma complementari.

## 17.1 Gold umano

Per i 25 report:

- pilot iniziale validato;
- remaining22 completati;
- Entity gold congelato;
- Relation-Presence gold congelato;
- agreement misurato prima dell'arbitraggio;
- repair usato quando necessario;
- provenance delle assertion mantenuta.

## 17.2 Studio di canonicalizzazione

La canonicalizzazione semantica non può essere affidata alla sola normalizzazione lessicale.

Il giudizio finale deve considerare:

```text
predicate sense
subject semantic role
object semantic role
direction
evidence
```

Questo giustifica una pipeline in cui:

```text
raw predicate
→ deterministic normalization candidate
→ semantic validation
→ eventual canonical relation schema
```

e non:

```text
raw predicate
→ deterministic normalized string
→ automatic destructive merge
```

---

# 18. Stato finale di Neo4j

Alla chiusura della Week 4:

```text
Week3 evidence/provenance baseline = preservata
Entity/Relation gold               = prodotto fuori dal layer distruttivo
Predicate candidate studies        = completati
Semantic evaluation V2.1           = frozen
Approved destructive merges        = 0
Neo4j merge writes                 = 0
```

Questa scelta è intenzionale.

Il gold e le evaluation servono per guidare la fase successiva della tesi; non riscrivono retroattivamente le evidenze originali.

---

# 19. Tabella finale degli script identificati

| Script / file | Fase | Funzione |
|---|---|---|
| `src/week4_setup_pilot3_v1.py` | Pilot | setup G09/G11/G24 |
| `configs/week4_pilot3_v1.yaml` | Pilot | config setup |
| `src/week4_gliner_pilot_preannotate_v1.py` | Pilot | GLiNER proposals |
| `configs/week4_gliner_pilot_preannotation_v1.yaml` | Pilot | config GLiNER |
| `src/week4_build_entity_e1_packages_v1_1.py` | Pilot | pacchetti E1 |
| `src/week4_finalize_remaining22_l1_entities_v1_2.py` | L1 | finalizzazione Entity L1 |
| `src/week4_build_remaining22_l3_r1_packages_v1_2.py` | L3 | builder R1 L3 |
| `src/week4_build_remaining22_l4_r1_packages_v1_2.py` | L4 | builder R1 L4 |
| `src/week4b_embedding_pilot.py` | Week4b | embedding pilot |
| `src/week4b_embedding_full.py` | Week4b | embedding full/checkpoint |
| `src/week4b_clustering_preflight.py` | Week4b | verifica embedding |
| `src/week4b_clustering_candidates.py` | Week4b | HDBSCAN candidate groups |
| `src/week4b_step11f_llm_assisted.py` | Week4b | LLM semantic review pilot |
| `configs/week4b_step11f_llm_review_v1.yaml` | Week4b | config LLM review |
| `src/week4b_step09_llm_definitions.py` | Week4b | pilot definizioni |
| `src/week4b_full_canonicalization.py` | Week4b | full evidence + LLM review |
| `src/week4b_consolidate_reviewed_proposals.py` | Week4b | consolidamento review |
| `src/test_week4b_consolidate_reviewed_proposals.py` | Week4b | test consolidamento |
| `src/week4b_freeze_reviewed_proposals.py` | Week4b | freeze/verify storico |
| `src/test_week4b_freeze_reviewed_proposals.py` | Week4b | test freeze |

### Nota sugli script non elencati

Per alcuni passaggi di:

- L1/L2/L3/L4 E2 packaging;
- calcolo κ;
- repair;
- arbitraggio;
- freeze;

il nome letterale dello script repository non è stato recuperato in modo affidabile.

Gli artefatti finali, gli SHA e i receipt restano autorevoli.

Non vengono inventati nomi di script mancanti.

---

# 20. Output finali autorevoli da conservare

## 20.1 Remaining22 Entity

Struttura:

```text
outputs/week4/week4a/annotations/gold25_remaining22_v1_2/
└── final/
    ├── L1/
    ├── L2/
    ├── L3/
    └── L4/
```

Per ogni lotto conservare almeno:

```text
freeze receipt / summary
canonical entity inventory
accepted PRESENT mentions
arbitration audit
SHA canonico
```

## 20.2 Remaining22 Relation-Presence

```text
outputs/week4/week4a/annotations/gold25_remaining22_v1_2/
└── R1/
    ├── L1/
    ├── L2/
    ├── L3/
    └── L4/
```

Per ciascun lotto:

```text
packages/
reviews/
repair/          # se applicabile
arbitration/
final_presence_gold/
```

## 20.3 Week4b semantic evaluation

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-v2/
└── evaluation_v2_1/
    ├── packages/
    ├── reviews/
    ├── arbitration/
    └── final/
```

Freeze finale principale:

```text
EVALUATION_V2_1_FINAL_GOLD.csv
FINAL_EVALUATION_SUMMARY.json
PER_NORM_KEY_FINAL.csv
EVALUATION_V2_1_ARBITRATION_23_COMPLETED.json
```

---

# 21. Comandi PowerShell di verifica finale

## 21.1 Script Week 4

```powershell
Get-ChildItem .\src\ -File -Filter "week4*.py" |
  Sort-Object Name |
  Select-Object Name
```

## 21.2 Output Week 4

```powershell
Get-ChildItem .\outputs\week4 -Directory
Get-ChildItem .\outputs\week4 -Recurse -File |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 50 FullName, LastWriteTime, Length
```

## 21.3 Receipt / freeze / arbitration

```powershell
Get-ChildItem .\outputs\week4 -Recurse -File |
  Where-Object {
    $_.Name -match 'freeze|receipt|summary|arbitration|gold'
  } |
  Select-Object FullName
```

## 21.4 Hash

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath "PERCORSO_REALE_DEL_FILE"
```

## 21.5 Controllo builder L4

```powershell
python src/week4_build_remaining22_l4_r1_packages_v1_2.py --check-only
```

Valori attesi:

```text
reports=5
accepted_mentions=692
relation_candidates=1234
aggregate_relation_freeze_sha256=297bd487c3b5b2b10c54d5572869b9b7d259ee47fdb6694702796a9e4f4159a5
```

## 21.6 Git

```powershell
git status --short
git diff --stat
git log -5 --oneline
```

Non eseguire:

```powershell
git add .
```

senza controllare prima i file generati.

---

# 22. Raccomandazione Git per la chiusura Week 4

## 22.1 Da versionare

### Codice e configurazione

```text
src/week4*.py
src/week4b*.py
configs/week4*.yaml
configs/week4b*.yaml
tests/test_week4*.py
requirements-week4b-clustering.txt
requirements-week4b-clustering-step11b.txt
```

### Documentazione

Versionare questo diario:

```text
docs/COMANDI_POWERSHELL_E_SCRIPT_TESI_WEEK4_FINAL.md
```

### Freeze piccoli e riproducibili

Se la policy del repository prevede il versionamento dei risultati sperimentali, è consigliabile includere:

```text
freeze_receipt.json
FINAL_FREEZE_SUMMARY.json
FINAL_EVALUATION_SUMMARY.json
canonical *.csv di gold/final presence
PER_NORM_KEY_FINAL.csv
manifest / SHA / audit summary
```

Questi file permettono di ricostruire i risultati numerici senza committare tutti i pacchetti di lavoro.

## 22.2 Da NON versionare normalmente

Salvo uso esplicito di Git LFS / release artifact:

```text
*.zip di annotazione
pacchetti annotator_A / annotator_B
checkpoint temporanei
embedding full / matrici vettoriali grandi
cache
file intermedi duplicati
coordinator backup ZIP
```

Non versionare mai:

```text
.env
API keys
token
credential
secret
```

Per prudenza, non includere nel commit pubblico:

```text
private/system_key_PRIVATE.csv
```

anche se l'evaluation è conclusa; conservarlo negli artifact locali/frozen se necessario.

## 22.3 Sequenza consigliata

Prima vedere cosa è cambiato:

```powershell
git status --short
```

Poi aggiungere in modo selettivo.

Esempio:

```powershell
git add docs/COMANDI_POWERSHELL_E_SCRIPT_TESI_WEEK4_FINAL.md

git add src/week4*.py
git add src/week4b*.py
git add configs/week4*.yaml
git add configs/week4b*.yaml

git add requirements-week4b-clustering.txt
git add requirements-week4b-clustering-step11b.txt
```

Per i risultati finali, aggiungerli uno per uno dopo aver controllato dimensione e contenuto:

```powershell
git add PERCORSO_DEL_FREEZE_RECEIPT
git add PERCORSO_DEL_FINAL_SUMMARY
git add PERCORSO_DEL_GOLD_CSV
```

Verificare lo staging:

```powershell
git status
git diff --cached --stat
git diff --cached
```

Commit suggerito:

```powershell
git commit -m "Close Week 4 gold annotation and semantic normalization evaluation"
```

---

# 23. Risultati finali da riportare nella tesi

## Pilot

```text
Entity:
448 candidate
259 PRESENT
189 ABSENT
κ ≈ 0.8992

Relation:
491 candidate
166 PRESENT
325 ABSENT
κ ≈ 0.8160
```

## Remaining22

```text
Entity:
7066 candidate
3524 PRESENT
3542 ABSENT

Relation-Presence:
22768 candidate
1166 PRESENT
21602 ABSENT
```

## Predicate study

```text
33046 raw predicate strings
33044 embedding requests
1843 candidate groups
9622 grouped members
1429 SPLIT_REQUIRED
372 COHESIVE
42 UNRESOLVED
0 destructive semantic merges applied
```

## Evaluation V2.1

```text
200 frozen same-norm-key/same-direction pairs

A/B:
raw agreement = 88.5%
Cohen κ = 0.547778
23 disagreements

Final adjudicated:
26 SAME
174 DIFFERENT

valid-merge precision = 13%
false-merge rate = 87%
```

---

# 24. Chiusura Week 4

La Week 4 è considerata **CLOSED**.

Sono stati completati:

```text
✓ pilot Entity/Relation
✓ remaining22 Entity L1–L4
✓ remaining22 Relation R1 L1–L4
✓ repair indipendenti dove richiesti
✓ arbitraggio post-κ
✓ freeze gold Entity
✓ freeze gold Relation-Presence
✓ embedding predicate
✓ clustering candidate
✓ review LLM full
✓ reviewed proposal freeze
✓ CAL2 V2.1 come regola semantica approvata
✓ endpoint bridge
✓ evaluation V2.1 su 200 pair
✓ arbitraggio evaluation
✓ final semantic evaluation freeze
```

Non sono stati eseguiti:

```text
✗ CAL3, non necessaria dopo approvazione CAL2
✗ merge distruttivi di predicati in Neo4j
✗ riscrittura della provenance originale
```

## Conclusione metodologica

La fase ha prodotto:

1. un gold umano tracciabile per Entity e Relation-Presence;
2. una misurazione riproducibile dell'affidabilità inter-annotatore;
3. una baseline di candidate predicate canonicalization;
4. evidenza empirica che la canonicalizzazione deterministica lessicale da sola non è sufficiente;
5. un criterio semantico basato su relation sense, endpoint roles e direction.

La fase successiva della tesi può quindi partire da:

```text
frozen evidence
+ frozen human gold
+ frozen semantic evaluation
```

senza dover riaprire la Week 4.

---

*Fine del diario operativo Week 4 / Week 4b — chiusura finale 24 novembre 2026.*
