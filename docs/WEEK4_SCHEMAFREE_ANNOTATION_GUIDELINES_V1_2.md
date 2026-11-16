# Week 4 â€” Schema-free Annotation Guidelines v1.2

**Protocol ID:** `week4-schemafree-annotation-v1.2`
**Gold set:** `week4-gold25-v1`
**Candidate-universe version:** `week4-iaa-candidate-universe-v1.2`
**Scope:** human entity/relation gold for the frozen CTI corpus
**Reason for v1.2:** the v1.1 pilot produced `Îº_entity = 0.108`, with 170 disagreements.
A diagnostic classification showed that 161/170 disagreements (94.7%) came from four recurring rule families:
document scaffolding, generic concepts/classes, competing spans/fragments, and reporting/reference material.

v1.2 preserves the schema-free objective but makes the **entity inclusion policy operational and testable**.

---

## 1. Task objective

The gold annotation must answer:

1. Which exact spans are **specific CTI-relevant referents**?
2. Which explicit relations are stated between accepted referents?

Entity semantic types are still **not annotated**.

Do not assign:

- STIX types;
- ATT&CK techniques;
- ontology classes;
- canonical identities;
- cross-report aliases inferred from external knowledge.

The annotation is occurrence-based and uses only the frozen authoritative report text.

---

## 2. Mandatory pre-pilot calibration

Before an annotator can start the v1.2 three-report pilot, the annotator must pass:

`week4-calibration-v1.2`

Calibration is **training/qualification only** and is never included in Gate 3.

Pass requirements:

- at least **22/24** correct overall;
- at least **3/4** correct in every rule family.

If an annotator fails, review the v1.2 worked examples and repeat a fresh calibration form before the pilot.

The calibration answer key is coordinator-only.

---

## 3. Annotation authority

The only authority is the frozen report text identified by:

- `report_id`;
- `document_sha256`.

Do not use:

- external web pages;
- ATT&CK;
- Malpedia;
- STIX;
- another annotator's file;
- prior pilot decisions.

Offsets remain absolute half-open character offsets:

`[start_char, end_char_exclusive)`

The exact slice must equal `surface`.

---

# PART A â€” ENTITY POLICY

## 4. v1.2 five-question decision test

For **every candidate occurrence**, apply these questions in order.

### Q1 â€” Is this occurrence only document scaffolding?

Examples:

- report title;
- repeated page header/footer;
- byline;
- date metadata;
- section heading;
- figure/table label or caption;
- navigation/source URL;
- IOC section label such as `C2s`, `Decoy URLs`, `MITRE ATT&CK`.

If **yes** â†’ `ABSENT`.

This is occurrence-specific.
The same string can be `ABSENT` in a title and `PRESENT` in a factual body sentence.

---

### Q2 â€” Is the candidate only a fragment of a more complete referent at the same occurrence?

If a larger span at the same occurrence is the actual identifier/referent, the non-independent fragment is `ABSENT`.

Examples:

- `email` inside a complete malicious URL â†’ `ABSENT`;
- `maildrive` inside that URL â†’ `ABSENT`;
- `att=1579160420` inside that URL â†’ `ABSENT`;
- `107.175.64` inside `107.175.64[.]209` â†’ `ABSENT`;
- `India` inside `government of India` when the claim refers to the government â†’ `ABSENT`;
- `Hades group` when the identifying name is `Hades` â†’ `ABSENT`.

The complete identifying span is considered separately.

If **yes** â†’ `ABSENT`.

---

### Q3 â€” Is it a concrete named referent or formal technical identifier?

Normally `PRESENT`.

Typical examples:

- `APT36`;
- `Crimson RAT`;
- `RoyalCli`;
- `CVE-2017-0199`;
- a full hash;
- a full IP/defanged IP;
- a full malicious URL;
- `UserForm1`;
- `UnAldizip`;
- `spwebmember`;
- a specific named organization/victim;
- a specifically named product or service when it participates in the CTI fact.

If **yes** â†’ `PRESENT`, unless Q1 or Q2 already made the occurrence `ABSENT`.

---

### Q4 â€” Is it only a generic class, capability, technique, data category or technical concept?

Normally `ABSENT`.

Examples:

