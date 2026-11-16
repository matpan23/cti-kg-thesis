# Week 4b â€” STEP 10: baseline e policy per la canonicalizzazione

## Decisione sulla base dei dati (12/11/2026)

Nel registro staging congelato: **33.046** predicati raw, **33.044** richieste embedding, **1.843** gruppi candidati. Ogni raw ha `predicate_id` univoco; nessun raw eÌ€ escluso. Le due richieste embedding condivise derivano solo dalle forme Unicode:

- `ERQ-00799`: `defines` e `deï¬nes` â†’ `defines` dopo **NFKC**;
- `EAQ-03523`: `exfiltrated file` e `exï¬ltrated file` â†’ `exfiltrated file` dopo **NFKC**.

La normalizzazione della superficie **non** equivale a una decisione di fusione semantica degli archi del grafo. Anche un'identitaÌ€ lessicale va separata dal grounding della relazione originale.

## Politica operative

1. Il mapping conservativo `raw_to_identity_baseline.csv` conserva **un ID effettivo distinto per ogni raw**. Questo eÌ€ il baseline senza consolidamento, utile nei successivi esperimenti e ablation.
2. I campi `canonical_predicate_id` e `canonical_predicate_name` restano vuoti; `semantic_merge_authorized=NO` per ogni riga.
3. Le due coppie NFKC sono **candidate ortografiche**, non fusioni automatiche. Il CSV `orthographic_decision_template.csv` eÌ€ predisposto, con decisione `PENDING`, per eventuale revisione documentata; il programma non consuma tale template per fondere alcun nodo.
4. **Non promuovere a sinonimi** i 55 predicati della QA percheÌ sono `PLAUSIBLE_NOT_VALIDATED`, o i 9 rigettati, o i 23.422 nel rumore.
5. No **casefolding** come regola automatica di equivalenza: per il dominio CTI mai assumere che capitalizzazione, ruoli di evento, negazione, modalitaÌ€ e direzione siano irrilevanti.
6. Per ogni **fusione semantica non banale** richiedere una decisione versionata che riporti le menzioni sorgente con report e sentence/evidence, compatibilitaÌ€ dei ruoli, decisione motivata, revisore. Il Layer 1 deve poter risalire alla frase originale.
7. Non dichiarare completati STEP 10 / 11 come canonicalizzazione semantica e compression ratio. Il rapporto **1,0000Ã—** eÌ€ *solo il baseline identity/no-merge*, non un risultato di compressione della canonicalizzazione.

## Output e riproducibilitaÌ€

Il codice usa solo la libreria standard Python. Gli SHA del file staging e della config sono controllati; nessun input o checkpoint viene modificato. Output in `outputs/week4/week4b/week4b-step10-identity-baseline-v1`.

Le definizioni dei cluster restano **proposte**, non nomi approvati. Non viene effettuata alcuna chiamata Azure o scrittura Neo4j. Lo STEP 12 useraÌ€ il Gold Standard **indipendente** dal giudice LLM.
