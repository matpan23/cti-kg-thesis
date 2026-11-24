# Week4B — Deterministic Normalization Evaluation V2.1 — Final Freeze

Method basis: CAL2 V2.1 approved by thesis engineer.

Frozen evaluation sample:
- 200 pairs
- same deterministic norm_key and direction by construction
- no resampling

Pre-arbitration IAA:
- raw agreement: 0.885
- Cohen kappa: 0.547778
- disagreements: 23

Arbitration:
- SAME: 8
- DIFFERENT: 15

Final adjudicated evaluation:
- SAME / valid merge: 26 / 200 = 13.000%
- DIFFERENT / false merge: 174 / 200 = 87.000%
- valid-merge precision Wilson 95% CI: [9.028%, 18.366%]
- false-merge Wilson 95% CI: [81.634%, 90.972%]

Canonical final-gold SHA256:
`8fea86599aafa5e5c731de634cddd09533aa564541ea78e5197be14d5001c75b`

Important:
Cohen kappa remains the PRE-ARBITRATION inter-annotator agreement statistic.
Arbitration creates the final adjudicated labels; it does not retroactively change kappa.

Recommended repository location:
`outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation_v2_1/final/`
