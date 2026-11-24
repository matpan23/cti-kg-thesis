# Post-repair evaluation patch: 38-pair independent fused census

The feasibility check found:
- 91 total post-repair fused pairs in the frozen 400-key head;
- 38 fresh fused pairs not used in the original Step 6 evaluation;
- 79,462 fresh near-nonfused candidates.

Because the original Step 6 labels were used as hard repair constraints, those old pairs cannot be reused as an independent post-repair test. The frozen 400-key head is not expanded retrospectively.

Therefore the post-repair evaluation uses:
- ALL 38 fresh fused pairs (a census of the independent fused holdout universe);
- 100 fresh near-nonfused pairs for missed-fusion rate.

Commands:

```powershell
python src/week4b_v2_step6_postrepair_sample.py --check-only
python src/week4b_v2_step6_postrepair_sample.py
```

Expected total: 138 pairs.

After A and B return:

```powershell
python src/week4b_v2_step7_postrepair_agreement.py `
  --annotator-a outputs/week4/week4b/week4b-v2-postrepair-eval/annotator_A_completed.csv `
  --annotator-b outputs/week4/week4b/week4b-v2-postrepair-eval/annotator_B_completed.csv `
  --sample-metrics outputs/week4/week4b/week4b-v2-postrepair-eval/sample/metrics_postrepair_sample.json
```

Arbitrate only disagreements, then:

```powershell
python src/week4b_v2_step7_postrepair_finalize.py `
  --agreement-csv outputs/week4/week4b/week4b-v2-postrepair-eval/agreement/pairwise_agreement.csv `
  --agreement-metrics outputs/week4/week4b/week4b-v2-postrepair-eval/agreement/metrics_postrepair_agreement.json `
  --arbitration-csv outputs/week4/week4b/week4b-v2-postrepair-eval/agreement/disagreements_for_arbitration.csv `
  --private-key outputs/week4/week4b/week4b-v2-postrepair-eval/sample/private/postrepair_system_key_PRIVATE.csv `
  --sample-metrics outputs/week4/week4b/week4b-v2-postrepair-eval/sample/metrics_postrepair_sample.json
```

The original 0.85 precision target is kept only as a reference. The original formal 200-fused design is not applicable after repair because only 38 independent fused pairs remain.
