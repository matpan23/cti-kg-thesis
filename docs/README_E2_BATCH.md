# Week 4a Remaining22 — E2 builder for G02,G05,G08,G18,G22,G23

Reads the completed E1 files from:

- `outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews/annotator_A/L1`
- `outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews/annotator_B/L1`

It unions A/B `new_mention_proposals`, removes proposer identity, deduplicates by exact `(start_char,end_char_exclusive)` span, skips exact spans already present in the E1 candidate universe, assigns identical `HUMAN_ADDED` candidate IDs to A/B, and preserves each annotator's E1 decisions unchanged.

Run from repository root:

```powershell
python src/test_week4_build_remaining22_e2_batch.py
python src/week4_build_remaining22_e2_batch.py
```

Outputs:

- `.../reviews/annotator_A/E2/*.json`
- `.../reviews/annotator_B/E2/*.json`
- `.../packages/E2_batch_G02_G05_G08_G18_G22_G23/ANNOTATORE_A_E2.zip`
- `.../packages/E2_batch_G02_G05_G08_G18_G22_G23/ANNOTATORE_B_E2.zip`
- `.../e2_build_metrics.json`

Do not send one annotator the other annotator's ZIP.
