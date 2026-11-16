# Week 4 Annotation Protocol v1.2 â€” Changelog

The v1.1 pilot remains frozen and unchanged.

## Diagnostic input

Final v1.1 entity IAA:

- pooled candidates: 446
- `kappa_entity = 0.108`
- A PRESENT prevalence â‰ˆ 58.3%
- B PRESENT prevalence â‰ˆ 93.7%
- disagreements: 170

Cause classification:

- scaffolding/caption/heading: 63
- generic class/technical concept: 55
- nested/partial/competing span: 26
- reporting/reference material: 17
- specific entity in body: 5
- contextual sector/policy term: 4

The first four families account for 161/170 disagreements (94.7%).

## v1.2 changes

1. Adds mandatory pre-pilot calibration.
2. Introduces a five-question entity decision test.
3. Makes scaffolding exclusion occurrence-based and explicit.
4. Makes generic technical concepts explicitly ABSENT.
5. Defines the bounded target-category exception.
6. Prohibits simultaneous acceptance of a complete identifier and its non-independent fragments.
7. Clarifies source/reporting organization vs threat-fact participant.
8. Clarifies named products/services.
9. Keeps GLiNER labels and scores hidden.
10. Keeps the v1.1 exact candidate-ID Îº methodology.
11. Keeps relation annotation blocked until Entity Gate passes.
12. Keeps Gate thresholds unchanged (`Îº >= 0.70`).

No v1.1 annotation is overwritten.
