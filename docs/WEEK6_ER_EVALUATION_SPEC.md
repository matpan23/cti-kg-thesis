# Weeks 6–8 — Entity-resolution evaluation specification v1

**Status:** FROZEN BEFORE ANY RESOLVER EXISTS · 2026-11-24
**Non-contamination:** Option A (week1-non-contamination.md). MITRE ATT&CK and Malpedia alias
clusters (`outputs/week1/cross_vendor_expanded_v2/reference_cluster_aliases.csv`) are used
**only** here, as evaluation reference. The resolver never reads them.

## 1. Why no LLM-annotated pair set

The plan foresaw 400–600 annotated mention pairs. With Option A already fixed, the public alias
clusters provide an annotation-free, reproducible reference that is larger and covers exactly
the phenomenon of interest (different names, different reports, same actor). Limits are stated
in §6.

## 2. Labeled mention universe

* Mentions: Layer-1 entity mentions (`entity_mentions.csv` of the extraction used for the graph).
* A mention is **labeled** iff its normalized surface (NFKC, casefold, whitespace collapsed,
  outer punctuation stripped) equals an alias with `eligible_for_gate_matching = YES` that is not
  in `ambiguous_final_aliases.csv`. Label = `reference_cluster_id`.
* Feasibility on v5.2 (`src/week6_er_gold_feasibility.py`): 4,560 labeled mentions,
  321 clusters, 188 attested in ≥ 2 reports, 118 with ≥ 2 distinct aliases across ≥ 2 reports.
* Unlabeled mentions are still resolved by the system; metrics are computed on the
  labeled subset (the system's clustering restricted to labeled mentions).

## 3. Metrics (all on the labeled subset)

1. **B³, MUC, CEAF-e** (P/R/F1), **pairwise P/R/F1**, ARI, NMI, purity.
2. **Cross-alias pairwise recall**: positive pairs whose two mentions have *different*
   normalized surfaces and come from *different reports*. Exact-string matching scores 0 here by
   construction; this isolates alias discovery.
3. **Cross-report linking rate**: share of reference clusters attested in ≥ 2 reports whose
   labeled mentions all fall in one predicted cluster (strict) and share of their cross-report
   mention pairs that are merged (soft).
4. **False-merge rate** = share of predicted merged labeled pairs whose labels differ;
   **missed-merge rate** = share of gold positive pairs not merged. Reported separately, plus the
   curve of both versus the decision threshold.
5. **Hard negatives**: `trap_cases.csv` alias pairs with both aliases attested; each must stay
   DISTINCT. Reported as count/rate of violations.
6. **IoC guard**: CVE IDs, hashes, IPs, domains, URLs merge only on exact normalized identity;
   regression test with near-identical identifiers must show 0 merges.

## 4. Systems compared (ablation A3 and baselines)

`EXACT` (GraphRAG-style exact string) · `STRING` (normalized string + fuzzy) · `+EMBEDDING`
(name + contextual description) · `+GRAPH_CONTEXT` · `+TEMPORAL` · `+LLM_ADJUDICATION` (full
cascade) · Neo4j GraphRAG built-in resolver.

## 5. Gate 5

The full cascade must beat `EXACT` and the Neo4j resolver on cross-report linking (§3.2–3.3)
without a higher false-merge rate than `STRING`. Otherwise the contribution is reframed onto the
benchmark and the comparative analysis (plan, Week 8).

## 6. Declared limits

Labels come from public reporting, not ground truth; only threat-actor names in the reference
lists are labeled (malware families and campaigns are covered by the IoC guard and qualitative
analysis only); mentions whose surface is not exactly an alias (e.g. "APT28 (Fancy Bear)") are
unlabeled, so the labeled subset is biased toward clean name mentions.

---
## Amendment v1.1 — DEV/TEST split for threshold calibration (2026-11-24, before any resolver output)

Choosing the operating threshold on the same labels used for reporting would overfit. The 321
reference clusters attested in the corpus are split deterministically: a cluster is **DEV** if
`int(sha256(reference_cluster_id).hexdigest(), 16) % 2 == 0`, otherwise **TEST**.
* Threshold sweeps and the over/under-merge curve are reported on ALL labeled mentions and per split.
* The operating threshold of every system that has one is chosen on **DEV** (maximum B³ F1 subject
  to false-merge rate ≤ the STRING baseline's); the official numbers in the thesis are on **TEST**.
* Labeled-mention count on v5.2 after the final normalization: 4,564 mentions, 321 clusters
  (the feasibility count 4,560 used a slightly smaller punctuation set).
Coarse entity families used for blocking are derived only from the system's own free-form
`semantic_type` (keyword rules in `src/week6_er_common.py`), never from the reference lists.

---

## Amendment v1.2 (2026-11-25) — in-text alias stage and false-merge cap

**What changed.**
1. A new deterministic stage, ALIAS_TEXT (`src/week6_er_text_aliases.py`), was added after the first
   A3 run. It turns naming statements found in the reports into SAME_AS evidence:
   (a) layer-1 relations with naming predicates ("also known as", "tracked as", ...; "overlaps with" excluded);
   (b) surfaces `NAME (ALIAS, ALIAS)` on ACTOR/MALWARE/CAMPAIGN mentions.
   It is part of every later configuration (EMB, EMB_GRAPH, EMB_GRAPH_T, FULL_LLM).
2. Filters F1–F3 (system-side only, no reference list):
   - F1: both names must have a majority system family in {ACTOR, MALWARE, CAMPAIGN};
   - F2: a parenthetical string that follows >= 3 distinct outer names is an attribution source
     (vendor/sector), not an alias, and its pairs are dropped;
   - F3: drop pairs with IoC-like tokens or without letters.
3. The DEV false-merge cap of a configuration is the DEV false-merge rate of the base it extends:
   STRING for ALIAS_TEXT, ALIAS_TEXT for EMB / EMB_GRAPH / EMB_GRAPH_T / FULL_LLM.
   Under v1.1 the cap came from STRING, which made every configuration containing ALIAS_TEXT infeasible by construction.

**Why.** On DEV the unfiltered parenthetical rule produced one cluster of 382 labelled mentions mixing
Darkhotel, APT28, Winnti, Carbanak, ... joined through "Kaspersky", "Microsoft", "Group-IB", "360"
(e.g. "Darkhotel (Kaspersky)" names the vendor, not an alias). DEV false-merge dropped from 0.46 to 0.0034 after F1–F3.

**Disclosure.**
- Before this amendment, one diagnostic counted how many alias relations fell in the same versus a
  different reference cluster over ALL clusters (128 vs 28), so TEST labels were seen in aggregate.
- The first ALIAS_TEXT run (unfiltered) was also scored on TEST (B³ F1 .677, false-merge .464).
- F1–F3 and the cap rule were designed from DEV error inspection only. They were not changed after
  the TEST scores below were computed.

**TEST errors that remain (post-hoc description, no tuning).** The remaining TEST false merges are
alias statements that the reports make but the reference lists reject: Lazarus Group ↔ APT37/ScarCruft,
Naikon ↔ Goblin Panda, Lotus Blossom ↔ OceanLotus. These are vendor-attribution disagreements, not
extraction errors. One large cluster (Lazarus, 109 mentions) dominates the pairwise false-merge rate,
so B³ precision is reported alongside it.
