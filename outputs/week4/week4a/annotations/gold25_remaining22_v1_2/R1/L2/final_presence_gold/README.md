# Week4A — L2 R1 Final Relation-Presence Freeze

Status: **FINAL / FROZEN for relation presence**

## Reliability
- Frozen R1 universe: 4,015 relation candidates
- Pooled Cohen's kappa: 0.854870
- Gate: >= 0.70 -> PASS
- User-arbitrated original disagreements: 107

## Final relation presence
- PRESENT: 459
- ABSENT: 3556
- Final presence SHA256: `02fd1d663dd6641a49bc0f6d903357c4d267f191b4e3bfacb1c2fbd81f5c651d`
- Source frozen-universe SHA256: `88739734852851b428ca10a2494074ff64d78f514bc78fc2472bd26f34f51994`

## Assertion payload policy
Presence and assertion payload resolution are deliberately separated.

Among the 357 candidates where A and B both marked PRESENT:
- 8 have identical assertion payloads;
- 349 have differing A/B assertion payloads.

For those 349 items, both payloads are preserved in
`audit/AGREED_PRESENT_ASSERTION_VARIANTS.json`. Neither annotator is silently preferred.

A canonical `final_assertions` payload is therefore present only when:
1. the user arbitrated a disagreement as PRESENT; or
2. A and B had identical PRESENT assertion payloads.

This means **relation presence is fully frozen**, while a later assertion-harmonization step
would be required only if downstream evaluation needs one canonical predicate/direction/evidence
payload for every PRESENT relation.

## Recommended repository location

Extract this package into:

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/R1/L2/final_presence_gold/`

Run:

`python outputs/week4/week4a/annotations/gold25_remaining22_v1_2/R1/L2/final_presence_gold/src/validate_l2_r1_final_presence_gold.py`