- `malware campaigns`;
- `spear phishing`;
- `malicious document`;
- `payload`;
- `credentials`;
- `TCP protocol`;
- `antivirus software`;
- `running processes`;
- `hostname`;
- `username`;
- `command and control`;
- `remote access tools`;
- `vulnerabilities`;
- `social engineering attacks`;
- `threat actors`;
- `RAT` when used only as a class name.

A useful operational test is:

> If another member of the same class could replace the phrase without changing the identity of a concrete referent, the phrase is normally a class/concept, not an entity.

If **yes** â†’ `ABSENT`, except for the target-category exception in Q5.

---

### Q5 â€” Is a common-noun phrase an explicit bounded target/victim sector, organization class, geography or named policy/document participating in the CTI claim?

This is the narrow exception to Q4.

It can be `PRESENT` when the report explicitly states that the threat actor targets, compromises, operates in, or is associated with that bounded category.

Examples:

- `defense` in `APT36 ... targeting the defense` â†’ `PRESENT`;
- `aerospace` in an explicit list of targeted sectors â†’ `PRESENT`;
- `military technology` when it is explicitly the information target â†’ `PRESENT`;
- `Five Year Plan` as a named government policy/document â†’ `PRESENT`;
- `UK government departments` as an explicit target class â†’ `PRESENT`.

But:

- `victims`;
- `organizations`;
- `users`;
- `processes`;
- `credentials`

remain `ABSENT` because they are not a bounded target-sector identity.

---

## 5. Document scaffolding â€” strict occurrence rule

The v1.1 pilot showed that named strings were often accepted merely because the surface looked like a valid entity.

v1.2 requires context.

### ABSENT examples

A report begins:

`APT36 jumps on the coronavirus bandwagon, delivers Crimson RAT | Malwarebytes Labs`

All three occurrences in that **title/header occurrence** are `ABSENT`.

Later body sentence:

`APT36 used Crimson RAT in this campaign.`

`APT36` and `Crimson RAT` are `PRESENT`.

### Figures and captions

`Figure 3: embedded payloads in ZIP format`

- `Figure 3` â†’ `ABSENT`;
- a named malware string appearing only as caption scaffolding â†’ `ABSENT`.

Do not extract knowledge only because it is visually present in a caption.

---

## 6. Generic technical concepts â€” strict rule

Do not annotate a phrase merely because it is relevant to cybersecurity.

`PRESENT` requires a **specific referent**, not merely a useful concept.

### ABSENT

- `spear phishing`
- `watering hole attacks`
- `payload`
- `credentials`
- `TCP communications`
- `malicious document`
- `processes`
- `username`
- `vulnerabilities`
- `command and control`

### PRESENT

- `CVE-2017-0199`
- `Crimson RAT`
- `RoyalDNS`
- `107.175.64[.]209`
- a complete SHA-256
- `UserForm1`
- `UnAldizip`

---

## 7. Nested and competing spans

Only the **minimal complete identifying span** is `PRESENT`.

Do not accept both a complete technical identifier and fragments of it at the same occurrence.

Examples:

### URL

`email.gov.in.maildrive[.]email/?att=1579160420`

- full URL â†’ `PRESENT`;
- `email` â†’ `ABSENT`;
- `maildrive` â†’ `ABSENT`;
- `att` â†’ `ABSENT`;
- `1579160420` â†’ `ABSENT`.

### IP

`107.175.64[.]209`

- full defanged IP â†’ `PRESENT`;
- `107.175.64` â†’ `ABSENT`.

### Proper name plus generic suffix

`Hades group`

If `Hades` is the identifying actor name:

- `Hades` â†’ `PRESENT`;
- `Hades group` â†’ `ABSENT`.

### Government phrase

`government of India`

When the government is the actual target:

- `government of India` â†’ `PRESENT`;
- nested `India` at the same occurrence â†’ `ABSENT`.

A separate occurrence of `India` as an independent geographic argument can still be `PRESENT`.

---

## 8. Reporting source / reference material

A named organization is **not automatically** a gold entity.

Ask:

> Is this occurrence part of the threat fact, or only part of how the report learned/reported it?

### Normally ABSENT

