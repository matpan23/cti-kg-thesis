# Week 4 â€” Schema-free Annotation Guidelines v1

**Protocol ID:** `week4-schemafree-annotation-v1`
**Gold set:** `week4-gold25-v1`
**Scope:** extraction gold set for 25 frozen CTI reports
**Annotation target:** entity mentions + explicit relation triplets
**Semantic types:** **not annotated**
**Entity resolution:** **not performed at this stage**

---

## 1. Purpose

The goal is to build a human gold set for evaluating schema-free extraction from CTI reports.

The annotator answers only two semantic questions:

1. **What textual spans are entity mentions relevant to the CTI content?**
2. **What relations between those mentions are explicitly asserted by the report?**

The annotator must **not** assign entity types, relation classes from a fixed ontology, STIX classes, ATT&CK labels, or canonical entity identities.

This separation is intentional. The thesis first extracts open-schema knowledge and only later induces/canonicalizes the schema and resolves entities across documents.

The internal implementation may contain objects such as `EntityMention`, `EventMention` and `RelationAssertion`. Those implementation structures do **not** change the human annotation protocol: the human gold is expressed as **mentions and explicit triplets**.

---

## 2. Annotation authority and unit of work

Annotate the **frozen reconstructed report text** identified by `report_id` and `document_sha256`.

Do not annotate the same content independently from overlapping chunks. Chunking is an implementation detail and may contain overlap. Every human annotation is anchored once to the report text by **absolute half-open offsets**:

`[start_char, end_char_exclusive)`

The selected substring must exactly equal the annotated surface text.

Every relation must also point to an evidence sentence or minimal evidence span contained in the report text.

---

## 3. Entity mention: inclusion rule

Annotate a span when it denotes a specific or contextually identifiable referent that participates, or can reasonably participate, in a CTI-relevant factual claim.

Examples of referents that can be annotated include, without assigning these as labels:

- named threat groups, organizations, products, campaigns, malware, tools or services;
- files, processes, registry paths, commands or technical artifacts;
- domains, IP addresses, URLs, email addresses, hashes and other indicators;
- vulnerabilities and identifiers;
- specific victims, sectors, countries or locations when used as arguments of a claim;
- dates, versions or numeric values **only when they are a meaningful argument of a CTI claim**.

These examples define scope; they are **not an ontology** and no type is recorded.

### Positive examples

Text:

`Our investigation led us to link this attack to advanced persistent threat (APT) group APT34.`

Annotate:

- `this attack` only if it is a contextually identifiable attack/campaign mention used as an argument;
- `APT34`.

Text:

`the backdoor contacts hxxps://skylineqaz.crabdance.com/`

Annotate:

- `the backdoor` if the phrase refers to the specific backdoor under discussion;
- `hxxps://skylineqaz.crabdance.com/`.

Text:

`the domain resolves 154.223.167.20`

Annotate the specific domain mention in context and `154.223.167.20`.

Text:

`this RTF exploits again the CVE-2017_1882`

Annotate the specific RTF referent when identifiable and `CVE-2017_1882`.

---

## 4. Entity mention: exclusion rule

Do **not** annotate text merely because it is a noun phrase.

Normally exclude:

- generic background concepts with no specific referent;
- section headings and document scaffolding;
- author/byline metadata unless it is itself part of a CTI claim;
- generic recommendations;
- isolated verbs;
- punctuation, determiners and formatting outside the identifying span;
- page counters and extraction artifacts;
- a numeric value that has no CTI-relevant semantic role.

### Negative examples

`Users and organizations are strongly advised to reinforce their current security measures.`

Do not annotate `Users`, `organizations`, or `security measures` solely from this generic recommendation.

`Routine`

Do not annotate a section heading.

`Read time: 8 min`

Do not annotate `8 min`.

---

## 5. Generic referring expressions and pronouns

A generic noun phrase **may** be annotated when the local context clearly makes it a mention of one particular previously introduced referent.

Example:

`The malware is capable of sending the new credentials to the threat actors.`

If `The malware` clearly refers to the specific malware being analyzed, it may be annotated as a mention.

Avoid annotating bare pronouns such as `it`, `they`, `this` when an explicit referent is available in the same evidence sentence. Do not perform document-level coreference resolution here.

If a relation can only be created by resolving an ambiguous pronoun across sentences, prefer **not** to annotate the relation. Record an annotator note if useful.

---

## 6. Span boundary rules

Use the smallest span that preserves the identity intended by the text.

Prefer:

- `APT34`, not `advanced persistent threat (APT) group APT34`;
- `CVE-2017_1882`, not `the CVE-2017_1882`;
- `154.223.167.20`, not trailing punctuation.

For technical paths, URLs, hashes or commands, preserve the complete meaningful technical string as it appears in the frozen text.

