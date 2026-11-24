# Week 5 — Extraction correction v6.1 + grounding R2 (developed on test20 only)

Dev set: 18 test20 reports / 310 chunks, 0 overlap with Gold25. No Gold report or label used.

| Run (test20) | Entity relations proposed | accepted after grounding | relation rejections |
|---|---|---|---|
| v5.2 + R1 (frozen) | 913 | 380 | 533 |
| v6 iteration 1 + R1 (28 chunks failed, rate limit) | 1,178 | 329* | 849 |
| v6.1 + R1 | 1,082 | 444 | 638 |
| **v6.1 + R2 + R1** | 1,082 | **640** | 442 |

\* raw-run acceptance, before offline grounding.

Findings that drove the two dev iterations (manual inspection of 40 + 20 sampled relations):
1. v6: generic endpoints remained ("C2 server", "IP address", "organizations"), self-relations,
   scaffolding relations → v6.1 adds rules R7–R9 to the prompt.
2. v6.1: 474 of 638 rejected relations were rejected only because an endpoint entity was
   rejected; the dominant entity rejections were non-contiguous mention_unit_ids (the model
   cites every line where a name occurs) and ambiguous windows → grounding R2 pre-pass
   (`src/week5_grounding_r2_occurrence_split.py`), deterministic occurrence splitting before the
   unchanged R1 validator.
3. Export post-processing `--dedup`: removes self-relations (same span or same normalized
   surface) and duplicates created by the 200-char chunk overlap.

Frozen correction package for the single Gold25 run: prompt v6.1
(`src/week5_extraction_prompt_v6.py`), runner `src/week5_schemafree_extraction_v6.py`,
R2 + R1 grounding, export with `--dedup`. Same model (gpt-4.1-mini), temperature 0, seed 42,
same chunking. Remaining known weakness on dev: some generic endpoints ("malware", "attacker").
