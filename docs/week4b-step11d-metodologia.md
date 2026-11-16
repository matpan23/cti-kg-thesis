# Week 4b â€” STEP 11D: Evidence-aware clustering diagnostics

## 1. Motivazione e relazione con il piano esecutivo

Nel piano della tesi *Knowledge Graph CTI text-first, LLM-native*, la Week 4b prevede: embedding dei predicati, HDBSCAN + agglomerativo, definizione dei cluster via LLM e misurazione del compression ratio. Il piano richiama espressamente il rischio di sovra-generalizzazione e prescrive l'ispezione manuale dei cluster.

Il pilot STEP 11B ha prodotto 25 cluster candidati per `entity_relations` (231/800 elementi assegnati) e 24 cluster per `event_arguments` (307/800 assegnati). Il successivo STEP 11C ha documentato relazioni non equivalenti nello stesso gruppo, quali `renamed to` / `renamed from`, `owned by` / `chief executive officer at`, `notifies of` / `does not notify` e `object replaced` / `time period`.

Di conseguenza **non** Ã¨ corretto promuovere i 49 gruppi a etichette canoniche. Lo STEP 11D aggiunge analisi delle coppie e ricerca di provenienza prima della nuova sperimentazione.

## 2. Input effettivi e vincoli

| Origine | Percorso nel progetto | Utilizzo |
|---|---|---|
| STEP 11C | `outputs/week4/week4b/week4b-semantic-review-v1/review_members.csv` | ID del predicato, gruppo proposto, indice dell'embedding, superficie |
| Alternativa STEP 11C | `outputs/week4/week4b/week4b-semantic-audit-v1/members_review_template_538.csv` | Fallback se il file precedente manca |
| Audit STEP 11C | `outputs/week4/week4b/week4b-semantic-audit-v1/counterexample_pairs_24.csv` | Controesempi obbligatori della coda |
| STEP 10 | `outputs/week4/week4b/week4b-embedding-full-v1/` | Matrici finali 3072D, metadati e SHA-256 |
| STEP 4b | `outputs/week4/week4b/week4b-embedding-input-v1/` | CSV congelati con `predicate_ids`, per il join alle asserzioni |
| Facoltativo | CSV di provenance reali del progetto | Frasi, soggetto/oggetto o ruolo, report sorgente |

Gli ID `embedding_request_id` e `predicate_id` vanno usati come chiavi tecniche di join. **La somiglianza del predicato non Ã¨ una chiave valida per ricostruire la provenance**.

I dati del pilot sono due universi distinti: `ENTITY_RELATION` indica un rapporto fra entitÃ , `EVENT_ARGUMENT` tende a esprimere un ruolo argomentale. Non devono essere inseriti nella stessa classe canonica soltanto perchÃ© hanno vettori simili.

## 3. Metodo STEP 11D

1. **Verifica di integritÃ :** hashing SHA-256 di matrice/metadati/CSV congelato, controllo della posizione e identitÃ  dei 538 elementi nella matrice completa.
2. **Confronto originale:** calcolo della similaritÃ  coseno tra membri dello stesso gruppo usando i vettori **3072D senza PCA**, mantenendo nel review queue i primi `k=3` vicini e il rappresentante del gruppo.
3. **Contrasti noti:** aggiunta obbligatoria delle 24 coppie di controesempi dell'audit precedente, anche quando non compaiono tra i primi vicini.
4. **Alert lessicali:** flag per negazione/polaritÃ , rinomina nella direzione opposta e possibili ruoli inversi. Sono promemoria, **non inferenze semantiche**.
5. **Join contestuale:** quando fornito un CSV di asserzioni reali, usa l'uguaglianza esatta di `embedding_request_id` oppure di uno dei `predicate_ids` associati. Il match esatto della stringa di evidenza in un report Ã¨ un secondo controllo, non un giudizio semantico.
6. **Coda di revisione umana:** campi vuoti da compilare dopo aver verificato soggetto, oggetto / ruolo, direzione, temporalitÃ , negazione e frase originale.

## 4. Stati di provenance

