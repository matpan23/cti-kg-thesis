**Scopo:** documentare in modo riproducibile e il piÃ¹ possibile completo tutto ciÃ² che Ã¨ stato effettivamente fatto nella Week 2:
- obiettivi metodologici;
- input provenienti dalla Week 1;
- chunking e conservazione degli offset;
- evoluzione delle versioni di estrazione LLM;
- problemi individuati e motivazioni delle correzioni;
- Test20, challenge set e controlli manuali;
- Grounding R1;
- esperimenti di recovery R2/R3;
- gate di sicurezza contro l'over-extraction;
- freeze e preflight full-corpus;
- incidente del primo full run;
- patch checkpoint/resume;
- full extraction V5.2;
- failure audit;
- problema Azure dopo l'esaurimento del credito;
- grounding full-corpus offline;
- verifiche di integritÃ ;
- hash SHA-256 e freeze receipt finale;
- stato finale e artefatti autorevoli da usare nella Week 3.

> **Regola di lettura:** le versioni intermedie sono mantenute nella cronologia perchÃ© spiegano perchÃ© la pipeline finale Ã¨ costruita in questo modo.
> **Output autorevole finale della Week 2:** `outputs/week2/extraction_full_v5_2_grounding_r1/`.

---


# 1. Obiettivo metodologico della Week 2

Il piano della tesi definisce la Week 2 come:

```text
Settimana 2 â€” Estrazione aperta, prima versione
Obiettivo: trasformare testo in triple con provenance.
```

Le attivitÃ  previste erano:

```text
1. chunking semantico;
2. conservazione degli offset assoluti;
3. Structured Output/Pydantic come vincolo di formato;
4. nessuna ontologia o tassonomia CTI imposta;
5. tipi di entitÃ  liberi;
6. predicati liberi;
7. ogni asserzione deve essere supportata dal testo;
8. nessuna inferenza non presente nel report;
9. prova su Test20;
10. ispezione manuale;
11. iterazione del prompt;
12. solo dopo, scala sul corpus.
```

La Week 2 effettiva ha aggiunto diversi controlli non banali rispetto alla traccia iniziale:

```text
- evidence-unit citation;
- grounding offline;
- gestione delle mention multilinea;
- separazione EntityRelation / EventArgument;
- assertion endpoint closure limitata;
- recovery sperimentale controllata;
- negative control contro over-extraction;
- freeze config/prompt/input;
- preflight zero-Azure;
- runner con checkpoint/resume;
- audit failure;
- freeze SHA-256 del risultato grounded.
```

Queste aggiunte servono a rendere il futuro Evidence Graph della Week 3 realmente verificabile.

---

# 2. Input della Week 2

## 2.1 Corpus finale proveniente dalla Week 1

Manifest autorevole:

```text
outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv
```

Report utilizzabili:

```text
988
```

Distribuzione:

```text
APTnotes       258
CyberMonitor   635
Panza           95
-----------------
Totale         988
```

Il Gate 1 era giÃ  superato:

```text
report count = 988 >= 300
median canonical vendors per attested cluster = 2.0 >= 2
```

## 2.2 Regola di non-contaminazione giÃ  fissata

Scelta:

```text
OPTION A
```

Quindi:

```text
MITRE ATT&CK + Malpedia
-> reference/evaluation only

NON
-> input per aiutare il resolver o l'estrazione
```

La Week 2 mantiene questa decisione: l'estrazione aperta non riceve uno schema ATT&CK/STIX e non usa alias reference per decidere cosa estrarre.

---

# 3. Chunking semantico â€” versione autorevole

## 3.1 Scelta progettuale

Il chunking deve essere abbastanza piccolo da:
- contenere contesto locale leggibile dal modello;
- evitare prompt eccessivamente lunghi;
- preservare relazioni locali;

ma abbastanza grande da:
- non spezzare continuamente le evidenze;
- contenere soggetto, azione e oggetto;
- evitare frammenti troppo poveri semanticamente.

Parametri adottati:

```text
target_chars = 1500
overlap_chars_requested = 200
min_chars = 900
max_chars = 1800
overlap_boundary_adjustment_chars = 40
seed = 42
```

PrioritÃ  dei boundary:

```text
1. page
2. paragraph
3. sentence
4. line
5. whitespace
6. hard character fallback
```

## 3.2 Principio fondamentale: offset assoluti

Per ogni chunk vengono conservati gli offset rispetto al documento immutabile.

La regola metodologica Ã¨:

```text
chunk text
+
chunk_start_absolute
+
offset locale nel chunk
=
offset assoluto nel documento
```

Questo Ã¨ necessario perchÃ© nella Week 3 ogni EvidenceSpan deve poter essere ricondotto al testo originale.

## 3.3 Output autorevole

Directory:

```text
outputs/week2/chunking_v1/
```

Artefatti conosciuti:

```text
chunks.jsonl
chunk_manifest.csv
document_manifest.csv
page_offsets.csv
manual_chunk_review_20.csv
summary.json
document_text/
```

Marker:

```text
WEEK2_CHUNKING_OK
```

## 3.4 Risultato chunking

```text
input_reports = 988
total_chunks = 24570
```

Chunks per report:

```text
min      = 1
median   = 16.0
mean     = 24.86842105263158
max      = 483
```

Lunghezza chunk:

```text
min      = 279
median   = 1482.0
mean     = 1424.417785917786
max      = 1800
```

Overlap reale per chunk non iniziali:

```text
min      = 24
median   = 196.0
mean     = 193.7407344584853
max      = 200
```

Boundary counts:

```text
page_boundary      = 10540
sentence_boundary  =  9932
paragraph_boundary =  1466
line_boundary      =  1644
document_end       =   988
```

## 3.5 Validazione chunking

```text
raw_or_text_hash_failures = 0
chunk_slice_failures      = 0
chunk_coverage_failures   = 0
reports_with_full_coverage = 988
```

Quindi:

```text
988/988 report con copertura completa
0 errori di slice
0 errori di hash
0 buchi di coverage
```

## 3.6 SHA del corpus chunked usato per lo scale freeze

SHA-256 dell'input chunk full-corpus congelato:

```text
38a06fc4d308eccd06f6fee84bf538a6ca44cbbb53279a1f4db17c37c7944d63
```

Input full-corpus:

```text
outputs/week2/chunking_v1/chunks.jsonl
```

## 3.7 Revisione manuale chunking

Ãˆ stato generato:

```text
outputs/week2/chunking_v1/manual_chunk_review_20.csv
```

---

# 4. Test20 â€” selezione controllata prima della scala

Prima di scalare, il piano richiedeva una prova manualmente ispezionabile.

Ãˆ stato costruito un Test20 composto da:

```text
20 report
310 chunk
```

Distribuzione dei report:

```text
APTnotes       7
CyberMonitor   8
Panza          5
```

Seed:

```text
42
```

Scopo:

```text
- confrontare iterazioni del prompt sullo stesso materiale;
- individuare errori di grounding;
- individuare errori strutturali;
- non usare il full corpus come ambiente di debug;
- evitare di spendere decine di migliaia di chiamate prima di stabilizzare il contratto.
```

---

# 5. Contratto schema-free dell'estrazione

## 5.1 Cosa viene vincolato

Structured Outputs/Pydantic vincola:

```text
la FORMA del JSON
```

Non vincola:

```text
il vocabolario semantico
```

Quindi i campi del tipo:

```text
semantic_type
event_type
predicate
role
```

rimangono aperti.

Esempi ammessi:

```text
threat group
threat actor
malware
backdoor
campaign
cyber attack
data encoding format
encryption technique
industrial control system component
```

Nessuna lista chiusa Ã¨ caricata nel prompt.

## 5.2 Cosa non deve fare il modello

Regole consolidate durante la Week 2:

```text
- non inferire relazioni non esplicitamente sostenute;
- non trasformare conoscenza generale in evidenza;
- non inventare offset;
- non usare una tassonomia predefinita;
- non fare canonicalizzazione in fase di extraction;
- non unire alias cross-documento;
- non correggere semanticamente il testo;
```

La canonicalizzazione e l'Entity Resolution appartengono a layer successivi.

---

# 6. Evoluzione dell'estrazione â€” perchÃ© sono servite piÃ¹ versioni

La Week 2 non Ã¨ stata una singola chiamata LLM. Ãˆ stata una sequenza di iterazioni di engineering e validazione.

Cronologia concettuale:

```text
V1
â†“
V2
â†“
V3
â†“
V4
â†“
V4 + Grounding R1
â†“
V4 engineering QA
â†“
V5 semantic-strict
â†“
V5 challenge/manual QA
â†“
V5.1 structural separation
â†“
V5.2 multiline mentions
â†“
V5.2 + Grounding R1
â†“
recovery experiments R2/R3
â†“
safety gate
â†“
V5.2 + R1 frozen for full corpus
```

---

# 7. V1 â€” offset diretti generati dal modello

## Problema

La prima impostazione chiedeva al modello di restituire direttamente offset/spans.

Problema osservato:

```text
gli offset numerici generati dal modello non sono abbastanza affidabili
```

Un LLM puÃ²:
- ricostruire la frase con whitespace diverso;
- normalizzare caratteri;
- modificare punteggiatura;
- sbagliare start/end di pochi caratteri;
- produrre una citazione semanticamente corretta ma non byte/character-identical.

## Decisione

```text
V1 non Ã¨ stata mantenuta come baseline finale.
```

Le versioni successive spostano la localizzazione dal â€œfidarsi dei numeri prodotti dal modelloâ€ a una procedura controllata sul chunk immutabile.

---

# 8. V2 â€” deterministic span localization

Output storico noto:

```text
outputs/week2/extraction_test20_v2/
```

Prompt version osservata nei log:

```text
week2-schemafree-cti-v2-deterministic-span-localization
```

Prompt SHA-256:

```text
bb1c458c92b8870388e37eaeba9eb89911b4195f6d775dbb778ff57b5c6b001a
```

Deployment:

```text
cti-gpt41mini-standard
```

Modello restituito osservato:

```text
gpt-4.1-mini-2025-04-14
```

Seed/temperature:

```text
seed = 42
temperature = 0.0
```

## 8.1 Problema emerso

V2 richiedeva `evidence_text` e cercava corrispondenza esatta.

Esempio reale di failure:

```text
failure_type = OUTPUT_VALIDATION

entity E1: evidence_text is not an exact substring of the chunk
entity E2: evidence_text is not an exact substring of the chunk
...
relation: unknown/unvalidated subject_local_id
```

Conseguenza:

```text
se l'evidenza di una entity non viene validata
-> l'entity viene scartata
-> le relazioni che puntano a quell'entity diventano invalide
-> effetto cascata
```

## 8.2 Lezione

La semanticitÃ  della citazione puÃ² essere corretta, ma:

```text
â€œevidence_text generato liberamenteâ€
!=
â€œspan riproducibileâ€
```

Da qui nasce il passaggio a citation units / mention units.

---

# 9. V3 â€” exact + whitespace handling

V3 introduce una gestione piÃ¹ realistica delle differenze di presentazione.

Principio:

```text
EXACT preferito
+
normalizzazione whitespace controllata
```

Non viene introdotto fuzzy matching semantico.

Scopo:

```text
recuperare differenze di line wrapping / whitespace
senza aprire la porta a correzioni arbitrarie
```

Questa versione Ã¨ stata un passaggio verso un grounding piÃ¹ robusto, ma non Ã¨ la baseline finale.

---

# 10. V4 â€” evidence-unit citations

Cambio progettuale principale:

```text
il modello cita unitÃ  di testo
invece di essere responsabile della localizzazione finale arbitraria dello span
```

L'idea Ã¨ separare:

```text
LLM:
â€œquale parte del testo supporta l'item?â€

validator offline:
â€œdove si trova esattamente quella parte nel chunk immutabile?â€
```

Questo rende piÃ¹ controllabile la provenance.

V4 Ã¨ stata successivamente rivalidata con Grounding R1.

---

# 11. Grounding R1 â€” policy

Grounding R1 Ã¨ un validatore/re-localizzatore offline.

Principio:

```text
il modello propone
il grounding verifica contro il testo immutabile
```

## 11.1 Match ammessi

Policy finale R1:

```text
1. EXACT
2. WHITESPACE_NORMALIZED
3. PDF_LIGATURE_AND_WHITESPACE_NORMALIZED
```

Ligature PDF ammesse:

```text
ï¬€
ï¬
ï¬‚
ï¬ƒ
ï¬„
ï¬…
ï¬†
```

## 11.2 Expansion locale della mention

Ãˆ ammesso al massimo:

```text
1 unitÃ  adiacente
```

ModalitÃ  osservate nella versione finale:

```text
MODEL_WINDOW
LOCAL_ADJACENT_EXPANSION_L0_R1
LOCAL_ADJACENT_EXPANSION_L1_R0
```

## 11.3 Assertion endpoint closure

Per relazioni/argomenti puÃ² essere necessario includere il minimo testo aggiuntivo che contiene gli endpoint.

Limite:

```text
max_assertion_endpoint_closure_extra_units = 2
```

ModalitÃ :

```text
MODEL_EVIDENCE
LOCAL_ENDPOINT_CLOSURE
```

## 11.4 Cose esplicitamente VIETATE

```text
fuzzy matching                = false
spelling repair               = false
lexical repair                = false
token insertion/deletion      = false
whole chunk search            = false
ambiguous matches             = reject
noncontiguous mention windows = reject
```

Questa Ã¨ una scelta metodologica importante: il grounding non deve â€œindovinareâ€ cosa intendeva il modello.

## 11.5 Offset

Regola:

```text
all_offsets_derived_from_immutable_chunk = true
```

Quindi l'offset finale non Ã¨ un valore accettato sulla fiducia dal modello.

---

# 12. V4 + Grounding R1 e QA ingegneristica

Dopo l'introduzione del grounding sono stati controllati casi problematici per distinguere:

```text
errore di grounding
vs
errore semantico dell'estrazione
```

Questa distinzione Ã¨ fondamentale.

Esempio:

```text
un item puÃ² essere semanticamente sensato
ma fallire perchÃ© la mention attraversa linee/pagine/unitÃ
```

oppure:

```text
puÃ² essere perfettamente grounded
ma semanticamente troppo generico o non utile
```

Da qui nasce l'iterazione V5.

---

# 13. V5 â€” semantic-strict

V5 rende il prompt piÃ¹ severo sul significato di ciÃ² che deve essere estratto.

Obiettivo:

```text
ridurre item semanticamente deboli,
frammenti privi di valore CTI,
relazioni vaghe,
over-extraction da testo descrittivo non operativo.
```

Non si tratta di introdurre una closed ontology.

