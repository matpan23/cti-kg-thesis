# Week4A L1 — R1 final relation-presence freeze

This package freezes the official relation PRESENCE gold for L1 after:
1. original R1 run on 4,292 candidates;
2. pooled kappa 0.689403 -> STOP;
3. clarified list/table guidelines;
4. blind Repair60, kappa 0.880000 -> PASS;
5. user arbitration of the 231 original PRESENT/ABSENT disagreements.

Final relation-presence universe:
- 4,292 candidates
- decisions are frozen as PRESENT/ABSENT
- original 4,061 A/B agreements are preserved
- only the 231 original decision disagreements are replaced by user arbitration

Important assertion note:
The v2 protocol defines relation kappa on PRESENT/ABSENT and arbitration after that gate.
Among the 292 original PRESENT/PRESENT agreements, A and B often differ in predicate wording,
evidence span, status, direction, or assertion count. This package DOES NOT silently choose one
annotator's payload. Both variants are preserved in the report JSONs and in:
`audit/AGREED_PRESENT_ASSERTION_VARIANTS.json`.

Therefore:
- relation-presence gold is FINAL/FROZEN;
- assertion payload variants remain provenance-preserved and can be harmonized later only if a
  downstream metric requires a single canonical assertion representation.
