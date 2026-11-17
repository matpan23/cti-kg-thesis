# Week4b v2 — Step 7

## Protocollo congelato

Domanda: i due predicati esprimono la stessa relazione, con gli stessi ruoli e la stessa direzione, a prescindere da tempo, modalità e incertezza? Label: `SAME` / `DIFFERENT`.

Soglie: Cohen's kappa A-B >= 0.70; fusion precision >= 0.85; IC 95% con **Wilson score interval** (metodo fissato prima di vedere A); missed-fusion rate senza soglia. Se la fusion precision è <0.85, Step 4 si rifà una sola volta e solo sui canonici con errori validati.

## 0. Validare B adesso

```powershell
python src/week4b_v2_step7_agreement.py `
  --single-file outputs/week4/week4b/week4b-v2-step7/annotator_B_completed.csv `
  --single-name B
```

Con il file B già ricevuto l'atteso è `rows=300 | SAME=70 | DIFFERENT=230`.

## 1. Quando arriva A: kappa prima dell'arbitraggio

```powershell
python src/week4b_v2_step7_agreement.py `
  --annotator-a outputs/week4/week4b/week4b-v2-step7/annotator_A_completed.csv `
  --annotator-b outputs/week4/week4b/week4b-v2-step7/annotator_B_completed.csv
```

Output in `outputs/week4/week4b/week4b-v2-step7/agreement/`: `pairwise_agreement.csv`, `disagreements_for_arbitration.csv`, `metrics_step7_agreement.json`. La chiave privata NON viene letta.

## 2. Arbitraggio

Apri solo `agreement/disagreements_for_arbitration.csv` e compila `arbitration_label` con SAME/DIFFERENT (note facoltative). Arbitrare solo i disaccordi e solo dopo il kappa. Non aprire ancora la chiave privata.

## 3. Metriche finali, solo dopo arbitraggio completo

```powershell
python src/week4b_v2_step7_finalize.py `
  --agreement-csv outputs/week4/week4b/week4b-v2-step7/agreement/pairwise_agreement.csv `
  --agreement-metrics outputs/week4/week4b/week4b-v2-step7/agreement/metrics_step7_agreement.json `
  --arbitration-csv outputs/week4/week4b/week4b-v2-step7/agreement/disagreements_for_arbitration.csv `
  --private-key outputs/week4/week4b/week4b-v2-step6/private/step6_system_key_PRIVATE.csv
```

Output finale: `metrics_step7_final.json`, `final_labels_with_system_key.csv`, `fusion_errors_for_repair.csv`, `missed_fusions_for_review.csv`, `repair_scope_by_canonical.csv`. Il JSON include anche A-only e B-only come diagnostica pre-arbitraggio; il numero ufficiale resta quello arbitrato.

## Commit codice/protocollo ora

```powershell
git add src/week4b_v2_step7_agreement.py
git add src/week4b_v2_step7_finalize.py
git add src/test_week4b_v2_step7.py
git add configs/week4b_v2_step7.json
git add docs/README_WEEK4B_V2_STEP7.md
git commit -m "week4b-v2: add predicate canonicalization evaluation protocol"
```