| Stato | Significato | Cosa NON implica |
|---|---|---|
| `MISSING_PROVENANCE` | Nessuna riga sorgente collegata per ID | Non implica predicato falso |
| `ID_JOIN_REVIEW_REQUIRED` | Associazione tramite ID presente, ma manca una verifica testuale diretta | Non implica relazione vera |
| `SPAN_FOUND_NOT_SEMANTICALLY_VALIDATED` | La frase compare nel file report locale indicato da `report_path` | Non implica equivalenza tra i predicati |

Nell'export `context_evidence.csv` lo stato `ID_JOIN_EVIDENCE_NOT_LOCATED` indica che ci sono evidenza/indirizzo, ma la frase non Ã¨ stata localizzata nel report locale; puÃ² dipendere anche dalla disponibilitÃ  dei file.

## 5. Schema consigliato del CSV di provenance

Un eventuale CSV sorgente (non creato artificialmente) puÃ² utilizzare, ad esempio:

```text
predicate_id,report_id,report_path,evidence_text,subject,object,argument_role,assertion_kind
```

Si puÃ² usare `embedding_request_id` **al posto** di `predicate_id`. Sono accettati anche alias documentati: `source_sentence`, `source_path`, `head`, `tail`, `role`. Se nella tabella sorgente mancano entrambe le chiavi, il programma **rifiuta** il file e non tenta un fuzzy matching dei testi.

Le etichette `predicate_ids` nel CSV degli embedding possono rappresentare una lista di ID originali: vengono espanse per trovare le asserzioni che hanno prodotto la voce aggregata.

## 6. Guidelines per chi deve revisionare

Per ogni coppia assegnare una sola delle seguenti classi, **solo dopo aver visto il contesto**:

- `EQUIVALENT`: le due relazioni hanno stessa direzione, polaritÃ  e ruolo degli argomenti nello stesso contesto d'uso.
- `DIFFERENT`: temi affini ma relazioni semanticamente diverse, ad esempio `owned by` vs `chief executive officer at`.
- `INVERSE`: stesse entitÃ  ma direzione argomentale inversa, come `renamed to` e `renamed from` (non unire direttamente).
- `UNCERTAIN`: mancano contesto, referenti, argomenti, o la semantica Ã¨ ambigua.

Annotare anche l'ID del report, la frase citata, le entitÃ  / ruoli e una motivazione. In presenza di negazione (`does not notify`) o modalitÃ  / condizionalitÃ , verificare che non sia persa nel processo di normalizzazione.

I casi `UNCERTAIN` non sono considerati esempi positivi. Due annotatori indipendenti possono annotare un sottoinsieme e risolvere i disaccordi con un arbitro; il Gold Standard preesistente non deve essere riutilizzato per **tarare** soglie e poi valutarle sugli stessi esempi.

## 7. Decisioni per lo STEP 11E

1. Separare la definizione dei cluster `ENTITY_RELATION` dalla normalizzazione degli slot `EVENT_ARGUMENT`.
2. Usare i valori coseno 3072D come strumento di **retrieval dei candidati**; valutare la densitÃ  come informazione aggiuntiva, non certificazione di sinonimia.
3. Confrontare il pilot originale con una nuova strategia che richiede accordo su direzione, negazione, tipo degli argomenti e motivazione contestuale prima del merge.
4. Stabilire soglie su un sottoinsieme di sviluppo annotato separato dal test finale.
5. Solo dopo verifiche e nuova iterazione determinare etichette canoniche, versioni dei mapping e compression ratio, riportando i falsi merge separatamente.

**Non Ã¨ un passaggio di inferenza LLM:** la fase di definizione via LLM del piano Week 4b verrÃ  dopo la revisione e su cluster stabilizzati, sempre con provenance.

## 8. Cosa riferire all'ingegnere o nella tesi

Il sistema ha implementato una pipeline controllata dall'evidenza: le similaritÃ  di embedding sono necessarie per restringere il numero di confronti, ma non bastano a garantire equivalenza semantica. Il fallimento qualitativo del pilot HDBSCAN ha portato a introdurre un controllo esplicito del contesto e della direzione delle relazioni.

**Non riportare precision / recall / F1 nÃ© un compression ratio come risultati dello STEP 11D**: in questa fase non sono stati misurati con annotazioni indipendenti.
