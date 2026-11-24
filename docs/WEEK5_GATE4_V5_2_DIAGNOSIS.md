# Week 5 — Gate 4 on Gold25 with the frozen v5.2 extractor (official, spec v2.1)

Run: `python src/week5_evaluation_harness_v2_1.py --gold-variant {A_OR_B,A_ONLY,B_ONLY}`
(spec `docs/eval_spec_v2_1.md`, committed in 65ff808 before these scores; extended predicate map
`outputs/week5/gold25-v2_1/predicate_map/`, 685 new rows, 0 predicates missing).

Scope: 25 reports, 3,783 Gold entities, 1,332 Gold relation units; 4,734 predicted entities,
872 predicted entity relations (v5.2 + grounding R1, frozen SHA-256).

| Metric | P | R | F1 |
|---|---|---|---|
| Entity Exact | 0.305 | 0.381 | 0.339 |
| Entity Partial | 0.482 | 0.603 | 0.535 |
| Pair Detection | 0.167 | 0.110 | 0.132 |
| Relation Exact | 0.045 | 0.029 | 0.035 |
| **Relation Partial (Gate 4)** | 0.126 | 0.083 | **0.100** |
| Relation Strict | 0.028 | 0.018 | 0.022 |

Sensitivity (Relation Partial F1): A_OR_B 0.100 · A_ONLY 0.088 · B_ONLY 0.093.
Negated Gold units: 5; predictions matched to them under Partial: 0.

**Gate 4: FAIL** (0.100 < 0.75).

## Diagnosis (`src/week5_gate4_endpoint_diagnosis.py`)

Of the 872 predicted relations:

| Class | n | % |
|---|---|---|
| at least one endpoint does not overlap any Gold entity | 493 | 56.5 |
| both endpoints are Gold entities, pair judged ABSENT by annotators | 200 | 22.9 |
| both endpoints Gold entities, pair PRESENT in Gold | 147 | 16.9 |
| endpoints Gold entities but pair outside the R1 candidate universe | 23 | 2.6 |
| both endpoints on the same Gold entity | 9 | 1.0 |

The dominant error is definitional: v5.2 links endpoints that the annotation guidelines exclude
(generic concepts, scaffolding, descriptive phrases), and many entity-entity facts are emitted
only as event frames (EVENT_ARGUMENT, excluded from the relation denominator by spec v2 §1).
Relation Partial is bounded by Pair Detection (0.132), so predicate canonicalization cannot
rescue the score.

## Allowed correction (plan, Gate 4 rule)

One prompt-level correction, v6 (`src/week5_extraction_prompt_v6.py`): the Week 4 guideline
task definition (entity five-question test, relation R1 rules) is added to the v5.2 prompt;
schema, chunking, model, temperature, seed and grounding are unchanged. Developed only on the
18 test20 reports (0 overlap with Gold25), then run **once** on Gold25.
