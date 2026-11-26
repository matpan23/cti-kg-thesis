# Week 11 — Emergent entity types (eval spec v2.1 §10, amendment T)

Input: the free-form `semantic_type` of the 231,058 grounded entity mentions of the v6.1 full corpus. Method:
the 4b v2 method applied to types (normalise → head → define → canonicalise). Outputs in `outputs/week11/types/`.

## Induced schema (step 5)

| Level | From → to | Compression | Mentions on a shared unit | Units for 80% / 90% of mentions |
|---|---|---|---|---|
| Normalisation | 23,708 raw types → 18,461 keys | 1.28 | 85.9% | 844 / 3,393 |
| Canonicalisation (head) | 400 keys → 201 canonical types | 1.99 | 86.9% of head mentions | – |
| Total | raw types → 18,262 units | 1.30 | 86.3% | 645 / 3,194 |

Head: cap of 400 keys binding (coverage 73.5% instead of 85%, declared); the tail (≈ 18,000 rare keys, 26.5% of
mentions) stays self-canonical. Largest canonical types: domain_name (16.8K mentions), threat_actor (13.0K),
organization (12.9K), malware (10.8K), country (9.0K), ip_address (6.7K), file_name, sha256_hash, malware_name,
tool. Known normalisation artefact: spaCy lemmatises "Windows" → "window" and "alias" → "alia" (labels only).

## Fusion precision — NOT met

Blind sample, one human annotator (Matteo), criterion "same class of referents" (broader/narrower = DIFFERENT).

| | n | Judged SAME | Rate | Wilson 95% CI |
|---|---|---|---|---|
| Fused key pairs (precision) | 100 | 33 | **0.33** | [0.25, 0.43] |
| Nearby non-fused pairs (missed fusion) | 50 | 9 | 0.18 | [0.10, 0.31] |

Target 0.85 (as in 4b v2): **not met; reported as a negative result, no rerun** (rule fixed in advance).
Single annotator: no κ.

**Why.** The prompt forbids broader/narrower merges, but the LLM merged mainly along the hierarchy: most of the 67
wrong fusions are hypernym/hyponym or sibling pairs inside one coarse class (the rest pair an identifier with
what it identifies, or a person with a group), e.g. software ⊃ application /
browser / software product; malware component ⊃ loader / payload / implant; threat actor ⊃ threat group /
cybercrime group / state actor; location ⊃ region / geography; c2 server vs c2 domain; directory vs directory path;
target country vs country. The canonical types are therefore **coarse categories**, not synonym sets. Missed
fusions are true synonyms left apart (payload / malicious payload, dll file / dynamic link library, government
organization / government agency).

## Stability (3 bootstrap subsets of reports)

| | Full | s1 | s2 | s3 |
|---|---|---|---|---|
| Canonical types from 400 head keys | 201 | 209 | 212 | 203 |
| Head keys shared with full run | – | 353 | 349 | 355 |
| Pairwise "same canonical" P / R / F1 vs full | – | 0.84 / 0.78 / 0.81 | 0.91 / 0.77 / 0.83 | 0.76 / 0.83 / 0.80 |
| Adjusted Rand index vs full | – | 0.81 | 0.83 | 0.80 |

The number of types and ~80% of the co-assignments are stable when reports and canonicalisation order change.
Stability is not correctness: the stable partition is the coarse one measured above.

## Alignment with STIX 2.1 / ATT&CK (measuring stick, not schema)

Human-verified mappings of the 36 canonical types that cover 80% of head mentions (136,056 mentions):

| Vocabulary | Aligned types | Aligned mentions | LLM–human agreement |
|---|---|---|---|
| STIX 2.1 | **97.2%** (35/36; only `function` has no equivalent) | **99.0%** | 0.89 |
| ATT&CK | 27.8% | 29.9% | 0.83 |

Human corrections: threat_actor → intrusion-set (named groups); malware_component → malware; file_path,
target_sector → file, identity (LLM said NONE); ATT&CK "Software" rejected for generic software, executables,
software components and malicious files; "Asset" rejected for attacker infrastructure; "Group" rejected for
victim groups. Secondary, unverified (LLM only, all 201 types): STIX 76.1% of types / 92.1% of mentions;
ATT&CK 32.8% / 36.5%. Reference: AutoSchemaKG 92%.

## Reading

- The free-form extraction converges on the kinds of things STIX already models: the frequent induced types align
  with STIX almost completely (97–99%), so the schema-free design does not invent an alien ontology; ATT&CK covers
  only actors, software and campaigns, hence its low rate (expected: it is not an entity ontology).
- The alignment is helped by the coarseness of the canonical types: coarse categories map easily onto STIX objects.
- The canonicalisation step does not produce synonym sets (precision 0.33): an LLM asked to merge only equivalents
  merged along the hierarchy. For the graph this means canonical types should be read as categories; a two-level
  scheme (category + fine type kept as attribute) is the natural fix, left as future work.
- Limits: one annotator; cap binding (26.5% of mentions in the uncanonicalised tail); event types out of scope.
