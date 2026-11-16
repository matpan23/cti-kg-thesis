# Week 5 â€” Valutazione dell'estrazione, pilot3

**Pacchetto riproducibile, senza dipendenze Python esterne.**

Questo pacchetto avvia la Week 5 sulla base delle annotazioni congelate Week 4a e delle 74 asserzioni Neo4j esportate per i report G09/G11/G24. Non sostituisce l'annotazione Gold e non effettua nessuna chiamata Azure/Neo4j.

## Dove estrarre

Estrarre il contenuto dello ZIP nella **root giÃ  esistente** `cti-kg-thesis-starter/`. Lo ZIP contiene esclusivamente:

- `src/week5_evaluation_pilot.py`
- `src/test_week5_evaluation_pilot.py`
- `docs/README_WEEK5_PILOT3.md`
- `docs/week5_evaluation_protocol_v1.md`
- `outputs/week5/pilot3-evaluation-v1/inputs/` â€” snapshot verificabili del Gold, dell'export Neo4j e dei tre report
- `outputs/week5/pilot3-evaluation-v1/results/` â€” risultati del pilot3 giÃ  calcolati, manifest e template di revisione

**Nessuna nuova directory nella root, nessuna cartella `data`, nessuna modifica a `configs`**. I file sorgenti Week 4a e Week 3 restano immutati.

## Come eseguire

Da PowerShell nella root del progetto, con `.venv` attivo:

```powershell
python src/test_week5_evaluation_pilot.py
python src/week5_evaluation_pilot.py --check-only
python src/week5_evaluation_pilot.py --run
```

`--check-only`: controlla SHA-256, cardinalitÃ , riferimenti endpoint e corrispondenza esatta degli offset senza scrivere file. `--run`: rigenera le metriche diagnostiche e le liste di candidati; **non sovrascrive** `human_pair_review_template.csv` se esiste giÃ  (per proteggere eventuali revisioni manuali).

### File importanti

- `results/evaluation_metrics.json`: metriche effettivamente calcolabili e metriche non ancora valutabili.
- `results/evaluation_report.md`: sintesi del confronto.
- `results/report_counts.csv`: cardinalitÃ  per report.
- `results/all_within_report_candidate_pairs.csv`: tutte le combinazioni Gold Ã— modello **nello stesso report**, utili a cercare abbinamenti non in shortlist.
- `results/ranked_review_shortlist.csv`: campione prioritizzato con etichette, endpoint, frasi, offset e score di **ordinamento**, NON una probabilitÃ  di correttezza.
- `results/entity_relation_first_pass_17.csv`: punto di partenza leggero: un candidato Gold prioritario per ciascuna delle 17 ENTITY_RELATION; un candidato NON e un TP.
- `results/human_pair_review_template.csv`: copia modificabile delle righe prioritarie, inizialmente tutte `PENDING`.
- `results/results_manifest_sha256.json`: hash dei risultati generati.

## Cosa significa la F1 disponibile

La `lexical_exact_operational_*` misura **esclusivamente** l'uguaglianza di soggetto, predicato e oggetto, conservando la direzione, dopo NFKC, casefold e normalizzazione spazi. Ãˆ un'indicazione lessicale stretta e **non sostituisce** le tre metriche canoniche EDC che il piano della tesi chiede di operazionalizzare. L'etichetta `partial_semantic.f1` Ã¨ intenzionalmente `null` fino alla verifica delle equivalenze. La `strict_typed.f1` Ã¨ `null` perchÃ© non si possono estrarre con certezza tipi comparabili dalle colonne disponibili. Il **Cancello 4 non viene dichiarato nÃ© PASS nÃ© FAIL**.

Il Gold Week 4a qui disponibile contiene relazioni *entity-pair* su 3 report, mentre l'export Neo4j contiene 17 `ENTITY_RELATION` + 57 `EVENT_ARGUMENT`: trattare automaticamente queste ultime come relazioni tra entitÃ  altererebbe denominatori, TP e F1.

## Cosa fare dopo questo primo pacchetto

1. Esaminare la shortlist e individuare, **a livello semantico**, le associazioni corrette e quelle false. La shortlist non esclude l'esistenza di una corrispondenza fuori dalla selezione: Ã¨ disponibile l'universo completo per ciascun report.
2. Concordare/definire un protocollo di scoring indipendente per `partial` e per il trattamento degli `EVENT_ARGUMENT` (valutazione separata o proiezione documentata e validata).
3. Valutare le baseline Neo4j GraphRAG `schema="FREE"` e LlamaIndex `DynamicLLMPathExtractor` **sullo stesso insieme di report**.
4. Prima del Gate 4 sull'intero campione, chiarire il Gold dei 25 report selezionati: nel materiale congelato attuale solo G09/G11/G24 hanno Gold semantico finale.

Il pacchetto non contiene chiavi API, non interroga il network e non modifica Neo4j.
