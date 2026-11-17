# Week4b v2 — Step 3 QA / repair layer

Questo layer non sovrascrive `definitions.csv`. Produce un input validato per Step 4.

Sono registrate 31 chiavi ispezionate: campione casuale 20 + 12 `auto_vague`, con una sovrapposizione.

Decisioni: `PASS_REVIEWED`, `REPAIR`, `BLOCK_SELF_CANONICAL`, `PASS_UNREVIEWED`.

Bloccate: `from`, `use to with`, `see`. Restano nel grafo ma Step 4 deve renderle self-canonical.

Riparate: `execute`, `resolve`, `store`, `obtain from`, `derive from`, `conduct against`.

Comandi:
```powershell
python src/test_week4b_v2_step3_qa.py
python src/week4b_v2_step3_qa.py --check-only
python src/week4b_v2_step3_qa.py
```

Output:
```text
outputs/week4/week4b/week4b-v2-step3-qa/
├── definitions_validated.csv
├── step3_qa_decisions.csv
├── metrics_step3_qa.json
└── run_config.json
```

Step 4 deve leggere `definitions_validated.csv` e rispettare `eligible_for_step4_merge=False` come vincolo assoluto.
