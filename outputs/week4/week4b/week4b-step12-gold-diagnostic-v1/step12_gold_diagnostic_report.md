# STEP 12 â€” Audit diagnostico del Gold Week 4a â†” inventario Week 4b

**Stato: audit diagnostico completato; valutazione della canonicalizzazione semantica NON calcolabile con questo Gold.**

## Fonti congelate

- ZIP utente: `week4a.zip`, SHA256 `0223f0e4de694b536490b08ff78c36a8805d6f23bcee6f0aab33a4a3854f8a50`.
- Registro: `raw_to_candidate_qa_staging.csv`, SHA256 `854e2ccc3d1db3151ab2701fa68b66db81f94e333bcc4d10394e83df76f8eda5`.
- Verifica di **sei hash** dei Gold congelati contro i rispettivi freeze receipt: **PASS**.

## Gate 3 â€” accordo indipendente verificato

| Misura | Valore |
|---|---:|
| Gold selezionati nel campione v1 | 25 report |
| Report effettivamente annotati nel pilot v1.2 | 3: G09, G11, G24 |
| Candidati entitÃ  | 448 |
| EntitÃ  Gold PRESENT | 259 |
| Disaccordi entitÃ  arbitrati | 22 |
| Cohen Îº entitÃ  pre-arbitraggio | 0.899190 |
| Candidati relazioni | 491 |
| Relazioni Gold PRESENT | 166 |
| Disaccordi presenza relazioni arbitrati | 38 |
| Cohen Îº presenza relazioni pre-arbitraggio | 0.816040 |
| Asserzioni semantiche finali | 169 |
| Predicati testuali Gold distinti | 77 |

La soglia di Gate 3 Ã¨ 0,70: **PASS**. Il Îº Ã¨ pre-arbitraggio; non va ricalcolato sulle etichette finali arbitrate. Nel Gold v1.2 sono state revisionate manualmente 132 relazioni semantiche oltre a 34 casi autoaccettati per accordo esatto.

## Diagnostica di copertura lessicale (non Ã¨ precision/recall)

- 24/77 forme Gold (31.17%) corrispondono esattamente a un predicato raw `entity_relations` Week 4b.
- 74/169 asserzioni Gold (43.79%) impiegano una delle forme testuali con match.
- 53/77 etichette Gold non hanno un identico raw nella Week 4b: **non sono automaticamente errori**, perchÃ© il Gold Ã¨ una verbalizzazione indipendente da quella del modello.
- Tra le 24 etichette corrispondenti, 16 risultano in un gruppo candidato HDBSCAN; 8 sono noise/unassigned.
- Due coppie di etichette Gold sono accomunate da un gruppo candidato:
  - `P000039`: `impersonates` / `masquerades as`; parafrasi plausibile ma non equivalente in ogni scelta degli endpoint;
  - `P000010`: `communicates to` / `communicates through`; **rischio di overmerge** perchÃ© il Gold distingue destinazione della comunicazione (dominio) da mezzo di comunicazione (Internet Explorer).

**Nessuna di queste coppie risulta approvata come merge semantico.** HDBSCAN genera candidature, non equivalenze certificate.

## Limite scientifico

Il Gold Week 4a annota menzioni, presenza di relazioni e predicati per asserzione su **3 report**. Non contiene etichette GOLD SAME/DIFFERENT su **coppie di predicati** nÃ© classi di equivalenza canoniche. Inoltre il registro Week 4b non contiene l'insieme esaustivo dei `assertion_id` corrispondenti a ogni etichetta, solo il join lessicale verificato. Dunque **non Ã¨ lecito** ricavare precision, recall, F1 della canonicalizzazione da 24/77 o 74/169.

L'audit NON sostituisce una valutazione delle asserzioni modello vs Gold nei 3 report: tale valutazione richiede le predizioni Week 3 in forma completa (endpoint, evidenza, offset, status), allineate agli stessi candidati fissati dal protocollo Week 4a; i soli inventari di etichette non bastano.

## Conclusione operativa

1. **Week 4a Gate 3 Ã¨ chiuso e congelato** (non serve richiamare i due annotatori per ripetere quel Gold).
2. **STEP 12 parziale:** metriche IAA e diagnostica di comparabilitÃ  complete; metriche F1 delle fusioni canoniche NON DISPONIBILI.
3. Non promuovere i due gruppi `P000039`/`P000010` nÃ© gli altri 1.843 candidati a canonici senza una vera decisione di equivalenza.
4. Il freeze finale Week 4b, se necessario, deve indicare esplicitamente il limite di valutazione; non usare il Îº del Gold come se fosse un punteggio del clustering.
