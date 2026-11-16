# Protocollo operativo Week 5 â€” v1 (pilot3)

## Fonti autorevoli

- `week4a.zip`: Gold delle relazioni v1.2 congelato (`169` asserzioni su `166` coppie PRESENT, con `325` coppie ABSENT) e inventory entitÃ .
- CSV di Neo4j esportato per i tre report Gold: `74` RelationAssertion, di cui `17 ENTITY_RELATION` e `57 EVENT_ARGUMENT`.
- Testi autorevoli G09/G11/G24 e offset assoluti, controllati tramite slice Python; SHA verificati con `input_manifest.json`.

Nessun evento, tipo, soggetto, oggetto o giudizio semantico Ã¨ inventato.

## DifficoltÃ  metodologica

Il piano richiede **exact, partial, strict**. Non specifica nel dettaglio una regola computazionale per le relazioni con predicato libero e due universi non isomorfi. Abbiamo quindi implementato **soltanto una baseline exact lessicale operativa** (con etichetta esplicita), separando le metriche non identificabili con questi input.

**Exact lessicale operativo:** stesso `report_id` e stesse stringhe normalizzate per `(subject, predicate, object)` con direzione. NFKC, casefold, spazi compressi. I tipi non entrano nel match; nessuna fusione da thesaurus o sinonimi. Per duplicati: un TP per occorrenza massima possibile (`min(n_gold,n_pred)`), evitando doppio conteggio. P/R/F1 micro calcolati sui denominatori espliciti.

**Partial semantico, da definire/annotare:** una coppia con nomi diversi puÃ² esprimere lo stesso fatto (e.g. `used tool` versus `uses`), ma eguaglianza degli endpoint o sovrapposizione delle evidenze non sono sufficienti per dichiararla TP. Occorre validare significato, direzione, modalitÃ  e contesto. Non attribuire F1 prima di un adjudication di match con policy per missing e unmatched.

**Strict tipizzato, non calcolato:** il Gold attuale identifica mention per span e coppie relazionali, ma non fornisce per entrambe le parti un vocabolario di tipi endpoint comparabile a quello della pipeline. `assertion_kind` non Ã¨ il tipo dell'entitÃ . Segnalare `null` finchÃ© non viene definito il mapping dei tipi e validato.

## Due universi da tenere distinti

- **Gold:** 169 asserzioni tra due mention entitÃ  accettate; direzione scelta dagli annotatori.
- **Neo4j:** 17 archi `ENTITY_RELATION` e 57 archi `EVENT_ARGUMENT`, con semantica del ruolo evento, non equivalenti automaticamente alla tripla fra le due mention Gold.

L'harness riporta sia il confronto *tutte le 74 asserzioni contro il Gold* come indicatore lessicale descrittivo sia il confronto *solo 17 ENTITY_RELATION* come baseline piÃ¹ simile al task, **senza presentare nessuno dei due come recall semantica definitiva**.

## Come usare la coda di review

L'universo completo di confronto Ã¨ il prodotto cartesiano GoldÃ—modello **all'interno dello stesso report**. Il rank assegna prioritÃ  con similaritÃ  superficiale di endpoint/predicato e overlap evidenze; serve esclusivamente a rendere la review gestibile.

La shortlist include i primi 5 candidati per ciascuna asserzione modello e i primi 2 per ciascuna asserzione Gold. Di conseguenza ogni asserzione compare in almeno una coppia, **ma non Ã¨ garantito che un match semantico corretto sia tra le righe selezionate**. Quando si ricerca un match non presente usare `all_within_report_candidate_pairs.csv` e il testo sorgente.

Nel template, `human_decision` resta `PENDING`. Possibili etichette future, **solo previa policy condivisa**: `MATCH_FULL`, `MATCH_PARTIAL`, `NO_MATCH`, `UNCERTAIN`. Le decisioni umane devono specificare `reviewer`, `review_date`, `rationale` e il criterio adottato; l'applicazione corrente non converte la shortlist in metriche senza una procedura di adjudication e matching 1-a-1.

## QualitÃ , comparabilitÃ  e gate

Il Gate 4 del piano prescrive F1 partial â‰¥0,75 **sul Gold**. I tre report costituiscono un *pilot diagnostico*, non una stima sui 25 report selezionati. Qualsiasi confronto con baseline deve usare identici report, estrazione, normalizzazione, scoring e budget dichiarati. Il valore `Gate 4 = NOT_ASSESSED` Ã¨ voluto, non indica FAIL.
