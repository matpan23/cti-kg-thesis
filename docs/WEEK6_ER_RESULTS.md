# Weeks 6–8 — ER results on v5.2 (spec v1 + amendments v1.1, v1.2)

TEST (157 reference clusters, 1,822 labelled mentions); tau chosen on DEV.

| Config | tau | B³ P | B³ R | B³ F1 | CEAF-e F1 | false-merge | cross-alias R |
|---|---|---|---|---|---|---|---|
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

Pending: Neo4j GraphRAG resolver baselines (`src/week6_er_baseline_graphrag_resolvers.py`, run on Windows).