Do not silently normalize:

- defanged domains;
- hashes;
- case;
- underscores;
- spelling;
- escaped characters.

The human gold stores the **surface form**. Normalization belongs to later processing.

### Enumerations

If a sentence lists several separately identifiable referents, annotate them separately.

Example:

`It drops psgfilter.dll, DevicesSrv.exe, Microsoft.Exchange.WebServices.dll and DevicesSrv.exe.config.`

Create four mention spans.

### Repeated mentions

Annotate each occurrence independently. Do not merge repeated mentions into a single canonical entity. Entity resolution belongs to later thesis stages.

---

## 7. Relation annotation

A relation annotation is an explicit triplet:

`<subject mention, free predicate, object mention>`

The predicate is **free text**. There is no predefined relation vocabulary.

A valid relation must satisfy all of the following:

1. subject and object correspond to annotated mentions;
2. the report explicitly states the relation;
3. the evidence is identifiable in the frozen report text;
4. the relation does not depend on external knowledge;
5. the predicate is concise but preserves the meaning asserted by the text.

### Positive examples

Text:

`the backdoor contacts hxxps://skylineqaz.crabdance.com/`

Triplet:

`<the backdoor, contacts, hxxps://skylineqaz.crabdance.com/>`

Text:

`the domain resolves 154.223.167.20`

Triplet:

`<skylineqaz.crabdance.com, resolves to, 154.223.167.20>`

Text:

`APT34 used this for their campaign deployment.`

When the surrounding sentence identifies what `this` denotes unambiguously and both endpoints are explicit enough in the evidence, annotate the corresponding semantic relation.

---

## 8. Predicate wording

Use a short verb or verb phrase.

Good examples:

- `uses`
- `targets`
- `contacts`
- `resolves to`
- `drops`
- `downloads`
- `executes`
- `is attributed to`
- `is located in`

Do not force predicates into a taxonomy.

Do not replace a specific relation with a vague one when the text is more precise.

Prefer:

`downloads`

over:

`related to`

when the report says that one artifact downloads another.

### Active and passive voice

Represent the **semantic direction**, not necessarily surface word order.

`RasTls.dll is loaded by iassvcs.exe`

should be represented semantically as:

`<iassvcs.exe, loads, RasTls.dll>`

This makes active and passive formulations comparable while still preserving an open predicate.

---

## 9. Explicit statements only: no inference

The annotation gold represents **observed textual knowledge**, not analyst inference added by the annotator.

Do not add a relation because:

- it is generally true in cybersecurity;
- ATT&CK, STIX, Malpedia or another source says so;
- two strings look like aliases;
- two indicators share infrastructure;
- the relation is strongly plausible but not stated.

Example:

`Another thing is the dropper what has submitted by an ID coming of the Kazakhstan. So Goblin Panda targets it ?`

The question `So Goblin Panda targets it ?` is not a factual assertion. Do not create a positive `targets` triplet solely from that question.

---

## 10. Negation, uncertainty, attribution and questions

### Negation

Do not convert a negated statement into a positive relation.

If the text says that a domain is **not** owned by Microsoft, do not annotate:

`<domain, owned by, Microsoft>`

The annotation format permits `assertion_status = NEGATED` for analysis, but a negated statement is not counted as a positive extraction triplet.

### Hedged claims

A report may explicitly assert uncertainty:

- `likely linked to`
- `possibly associated with`
- `we assess that`
- `we suspect`

Annotate the relation when the report genuinely makes the claim, and set:

`assertion_status = HEDGED`

Keep the predicate semantically meaningful without inventing certainty.

### Direct factual assertions

Use:

`assertion_status = ASSERTED`

### Questions

Questions and rhetorical speculation are not positive assertions unless the report separately answers them.

---

## 11. Evidence rule

Each relation must be supported by a **minimal textual evidence span**, normally one sentence.

Do not use a paragraph merely because it contains all relevant terms.

Evidence should be sufficient for another annotator to understand why the triplet exists without consulting external sources.

If subject and object occur only in separate sentences and the relation depends on non-trivial coreference, do not create the triplet in v1.

This conservative rule protects provenance quality and inter-annotator agreement.

---

## 12. What not to annotate

Exclude from the extraction gold:

- relations inferred from diagrams that are not represented in extracted text;
- knowledge imported from external CTI sources;
- canonical aliases not stated in the report;
- entity types;
- STIX object classes;
- ATT&CK technique IDs unless the ID itself occurs in the report as a textual referent;
- document-level entity merging;
- implicit long-distance relations;
- recommendations phrased as desired future actions rather than observed threat behavior.

---

## 13. GLiNER pre-annotation policy

GLiNER is used only to **reduce manual span-discovery effort**.

Its output is a proposal, never gold truth.