La pipeline rimane:

```text
schema-free
```

ma con criteri piÃ¹ severi su:

```text
- semanticitÃ ;
- supporto testuale;
- utilitÃ  dell'entitÃ /evento;
- relazione esplicita;
- non-inferenza.
```

---

# 14. Challenge set e problem audit

Ãˆ stato costruito un audit di chunk problematici, incluso il file storico:

```text
test20_problem_audit.txt
```

Tra i problemi osservati:

```text
- mention_unit_ids non contigui;
- entity mention non groundable;
- eventi non accettati;
- relation endpoint non accettato;
- event argument riferito a evento scartato;
- testi PDF spezzati su linee/pagine;
- tabelle;
- URL defanged e liste tecniche multilinea;
- ripetizioni da header/footer;
```

Questo ha portato alla separazione strutturale V5.1 e poi al supporto multilinea V5.2.

---

# 15. V5.1 â€” separazione strutturale EntityRelation / EventArgument

Problema:

```text
una relazione entity-to-entity
non Ã¨ la stessa cosa di
un argomento/ruolo collegato a un evento
```

V5.1 separa esplicitamente:

```text
entity_relations
event_arguments
```

Questo evita di trattare uniformemente strutture semanticamente diverse.

Concettualmente:

```text
EntityRelation:
EntityMention --predicate--> EntityMention

EventArgument:
EventMention --role--> EntityMention
```

La distinzione viene mantenuta nella V5.2 e nei CSV finali.

---

# 16. V5.2 â€” multiline mentions

Script finale/autorevole:

```text
src/week2_schemafree_extraction_v5_2.py
```

Prompt version finale:

```text
week2-schemafree-cti-v5-2-multiline-mentions
```

Prompt SHA-256:

```text
8b0425f6f14a0e9f11440052a5c257c506131b8d0dcc3719d0f0e6734c2f39f4
```

## 16.1 PerchÃ© serviva

Nei PDF CTI molti elementi sono spezzati graficamente:

```text
nome malware
URL
hash
frasi
titoli
tabelle
```

Una mention reale puÃ² attraversare piÃ¹ righe pur essendo un solo span semanticamente continuo.

V5.2 stabilisce:

```text
multiline_mentions_supported = true
mention_windows_must_be_contiguous = true
whitespace_only_surface_normalization = true
line_fragments_discouraged = true
```

Quindi:

```text
multilinea sÃ¬
non-contigua no
```

## 16.2 Vincoli preservati

```text
entity_relation_event_argument_separation_preserved = true
long_distance_repeated_table_relations_discouraged = true
```

---

# 17. Test20 autorevole V5.2 + Grounding R1

Test20:

```text
310 chunk
```

Status:

```text
VALID                  = 46
VALID_EMPTY            = 12
VALID_WITH_REJECTIONS  = 243
INVALID                = 9
---------------------------
Totale                 = 310
```

Accepted:

```text
entities          = 2977
events            = 1128
entity_relations  =  394
event_arguments   =  953
-----------------------
Totale accepted   = 5452
```

Item rejections:

```text
1892
```

Questa combinazione diventa la base tecnica per decidere la policy full-corpus.

---

# 18. Recovery experiments â€” perchÃ© sono stati provati

Dopo la V5.2 + R1 sono rimasti casi in cui:

```text
il chunk contiene CTI estraibile
ma baseline produce omissione/empty/rejection
```

Non si Ã¨ deciso di â€œrilassare tuttoâ€.

Ãˆ stata adottata una strategia sperimentale:

```text
baseline conservativa
+
recovery solo su omissioni umanamente confermate
```

## 18.1 Omissioni confermate

Totale:

```text
29 human-confirmed semantic omissions
```

Recovery usati:

```text
R2 + Grounding R1       = 26
R3.1 title + R1          = 1
R3 hard + R1             = 2
---------------------------
Totale                   = 29
```

R3.2:

```text
EXCLUDED
```

## 18.2 Residuo

Dopo la recovery analysis:

```text
2 recall misses residui
1 acceptable empty
```

I 9 `INVALID` baseline sono stati preservati e non mascherati.

---

# 19. Manual recovery QA â€” 100 item

Ãˆ stato costruito un campione manuale da:

```text
100 item
```

Risultato grounding:

```text
grounding correct = 100/100
```

Valutazione semantic label:

```text
YES        = 72
NO         = 15
UNCERTAIN  = 13
```

Overall:

```text
YES        = 70
NO         = 18
UNCERTAIN  = 12
```

Assertion supported, sul sottoinsieme pertinente:

```text
YES        = 37
NO         = 12
UNCERTAIN  = 6
```

### Nota metodologica

Questi valori sono:

```text
risultati di QA manuale sul campione
```

NON devono essere chiamati automaticamente:

```text
accuracy globale del sistema
```

Il campione era costruito per valutare recovery/problem cases, non Ã¨ una stima casuale dell'intero corpus.

---

# 20. Negative control R2 e safety gate

Per capire se R2 potesse essere automatizzato sull'intero corpus Ã¨ stato fatto un controllo negativo su chunk umanamente considerati ragionevolmente empty.

Campione:

```text
9 human-confirmed reasonable empty
```

Risultato:

```text
preserved empty = 6
over-extraction = 2
invalid         = 1
```

Over-extraction chunk rate sul piccolo negative-control:

```text
2 / 9 = 22.2%
```

### Interpretazione corretta

Questo valore:

```text
22.2%
```

NON Ã¨:

```text
FPR globale
precision globale
accuracy globale
```

Ãˆ esclusivamente il tasso di over-extraction osservato in quel piccolo negative-control selezionato.

## 20.1 Decisione

Marker/status:

```text
RECOVERY_AUTOMATION_SAFETY_GATE_FAIL
```

Policy congelata:

```text
automatic R2 full-corpus = FALSE
R2 diagnostic/human-guided only = TRUE
```

Questa Ã¨ una scelta progettuale importante: meglio conservare alcune omissioni che introdurre sistematicamente false estrazioni nel Layer 1.

---

# 21. Policy definitiva scelta per la scala

Full corpus:

```text
V5.2
â†“
Grounding R1 offline
```

NON:

```text
V5.2
â†“
automatic R2
```

Motivo:

```text
il safety gate di recovery automatica non Ã¨ passato
```

Quindi la baseline full-corpus rimane conservativa.

---

# 22. Full-corpus scale freeze

Prima di scalare sono stati congelati:

```text
input
prompt
deployment
seed
temperature
worker count
retry policy
output path
grounding policy
```

Marker:

```text
WEEK2_V5_2_FULL_CORPUS_SCALE_CONFIG_FREEZE_OK
```

Status:

```text
FULL_CORPUS_V5_2_PLUS_GROUNDING_R1_CONFIG_FROZEN_READY_FOR_SCALE_DECISION
```

## 22.1 Config extraction congelato

File:

```text
configs/week2_extraction_full_v5_2_FROZEN.yaml
```

Parametri principali:

```text
deployment = cti-gpt41mini-standard
prompt_version = week2-schemafree-cti-v5-2-multiline-mentions
prompt_sha256 = 8b0425f6f14a0e9f11440052a5c257c506131b8d0dcc3719d0f0e6734c2f39f4
seed = 42
temperature = 0
max_workers = 4
sdk_max_retries = 2
```

Input:

```text
outputs/week2/chunking_v1/chunks.jsonl
```

Output:

