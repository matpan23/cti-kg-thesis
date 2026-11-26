# Weeks 6–8 — ER results on v5.2 (spec v1 + amendments v1.1, v1.2)

TEST (157 reference clusters, 1,822 labelled mentions); tau chosen on DEV.

| Config | tau | B³ P | B³ R | B³ F1 | CEAF-e F1 | false-merge | cross-alias R |
|---|---|---|---|---|---|---|---|
| GraphRAG Exact (per label) | – | 1.000 | .420 | .591 | .451 | 0 | 0 |
| GraphRAG Fuzzy (WRatio ≥ .8) | .80 | .170 | .726 | .276 | .227 | .953 | .607 |
| GraphRAG SpaCy (lg, cos ≥ .8) | .80 | .944 | .431 | .592 | .452 | .271 | .062 |
| EXACT | – | 1.000 | .498 | .665 | .585 | 0 | 0 |
| STRING | – | .999 | .503 | .669 | .591 | .0003 | .004 |
| ALIAS_TEXT | – | .941 | .583 | .720 | .620 | .220 | .169 |
| EMB | .90 | .941 | .590 | .725 | .627 | .215 | .184 |
| EMB_GRAPH | .94* | .941 | .590 | .725 | .632 | .215 | .184 |
| EMB_GRAPH_T | .94* | .941 | .590 | .725 | .632 | .215 | .184 |
| FULL_LLM | .94* | .941 | .588 | .724 | .634 | .215 | .184 |

\* DEV cap infeasible; most conservative tau reported.

- IoC guard regression test: 0 violations, 7 systems, 51,506 IoC mentions (`outputs/week6/v5_2/ioc_guard_test.json`).
- LLM adjudication: 2,404 band pairs → 513 SAME / 861 DIFFERENT / 1,030 UNSURE; 18/18 SAME correct on doubly-labelled pairs.
- Label coverage: 95% of embedding/LLM merges involve names absent from MITRE/Malpedia.

## Blind human precision sample (100 pairs, seed 42; `src/week6_er_precision_sample.py`, `..._finalize.py`)

| Stratum | n | SAME | UNSURE | SAME rate (Wilson 95%) |
|---|---|---|---|---|
| S1 embedding SAME_AS (score ≥ .99) | 40 | 5 | 0 | .125 (.055–.261) |
| S2 LLM SAME | 30 | 12 | 4 | .462 (.288–.645); .400 with UNSURE as wrong |
| S3 LLM DIFFERENT | 30 | 0 | 0 | .000 (.000–.114) |

Root cause of S1 errors: in 28/35 wrong merges the two names come from the same sentence, usually as items
of one list. The embedding text (name + contexts) is dominated by the shared context, and the graph
neighbours are shared too. The other errors pair a name with a generic description.

Decision for layer 3 (design, consistent with architecture): SAME_AS only from string identity and in-text
aliases; LLM-confirmed pairs become POSSIBLY_SAME_AS; embedding similarity only generates candidates and never
merges on its own. The protocol-selected config (EMB) is still reported as the official A3 result.

GraphRAG resolvers reproduced offline (neo4j-graphrag 1.24.0 similarity functions and _consolidate_sets, per-label all-pairs, default threshold 0.8): `src/week6_er_baseline_graphrag_resolvers.py`; scored with `src/week6_er_score_split.py`.

## Gate 5 (spec §5) — NOT PASSED

TEST cross-report linking (95 multi-report reference clusters): strict = cluster fully linked; soft = share of
cross-report mention pairs merged.

| System | strict | soft | false-merge |
|---|---|---|---|
| GraphRAG Exact | 23 (.242) | .211 | 0 |
| GraphRAG Fuzzy | 37 (.390) | .673 | .953 |
| GraphRAG SpaCy | 23 (.242) | .259 | .271 |
| EXACT | 40 (.421) | .239 | 0 |
| STRING | 40 (.421) | .242 | .0003 |
| FULL_LLM | 42 (.442) | .379 | .215 |

