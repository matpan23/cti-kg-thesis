# Step 4 targeted repair — LLM runner patch v2

This patch replaces only:

```text
src/week4b_v2_step4_repair_llm.py
```

It fixes invalid structured partitions such as:

```text
Hard DIFFERENT violated
Partition must cover each input norm_key exactly once
```

Changes:

1. detailed validation diagnostics (`missing`, `duplicate`, `extra`, hard constraints);
2. correction feedback is passed to the next LLM attempt;
3. default maximum attempts increased to 6;
4. valid existing checkpoints are reused unchanged;
5. after repeated invalid outputs, a conservative deterministic fallback is used:
   - HARD SAME components remain together;
   - every other member becomes singleton;
   - HARD DIFFERENT is therefore preserved;
   - contradictory human constraints still abort.

This fallback is precision-first and is consistent with the thesis rule that
over-merging is more harmful than under-merging.

Run:

```powershell
python src/test_week4b_v2_step4_repair_llm_patch_v2.py

python src/week4b_v2_step4_repair_llm.py --check-only

python src/week4b_v2_step4_repair_llm.py
```

The previous checkpoints for completed clusters are retained and will print
`CACHE ...`; the run resumes at the first unresolved cluster.
