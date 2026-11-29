# Week 10 — Gate 6: 20 queries on the v6.1 graph (layer 1 + layer 3 conservative)

Queries fixed in `src/week10_queries_gate6.py` before execution; outputs in `outputs/week10/v6_1/queries/`.
Grading: top 10 rows per query, human, against the attached evidence (layer-1 assertion: subject | predicate |
object as extracted + sentence + publisher + date). Q03/Q10/Q12 are exact-identity counts, correct by construction.
Multi-hop rows count only if every hop is supported and the hops cite >= 2 reports.

LLM judge (gpt-4.1-mini, rubric per query type): failed validation against the human on 29 items (agreement 0.76,
kappa 0.08); not used. Its 7 disagreements: identity of detection names (3), a misleading rendering of passive
predicates in Q13 (2, fixed in the human sheet), Q16 rubric needing per-actor evidence (2).

| Query | Type | Rows | Correct | Incorrect | Unsure | Precision |
|---|---|---|---|---|---|---|
| Q01 aliases of APT28 | lookup | 1 | 0 | 1 | 0 | 0 ("russian hackers" in the alias set) |
| Q02 identity decisions on PlugX | identity | 25 | 10 | 0 | 0 | 1.00 |
| Q03 reports citing CVE-2017-11882 | IoC lookup | 17 | 10 | – | – | construct |
| Q04 unified view on APT28 (publishers per fact) | one-hop, cross-report view | 15 | 10 | 0 | 0 | 1.00 |
| Q05 who exploits CVE-2017-11882 | one-hop | 9 | 2 | 7 | 0 | 0.22 (documents/components, no actor) |
| Q06 targets of APT29 | one-hop | 15 | 7 | 2 | 1 | 0.78 |
| Q07 actors linked to PlugX | one-hop | 15 | 6 | 3 | 1 | 0.67 (direction errors) |
| Q08 hedged relations on Winnti | modality | 0 | – | – | – | empty, consistent with layer 1 |
| Q09 most cited actors | aggregation | 10 | 7 | 3 | 0 | 0.70 (generic "threat actor") |
| Q10 Emotet reports per year | temporal | 4 | 4 | – | – | construct |
| Q11 facts confirmed by several reports | aggregation | 12 | 9 | 1 | 0 | 0.90 |
| Q12 CVEs cited by most publishers | aggregation | 10 | 10 | – | – | construct |
| Q13 provenance of APT28 → malware | provenance | 6 | 5 | 1 | 0 | 0.83 |
| Q14 explicitly negated relations | negation | 15 | 5 | 4 | 1 | 0.56 |
| Q15 names kept distinct from APT28/29 | non-merge | 20 | 9 | 0 | 1 | 1.00 |
| **Q16** malware shared by several actors | multi-hop | 10 | 5 | 2 | 3 | 0.71 |
| Q17 indicators shared across publishers | multi-hop / IoC | 10 | 0 | 10 | 0 | 0 (generic services, localhost, malware names typed as domains) |
| **Q18** actor → malware → CVE across reports | multi-hop | 15 | 5 | 3 | 2 | 0.63 |
| **Q19** malware of actors exploiting CVE-2017-11882 | multi-hop | 0 | – | – | – | empty: no actor→CVE-2017-11882 edge |
| **Q20** path APT28 ↔ APT29 | multi-hop | 5 | 3 | 1 | 1 | 0.75 (one path within a single report) |
| **All** | | | 107 | 38 | 10 | **0.74** (0.69 with UNSURE as wrong) |

Gate 6: **NOT PASSED** as worded ("answers all 20 correctly"). 18/20 queries return answers (Q08, Q19 empty); of the 15
hand-graded ones 11 have precision ≥ 0.6, and the other 3 (Q03, Q10, Q12) are correct by construction.
(Corrected 2026-11-28: the earlier text said "16/20 ... 13 of these".) Of the 5 multi-hop cross-report queries, 4 return verified cross-report answers (Q16, Q18, Q20 with
precision 0.63–0.75; Q17 none correct) and 1 is empty (Q19).

Error causes (for the thesis):
1. generic mentions kept as entities ("payload", "RTF file", "threat actor"): Q05, Q09, Q16;
2. relation direction errors in passive/possessive phrasings: Q07;
3. negation scope (subject or object of the negation mis-assigned): Q14;
4. deterministic IoC typing: generic services (google.com, bit.ly, 8.8.8.8, 127.0.0.1) and malware/file names typed
   as indicators: Q17. Not fixed after grading (query and typing frozen);
5. extraction recall: no actor exploiting CVE-2017-11882 although reports name them: Q19;
6. generic alias merged by an in-text naming statement ("russian hackers"): Q01.
