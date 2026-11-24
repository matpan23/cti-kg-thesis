# Week4a — L1 R1 builder v1.2

Questo pacchetto costruisce e congela l'universo delle relazioni R1 per il lotto L1:

- G02
- G05
- G08
- G18
- G22
- G23

Prerequisito: il freeze entità L1 deve essere già stato completato con `week4_finalize_remaining22_l1_entities_v1_2.py`.

## Protocollo preservato

Il builder replica il protocollo del pilot R1 v1.2:

- segmentazione deterministica `sentence_units` del builder v1.1 congelato;
- `gold span guard` v1.2: se una mention PRESENT già congelata attraversa un confine di evidence-unit, vengono unite solo le unità adiacenti necessarie a contenerla;
- enumerazione di tutte le coppie **non ordinate**, distinte e non sovrapposte, di mention PRESENT nella stessa evidence unit;
- ID stabili `Gxx-EU####` e `Gxx-RC####`;
- universo R1 congelato e hashato **prima** dell'annotazione;
- stesso identico universo per Annotatore A e Annotatore B.

Il test opzionale di regressione ricostruisce i tre universi del pilot e verifica gli hash originali:

- G09: 108 coppie, `9d2fa709c8593bf5eb7475a602424f65fea5e565a80b7b720972ae94ef369846`
- G11: 230 coppie, `087158d763d062aa4698259413e9800d1938d45c2c4e16a80ba81ce376d6114f`
- G24: 153 coppie, `e483fdfe81908a02e27041139072062c2d7212dc701862c0ff606e06039e317d`

## Installazione

Estrarre lo ZIP nella root del repository.

## Test

```powershell
python src/test_week4_build_remaining22_l1_r1_packages_v1_2.py
```

I test core devono passare. Se gli artefatti coordinator del pilot sono ancora presenti nel checkout, passa anche il test di regressione pilot; altrimenti quel singolo test viene marcato `skipped`.

## Preflight senza scritture definitive

```powershell
python src/week4_build_remaining22_l1_r1_packages_v1_2.py --check-only
```

Il preflight legge:

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/campaign_manifest.csv`

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/final/L1/freeze_receipt.json`

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/final/L1/entity_inventory_final.csv`

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/final/L1/accepted_mentions/`

Verifica hash, slice del testo, inventario PRESENT e costruisce gli universi solo in una directory temporanea.

## Build definitivo

```powershell
python src/week4_build_remaining22_l1_r1_packages_v1_2.py
```

Output principale:

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/R1/L1/`

con:

- `coordinator/common/` — testo autorevole, mention PRESENT congelate e universo R1 per report;
- `coordinator/freeze_receipt_relation_r1_l1_v1_2.json` — receipt del freeze R1;
- `packages/ANNOTATORE_A_L1_R1.zip`;
- `packages/ANNOTATORE_B_L1_R1.zip`;
- `packages/package_receipt.json`.

## Cosa devono fare gli annotatori

Ogni candidato R1 deve ricevere `PRESENT` o `ABSENT`.

Se `ABSENT`, `assertions` resta vuoto.

Se `PRESENT`, inserire una o più assertion con:

- `subject_candidate_id`;
- `predicate`;
- `object_candidate_id`;
- `assertion_status`: `ASSERTED`, `HEDGED` o `NEGATED`;
- `evidence_start_char`;
- `evidence_end_char_exclusive`;
- `evidence_text`;
- `notes`.

Usare solo la stessa `evidence_unit_text`, direzione semantica e predicato libero. Non usare fonti esterne.

Al termine impostare `relation_review_complete=true` e `report_complete=true`.

G23 ha zero entità PRESENT nel freeze L1; è quindi normale che produca zero candidati R1.

## Dopo la consegna A/B

Non arbitrare prima del calcolo dell'IAA. Prima si valida A e B sullo stesso hash R1, poi si calcola Cohen's kappa pooled sulle decisioni PRESENT/ABSENT. Solo dopo si estraggono e si arbitrano i disaccordi.
