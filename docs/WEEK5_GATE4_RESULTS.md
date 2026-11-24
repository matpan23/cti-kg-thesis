# Week 5 — Gate 4 results on Gold25 (spec v2.1, single official run per system)

Gold: 25 reports, 3,783 entities, 1,332 relation units. Predicate map: frozen Week 4b v2 +
deterministic extension (`outputs/week5/gold25-v2_1/predicate_map/`, 945 new rows, 0 missing).
P / R / F1, official variant A_OR_B.

| System | Pred. rel. | Entity Exact | Entity Partial | Pair Det. | Rel. Exact | **Rel. Partial** | Rel. Strict |
|---|---|---|---|---|---|---|---|
| v5.2 + R1 (frozen graph) | 872 | .305/.381/.339 | .482/.603/.535 | .167/.110/.132 | .045/.029/.035 | .126/.083/**.100** | .028/.018/.022 |
| v5.2 + R1, dedup | 850 | = | = | .171/.109/.133 | .046/.029/.036 | .128/.082/**.100** | .028/.018/.022 |
| v6.1 + occurrence split + R1, dedup | 1,201 | .458/.491/.474 | .613/.657/.634 | .239/.215/.227 | .089/.080/.084 | .181/.163/**.171** | .088/.080/.084 |

Sensitivity (Rel. Partial F1): v5.2 A_ONLY .088 · B_ONLY .093; v6.1 A_ONLY .158 · B_ONLY .157.

**Gate 4 (≥ 0.75): FAIL for both.** Relation Partial is bounded by Pair Detection.

v6.1 endpoint diagnosis (`src/week5_gate4_endpoint_diagnosis.py`): of 1,201 relations,
538 (44.8%) have an endpoint outside the Gold entities, 259 link Gold entities judged ABSENT,
290 link a PRESENT Gold pair (v5.2: 147), 114 link Gold entities outside the R1 candidate
universe (different evidence units).

Token usage v6.1 Gold run: 1.12M prompt + 0.29M completion tokens (317 chunks).
Decision (engineer, 2026-11-24): Gate 4 reported as not passed, with diagnosis and improvement; no further extractor iterations; v6.1 frozen. Baseline and explanatory metrics: docs/WEEK5_GATE4_EXPLANATORY.md.
