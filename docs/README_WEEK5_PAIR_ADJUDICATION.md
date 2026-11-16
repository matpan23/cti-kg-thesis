# Week 5 â€” Adjudication uno-a-uno dei tre report pilota

Versione: `week5-pilot3-pair-adjudication-v1` â€” **offline, read-only sui file storici, zero Azure / Neo4j**.

## PerchÃ© questo passaggio

- Gold della Week4a: **169** asserzioni relazionali, G09 **24**, G11 **58**, G24 **87** (solo 3 report annotati in modo definitivo, non 25).
- Predizioni congelate Week3: **74** `RelationAssertion`, suddivise in **17 `ENTITY_RELATION`** e **57 `EVENT_ARGUMENT`**.
- Recupero sperimentale G24: **14** candidate strutturalmente valide; revisione sulla fonte sincronizzata a **12 `YES` e 2 `NO`**.
- Nuovo universo confrontabile: **17 + 12 = 29 `ENTITY_RELATION`**. I 57 `EVENT_ARGUMENT` restano in un CSV separato, *non* si sommano direttamente al denominatore del benchmark sulle relazioni entitÃ -entitÃ .
- Audit del Gold di G24: **10** associazioni **plausibili e non confermate**, **2** relazioni approvate rispetto alla fonte ma prive di equivalente Gold diretto. I due `NO` non vengono aggiunti alle predizioni.

### Installazione

Estrarre lo ZIP **nella root esistente** `cti-kg-thesis-starter`. Crea/modifica unicamente file dentro `src/` e `docs/`; i risultati saranno generati sotto `outputs/week5/`. Non serve modificare `configs/` e non vengono create cartelle `data/`.

Il pacchetto presuppone giÃ  presenti gli output dei pacchetti precedenti:

- `outputs/week5/pilot3-evaluation-v1/inputs/` (Gold, inventory, report e dump Neo4j originali, con manifest SHA).
- `outputs/week5/g24-recovery-v1/results/structural_candidates_for_human_review.csv` e `inputs/g24_chunks_verified.jsonl`.
- `outputs/week5/g24-semantic-review-v1/inputs/reviewer_submitted_14.csv` **sincronizzato 12 YES/2 NO**.
- `outputs/week5/g24-semantic-review-v1/results/review_vs_gold_provisional_audit_14.csv` **rigenerato dopo la sincronizzazione**.

Se manca un file, il programma **interrompe** l'esecuzione e indica il problema; non esegue mai nuovi download, inferenze LLM o query Neo4j.

### Comandi PowerShell

```powershell
python src/test_week5_pilot3_pair_adjudication.py
python src/week5_pilot3_pair_adjudication.py --check-only
python src/week5_pilot3_pair_adjudication.py --run
```

Risultati:

- `outputs/week5/pilot3-pair-adjudication-v1/results/prediction_ledger_entity_relations_29.csv`: universo sperimentale, con sorgente e span.
- `outputs/week5/pilot3-pair-adjudication-v1/results/gold_suggestions_original_17_top3.csv`: massimo tre candidati Gold ordinati per euristica *non semantica* per ciascuna predizione originale G09/G11.
- `outputs/week5/pilot3-pair-adjudication-v1/results/event_arguments_excluded_57.csv`: argomenti degli eventi, non confusi con le relazioni.
- `outputs/week5/pilot3-pair-adjudication-v1/results/metrics_diagnostic.json`: confronto lessicale operativo, conteggi, status delle metriche mancanti, controfattuale esplicitamente **ipotetico**, SHA degli input.
- `outputs/week5/pilot3-pair-adjudication-v1/results/README_results.md`.
- **`outputs/week5/pilot3-pair-adjudication-v1/reviews/pair_decisions_29.csv`**: unico file che il revisore deve compilare. `--run` lo crea **solo se non esiste**, non sovrascrive decisioni giÃ  inserite.

### Come compilare le 29 decisioni

L'operazione **non Ã¨ una seconda annotazione completa** dei report: Ã¨ un abbinamento tra ciascuna delle 29 predizioni e una specifica asserzione Gold, o l'esclusione documentata dell'abbinamento.

La tabella propone giÃ  10 Gold-ID G24 e una prima valutazione *non vincolante* dei 17 casi G09/G11. I suggerimenti `SUGGEST_MATCH`, `CHECK_COREFERENCE` e `SUGGEST_NO_MATCH` **non sono giudizi umani**, e potrebbero essere errati. Confrontare sempre la frase del modello con il testo Gold.

Per ogni riga:

1. `pair_decision`: scegliere `MATCH`, `NO_MATCH`, oppure `UNCERTAIN` (se il caso richiede un secondo giudice); `PENDING` significa che manca ancora la decisione.
2. Se `MATCH`: compilare `gold_relation_candidate_id` e `gold_assertion_index`. Si possono copiare i campi `suggested_*` **solo dopo aver verificato** equivalenza di soggetto, predicato, oggetto, direzione, evidenza e riferimenti anaforici. Sono ammesse inversioni semantiche motivate, non una semplice somiglianza di stringhe.
3. Se `NO_MATCH`: lasciare entrambi i campi Gold vuoti; spiegare se la predizione non Ã¨ equivalente, se Ã¨ errata o se il Gold non contiene il fatto, senza confondere un'assenza nel Gold con una falsitÃ  intrinseca.
4. Compilare sempre `reviewer_identifier` e `reviewer_reason` per una decisione definitiva.
5. Quando il Gold scelto ha `assertion_status=HEDGED`, impostare `modality_review` su `SOURCE_HEDGE_PRESERVED` o `MODALITY_NOT_REPRESENTED` dopo un controllo esplicito. Una corrispondenza *partial* non implica una corrispondenza *strict*.
6. Non modificare `model_assertion_id`, `model_source`, le superfici o `model_evidence`. La script controlla che siano rimaste intatte.
7. Un Gold-ID puÃ² essere attribuito a **una sola predizione**, all'interno del medesimo report. PiÃ¹ menzioni Gold dello stesso fatto possono restare distinte, perchÃ© questo esperimento misura **istanze annotate**, non un dedup semantico aggregato.

Per vedere se il registro Ã¨ completo, eseguire:

```powershell
python src/week5_pilot3_pair_adjudication.py --score
```

Se Ã¨ ancora presente un `PENDING` o `UNCERTAIN`, lo script stampa `SCORE BLOCKED` e **non scrive metriche**. Se tutte le 29 predizioni sono state adjudicate, genera `scores_after_human_pair_review.json`, `approved_one_to_one_pairs.csv`, `unmatched_gold.csv`.

Il file `scores_after_human_pair_review.json` **non Ã¨ un Cancello 4 PASS**: vale soltanto per i **3 report pilota e per `ENTITY_RELATION`**. Per il Gate4 servono protocollo confrontabile con le baseline, trattamento `EVENT_ARGUMENT`, campione indipendente ampliato, controllo delle tipizzazioni e metrica *partial* dichiarata nella tesi.

## Interpretazione dei risultati disponibili ora

- `exact` nel JSON significa solo **tripla letteralmente coincidente dopo NFKC, casefold e whitespace normalization con direzione invariata**, non equivalenza semantica.
- `partial` resta **null** fino al completamento delle 29 decisioni di corrispondenza *one-to-one*.
- `strict_typed` resta **null**: negli export correnti non sono disponibili in modo confrontabile i tipi di tutti gli elementi e la modalitÃ  epistemica delle predizioni.
- `counterfactual_if_10_suggestions_accepted_and_all_other_19_no_match` e `assistant_proposal_sensitivity_not_a_result` sono **esempi matematici non osservati**, da non citare come risultato sperimentale.
- Il lavoro correttivo Ã¨ stato sviluppato su G24 con ispezione del Gold; G24 Ã¨ **development/debug**, non una stima indipendente di generalizzazione.

## Confronto con EDC

La paper EDC valuta triple anche con metriche token-based *Exact*, *Partial* e *Strict* (con element typing nella *Strict*). Il presente harness sceglie invece di definire un matching **semantico one-to-one mediato da revisione umana** per la *partial CTI*, perchÃ© la pipeline usa predicati schema-free e argomenti evento non assimilabili a triple entitÃ -entitÃ . Pertanto **non chiamare questo score "F1 EDC"** e non confrontare direttamente i valori senza allineare il protocollo e implementare il relativo token-based evaluator.

## Sicurezza e riproducibilitÃ

- Nessuna chiamata Azure, nessun collegamento a Neo4j, nessuna modificazione delle cartelle Week2â€“4 o degli input congelati.
- SHA di Gold e modello originali verificati con il manifest precedente. SHA dei file runtime registrati nel risultato.
- Offsets Gold, predizioni Neo4j e recuperi G24 verificati come substring originale del report.
- PiÃ¹ predizioni verso lo stesso Gold, Gold di report differenti, revisioni parziali, campi alterati: scoring rifiutato.
- Lo script di test usa **solo decisioni sintetiche in memoria**, senza scriverle nel CSV del revisore o presentarle come adjudication reale.