```text
outputs/week2/extraction_full_v5_2
```

## 22.2 Config Grounding R1 congelato

File:

```text
configs/week2_v5_2_grounding_r1_full_corpus_FROZEN.yaml
```

Output:

```text
outputs/week2/extraction_full_v5_2_grounding_r1
```

Policy:

```text
max adjacent mention expansion = 1
max assertion endpoint closure extra units = 2
no fuzzy
no spelling repair
no token insertion/deletion
no whole chunk search
reject ambiguous
```

---

# 23. Preflight full-corpus

Marker:

```text
WEEK2_V5_2_FULL_CORPUS_PREFLIGHT_OK
```

Status:

```text
FULL_CORPUS_V5_2_PREFLIGHT_PASS_READY_FOR_EXPLICIT_SCALE_START
```

Controlli effettuati:

```text
- config esistenti;
- hash config coerenti;
- input 24570 chunk;
- input unico;
- prompt congelato;
- env vars presenti;
- deployment coerente;
- output dir non preesistente al primo run;
- spazio disco disponibile;
- nessuna chiamata Azure nel preflight.
```

Spazio disco osservato:

```text
632.82 GiB
```

Runner corretto identificato:

```text
src/week2_schemafree_extraction_v5_2.py
```

CLI:

```text
--config CONFIG
[--max-chunks MAX_CHUNKS]
```

Comando full-corpus:

```powershell
python src\week2_schemafree_extraction_v5_2.py `
  --config configs\week2_extraction_full_v5_2_FROZEN.yaml
```

---

# 24. Primo full-corpus run â€” incidente del sort finale

Il primo run arrivÃ² fino a:

```text
[24570/24570] chunks completed
usable = 24398
invalid_or_failed = 172
```

poi il processo terminÃ² con:

```text
TypeError: '<' not supported between instances of 'str' and 'int'
```

Punto problematico:

```python
def keyfun(r):
    if r["raw"] is not None:
        return (r["raw"]["report_id"], int(r["raw"]["chunk_index"] or 0))
    return (r["failure"]["report_id"], r["failure"]["chunk_id"])

results.sort(key=keyfun)
```

## 24.1 Causa

Le tuple di sort avevano secondo elemento eterogeneo:

```text
success -> int
failure -> str
```

Python non puÃ² ordinare in modo coerente quei valori.

## 24.2 PerchÃ© il danno fu grave

La prima versione scriveva gli output solo dopo il sort.

Quindi:

```text
24.570 chiamate elaborate
+
crash prima della write finale
=
payload in RAM persi
```

Controllo effettuato:

```text
nessun checkpoint
nessuna cache
nessun temp persistente
output directory non creata
```

Conclusione:

```text
le risposte del primo full run non erano recuperabili
```

Ãˆ stato un errore di engineering del runner, NON:
- un errore del prompt;
- un errore del corpus;
- un errore di Azure;
- un errore metodologico dell'estrazione.

---

# 25. Patch SAFE runner â€” checkpoint/resume

Per evitare che un crash futuro potesse nuovamente distruggere un run costoso, il runner Ã¨ stato patchato.

Backup:

```text
src/week2_schemafree_extraction_v5_2.py.pre_safe_checkpoint.bak
```

Marker:

```text
WEEK2_V5_2_SAFE_RUNNER_PATCH_OK
```

## 25.1 Correzioni introdotte

```text
1. sort key omogenea;
2. output directory creata prima;
3. checkpoint_results.jsonl persistente;
4. append per ogni chunk completato;
5. flush;
6. os.fsync;
7. resume automatico;
8. dedup dei chunk giÃ  presenti;
9. skip dei chunk completati;
10. repair di eventuale ultima riga checkpoint troncata;
11. checkpoint_state.json;
12. final output originale mantenuto.
```

## 25.2 Nuovo sort

La patch usa una chiave semanticamente omogenea del tipo:

```text
(str, int, str)
```

cosÃ¬ success/failure non producono piÃ¹ comparazioni `str` vs `int`.

---

# 26. Smoke3 del SAFE runner

Config separato:

```text
configs/week2_v5_2_safe_runner_smoke3.yaml
```

Primo run:

```text
max-chunks = 3
3/3 completati
usable = 3
api_calls_this_process = 3
```

Prompt SHA verificato identico al freeze:

```text
8b0425f6f14a0e9f11440052a5c257c506131b8d0dcc3719d0f0e6734c2f39f4
```

Secondo run identico:

```text
SAFE_RESUME_STATE: checkpoint_loaded=3; pending=0; total=3
```

Checkpoint state:

```json
{
  "status": "ALL_CHUNKS_COMPLETED_IN_MEMORY_AND_CHECKPOINT",
  "chunks_total": 3,
  "checkpoint_loaded_at_process_start": 3,
  "api_calls_this_process": 0,
  "results_available": 3,
  "usable": 3,
  "invalid_or_failed": 0
}
```

Conclusione:

```text
checkpoint/resume realmente verificato
```

---

# 27. Full corpus SAFE run â€” V5.2

Comando:

```powershell
python src\week2_schemafree_extraction_v5_2.py `
  --config configs\week2_extraction_full_v5_2_FROZEN.yaml
```

Marker:

```text
WEEK2_EXTRACTION_V5_2_RUN_OK
```

Output:

```text
outputs/week2/extraction_full_v5_2/
```

## 27.1 Summary iniziale

```text
experiment_id = week2-schemafree-extraction-full-v5-2
seed = 42
prompt_version = week2-schemafree-cti-v5-2-multiline-mentions
deployment = cti-gpt41mini-standard
run_scope = FULL_CORPUS_24570
max_workers = 4

chunks_attempted = 24570
api_calls_completed = 24536
```

Chunk status:

```text
VALID_WITH_REJECTIONS = 17674
VALID                 =  2618
VALID_EMPTY           =  4095
FAILED                =    34
INVALID               =   149
--------------------------------
Totale                = 24570
```

Usable:

```text
usable_chunks = 24387
invalid_or_failed_chunks = 183
```

## 27.2 Proposed

```text
entities          = 293990
events            =  71832
entity_relations  =  67508
event_arguments   =  89650
```

## 27.3 Accepted prima del Grounding R1 full

```text
entities          = 235603
events            =  60184
entity_relations  =  22250
event_arguments   =  37484
-------------------------
totale accepted   = 355521
```

## 27.4 Rejections

```text
item_rejections = 167459
```

Per tipo:

```text
entity          = 58387
entity_relation = 45258
event_argument  = 52166
event           = 11648
```

## 27.5 Mention match mode del raw validator

```text
EXACT_WITHIN_MENTION_WINDOW              = 278121
WHITESPACE_NORMALIZED_WITHIN_MENTION_WINDOW = 17666
```

## 27.6 Token usage

```text
prompt_tokens     = 63,153,523
completion_tokens = 24,200,305
total_tokens      = 87,353,828
```

Questo Ã¨ un dato operativo importante da conservare per la futura sezione costi.

---

# 28. IntegritÃ  del full run SAFE

Checkpoint state iniziale:

```json
{
  "status": "ALL_CHUNKS_COMPLETED_IN_MEMORY_AND_CHECKPOINT",
  "chunks_total": 24570,
  "checkpoint_loaded_at_process_start": 0,
  "api_calls_this_process": 24536,
  "results_available": 24570,
  "usable": 24387,
  "invalid_or_failed": 183,
  "checkpoint_path": "outputs\\week2\\extraction_full_v5_2\\checkpoint_results.jsonl"
}
```

