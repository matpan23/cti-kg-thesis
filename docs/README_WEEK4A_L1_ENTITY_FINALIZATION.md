# Week4a — L1 entity finalization

This package closes the entity phase of L1 after E2 and human arbitration.

## Frozen inputs
- Annotator A E2: 6 reports
- Annotator B E2: 6 reports
- Arbitration: 182 disagreements, all completed

## Official result
- Candidates: 1689
- A/B agreements: 1507
- Arbitrated disagreements: 182
- Pre-arbitration pooled Cohen's kappa: 0.780704
- Gate threshold: 0.70
- Gate: PASS
- Final PRESENT: 725
- Final ABSENT: 964

## Install
Extract the ZIP at the repository root.

The arbitration file is installed under:
`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews/arbitration/L1/`

## Reproduce
```powershell
python src/week4_finalize_remaining22_l1_entities_v1_2.py
python src/test_week4_finalize_remaining22_l1_entities_v1_2.py
```

Expected:
`PASS L1 ENTITY FINALIZE | candidates=1689 | present=725 | absent=964`
and
`kappa=0.780704 | gate=PASS`

## R1 handoff
The only accepted entity input for R1 is:
`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/final/L1/accepted_mentions/`

Do not rebuild E1/E2 or alter A/B decisions after this freeze.