The cascade beats the Neo4j resolver clearly. Over EXACT it gains +2/95 strict (not appreciable) and +14 points soft.
The false-merge condition (≤ STRING) fails on TEST, mostly because of vendor-attribution aliases asserted in
the text. Plan (week 8): do not rewrite the resolver; the reframing of the contribution is decided with the engineer.

# v6.1 (main result; full-corpus Batch re-extraction, same DEV/TEST split, thresholds recalibrated on DEV)

Mentions 231,058 (57,152 IoC); labelled 9,868 in 338 reference clusters (v5.2: 4,564 / 321). v6.1 extracts minimal
spans, so more surfaces equal an alias. Candidates: 18,948 nodes, 195,820 pairs. Text aliases: 657 pairs.
LLM adjudication: 2,500 band pairs → 464 SAME / 947 DIFFERENT / 1,089 UNSURE. IoC guard: 0 violations (57,152 IoC mentions).

| Config | tau | B³ P | B³ R | B³ F1 | CEAF-e F1 | false-merge | cross-alias R | cross-report strict | soft |
|---|---|---|---|---|---|---|---|---|---|
| GraphRAG Exact | – | 1.000 | .470 | .640 | .434 | 0 | 0 | 24/103 | .237 |
| GraphRAG Fuzzy | .80 | .189 | .651 | .293 | .252 | .935 | .485 | 30/103 | .596 |
| GraphRAG SpaCy | .80 | .956 | .481 | .640 | .443 | .168 | .054 | 24/103 | .277 |
| EXACT | – | 1.000 | .533 | .696 | .575 | 0 | 0 | 44/103 | .258 |
| STRING | – | 1.000 | .537 | .698 | .583 | 0 | .002 | 44/103 | .260 |
| ALIAS_TEXT | – | .953 | .595 | .732 | .622 | .159 | .101 | 49/103 | .333 |
| EMB | .86 | .951 | .599 | .735 | .628 | .160 | .102 | 51/103 | .334 |
| EMB_GRAPH | .90 | .949 | .602 | .736 | .634 | .157 | .116 | 51/103 | .344 |
| EMB_GRAPH_T | .90 | .949 | .602 | .736 | .634 | .157 | .116 | 51/103 | .344 |
| FULL_LLM | .94 | .951 | .602 | .737 | .635 | .157 | .116 | 51/103 | .344 |

With v6.1 the DEV cap is feasible at every stage. Gate 5: still NOT PASSED (false merge > STRING). Over EXACT the gain is
+7/103 fully linked clusters (v5.2: +2/95). Layer 3 v6.1: 114,521 canonical entities (conservative), 44,466 observed
relations, 263 supported by more than one report (v5.2: 37).

## False merges split by origin (v6.1 TEST, engineer request) — `src/week6_er_false_merge_split.py`

Pairwise false merges (two TEST mentions of different reference clusters in one predicted cluster), attributed to the
cheapest configuration that already makes them.

| Config | False-merge pairs | String identity | In-text alias (rejected by MITRE/Malpedia) | Rest (embedding, graph, LLM) |
|---|---|---|---|---|
| ALIAS_TEXT (= conservative SAME_AS, "exact + alias") | 24,147 | 8 | 24,139 (100%) | 0 |
| EMB_GRAPH | 24,300 | 8 | 24,139 (99.3%) | 153 (0.6%) |
| FULL_LLM (official) | 24,278 | 8 | 24,139 (99.4%) | 131 (0.5%) |

Largest disagreements (pairs): APT38 ↔ APT37 18,907; APT38 ↔ Opal Sleet 2,590; Naikon ↔ Goblin Panda 1,768;
APT37 ↔ Opal Sleet 730; Magic Hound ↔ CURIUM 133; APT30 ↔ Lotus Blossom 11. They come from alias statements in the
reports, sometimes chained by transitivity through the union-find.

Conservative rule (layer 3): its SAME_AS is exactly ALIAS_TEXT. TEST false-merge rate 0.159 (B³ P .953, R .595, F1 .732).
Decided after the blind human sample on v5.2, kept separate from the official result (FULL_LLM).