Conteggi:

```text
checkpoint_results.jsonl     = 24570 record
raw_chunk_extractions.jsonl  = 24536 record
failures.csv                 =    34 record
```

Invariante:

```text
24536 raw + 34 failure = 24570 chunk
```

Quindi tutti i chunk sono contabilizzati.

---

# 29. Failure audit â€” 34 chunk

Breakdown del primo full SAFE run:

```text
RateLimitError                    = 18
BadRequestError                   = 14
ContentFilterFinishReasonError    =  2
--------------------------------------
Totale                            = 34
```

## 29.1 RateLimitError

I 18 rate limit erano considerati potenzialmente transitori e quindi candidati a retry selettivo.

Erano concentrati in due report CyberMonitor:

```text
CM:d31648d83d04cc22669f21fa92ee48345e76e062
14 chunk

CM:d44d93c12fce2403517bf53705dfd78dbb61ae51
4 chunk
```

## 29.2 Content filter

I 16 errori rimanenti erano:

```text
14 BadRequestError / content_filter
2 ContentFilterFinishReasonError
```

Sono stati osservati trigger come:

```text
jailbreak
violence
hate
sexual
```

in testi CTI legittimi che contengono materiale aggressivo/sensibile.

Decisione:

```text
NON retry automatico infinito con lo stesso prompt
```

Questi casi vengono mantenuti come failure espliciti.

---

# 30. Selective retry dei soli RateLimitError

Ãˆ stato preparato un retry che doveva rimuovere dal checkpoint SOLO i 18 failure transitori.

Script:

```text
src/week2_prepare_rate_limit_retry.py
```

Scopo:

```text
- non toccare i risultati buoni;
- non ritentare i content-filter terminali;
- rendere pending soltanto i 18 RateLimitError;
- conservare un backup del checkpoint.
```

Marker:

```text
WEEK2_V5_2_RATE_LIMIT_RETRY_PREPARE_OK
```

Risultato prepare:

```text
checkpoint_before = 24570
checkpoint_after  = 24552
pending_retry_chunks = 18
terminal_failures_preserved = 16
```

Backup:

```text
outputs/week2/extraction_full_v5_2/checkpoint_results_before_rate_limit_retry_01.jsonl
```

Expected resume:

```text
checkpoint_loaded = 24552
pending = 18
total = 24570
```

---

# 31. Retry effettivo e problema Azure

Comando:

```powershell
python src\week2_schemafree_extraction_v5_2.py `
  --config configs\week2_extraction_full_v5_2_FROZEN.yaml
```

Resume osservato:

```text
SAFE_RESUME_STATE: checkpoint_loaded=24552; pending=18; total=24570
```

Ma il retry non ha prodotto nuove risposte utili.

Failure finali del retry:

```text
AuthenticationError               = 18
BadRequestError                   = 14
ContentFilterFinishReasonError    =  2
```

Per i 18:

```text
HTTP 401
Access denied due to invalid subscription key or wrong API endpoint
```

## 31.1 Diagnosi

Ãˆ stato verificato che:

```text
.env viene caricato correttamente
endpoint presente
deployment presente
API key presente
```

La key Ã¨ stata anche sostituita, ma il problema reale emerso successivamente era:

```text
credito Azure for Students esaurito
```

Sottoscrizione:

```text
Azure for Students
credito iniziale = 100 USD
attivata circa 1 mese prima
credito completamente consumato
```

Quindi non era disponibile un rinnovo annuale immediato.

## 31.2 Decisione metodologica

Non si Ã¨ cambiato modello/provider per gli ultimi 18 chunk.

Motivo:

```text
mischiare un modello diverso dentro la stessa extraction V5.2
renderebbe meno pulita la baseline sperimentale
```

Si Ã¨ quindi deciso di:

```text
- preservare i 34 failure upstream;
- non falsificare dati mancanti;
- procedere con il grounding offline sui 24.536 raw disponibili.
```

Copertura raw:

```text
24536 / 24570 = circa 99.86%
```

---

# 32. Grounding R1 full-corpus

Runner verificato:

```text
src/week2_revalidate_v5_2_grounding_r1_generic.py
```

Help:

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py --help
```

CLI:

```text
usage: week2_revalidate_v5_2_grounding_r1_generic.py [-h] --config CONFIG
```

Comando full:

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py `
  --config configs\week2_v5_2_grounding_r1_full_corpus_FROZEN.yaml
```

Marker:

```text
WEEK2_V5_2_GROUNDING_R1_OK
```

Azure:

```text
azure_calls_made = 0
```

Quindi il grounding finale Ã¨ interamente offline.

---

# 33. Risultati Grounding R1 full-corpus

Chunk rivalidati:

```text
24536
```

Status:

```text
VALID_WITH_REJECTIONS = 16152
VALID                 =  4140
VALID_EMPTY           =  4095
INVALID               =   149
--------------------------------
Totale                = 24536
```

Nota:

```text
i 34 FAILED upstream non sono presenti qui
perchÃ© non esiste una raw response da groundare
```

## 33.1 Accepted grounded finali

```text
entities          = 256960
events            =  66856
entity_relations  =  32079
event_arguments   =  55771
-------------------------
totale accepted   = 411666
```

Rejections:

```text
111314
```

Per tipo:

```text
entity          = 37030
entity_relation = 35429
event_argument  = 33879
event           =  4976
```

---

# 34. Effetto esatto del Grounding R1

Prima:

```text
accepted = 355521
rejected = 167459
```

Dopo:

```text
accepted = 411666
rejected = 111314
```

Differenza:

```text
411666 - 355521 = 56145
167459 - 111314 = 56145
```

Quindi:

```text
56145 item
sono passati da rejected a accepted
```

senza creare o perdere item.

Invariante:

```text
prima:
355521 + 167459 = 522980

dopo:
411666 + 111314 = 522980
```

Questa Ã¨ una verifica di integritÃ  molto importante.

---

# 35. Invarianti sugli status

Prima R1:

```text
VALID_WITH_REJECTIONS = 17674
VALID                 =  2618
VALID_EMPTY           =  4095
INVALID               =   149
```

Dopo R1:

```text
VALID_WITH_REJECTIONS = 16152
VALID                 =  4140
VALID_EMPTY           =  4095
INVALID               =   149
```

Differenza:

```text
VALID_WITH_REJECTIONS: -1522
VALID:                 +1522
VALID_EMPTY:                0
INVALID:                    0
```

Interpretazione:

```text
R1 ha risolto grounding/rejection
senza trasformare artificialmente empty o invalid
```

---

# 36. Mention grounding modes finali

```text
EXACT                               = 292865
WHITESPACE_NORMALIZED               =  29809
PDF_LIGATURE_AND_WHITESPACE_NORMALIZED = 1142
```

Somma:

```text
292865 + 29809 + 1142 = 323816
```

Accepted mention:

```text
entities + events
256960 + 66856 = 323816
```

Quindi la somma coincide esattamente.

---

# 37. Mention window modes finali

```text
MODEL_WINDOW                       = 295293
LOCAL_ADJACENT_EXPANSION_L0_R1    =  23156
LOCAL_ADJACENT_EXPANSION_L1_R0    =   5367
```

La local expansion rimane limitata a una sola unitÃ  adiacente.

---

# 38. Evidence resolution modes finali

