# Week 5 â€” G24 review-to-Gold audit v1

La revisione umana ricevuta (`reviewer_submitted_14.csv`) conserva le 14 decisioni YES originali.
Questo package *non* converte automaticamente i YES in veri positivi Gold.

Eseguire dalla root del progetto con `.venv` attivo:

```powershell
python src/test_week5_g24_review_audit.py
python src/week5_g24_review_audit.py --check-only
python src/week5_g24_review_audit.py --run
```

Tutti gli input sono autosufficienti e si trovano in `outputs/week5/g24-semantic-review-v1/inputs/`.
Gli output sono in `outputs/week5/g24-semantic-review-v1/results/`.
Nessun accesso a Azure, Neo4j, nÃ© scritture in Week 2-4.

La comparazione Ã¨ uno **screening preliminare** su un Gold congelato di 87 asserzioni per G24, non Ã¨ un matching definitivo, non copre gli `EVENT_ARGUMENT`, non calcola TP/FP/FN o F1. Richiede adjudication umana indipendente e protocollo uniforme prima dell'uso sperimentale.

Due review YES andrebbero riconsiderate perchÃ© il testo dice *national/provincial/local elements*, non *provincial-level governments* e *local offices*.
