# Week 4b â€” STEP 10/11: policy conservativa e metriche (v1)

**Stato**: `SAFE_BASELINE_COMPLETE_SEMANTIC_VALIDATION_OPEN`. Esportazione offline, nessun nuovo embedding, chiamata Azure, scrittura Neo4j o Gold automatico.

## Input verificati

- Inventario Week 4b: **33,046** predicati raw, **33,044** embedding request, due duplicazioni Unicode.
- Bridge Week 3: **33,046/33,046** etichette con join esatto per tipo+testo e **87,850** asserzioni rappresentate.
- Gate 2 della Week 3: **PASS** per **87,850** asserzioni; ogni asserzione possiede un percorso di provenance completo nell'audit congelato.

## Metriche STEP 11 (baseline, non risultato semantico finale)

| Metrica | Valore |
|---|---:|
| Raw predicati | 33,046 |
| Forme NFKC distinte per universo | 33,044 |
| Duplicazioni NFKC | 2 classi / 2 righe ridotte |
| Compressione ortografica NFKC | 1.00006053Ã— |
| Riduzione ortografica NFKC | 0.00605217% |
| Forme lessicali incluse eventuali decisioni case firmate | 33,043 |
| Gruppi candidati HDBSCAN | 1,843 |
| Copertura candidati su embedding request | 9,622/33,044 (29.12%) |
| Noise HDBSCAN (embedding request) | 23,422 |
| Nuclei esaminati / predicati | 7 / 20 |
| Evidence campionate | 41 |
| Occorrenze dei predicati revisionati nel grafo | 4,384 (4.99% del grafo) |
| Merge semantici firmati | 0 |
| Ratio semantico **finale** | **non disponibile** |

## Regole di interpretazione

1. `canonical_predicate_id` e `canonical_predicate_name` restano vuoti per tutti i raw senza approvazione umana esplicita. Il fallback per l'uso applicativo Ã¨ sempre l'ID raw; non Ã¨ un ID canonico validato.
2. `NFKC` e (eventualmente, dopo firma) `CASE_ONLY` modificano soltanto la **vista lessicale**; non dichiarano equivalenza semantica.
3. `HDBSCAN` produce **candidati**. La copertura 29.12% non Ã¨ una precision/recall e non indica predicati canonici.
4. Le 41 evidence sono un campione mirato, non una valutazione rappresentativa delle 4,384 occorrenze. Il Gate 2 certifica il grounding, non la correttezza dei predicati estratti.
5. Il bridge consente il recupero delle asserzioni per `(assertion_kind, predicate)`, **non** un join 1:1 `predicate_id â†’ assertion_id`.
6. Le raccomandazioni dell'analisi non sono approvazioni. `REJECT_AS_PROPOSED` riguarda i 3 nuclei completi problematici; per gli altri restano necessari criteri di tipo, direzione, modalitÃ , controesempi e firma.
7. Il ratio semantico finale resta `null` fino alla validazione di un registro canonico sufficiente a coprire l'inventario. Lo STEP 12 richiede Gold separato con due annotatori indipendenti. Lo STEP 13 non Ã¨ autorizzato.

## Decisioni umane

Modificare **solo** `outputs/week4/week4b/week4b-step10-11-policy-metrics-v1/step10_human_decisions_v1.csv`; nessuno script inserisce `APPROVE_SEMANTIC_MERGE` di propria iniziativa. Per firmare una decisione compilare `reviewer`, `review_date` (YYYY-MM-DD), `decision_rationale` e `human_signoff=YES`. Per una fusione semantica in piÃ¹ occorrono `approved_canonical_name`, controlli `evidence_checked`, `endpoint_roles_checked`, `counterexamples_checked` a `YES`, e `review_scope_description` non vuoto. Il controllo rifiuta promozioni di nuclei giÃ  `REJECT_AS_PROPOSED` e del nucleo `ORTHOGRAPHIC_CASE_ONLY` a merge semantico.