```text
MODEL_EVIDENCE          = 351143
LOCAL_ENDPOINT_CLOSURE  =  60523
```

Somma:

```text
351143 + 60523 = 411666
```

che coincide con tutti gli accepted item.

---

# 39. Nota sui VALID_EMPTY

Il summary finale contiene esplicitamente:

```text
Raw V5.2 items with proposed=0 remain VALID_EMPTY;
offline grounding cannot recover semantic omissions.
```

Questa Ã¨ una scelta corretta:

```text
Grounding R1
non Ã¨ un secondo extractor
```

R1 puÃ² validare/localizzare ciÃ² che Ã¨ stato proposto; non deve inventare item mancanti.

---

# 40. Artefatti finali Grounding R1

Directory autorevole:

```text
outputs/week2/extraction_full_v5_2_grounding_r1/
```

File:

```text
chunk_validation.csv
entity_mentions.csv
entity_relations.csv
event_arguments.csv
event_mentions.csv
item_rejections.csv
summary.json
artifact_hashes_sha256.csv
freeze_receipt.json
```

Dimensioni osservate prima del manifest/freeze:

```text
chunk_validation.csv   3,105,665 bytes
entity_mentions.csv   90,984,907 bytes
entity_relations.csv  12,517,887 bytes
event_arguments.csv   21,079,184 bytes
event_mentions.csv    25,644,967 bytes
item_rejections.csv   17,729,421 bytes
summary.json               1,794 bytes
```

---

# 41. Controllo CSV â€” errore da evitare

Primo tentativo di conteggio:

```powershell
Get-Content <file.csv> | Measure-Object -Line
```

Produsse falsi conteggi:

```text
entity_mentions.csv   608404 linee fisiche
event_mentions.csv    168896 linee fisiche
...
```

Questo NON indicava corruzione.

## Causa

I CSV contengono campi multilinea.

Quindi:

```text
riga fisica
!=
record CSV
```

## Metodo corretto

```powershell
$dir = "outputs\week2\extraction_full_v5_2_grounding_r1"

$files = @(
    "chunk_validation.csv",
    "entity_mentions.csv",
    "event_mentions.csv",
    "entity_relations.csv",
    "event_arguments.csv",
    "item_rejections.csv"
)

$results = foreach ($f in $files) {
    $path = Join-Path $dir $f

    [PSCustomObject]@{
        File     = $f
        DataRows = (Import-Csv $path | Measure-Object).Count
    }
}

$results | Format-Table -AutoSize
```

Risultato corretto:

```text
chunk_validation.csv    24536
entity_mentions.csv    256960
event_mentions.csv      66856
entity_relations.csv    32079
event_arguments.csv     55771
item_rejections.csv    111314
```

Questi valori coincidono con `summary.json`.

---

# 42. SHA-256 degli artefatti finali

Comando usato:

```powershell
$dir = "outputs\week2\extraction_full_v5_2_grounding_r1"

Get-ChildItem $dir -File |
Where-Object { $_.Name -ne "artifact_hashes_sha256.csv" } |
ForEach-Object {
    $h = Get-FileHash $_.FullName -Algorithm SHA256

    [PSCustomObject]@{
        File   = $_.Name
        SHA256 = $h.Hash.ToLower()
        Bytes  = $_.Length
    }
} |
Sort-Object File |
Export-Csv (Join-Path $dir "artifact_hashes_sha256.csv") -NoTypeInformation

Import-Csv (Join-Path $dir "artifact_hashes_sha256.csv") |
Format-Table -AutoSize
```

Hash:

```text
chunk_validation.csv
4a239b01b379156222aac2f760e83710b2c50cf1a93f08e072aa60ce01418e8e

entity_mentions.csv
1e282b3d2252e5b4dece813920a63405bdde1d2c0a059090f25b43e39317a7f0

entity_relations.csv
7dca628eaf8b9a47043ed3600722f619585033ed8a1de27fadf6b557b36bad0a

event_arguments.csv
d58b8134ee83afac8448dc75d8e05ff31296a44a7b18ac8ac1938798fdb973bc

event_mentions.csv
6b47c2974268973582ba199a615ff38c6e0c021daed7ae9db1386e30019d1b60

item_rejections.csv
ef3aa070b224c6b45dbfa37d5dcaa5d0d2605cd53d7d30605ab2a9c263e32778

summary.json
a611351081017e6c734378c589ab117c924f6aa3f9074c29d32c7c44718eaf40
```

---

# 43. Freeze receipt finale

Ãˆ stato creato:

```text
outputs/week2/extraction_full_v5_2_grounding_r1/freeze_receipt.json
```

Contenuto:

```json
{
  "status": "WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN",
  "experiment_id": "week2-v5-2-grounding-r1-full-corpus",
  "source_run": "week2-schemafree-extraction-full-v5-2",
  "frozen_at": "2026-09-04T10:54:46.0042529+02:00",
  "azure_calls_grounding": 0,
  "corpus_chunks": 24570,
  "chunks_revalidated": 24536,
  "upstream_extraction_failures": 34,
  "accepted_items": 411666,
  "item_rejections": 111314,
  "artifact_manifest": "artifact_hashes_sha256.csv",
  "artifact_manifest_sha256": "29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9"
}
```

Manifest SHA-256 che identifica la baseline:

```text
29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9
```

Status finale:

```text
WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN
```

---

# 44. Copertura finale e failure upstream

Corpus chunk:

```text
24570
```

Raw LLM disponibili:

```text
24536
```

Failure upstream:

```text
34
```

Copertura:

```text
24536 / 24570 â‰ˆ 99.86%
```

I 34 failure NON devono essere nascosti.

Stato al momento del freeze:

```text
18 AuthenticationError
14 BadRequestError / content filter
2 ContentFilterFinishReasonError
```

Nota storica:

```text
i 18 AuthenticationError corrispondono ai 18 chunk
originariamente RateLimitError selezionati per retry;
il retry Ã¨ avvenuto dopo l'esaurimento del credito Azure.
```

---

# 45. PerchÃ© la Week 2 puÃ² essere considerata COMPLETE nonostante i 34 failure

Il risultato Ã¨ difendibile perchÃ©:

```text
1. tutti i 24570 chunk sono contabilizzati;
2. non sono stati inventati dati per i 34 mancanti;
3. i failure sono persistiti come failure espliciti;
4. la copertura raw Ã¨ â‰ˆ99.86%;
5. Grounding R1 ha lavorato solo sui raw realmente disponibili;
6. gli output grounded sono internamente consistenti;
7. l'intera baseline Ã¨ hashata e congelata;
8. il Layer 1 della Week 3 potrÃ  caricare soltanto assertion realmente supportate.
```

Il Cancello 2 della Week 3 riguarda:

```text
100% degli archi caricati deve avere provenance/evidenza
```

Non significa:

```text
100% dei chunk deve necessariamente produrre una extraction
```

---

# 46. Stato delle attivitÃ  manuali da non sovrastimare

## Completato/registrato

```text
Test20 inspection/iteration
challenge/problem audit
human-confirmed recovery omissions
manual recovery QA 100 item
negative control 9 empty
```

## Non dichiarare completato senza ulteriore prova

```text
manual_chunk_review_20.csv
```

Il file esiste, ma il diario finale non contiene una conferma formale della review manuale del chunking.

Questa distinzione Ã¨ importante per non trasformare un artefatto â€œgeneratoâ€ in una QA â€œeffettivamente completataâ€.

