# Week 11 — Ablation A2: predicate canonicalisation (eval spec v2.1 §6, committed 7cdf313 before the run)

Script: `src/week11_ablation_a2.py` → `outputs/week11/a2/` (results + match ledgers per system and configuration).
C0 = raw predicate; C1 = deterministic normalisation (norm_key + direction); C2 = normalisation + EDC canonicalisation.

## Measure 1 — agreement with the Gold (25 reports, A_OR_B, endpoint rule = Pair Detection)

| System | Pairs (ceiling) | C0 F1 | C1 F1 | C2 F1 | Partial (semantic compatibility) |
|---|---|---|---|---|---|
| v6.1 (main) | .227 | .107 (P .113 R .102) | .133 (P .140 R .126) | .135 (P .142 R .128) | .171 |
| v5.2 | .132 | .032 | .046 | .051 | .100 |

Paired bootstrap 95% CI of F1 differences (1,000 resamples of the 25 reports, seed 42):
- v6.1: C1−C0 [+.015, +.035]; C2−C1 [.000, +.005]; C2−C0 [+.017, +.037].
- v5.2: C1−C0 [+.007, +.026]; C2−C1 [.000, +.011]; C2−C0 [+.010, +.030].

On v6.1, C1 adds 32 matches over C0. Nearly all are wording variants of the same fact: loaded/loads,
is used by/was used by, "communicates with command and control through"/"communicates with C2 through",
"injects into"/"loader components inject into". A few drop information ("downloads and executes"/"downloads",
"is more likely to run"/"runs"). C2 adds 3 more, at least 2 of them doubtful ("used by typosquat publisher"/"used email
provider", "is targeted by"/"is targeted using").

## Measure 2 — compression and fusion correctness (corpus v5.2, frozen Week 4b evaluations)

| Config | Distinct predicates | Compression | Assertions on shared units | Fusion precision (Wilson 95%) |
|---|---|---|---|---|
| C0 | 12,690 | 1.00× | – | – (no fusions) |
| C1 | 5,916 | 2.15× | 77.8% | .130 (.090–.184), 200 pairs, κ .548 before arbitration |
| C2 (increment over C1) | 5,847 | 1.01× (2.17× total) | 31.9% (79.1% total) | .474 (.325–.627), 38 pairs, κ .791 |

## Measure 3 — cross-report aggregation in the v6.1 graph (layer-3 conservative entities)

| Config | Distinct facts | Facts in ≥ 2 reports | Facts in ≥ 3 reports | Relation types |
|---|---|---|---|---|
| C0 | 44,818 | 188 | 38 | 16,685 |
| C1 | 44,531 | 249 | 42 | 7,702 |
| C2 | 44,466 | 263 | 44 | 7,567 |

## Reading (rule fixed in the amendment)

- **Normalisation (C1) helps, and its gain is significant.** Agreement with the Gold rises by +.026 F1 on v6.1
  (CI excludes 0). Facts confirmed by more than one report rise from 188 to 249 (+32%). Relation types halve.
- **The fusion precision depends on what is fused.** Between assertions with the same endpoints (Measure 1) the
  normalisation fusions are almost always correct wording variants. Across arbitrary assertions of the corpus
  (Measure 2) only 13% of the deterministic fusions keep the meaning: the key "use" alone is 97 of the 200 pairs, with
  precision .06. The facts aggregated by C1 are reliable when the two endpoints already agree. A predicate type
  shared across different argument types is not.
- **EDC canonicalisation (C2) adds little.** +.002 F1 (CI [0, +.005]), +14 cross-report facts, 69 fewer keys,
  with fusion precision .47. It is a negative result for the semantic step at this scale: almost all of
  layer 2's value comes from the deterministic normalisation.
