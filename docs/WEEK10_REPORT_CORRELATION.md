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

## Leiden communities (v5.2, protocol layer 3) — `src/week10_communities.py`

Graph: 40,398 canonical ACTOR/MALWARE/CAMPAIGN/IoC entities; 261,945 edges (OBSERVED_RELATION + same-chunk
co-occurrence, chunks with ≤ 30 entities). Leiden RBConfiguration, resolution 1.0, seed 42.

- 1,590 communities (529 with ≥ 5 nodes); modularity 0.898.
- Reference actor cohesion 0.938. Purity of communities holding ≥ 2 reference actors is 0.372, so communities
  group related actors (ecosystems), not single actors.
- Campaign folders whose reports share the same dominant community: 12/24.

Qualitative inspection (largest communities, top entities by number of reports):
- recognisable ecosystems: North Korea (Lazarus, Andariel, DarkSeoul, WannaCry); Russia (APT28/Sofacy/Fancy Bear,
  APT29/MiniDuke/CosmicDuke); China (Winnti, ShadowPad, APT17, LEAD); Iran (Charming Kitten, APT33, APT34, Shamoon);
  cybercrime (TrickBot, Dridex, TA505, Emotet, Evil Corp); commodity RATs (njRAT, DarkComet, AsyncRAT, Remcos);
  Ukraine-focused (Gamaredon/Armageddon);
- mid-size communities are single campaigns or families (Ghost Dragon/Gh0st RAT/VOHO, APT-C-09/Donot, APT37 NarwhalRAT,
  JS-sniffers, Empire/Koadic);
- the two largest communities (3,474 and 2,563 nodes) are hubs of generic mentions ("backdoor", "malware",
  "threat actors", "attackers"), the over-extraction that v6.1 corrects. To be re-measured on v6.1.

## v6.1

| Method | Campaign P@1 | Campaign MRR | Campaign MAP | Actor P@1 | Actor MRR | Actor MAP |
|---|---|---|---|---|---|---|
| TEXT_TFIDF | .815 | .872 | .809 | .505 | .627 | .230 |
| TEXT_BM25 | .815 | .875 | .809 | .512 | .624 | .210 |
| NAMES_EXACT | .593 | .630 | .569 | .676 | .770 | .405 |
| KG_CONSERVATIVE | .593 | .630 | .568 | .624 | .737 | .416 |
| KG_PROTOCOL | .593 | .630 | .570 | .625 | .738 | .418 |
| HYBRID_RRF | .667 | .733 | .691 | **.690** | **.792** | **.454** |

The actor ground truth depends on the labelled mentions, which differ between versions (574 queries on v6.1,
538 on v5.2), so it is not comparable across versions. Text still leads on campaigns. On v6.1 entity resolution
gives no gain over exact names on campaigns, raises MAP on actors (.405 → .418) and lowers P@1. The hybrid is best on actors.

## Leiden communities, v6.1 (protocol layer 3)

36,697 nodes, 254,073 edges; 1,127 communities (418 with ≥ 5 nodes); modularity 0.892.
Reference-actor cohesion 0.954 (v5.2 0.938); purity of multi-actor communities 0.443 (v5.2 0.372);
campaign folders in one dominant community 13/24 (v5.2 12/24). Largest community 2,079 nodes (v5.2 3,474).

Largest communities: post-exploitation tooling (Mimikatz, PsExec, web shells, ProcDump, Gh0st RAT) with
generic "threat actor"; droppers/loaders (BlackEnergy, CoinMiner); Chinese PlugX ecosystem (PlugX, Mustang Panda, APT10,
Poison Ivy, QuasarRAT); Iran (Charming Kitten, OilRig, MuddyWater, APT33, Shamoon); Korean peninsula (Lazarus, Kimsuky,
DarkHotel); South Asia (Patchwork, Transparent Tribe, njRAT); Winnti/ShadowPad/APT17; cybercrime (TA505, Dridex,
TrickBot, Emotet); Russia (APT28/Fancy Bear/Sednit, CozyDuke/MiniDuke/the Dukes); older Chinese APTs (Deep Panda,
APT1, Naikon, Tonto Team). With v6.1 the generic hub of v5.2 is replaced by a tooling community.

## 95% bootstrap CIs, campaign ground truth (v6.1; 54 queries, 2,000 resamples, seed 42)

| Method | P@1 | MRR | MAP | P@1 − BM25 | MAP − BM25 |
|---|---|---|---|---|---|
| TEXT_BM25 | .815 [.704, .907] | .875 [.799, .944] | .809 [.731, .885] | – | – |
| TEXT_TFIDF | .815 [.704, .907] | .872 [.794, .944] | .809 [.729, .889] | [−.056, +.056] | [−.027, +.027] |
| NAMES_EXACT | .593 [.463, .722] | .630 [.503, .751] | .569 [.452, .679] | [−.352, −.093] | [−.346, −.136] |
| KG_PROTOCOL | .593 [.463, .722] | .630 [.503, .751] | .570 [.454, .681] | [−.352, −.093] | [−.345, −.134] |
| HYBRID_RRF | .667 [.537, .778] | .733 [.628, .831] | .691 [.588, .788] | [−.259, −.037] | [−.206, −.036] |

On the primary (campaign) ground truth text retrieval is significantly better than entity-based and hybrid ranking
(all CIs of the difference exclude 0). The graph's advantage appears only on the secondary actor ground truth,
which favours name-based methods.
