# Week 10 — Report correlation (RQ4), v5.2 graph

Script: `src/week10_report_correlation.py` (pure Python, deterministic). Output: `outputs/week10/v5_2/`.
Task: given a report, rank the other 987. Methods are unsupervised; reference lists are used only for one ground truth.

Ground truths:
- **CAMPAIGN_FOLDER (primary)**: CyberMonitor reports in the same campaign folder of the source collection
  (24 folders, 54 query reports). Independent of the system and of the alias lists.
- **SHARED_ACTOR (secondary, biased toward name matching)**: reports with mentions of the same MITRE/Malpedia
  actor cluster (538 query reports).

| Method | Campaign P@1 | Campaign MRR | Campaign MAP | Campaign R@10 | Actor P@1 | Actor MRR | Actor MAP |
|---|---|---|---|---|---|---|---|
| TEXT_TFIDF | .815 | .872 | .809 | .880 | .461 | .589 | .221 |
| TEXT_BM25 | .815 | .875 | .809 | .907 | .463 | .586 | .203 |
| NAMES_EXACT (no ER) | .556 | .642 | .605 | .694 | .554 | .677 | .345 |
| KG_CONSERVATIVE | .574 | .651 | .609 | .694 | .528 | .662 | .360 |
| KG_PROTOCOL | .593 | .660 | .614 | .694 | .522 | .658 | .360 |
| HYBRID_RRF (BM25 + KG_PROTOCOL, k=60) | .741 | .804 | .744 | .806 | **.608** | **.734** | **.411** |

Reading:
- Text wins on the campaign ground truth. In 14 of 54 queries (26%) the query and its related reports
  share no ACTOR/MALWARE/CAMPAIGN/IoC canonical entity, so entity-based ranking cannot reach them; text
  similarity can (shared vocabulary, sectors, topics). 3 queries have no entity features at all.
- Entity resolution helps entity-based ranking (P@1 .556 → .593 on campaigns; MAP .345 → .360 on actors).
- The hybrid gives the best actor-level correlation and sits between text and entities on campaigns.