The pre-annotation pipeline may internally query broad cybersecurity-oriented labels to increase recall, but:

1. the semantic label produced by GLiNER is discarded before human annotation;
2. annotators see only proposed spans, not proposed entity types;
3. annotators must delete false positives;
4. annotators must add missed mentions;
5. relations remain human-reviewed;
6. no GLiNER proposal is accepted automatically.

This preserves the schema-free nature of the gold set while complying with the project plan to use GLiNER as a workload-reduction tool.

---

## 14. Independent annotation protocol

Annotator A and Annotator B work independently.

They must not:

- see the other annotator's file;
- discuss individual reports before submitting the first pass;
- see the arbiter's decisions before first-pass completion.

Both receive:

- the same frozen report text;
- the same unlabeled GLiNER span proposals;
- the same guideline version;
- independent annotation output files.

After both complete the assigned set, an arbiter receives the two outputs and resolves disagreements.

---

## 15. Inter-annotator agreement (IAA)

Because semantic types are intentionally absent and predicates are free text, IAA is measured without turning free predicates into a hidden ontology.

Report at least:

### 15.1 Entity-presence Cohen's kappa

Construct the union of aligned mention-span candidates from A and B.

For each candidate, each annotator contributes a binary decision:

- present;
- absent.

Compute `kappa_entity`.

### 15.2 Relation-presence Cohen's kappa

After aligning entity endpoints, construct the union of candidate relations identified by:

- report/evidence unit;
- semantic subject endpoint;
- semantic object endpoint.

For each candidate endpoint pair, each annotator contributes:

- relation present;
- relation absent.

Compute `kappa_relation`.

Predicate wording is **not** treated as a categorical label for Cohen's kappa, because arbitrary free-text predicates would create an artificial and unstable label space.

### 15.3 Predicate agreement

Report separately:

- normalized surface exact agreement;
- arbiter-confirmed semantic predicate agreement;
- examples of disagreements such as `uses` vs `leverages`.

### 15.4 Gate 3 operationalization

For this thesis run, use the conservative operational rule:

- `kappa_entity >= 0.70`
- `kappa_relation >= 0.70`

If either fails, revise the guidelines and re-annotate a controlled subset before proceeding.

This is stricter and more interpretable than hiding weak relation agreement inside one entity-dominated aggregate score.

---

## 16. Pilot before full annotation

Before annotating all 25 reports, perform an independent pilot on a small frozen subset covering:

- one multi-alias report;
- one relation-dense report;
- one sparse control.

Run IAA on the pilot.

If a repeated disagreement pattern appears, revise the guideline **version**, document the change, discard the affected pilot annotations, and restart that pilot under the new guideline version.

Do not silently change the rules midway through the 25-report annotation campaign.

---

## 17. Arbiter rules

The arbiter resolves disagreements only after independent submissions are frozen.

For every disagreement, record:

- report ID;
- annotation unit;
- annotator A decision;
- annotator B decision;
- final decision;
- short rationale;
- guideline rule used;
- whether the disagreement suggests a future guideline revision.

The arbiter must not introduce external ontology knowledge merely to "improve" the gold set.

---

## 18. Minimal annotation record

### Mention

Required fields:

- `mention_id`
- `report_id`
- `start_char`
- `end_char_exclusive`
- `surface`
- `annotator`
- `decision`
- `notes`

No semantic entity type field exists.

### Relation

Required fields:

- `relation_id`
- `report_id`
- `subject_mention_id`
- `predicate`
- `object_mention_id`
- `evidence_start_char`
- `evidence_end_char_exclusive`
- `evidence_text`
- `assertion_status`
- `annotator`
- `decision`
- `notes`

Allowed `assertion_status` values:

- `ASSERTED`
- `HEDGED`
- `NEGATED`

Only `ASSERTED` and `HEDGED` are positive relation candidates for extraction evaluation; `NEGATED` is retained for error analysis and must not be counted as a positive factual edge.

---

## 19. Final checklist for each report

Before marking a report complete, the annotator verifies:

- every accepted mention points to the exact frozen text span;
- no entity type has been assigned;
- repeated mentions were not globally merged;
- every accepted positive relation has two accepted endpoint mentions;
- every relation has evidence;
- no external knowledge was added;
- questions were not converted to facts;
- negative statements were not converted to positive facts;
- vague predicates were avoided when the report states a more precise relation;
- GLiNER suggestions were manually reviewed rather than automatically trusted.

---

## 20. Versioning rule

These guidelines are immutable once the full 25-report campaign starts.

Any methodological change creates a new version:

`week4-schemafree-annotation-v2`, `v3`, ...

The annotation file must always record the exact guideline version used.

A result that cannot be tied to a frozen gold-set ID, report hash and guideline version is not considered reproducible.