---

# 47. Script Week 2 sicuramente autorevoli/confermati

| Script | Comando/uso | Scopo | Stato |
|---|---|---|---|
| `src/week2_schemafree_extraction_v5_2.py` | `python ... --config configs\week2_extraction_full_v5_2_FROZEN.yaml` | Estrazione schema-free V5.2 | **autorevole** |
| `src/week2_revalidate_v5_2_grounding_r1_generic.py` | `python ... --config configs\week2_v5_2_grounding_r1_full_corpus_FROZEN.yaml` | Grounding R1 generico full-corpus | **autorevole** |
| `src/week2_revalidate_v5_2_grounding_r1.py` | rivalidazione R1 in fasi precedenti | Grounding V5.2 su scope controllato | storico/utility |
| `src/week2_prepare_rate_limit_retry.py` | preparazione retry selettivo | Rimuove solo RateLimitError dal checkpoint | completato |
| `src/week2_schemafree_extraction_v5_2.py.pre_safe_checkpoint.bak` | backup | Versione pre checkpoint/resume | storico, non usare |
| SAFE-patched `src/week2_schemafree_extraction_v5_2.py` | stesso comando finale | checkpoint/resume + sort fix | **versione da mantenere** |

### Nota sui runner storici

Durante la Week 2 sono state eseguite versioni V1/V2/V3/V4/V5/V5.1/V5.2.
I nomi concettuali e gli output sono documentati qui; per ricostruire **tutti i nomi file locali esatti** presenti oggi nel repository usare:

```powershell
Get-ChildItem src,configs -File -Recurse |
Where-Object {
    $_.Name -match 'week2|v5|ground|recovery|test20|chunk'
} |
Select-Object FullName, Length |
Sort-Object FullName |
Format-Table -AutoSize
```

Questo comando Ã¨ preferibile a inventare retroattivamente un filename per una versione storica.

---

# 48. Config autorevoli da non modificare

```text
configs/week2_extraction_full_v5_2_FROZEN.yaml
configs/week2_v5_2_grounding_r1_full_corpus_FROZEN.yaml
```

Config smoke SAFE:

```text
configs/week2_v5_2_safe_runner_smoke3.yaml
```

Questi file devono rimanere immutati se si vuole poter riprodurre/identificare la baseline.

---

# 49. Output autorevoli da non perdere

## Chunking

```text
outputs/week2/chunking_v1/
```

In particolare:

```text
chunks.jsonl
summary.json
```

## Full raw extraction

```text
outputs/week2/extraction_full_v5_2/
```

Artefatti critici:

```text
checkpoint_results.jsonl
checkpoint_state.json
raw_chunk_extractions.jsonl
failures.csv
summary.json
```

## Grounded final

```text
outputs/week2/extraction_full_v5_2_grounding_r1/
```

Artefatti critici:

```text
chunk_validation.csv
entity_mentions.csv
event_mentions.csv
entity_relations.csv
event_arguments.csv
item_rejections.csv
summary.json
artifact_hashes_sha256.csv
freeze_receipt.json
```

---

# 50. Marker di successo / stato incontrati nella Week 2

```text
WEEK2_CHUNKING_OK

WEEK2_V5_2_FULL_CORPUS_SCALE_CONFIG_FREEZE_OK
FULL_CORPUS_V5_2_PLUS_GROUNDING_R1_CONFIG_FROZEN_READY_FOR_SCALE_DECISION

WEEK2_V5_2_FULL_CORPUS_PREFLIGHT_OK
FULL_CORPUS_V5_2_PREFLIGHT_PASS_READY_FOR_EXPLICIT_SCALE_START

WEEK2_V5_2_SAFE_RUNNER_PATCH_OK

WEEK2_EXTRACTION_V5_2_RUN_OK

WEEK2_V5_2_RATE_LIMIT_RETRY_PREPARE_OK

WEEK2_V5_2_GROUNDING_R1_OK

WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_INTEGRITY_PASS

WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN
```

Safety marker importante:

```text
RECOVERY_AUTOMATION_SAFETY_GATE_FAIL
```

Questo non Ã¨ un fallimento della Week 2: Ã¨ il risultato di un test che ha impedito di automatizzare una recovery troppo aggressiva.

---

# 51. Comandi operativi principali â€” riepilogo

## Attivazione

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

## Full V5.2

```powershell
python src\week2_schemafree_extraction_v5_2.py `
  --config configs\week2_extraction_full_v5_2_FROZEN.yaml
```

## Grounding R1 help

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py --help
```

## Grounding R1 full

```powershell
python src\week2_revalidate_v5_2_grounding_r1_generic.py `
  --config configs\week2_v5_2_grounding_r1_full_corpus_FROZEN.yaml
```

## Failure breakdown

```powershell
$failures = Import-Csv outputs\week2\extraction_full_v5_2\failures.csv

$failures |
Group-Object failure_type |
Sort-Object Count -Descending |
Select-Object Count, Name |
Format-Table -AutoSize
```

## Checkpoint state

```powershell
Get-Content outputs\week2\extraction_full_v5_2\checkpoint_state.json -Raw
```

## File grounded

```powershell
Get-ChildItem outputs\week2\extraction_full_v5_2_grounding_r1 |
Select-Object Name, Length, LastWriteTime |
Format-Table -AutoSize
```

## Conteggio record CSV corretto

```powershell
$dir = "outputs\week2\extraction_full_v5_2_grounding_r1"

$files = @(
    "chunk_validation.csv",
    "entity_mentions.csv",
    "event_mentions.csv",
    "entity_relations.csv",
    "event_arguments.csv",
    "item_rejections.csv"
)

$results = foreach ($f in $files) {
    $path = Join-Path $dir $f

    [PSCustomObject]@{
        File     = $f
        DataRows = (Import-Csv $path | Measure-Object).Count
    }
}

$results | Format-Table -AutoSize
```

## Hash artefatti

```powershell
$dir = "outputs\week2\extraction_full_v5_2_grounding_r1"

