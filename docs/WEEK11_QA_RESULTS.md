# Week 11 — QA retrieval: vector vs graph vs hybrid (eval spec v2.1 §11, amendment Q, commit 3864fd1)

70 questions (`outputs/week11/qa/qa_set_final.jsonl`), relevant chunks/reports fixed before querying any system.
Script `src/week11_qa_retrieval.py` (no API calls). Outputs: `outputs/week11/qa/retrieval_results.json`,
`retrieval_per_question.csv`. One implementation fix before any metric: sentence-final "?" was blocking the
entity linking of the last name ("Ke3chang?"); found on a linking-only check, fixed, then the single official run.

## Chunk level (exact 20, local multi-hop 15)

| Category | Metric | VECTOR | GRAPH | HYBRID |
|---|---|---|---|---|
| Exact | R@5 / R@10 / MRR | .150 / .250 / .120 | .200 / .250 / .167 | .275 / **.400** / **.207** |
| Local multi-hop | R@5 / R@10 / MRR | .233 / .267 / .135 | .167 / .233 / .130 | .267 / **.500** / **.243** |
| Local multi-hop | all relevant in top 10 | .20 | .20 | **.40** |

## Report level (cross-report 15, temporal 10, global 10)

| Category | Metric | VECTOR | GRAPH | HYBRID |
|---|---|---|---|---|
| Cross-report | nDCG@10 / MAP | .676 / .655 | .706 / .650 | **.741** / **.728** |
| Temporal | nDCG@10 / MAP | .549 / .444 | **.832** / **.783** | .770 / .682 |
| Global | nDCG@10 / MAP | .428 / .235 | **.780** / **.622** | .620 / .467 |

## Paired bootstrap over questions (2,000 draws, seed 42)

| Category (metric) | GRAPH − VECTOR | HYBRID − VECTOR |
|---|---|---|
| Exact (R@10) | .000 [−.25, +.25] | +.150 [−.05, +.35] |
| Local multi-hop (R@10) | −.033 [−.40, +.30] | **+.233 [+.07, +.47]** |
| Cross-report (nDCG@10) | +.030 [−.19, +.25] | **+.065 [+.01, +.14]** |
| Temporal (nDCG@10) | **+.283 [+.14, +.42]** | **+.221 [+.11, +.33]** |
| Global (nDCG@10) | **+.352 [+.19, +.48]** | **+.193 [+.12, +.27]** |

Linking: 3 questions link no entity (e.g. APT21 and SMBleed are not in the graph); several link generic noun
phrases extracted as entities ("other", "campaign", "report"), down-weighted by idf.

## Reading

- **Hybrid retrieval beats vector RAG where evidence is local:** on multi-hop questions it doubles Recall@10
  (.267 → .500, significant) and finds all evidence chunks in the top 10 twice as often (.20 → .40). On exact
  questions the gain (+.15) is not significant on 20 questions. Graph alone is not better than vector on chunks:
  the two signals are complementary, and the fusion is what helps.
- **Graph wins on entity-centred report questions** (temporal, global: +.28 and +.35 nDCG@10, significant). Caveat:
  their relevance comes from a text oracle on actor aliases, which favours name-based retrieval by construction.
- **Cross-report (campaign) questions:** hybrid slightly better than dense vectors (+.065, CI just above 0); graph alone
  not different. In the RQ4 correlation (same campaign ground truth) BM25 beat the graph clearly: lexical text
  retrieval remains the strongest single method for campaigns (BM25 was not run on this set).
- Absolute chunk-level recall is low for all systems (≤ .50 R@10): questions name entities that recur in many chunks.
- Limits: 70 questions; answer generation and grading out of scope (no validated judge); a single run.
