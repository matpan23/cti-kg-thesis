# Week4b v2 — one-time targeted Step 4 repair

Frozen pre-repair result: semantic fusion precision 53/200 = 26.5%, 95% Wilson CI [20.8682%, 33.0176%], missed-fusion rate 16/100 = 16.0%, 45 error-bearing canonicals, 147 erroneous fused pairs.

Only those 45 canonicals are reconsidered. Adjudicated SAME pairs are hard must-link constraints; DIFFERENT pairs are hard must-separate constraints. All other canonicals remain untouched. The original Step 4/5/7 outputs are never overwritten.

Important: because Step 7 labels are used to repair the system, the original 300 pairs cannot be reused as an independent post-repair precision estimate. A fresh blind semantic sample excluding the original Step 6 pairs is required after the repair.

## Run

```powershell
python src/week4b_v2_step4_repair_prepare.py --check-only
python src/week4b_v2_step4_repair_prepare.py

python src/week4b_v2_step4_repair_llm.py --check-only
python src/week4b_v2_step4_repair_llm.py

python src/week4b_v2_step4_repair_apply.py --check-only
python src/week4b_v2_step4_repair_apply.py
```

Then recompute Step 5 structural metrics:

```powershell
python src/week4b_v2_step5.py `
  --config outputs/week4/week4b/week4b-v2-step4-repair/repaired/week4b_v2_step5_postrepair.json
```

Do not rerun Step 0–3. Do not repair outside the 45 targets. Do not overwrite the original outputs.