Get-ChildItem $dir -File |
Where-Object { $_.Name -ne "artifact_hashes_sha256.csv" } |
ForEach-Object {
    $h = Get-FileHash $_.FullName -Algorithm SHA256

    [PSCustomObject]@{
        File   = $_.Name
        SHA256 = $h.Hash.ToLower()
        Bytes  = $_.Length
    }
} |
Sort-Object File |
Export-Csv (Join-Path $dir "artifact_hashes_sha256.csv") -NoTypeInformation
```

---

# 52. Scelte progettuali consolidate

## 52.1 Schema-free significa davvero schema-free

```text
Pydantic = formato
NON = ontologia
```

Tipi e predicati restano emergenti.

## 52.2 Evidence prima di canonicalizzazione

Week 2 produce mention/assertion.

NON produce:

```text
CanonicalEntity
SAME_AS
cluster finali
```

Quelli appartengono ai layer successivi.

## 52.3 Provenance non negoziabile

Un accepted item deve poter essere ricondotto a:

```text
report
chunk
testo
offset
prompt/model/run
```

## 52.4 Grounding conservativo

Meglio:

```text
reject ambiguo
```

che:

```text
fuzzy match che puÃ² collegare evidenza sbagliata
```

## 52.5 No recovery automatica senza safety gate

R2 Ã¨ rimasto:

```text
human-guided / diagnostic
```

## 52.6 No cambio modello per tappare 18 failure

Mantenere consistenza sperimentale Ã¨ piÃ¹ importante di avere un conteggio cosmeticamente perfetto.

## 52.7 Checkpoint obbligatorio per run costosi

Dopo l'incidente del primo full run:

```text
un processo che fa decine di migliaia di chiamate
NON puÃ² dipendere da una singola write finale
```

## 52.8 Hash degli artefatti

Il freeze finale permette di dimostrare che la Week 3 usa esattamente la baseline validata.

---

# 53. Errori/incidenti da ricordare e non ripetere

## 53.1 Fidarsi degli offset LLM

```text
NO
```

Localizzare offline.

## 53.2 Evidence text libero + exact substring troppo rigido

PuÃ² generare false rejection da presentazione/whitespace.

## 53.3 Fuzzy grounding

```text
NO
```

Rischia di trasformare una citazione simile in una falsa provenance.

## 53.4 Relazioni e argomenti evento nello stesso contenitore

```text
NO
```

Separarli.

## 53.5 Ignorare multilinea PDF

```text
NO
```

V5.2 esiste per questo.

## 53.6 Automatizzare R2 dopo aver visto che estrae su reasonable-empty

```text
NO
```

Safety gate fallito.

## 53.7 Full run senza checkpoint

```text
NO
```

Il primo full run ha dimostrato il rischio.

## 53.8 `Measure-Object -Line` per contare CSV multilinea

```text
NO
```

Usare `Import-Csv`.

## 53.9 Retry indiscriminato dei content filter

```text
NO
```

Trattarli come failure espliciti salvo nuova policy sperimentale.

## 53.10 Nascondere i 34 failure

```text
NO
```

Vanno riportati.

---

# 54. Dati numerici finali â€” snapshot sintetico

```text
REPORT
988

CHUNKS
24570

RAW EXTRACTION DISPONIBILE
24536

UPSTREAM FAILURES
34

RAW COVERAGE
â‰ˆ 99.86%

GROUNDING AZURE CALLS
0

GROUNDED CHUNKS
24536

ACCEPTED ENTITY MENTIONS
256960

ACCEPTED EVENT MENTIONS
66856

ACCEPTED ENTITY RELATIONS
32079

ACCEPTED EVENT ARGUMENTS
55771

TOTAL ACCEPTED
411666

TOTAL REJECTED
111314

GROUNDING RECOVERED FROM REJECTED
56145

VALID_EMPTY
4095

INVALID
149
```

---

# 55. Stato finale Week 2

```text
WEEK 0
COMPLETE

WEEK 1
COMPLETE
Gate 1 PASS

WEEK 2
- corpus input 988 report: COMPLETE
- chunking 24570 chunk: COMPLETE
- absolute offsets / coverage validation: COMPLETE
- schema-free extraction design: COMPLETE
- Test20 iterations: COMPLETE
- V5.2: COMPLETE
- Grounding R1 policy: COMPLETE
- recovery experiment: COMPLETE
- automatic recovery safety gate: FAIL -> recovery disabled, decision frozen
- scale freeze: COMPLETE
- preflight: COMPLETE
- safe runner checkpoint/resume: COMPLETE
- full extraction: COMPLETE
- failure audit: COMPLETE
- full grounding R1 offline: COMPLETE
- CSV integrity: COMPLETE
- SHA-256 artifact freeze: COMPLETE

WEEK 2 STATUS
COMPLETE
```

---

# 56. Baseline da usare nella Week 3

**NON usare come input principale:**

```text
outputs/week2/extraction_full_v5_2/
```

perchÃ© contiene la raw extraction pre-grounding.

**Usare come baseline autorevole per l'Evidence Graph:**

```text
outputs/week2/extraction_full_v5_2_grounding_r1/
```

Identificata da:

```text
artifact_manifest_sha256 =
29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9
```

CSV principali per il futuro loader Neo4j:

```text
chunk_validation.csv
entity_mentions.csv
event_mentions.csv
entity_relations.csv
event_arguments.csv
```

Rejections da preservare per audit:

```text
item_rejections.csv
```

---

# 57. Passaggio concettuale alla Week 3

La Week 2 risponde alla domanda:

```text
â€œChe cosa Ã¨ stato estratto dal testo e quale evidenza lo supporta?â€
```

La Week 3 deve trasformare questo risultato in un Evidence Graph immutabile:

```text
Report
Chunk
EvidenceSpan
EntityMention
EventMention
RelationAssertion
```

Regola:

```text
Week 3 NON deve modificare semanticamente la baseline Week 2.
```

Il loader Neo4j deve:
- importare;
- conservare provenance;
- essere idempotente;
- non canonicalizzare;
- non fare entity resolution;
- non fondere mention;
- mantenere distinguibili osservazione e interpretazione.

---

# 58. Nota sul Gate della Week 3

L'obiettivo successivo non Ã¨ â€œavere zero failure di extractionâ€.

L'obiettivo Ã¨:

```text
ogni arco osservato CARICATO
deve essere riconducibile a evidenza testuale
```

I 34 chunk senza raw extraction restano esplicitamente fuori dalle assertion estratte.

Questo mantiene il principio:

```text
assenza di dato
!=
dato inventato
```

---

# 59. Checklist prima di iniziare Week 3

```text
[âœ“] 988 report congelati dalla Week 1
[âœ“] 24570 chunk congelati
[âœ“] chunk hash disponibile
[âœ“] prompt V5.2 hashato
[âœ“] config full V5.2 frozen
[âœ“] Grounding R1 frozen
[âœ“] 24536 chunk grounded
[âœ“] 34 failure contabilizzati
[âœ“] CSV count verificati con parser CSV
[âœ“] SHA-256 artefatti
[âœ“] freeze receipt
[âœ“] recovery automatica disabilitata
[âœ“] baseline autorevole identificata
```

---

# 60. Riferimenti interni del progetto

Piano principale:

```text
tesi-cti-kg-piano-esecutivo(1).md
```

Sezione rilevante:

```text
Settimana 2 â€” Estrazione aperta, prima versione
```

Principio architetturale che motiva tutta la Week 2:

```text
Layer 1 â€” Evidence Graph
immutabile
provenance-aware
```

La Week 2 prepara i dati che la Week 3 caricherÃ  in Neo4j.

---

# 61. Nota finale di riproducibilitÃ

La combinazione autorevole della Week 2 Ã¨:

```text
CORPUS WEEK1 FINALE
988 report
        â†“
SEMANTIC RECURSIVE CHUNKING V1
24570 chunk
        â†“
OPEN EXTRACTION V5.2
prompt frozen
        â†“
24536 raw responses + 34 explicit failures
        â†“
GROUNDING R1 OFFLINE
        â†“
411666 accepted grounded items
111314 rejected items
        â†“
INTEGRITY CHECK
        â†“
SHA-256 MANIFEST
        â†“
FREEZE RECEIPT
```

IdentitÃ  finale:

```text
experiment:
week2-v5-2-grounding-r1-full-corpus

manifest:
29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9

status:
WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN
```

---

# 62. Chiusura

La Week 2 non va interpretata soltanto come â€œabbiamo fatto chiamate a un LLMâ€.

Il risultato progettuale reale Ã¨:

```text
una baseline schema-free,
versionata,
grounded,
auditabile,
con provenance,
con failure espliciti,
senza recovery aggressiva,
riproducibile
e congelata per il caricamento nel Layer 1.
```

Questo Ã¨ l'input ufficiale per la Week 3.

