# Week 11 — A4 results: cloud vs open-weight vs GLiNER (eval spec v2.1 §7)

Gold25, 25 reports, 317 chunks, A_OR_B, harness v2.1. Single official run per system, no tuning.
Llama uses the Gold25 predicate map extended with its 164 new labels by the frozen deterministic rule
(`outputs/week9/predicate_map/raw_to_canonical_a4_llama33_full.csv`, 101 of them on a known norm_key).

## Micro P / R / F1

| System | Entity Exact | Entity Partial | Pair | Rel. Exact | Rel. Partial | Rel. Strict |
|---|---|---|---|---|---|---|
| v6.1 gpt-4.1-mini (cloud, reference) | 0.458 / 0.491 / **0.474** | 0.613 / 0.657 / **0.634** | 0.239 / 0.215 / **0.227** | 0.089 / 0.080 / **0.084** | 0.181 / 0.163 / **0.171** | 0.088 / 0.080 / **0.084** |
| Llama-3.3-70B-Instruct (open-weight) | 0.483 / 0.552 / **0.515** | 0.570 / 0.650 / **0.607** | 0.205 / 0.197 / **0.201** | 0.078 / 0.075 / **0.077** | 0.133 / 0.128 / **0.130** | 0.059 / 0.056 / **0.057** |
| GLiNER frozen proposals (entities only)* | 0.501 / 0.987 / 0.664 | 0.502 / 0.990 / 0.667 | – | – | – | – |
| Neo4j GraphRAG free (first occ., for context) | 0.449 / 0.265 / 0.334 | 0.555 / 0.327 / 0.412 | 0.057 / 0.101 / 0.072 | 0.021 / 0.037 / 0.026 | 0.037 / 0.066 / 0.048 | 0.014 / 0.024 / 0.017 |

\* The Gold entity candidates are GLiNER's proposals (`MC*`), so GLiNER's recall is near 1 by construction and its
scores are an upper bound, as stated in the amendment. Its precision (0.50) is the informative number: half of
its proposals were rejected by the annotators. It extracts no relations.

## Paired bootstrap over reports (v6.1 − Llama, 2,000 draws, seed 42)

| Metric | Difference | 95% CI |
|---|---|---|
| Entity Exact F1 | −0.041 | [−0.106, +0.024] |
| Entity Partial F1 | +0.027 | [−0.008, +0.063] |
| Pair F1 | +0.026 | [−0.023, +0.104] |
| Relation Exact F1 | +0.008 | [−0.032, +0.057] |
| Relation Partial F1 | +0.041 | [−0.002, +0.108] |
| Relation Strict F1 | +0.026 | [−0.007, +0.076] |

`outputs/week11/a4/bootstrap_v61_vs_llama.json`. No difference is significant at 95% on 25 reports: every CI
contains 0. Relation Partial and Strict lean towards the cloud model (CI lower bound ≈ 0).

## Operational

| | v6.1 gpt-4.1-mini | Llama-3.3-70B |
|---|---|---|
| Failed / invalid chunks | 1 invalid, 47 empty | 0 invalid, 2 empty |
| Repair retries | – (structured output) | 3 of 317 chunks |
| Tokens in / out | 1.12M / 0.29M | 1.27M / 0.54M (schema in prompt; longer outputs) |
| Relations proposed → accepted (raw) | 1,731 → 865 | 2,330 → 770 |
| Relations after R2 + grounding | 1,271 | 1,296 |

## Reading

- Model family matters little for this pipeline on Gold25: an open-weight 70B model with the same frozen prompt
  reaches the same entity quality (slightly higher exact recall) and relation scores within the CI of the cloud model.
- The open-weight model proposes more relations but fewer survive grounding (evidence units not matching the text),
  so its relation precision is lower; the predicate labels also map less often onto the Gold canonical forms (Strict).
- GLiNER alone is not an alternative: it finds candidate spans but does not separate entities from noise
  (precision 0.50) and produces no relations.
- Limits: 25 reports; one run per system; Llama's output format is enforced by JSON mode + validation instead of
  structured output (the only difference from the reference run).
