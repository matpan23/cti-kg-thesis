# Week 11 — A1 results: closed (STIX 2.1) vs open schema (eval spec v2.1 §9)

Gold25, 25 reports, 317 chunks, A_OR_B, harness v2.1; same model (gpt-4.1-mini), prompt, runner and downstream.
All 34 closed labels were already in the Gold25 predicate map (0 new rows), so the closed run is evaluated with the
same map as the open run.

## Micro P / R / F1

| System | Entity Exact | Entity Partial | Pair | Rel. Exact | Rel. Partial | Rel. Strict |
|---|---|---|---|---|---|---|
| Open, v6.1 (reference) | 0.458 / 0.491 / 0.474 | 0.613 / 0.657 / 0.634 | 0.239 / 0.215 / 0.227 | 0.089 / 0.080 / 0.084 | 0.181 / 0.163 / 0.171 | 0.088 / 0.080 / 0.084 |
| Closed, STIX 2.1 | **0.609** / 0.466 / **0.528** | **0.723** / 0.554 / 0.627 | **0.270** / 0.160 / 0.201 | 0.027 / 0.016 / 0.020 | 0.066 / 0.039 / 0.049 | 0.023 / 0.014 / 0.017 |

## Paired bootstrap over reports (open − closed, 2,000 draws, seed 42)

| Metric | Difference | 95% CI |
|---|---|---|
| Entity Exact F1 | −0.053 | [−0.081, −0.016] (closed better) |
| Entity Partial F1 | +0.007 | [−0.030, +0.044] |
| Pair F1 | +0.026 | [−0.026, +0.095] |
| Relation Exact F1 | +0.065 | [+0.032, +0.116] |
| Relation Partial F1 | +0.122 | [+0.084, +0.192] |
| Relation Strict F1 | +0.067 | [+0.035, +0.115] |

`outputs/week11/a1/bootstrap_open_vs_closed.json`.

**Decision rule (fixed in advance):** open − closed on Pair and Partial F1 ≥ 0 with a CI not entirely below 0 →
satisfied (Pair +0.026, CI includes 0; Partial +0.122, CI above 0). **Expectation not confirmed:** we expected the
closed schema to be favoured on Strict; it is not (0.017 vs 0.084). Reported as such.

## Reading

- **Entities.** The closed schema is more precise (0.61 vs 0.46) and less complete (recall 0.47 vs 0.49 exact,
  0.55 vs 0.66 partial): entities with no STIX type are dropped, and the typing step filters noise. Exact F1 is
  significantly higher for the closed schema; Partial F1 is the same.
- **Pairs.** The closed schema finds fewer related pairs (213 vs 287 correct pairs) with higher precision; F1
  difference not significant.
- **Predicates.** Given a correct pair, the predicate is compatible with the Gold in 52/213 cases (24%) for the
  closed schema vs 217/287 (76%) for the open one (the frozen Gate 4 explanatory metrics give 216/287 = 75% for
  the same v6.1 run; the thesis reports 75%). Two causes, not separable without a human check:
  1. *Loss of meaning*: 34 coarse labels flatten the text (alias statements become "related to": 29 of the 161
     incompatible pairs; "is sha256 hash of", "is a vulnerability of" -> "variant of"; "published" -> "uses").
  2. *Evaluation vocabulary*: the frozen map compares labels with the Gold's free-form predicates and does not
     equate, e.g., "has deployed"/"loads"/"side-loaded" with "uses" or "connects to" with "communicates with".
     Part of the Partial/Strict gap is therefore the cost of evaluating STIX labels against an open-vocabulary Gold.
- **What the closed schema cannot express**, by construction: alias statements (≈ 12.6% of Gold relation
  alternatives have an alias-like predicate), hedged (3.7%) and negated (0.3%) assertions; events.
- **Robustness and cost.** Closed: 12 invalid and 88 empty chunks (open: 1 and 47); 1.35M input / 0.18M output
  tokens (open: 1.12M / 0.29M).

## Conclusion for RQ (A1)

The schema-free design pays a price on entity precision (0.46 vs 0.61; Entity Exact F1 significantly lower) and
finds about as many correct pairs (difference not significant). In exchange it keeps far more of the stated relation
meaning (compatible predicate in 76% vs 24% of correct pairs) and can express aliases, hedges and negations that
STIX cannot. The closed schema is the better entity filter, the open one the better relation extractor. Limits: 25 reports, one run;
Partial/Strict penalise the closed labels partly because the Gold vocabulary is open.
