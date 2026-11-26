# Week 11 — Different-family LLM judge (eval spec v2.1 §8, amendment J): FAILED

Judge: Llama-3.3-70B-Instruct, temperature 0, seed 42, JSON mode; same input the human saw in the Gate 6 sheet
(question, graph answer, evidence) + the frozen rubric of the query mode. Reference: the 131 human-graded Gate 6
v6.1 rows (15 queries). Output: `outputs/week11/judge/llama_judge_rows.csv`, `judge_agreement.json`.

| Judge | n | Agreement (3 classes) | κ 3 classes | κ binary (CORRECT vs not) | 95% CI (binary) |
|---|---|---|---|---|---|
| Llama-3.3-70B (different family) | 131 | 0.557 | 0.06 | **0.044** | [−0.128, 0.221] |
| gpt-4.1-mini (same family, week 10 verdicts, same rows) | 131 | 0.641 | 0.31 | **0.296** | [0.126, 0.460] |

Decision rule fixed in advance: binary κ ≥ 0.60 and lower bound ≥ 0.40. **Both judges fail. Grading stays human.**
(The earlier κ = 0.08 of gpt-4.1-mini was on a 30-row sample; on all 131 rows it is 0.30, still far below the bar.)

Agreement by query mode (Llama): actor 1.00 (10 rows), relation 0.71 (65), identity 0.35 (20), multihop 0.28 (25),
indicator 0.20 (10), alias 1 row.

Confusion (human × Llama): of 84 rows the human judged CORRECT, Llama called 25 INCORRECT; of 37 INCORRECT, Llama
called 23 CORRECT. The judge never answers UNSURE.

## Where it fails (diagnosis only; no prompt change after seeing the numbers)

- **Identity (Q02, Q15):** the judge uses its own notion of "same entity". For `plugx` vs `backdoor.plugx.26` it
  calls DISTINCT_FROM wrong because "a variant is the same malware"; the human and the ER protocol treat variant
  signatures as distinct referents. Disagreement on the definition, not on the evidence.
- **Indicator (Q17):** it accepts `8.8.8.8` and `Mail.ru` as attack indicators because they appear in several
  reports; the human rejected them as generic infrastructure, which is the point of the rubric.
- **Multihop (Q18, Q20):** it demands that the evidence verb match the canonical predicate word for word
  ("installs" vs "deploys") and does not follow alias hops (APT28 → FANCY BEAR → CozyDuke), so correct paths are
  marked wrong.
- **Relation (65 rows):** agreement 0.71, the best of the judged modes, still with errors in both directions.

## Consequence

No LLM judge is used as evidence in the thesis. Gate 6 precision stays the human figure (0.74). Any later answer
grading (QA set) is human, which limits its size (30–40 questions, as allowed by the engineer).
