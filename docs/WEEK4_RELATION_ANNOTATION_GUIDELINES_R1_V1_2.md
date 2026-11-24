# Week 4 â€” Relation Annotation R1 v1.2

**Protocol:** `week4-schemafree-annotation-v1.2`
**Stage:** `week4-relation-r1-v1.2`
**Candidate universe:** frozen before annotation using the unchanged v1.1 relation-universe construction.

## Goal

For every frozen relation candidate pair, decide whether the evidence unit explicitly states at least one semantic relation between the two accepted entity mentions.

## Binary decision used for Cohen's kappa

- `PRESENT`: at least one explicit relation assertion between the two endpoints is recoverable entirely from the supplied frozen evidence unit.
- `ABSENT`: the endpoints only co-occur, are independently mentioned, or connecting them requires coreference from another evidence unit, inference, external knowledge, or a different sentence/evidence unit.

`NEGATED` assertions still count as `PRESENT` for relation-presence IAA because the text explicitly states and denies a relation. Questions/rhetorical speculation are `ABSENT`.

## If decision = ABSENT

Leave `assertions` as an empty array. Do not invent a predicate.

## If decision = PRESENT

Add one or more assertion records. Each assertion must contain:

- `subject_candidate_id`: semantic subject endpoint;
- `predicate`: shortest natural free-text verb phrase preserving the stated meaning;
- `object_candidate_id`: semantic object endpoint;
- `assertion_status`: exactly `ASSERTED`, `HEDGED`, or `NEGATED`;
- `evidence_start_char`;
- `evidence_end_char_exclusive`;
- `evidence_text`;
- `notes` (may be empty).

The subject/object must be the two endpoints of the candidate. Use semantic direction, not word order. Example: `RasTls.dll is loaded by iassvcs.exe` becomes `<iassvcs.exe, loads, RasTls.dll>`.

## Predicate wording

Use concise natural language such as `uses`, `targets`, `contacts`, `drops`, `downloads`, `executes`, `is attributed to`, `is located in`, `is also known as`. Do not force STIX/ATT&CK labels and do not use vague `related to` when the text states something more precise. Predicate wording is not part of relation-presence Cohen's kappa.

## Evidence

All support must be inside the supplied `evidence_unit_text`. The evidence span may be a smaller exact subspan, but it must include enough text to recover both endpoints and the relation meaning. Its offsets must exactly slice the authoritative report text.

Do not combine different evidence units. Do not resolve antecedents from another evidence unit. Do not use web search, ATT&CK, STIX, Malpedia, or external CTI knowledge.

## Assertion status

- `ASSERTED`: stated without epistemic qualification.
- `HEDGED`: uncertainty/confidence language such as `believed to`, `likely`, `possibly`, `appears to`, `we assess`, `we suspect`, or `with a high degree of confidence`.
- `NEGATED`: the report explicitly denies the relation.

## Multiple assertions

The candidate is binary for IAA, but if the same endpoint pair supports multiple explicit relations in the same evidence unit, record each assertion separately. Example: `APT15 developed and deployed ToolX` supports both `developed` and `deployed`.

## Completion rules

Review every candidate. At completion:

- every `decision` is `PRESENT` or `ABSENT`;
- every `PRESENT` has at least one valid assertion;
- every `ABSENT` has zero assertions;
- do not modify candidate IDs, endpoints, evidence-unit fields, hashes, report text, or accepted mention files;
- set `relation_review_complete` to `true`;
- set `report_complete` to `true`.

A and B must work independently and must not see each other's R1 decisions before relation IAA is computed.