- `According to NCC Group ...`
- `Recorded Future research identified ...`
- `Red Drip team reported that ...`
- `MITRE ATT&CK` in a references/IOC section;
- `https://github.com/...` when it is only the analyst's code/reference page;
- job-board domain used only as a research source.

### PRESENT

A named organization can be `PRESENT` when it is itself a victim, target, operator, infrastructure owner, or otherwise a direct argument of the CTI claim.

Example:

`APT3 compromised Example Energy Corp.`

`Example Energy Corp.` â†’ `PRESENT`.

The fact that an organization is also a security vendor does not force ABSENT; the **occurrence role** decides.

---

## 9. Named products and services

A named product/service is `PRESENT` when the text refers to that concrete product/service as part of the incident or threat behavior.

Examples:

- `Microsoft SharePoint` in a sentence describing enumeration/dumping of SharePoint â†’ `PRESENT`;
- `WinRAR` when explicitly used by the actor â†’ `PRESENT`;
- `.NET` when it is merely a generic implementation platform reference â†’ normally `ABSENT` unless the experiment explicitly needs that named platform as a concrete dependency.

The test is still specific referent vs generic concept.

---

## 10. Target-category exception

The v1.1 pilot also showed the opposite problem: an annotator can become too restrictive and remove useful target categories.

A common noun may be `PRESENT` when it is a **bounded, explicit target/victim category**.

### PRESENT

`APT36 ... mainly targeting the defense, embassies, and the government of India.`

- `defense` â†’ `PRESENT`;
- `embassies` â†’ `PRESENT`;
- `government of India` â†’ `PRESENT`.

`APT15 was targeting information related to UK government departments and military technology.`

- `UK government departments` â†’ `PRESENT`;
- `military technology` â†’ `PRESENT`.

### ABSENT

`the victim`

`users`

`organizations`

`credentials`

These do not identify a bounded target category in that occurrence.

---

## 11. Dates and isolated numbers

Remain `ABSENT`.

Exceptions are formal identifiers whose identity includes numbers:

- CVEs;
- IPs;
- ASNs;
- hashes;
- version identifiers when inseparable from the named artifact.

Query-parameter numbers inside a complete URL are not separate entities.

---

## 12. Human-added mentions

The v1.2 workflow remains:

### E1

Annotators review the same GLiNER base candidates and may add missed spans.

### E2

After both E1 submissions are frozen:

- additions are concatenated;
- proposer identity is removed;
- exact `(start, end, surface)` duplicates are merged;
- both annotators independently review the same supplement.

No fuzzy merging is used for Îº.

---

## 13. GLiNER

GLiNER is proposal-only.

Annotators never see:

- semantic GLiNER labels;
- model confidence scores.

A candidate being present in the JSON means only:

> `GLiNER proposed this span.`

It does **not** mean the span is correct.

---

# PART B â€” RELATIONS

## 14. Relation stage starts only after Entity Gate PASS

Do not construct `U_R` and do not annotate relations until:

`kappa_entity >= 0.70`

on a valid v1.2 pilot.

The relation policy from v1.1 is retained:

- one frozen evidence unit;
- same frozen mention inventory;
- all unordered non-overlapping accepted mention pairs within the evidence unit form the candidate universe;
- binary relation presence is `PRESENT` / `ABSENT`;
- semantic direction, predicate and assertion status are recorded separately.

---

## 15. Gate 3

For the controlled three-report pilot:

- pooled `kappa_entity >= 0.70`;
- pooled `kappa_relation >= 0.70`;
- candidate-universe hashes must match;
- schema validation must pass.

Report alongside Îº:

- n11/n10/n01/n00;
- observed/expected agreement;
- positive Dice;
- Jaccard;
- PRESENT prevalence by annotator.

Do not arbitrate disagreements before calculating IAA.

---

## 16. What annotators must remember

The shortest v1.2 rule is:

> **Annotate concrete referents, not generic concepts; annotate the occurrence, not merely the surface string.**

And in this order:

1. scaffolding? â†’ ABSENT;
2. fragment of a fuller referent? â†’ ABSENT;
3. concrete named/formal identifier? â†’ PRESENT;
4. generic concept/class? â†’ ABSENT;
5. explicit bounded target/policy exception? â†’ PRESENT.

When uncertain, write a short note but still choose one binary decision.
