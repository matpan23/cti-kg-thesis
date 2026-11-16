# Week 4 â€” Schema-free Annotation Guidelines v1.1

**Protocol ID:** `week4-schemafree-annotation-v1.1`
**Gold set:** `week4-gold25-v1`
**Guideline version:** `week4-schemafree-annotation-v1.1`
**Scope:** extraction gold set for the 25 frozen CTI reports
**Human target:** entity mentions + explicit relations
**Semantic entity types:** **not annotated**
**Entity resolution:** **not performed at this stage**
**Reason for v1.1:** the v1 pilot exposed systematic disagreement on span boundaries, document scaffolding, generic referring expressions, human-added mentions, and relation candidate construction.

---

## 1. Purpose

The human gold set evaluates schema-free extraction from CTI reports.

The annotation task answers two questions:

1. **Which exact textual spans are CTI-relevant entity mentions?**
2. **Which explicit relations are asserted between accepted mentions inside one evidence unit?**

Annotators do **not** assign:

- entity types;
- STIX classes;
- ATT&CK labels;
- canonical entity identities;
- fixed relation classes;
- cross-document aliases not explicitly stated in the report.

The predicate remains free text.

The annotation procedure is intentionally split into two stages:

1. **Entity stage** â€” independent mention decisions.
2. **Relation stage** â€” independent relation decisions over a common, frozen mention inventory.

This separation was introduced because the v1 pilot showed that many apparent relation disagreements were caused by different endpoint-mention choices rather than by disagreement about the relation itself.

---

## 2. Annotation authority

The only annotation authority is the **frozen authoritative report text** identified by:

- `report_id`;
- `document_sha256`.

Do not annotate from:

- PDF layout;
- screenshots;
- external websites;
- ATT&CK;
- STIX;
- Malpedia;
- personal cybersecurity knowledge;
- the other annotator's file.

All offsets are absolute half-open character offsets:

`[start_char, end_char_exclusive)`

For every mention:

`report_text[start_char:end_char_exclusive] == surface`

For every relation assertion:

`report_text[evidence_start_char:evidence_end_char_exclusive] == evidence_text`

must hold exactly.

---

## 3. Two-stage workflow

### Stage E1 â€” Base mention review

Both annotators receive the same frozen **base mention candidate universe**.

The base universe is generated from the public, untyped GLiNER proposals after exact deduplication.

Annotators must mark **every candidate** as:

- `PRESENT`
- `ABSENT`

They may also propose missing mentions in `new_mention_proposals`.

The annotator must still read the complete report. GLiNER is only a workload-reduction tool.

### Stage E2 â€” Supplemental mention review

After A and B finish E1:

1. the coordinator collects `new_mention_proposals` from both;
2. proposer identity is removed;
3. proposals are deduplicated by **exact span and exact surface only**;
4. the supplemental candidates are assigned stable shared candidate IDs;
5. both annotators independently review the same supplemental candidates.

No fuzzy matching or semantic merging is allowed when building the candidate universe.

The final entity candidate universe is:

`U_E = GLiNER_BASE âˆª HUMAN_SUPPLEMENT`

Every candidate in `U_E` therefore has one binary decision from A and one from B.

### Stage R1 â€” Relation review

Relation annotation begins only after:

1. entity review is complete;
2. entity IAA is calculated;
3. the entity pilot passes the threshold;
4. mention disagreements are arbitrated;
5. one common mention inventory is frozen.

Both annotators then receive the **same relation candidate universe** and independently label each candidate pair as:

- `PRESENT`
- `ABSENT`

If `PRESENT`, they provide one or more explicit relation assertions.

---

## 4. Entity mention â€” positive rule

Annotate a span only when it is a **lexically specific, textually explicit referent** that can participate in a CTI-relevant factual claim.

Typical valid examples include, without turning these examples into ontology labels:

- named threat actors or groups;
- named malware, tools, campaigns, products or services;
- named organizations and specific victims;
- specific countries, locations or sectors when they are arguments of a CTI claim;
- file names, process names, registry paths, commands and named technical artifacts;
- domains, IP addresses, full URLs, email addresses and hashes;
- CVE identifiers and other explicit technical identifiers;
- explicit aliases or abbreviations written in the report.

Examples:

`APT36`

`Crimson RAT`

`RoyalCli`

`Guangdong ITSEC`

`107.175.64[.]209`

`email.gov.in.maildrive[.]email/?att=1579160420`

`CVE-2023-38831`

`Chinese Ministry of State Security`

`MSS`

---

## 5. Generic expressions â€” v1.1 strict rule

The v1 pilot showed major disagreement on generic phrases such as:

- `the group`;
- `the malware`;
- `the victim`;
- `victims`;
- `the attacker`;
- `the backdoor`;
- `the domain`;
- `the payload`;
- `the tool`;
- `the process`;
- `client`;
- generic `organizations`.

In v1.1 these are **not entity mentions** by themselves.

Do not annotate a bare generic referring expression even when a human reader can infer its antecedent from previous sentences.

Examples to exclude:

`the group`

`the malware`

`the victim`

`the attackers`

`our client`

`organizations`

This deliberately removes document-level coreference from the human extraction gold.

A phrase is still valid when the identifying lexical material is present:

- `Crimson RAT`
- `APT36 group` â†’ annotate the minimal identifying name `APT36`
- `RoyalDNS backdoor` â†’ annotate `RoyalDNS`
- `Indian military`
- `UK Government`

The rule is conservative by design: entity resolution and coreference are later stages of the thesis.

---

## 6. Generic CTI concepts and techniques

Do not annotate a phrase merely because it sounds cybersecurity-related.

Normally exclude generic concepts such as:

- `social engineering attacks`;
- `TCP communications`;
- `commands`;
- `passport scans`;
- `coronavirus lures`;
- `command line style interface`;
- `backdoor` when no particular named backdoor is identified;
- `RAT` when used only as a generic class term.

Exception: a generic phrase may be annotated if the text treats it as the **specific named or uniquely identified object of the claim**, rather than as a class/background concept.

When uncertain, prefer exclusion and use `notes`.

---

## 7. Dates, numbers and versions

To remove a major source of inconsistency, v1.1 does **not** annotate standalone dates, times, counts or generic numeric values as entity mentions.

Normally exclude:

- `May 2017`;
- `March 16, 2020`;
- page numbers;
- counts;
- isolated query-parameter values such as `1581914657`.

Keep formal identifiers and technical strings whose identity depends on the number:

- `CVE-2023-38831`;
- `AS63949`;
- `107.175.64[.]209`;
- hashes;
- version strings only when inseparable from the named product/artifact being referred to.

For a URL, annotate the **full URL** as one mention. Do not separately annotate query-parameter names or values that occur only inside that URL.

---

## 8. Document scaffolding â€” always exclude

The v1 pilot showed disagreement caused by titles, headers, captions and reference links.

In v1.1, do not annotate mentions or relations whose only occurrence is in document scaffolding:

- report title;
- publication date;
- byline/author metadata;
- vendor/site header;
- repeated page header/footer;
- page counter;
- section heading;
- navigation text;
- `Figure N` / `Table N`;
- figure/table captions;
- source-site URL or citation URL whose role is only navigation/reference.

Example:

`APT36 jumps on the coronavirus bandwagon, delivers Crimson RAT | Malwarebytes Labs`

when it occurs as the report title/header is **not** relation evidence.

Example:

`Figure 5: TCP communications`

is not an entity/relation annotation unit.

### Reference URL vs malicious URL

Exclude:

`https://blog.vendor.com/report/...`

when it is simply the source/reference location of the article.

Include a URL when the report explicitly treats it as:

- malicious infrastructure;
- decoy URL;
- C2;
- download URL;
- phishing URL;
- IOC or other attack artifact.

---

## 9. Source organizations and reporting attribution

Do not annotate a publisher, journalist, research site or source organization merely because the report says:

`According to ZDNet...`

or because its name appears in metadata.

Annotate it only if that organization itself participates in a CTI-relevant factual relation in the report.

This prevents source/citation structure from becoming threat-knowledge structure.

---

## 10. Specific victims, locations and sectors

Specific victims, countries, locations and sectors may be annotated when they are explicit arguments of a factual CTI claim.

Examples:

`UK Government`

`Hong Kong`

`Indian military`

`aerospace`

when `aerospace` occurs as an explicitly targeted sector in a target list.

Do not annotate generic:

`victims`

`companies`

`organizations`

unless the phrase contains the lexical information needed to identify the specific class being targeted, such as:

`aerospace companies`

`government departments in Hong Kong`

Use the smallest span that preserves the intended identity.

---

## 11. Span boundaries â€” deterministic rule

Use the **smallest lexical span that uniquely identifies the referent in that occurrence**.

### Always exclude when they are not part of the name

- leading articles: `the`, `a`, `an`;
- possessive determiners;
- generic descriptors before a proper name;
- surrounding quotation marks;
- trailing punctuation.

Examples:

`the APT36 group` â†’ `APT36`

`the Crimson RAT` â†’ `Crimson RAT`

`â€œRoyalCliâ€` â†’ `RoyalCli`

`CVE-2023-38831,` â†’ `CVE-2023-38831`

### Include when part of the lexical identifier

Preserve exactly:

- internal spaces;
- hyphens;
- periods;
- underscores;
- brackets used for defanging;
- path separators;
- file extensions;
- case as written;
- line breaks if they occur inside the actual frozen mention.

Example:

`Chinese Ministry of\nState Security`

must preserve the newline if that is how it appears in the frozen authoritative text.

### Parenthetical abbreviations

Text:

`Chinese Ministry of State Security (MSS)`

annotate two mentions:

- `Chinese Ministry of State Security`
- `MSS`

Do not include the parentheses in the `MSS` span.

### Repeated occurrences

Annotate each occurrence independently.

---

## 12. Enumerations and lists

Annotate each separately identifiable referent as its own mention.

Example:

`Ke3chang, Mirage, Vixen Panda GREF and Playful Dragon`

creates four mention candidates.

Do not create one mention spanning the full list.

### Relation inheritance from an explicit list stem

A relation may be applied to multiple list members only when the same explicit grammatical stem clearly governs every listed member inside the same evidence unit.

Example:

`APT15 is also known as Ke3chang, Mirage and Playful Dragon.`

Valid:

`<APT15, is also known as, Ke3chang>`

`<APT15, is also known as, Mirage>`

`<APT15, is also known as, Playful Dragon>`

Do **not** add:

`<Ke3chang, is also known as, Mirage>`

because that requires transitive inference rather than direct textual assertion.

---

## 13. Relation definition

A relation exists when the evidence unit explicitly asserts a semantic connection between two accepted mentions.

The predicate is free text.

A positive relation record must provide:

- subject candidate ID;
- concise predicate;
- object candidate ID;
- exact evidence span;
- assertion status.

Do not annotate a relation simply because two mentions co-occur.

---

## 14. Relation direction

Use **semantic direction**, not surface word order.

Text:

`RasTls.dll is loaded by iassvcs.exe`

Record:

`<iassvcs.exe, loads, RasTls.dll>`

not:

`<RasTls.dll, loaded by, iassvcs.exe>`

For alias/abbreviation statements use the direction expressed by the sentence.

---

## 15. Predicate wording

Use the shortest natural verb phrase that preserves the asserted meaning.

Good:

- `uses`
- `targets`
- `contacts`
- `resolves to`
- `drops`
- `downloads`
- `executes`
- `is attributed to`
- `is located in`
- `is also known as`

Do not force predicates into STIX or any predefined taxonomy.

Do not replace a precise predicate with a vague one such as `related to`.

Predicate wording is **not** part of Cohen's Îº. It is evaluated separately.

---

## 16. Relation evidence â€” one frozen evidence unit only

v1.1 removes the ambiguity of cross-sentence relation construction.

A relation is valid only if the relation can be justified inside **one frozen evidence unit** from the v1.1 candidate-universe builder.

Normally an evidence unit corresponds to one sentence.

Do not create a relation that requires:

- resolving an antecedent from another evidence unit;
- combining two distant sentences;
- analyst inference;
- external knowledge.

The `evidence_text` may be a minimal subspan of the evidence unit, but subject, relation meaning and object must all be recoverable from that unit.

---

## 17. Assertion status

Allowed values:

- `ASSERTED`
- `HEDGED`
- `NEGATED`

### ASSERTED

Use when the report states the claim without epistemic qualification.

### HEDGED

Use whenever the report marks uncertainty or attribution confidence, including:

- `believed to`;
- `likely`;
- `possibly`;
- `appears to`;
- `we assess`;
- `we suspect`;
- `with a high degree of confidence`.

Even strong confidence language remains epistemically qualified.

### NEGATED

Use when the report explicitly denies the relation.

A `NEGATED` assertion is still an explicit relation statement for **relation-presence IAA**, but it is not a positive extraction triplet for later positive extraction evaluation.

### Questions

Questions and rhetorical speculation are not relation assertions.

---

## 18. GLiNER policy v1.1

GLiNER is a **proposal generator only**.

Its semantic labels are never exposed to annotators.

New in v1.1: **model confidence scores are also hidden from annotators** to reduce anchoring.

Annotators receive only:

- stable candidate ID;
- exact span offsets;
- surface;
- proposal source = `GLINER`.

The internal audit may preserve label and score for reproducibility.

No GLiNER proposal is automatically accepted.

---

## 19. Human-added mentions

If an annotator finds a valid mention that is not in the base candidate universe:

1. do not silently insert it as a final shared candidate;
2. add it to `new_mention_proposals`;
3. give exact offsets and surface;
4. do not include semantic type;
5. complete E1 normally.

After both E1 submissions are frozen, the coordinator merges and anonymizes the new proposals and creates the supplemental candidate set.

The other annotator must then review the same candidate.

This prevents a human-added mention from becoming a one-sided candidate by construction.

---

## 20. Independence

A and B must not:

- see the other's binary decisions;
- see who proposed a supplemental candidate;
- discuss individual candidates before both passes are frozen;
- see relation decisions from the other annotator;
- see arbiter relation decisions before R1 completion.

Both receive identical:

- authoritative text;
- guideline version;
- candidate universe files.

---

## 21. Entity Cohen's Îº â€” exact v1.1 definition

Let `U_E` be the frozen final mention candidate universe after E2.

For every candidate ID `c âˆˆ U_E`:

- A assigns `PRESENT` or `ABSENT`;
- B assigns `PRESENT` or `ABSENT`.

Build:

- `n11`: A PRESENT, B PRESENT
- `n10`: A PRESENT, B ABSENT
- `n01`: A ABSENT, B PRESENT
- `n00`: A ABSENT, B ABSENT

Then:

`Po = (n11 + n00) / N`

`pA = (n11 + n10) / N`

`pB = (n11 + n01) / N`

`Pe = pA*pB + (1-pA)*(1-pB)`

`kappa_entity = (Po - Pe) / (1 - Pe)`

No fuzzy span alignment is performed at Îº time.

Candidate identity is the frozen `candidate_id`.

Gate 3 uses the **pooled candidate-level Îº across the three pilot reports**. Per-report Îº is diagnostic only.

Also report:

- PRESENT/PRESENT Dice;
- Jaccard;
- number of human supplemental candidates;
- boundary-disagreement examples.

---

## 22. Relation candidate universe â€” exact v1.1 definition

After entity arbitration, freeze one accepted mention inventory `M*`.

The v1.1 builder then:

1. deterministically segments the authoritative text into frozen evidence units;
2. assigns each accepted mention occurrence to exactly one evidence unit;
3. enumerates every **unordered pair of distinct, non-overlapping accepted mentions** that occur in the same evidence unit;
4. assigns a stable `relation_candidate_id`;
5. freezes and hashes the resulting universe `U_R`.

A candidate is therefore:

`<report_id, evidence_unit_id, endpoint_1_candidate_id, endpoint_2_candidate_id>`

The pair is unordered only for defining candidate identity.

If an annotator marks the pair `PRESENT`, semantic direction is recorded separately through:

- `subject_candidate_id`;
- `object_candidate_id`;
- free predicate.

This prevents reverse-direction duplicates from artificially inflating the negative universe.

---

## 23. Relation Cohen's Îº â€” exact v1.1 definition

For every relation candidate `r âˆˆ U_R`:

- `PRESENT` = at least one explicit relation assertion exists between the two endpoints in that evidence unit;
- `ABSENT` = the endpoints merely co-occur or no explicit relation is asserted.

`NEGATED` assertions count as `PRESENT` for relation-presence IAA because the report explicitly states a relation with negative polarity.

Build the same binary contingency table:

- `n11`
- `n10`
- `n01`
- `n00`

and calculate Cohen's Îº with the same formula.

Gate 3 uses the **pooled candidate-level Îº across the three pilot reports**.

Always report alongside Îº:

- relation PRESENT/PRESENT Dice;
- Jaccard;
- prevalence (`PRESENT` rate);
- direction agreement when both mark PRESENT;
- assertion-status agreement;
- normalized predicate surface exact agreement;
- arbiter-confirmed semantic predicate agreement.

The relation candidate universe must be frozen **before either annotator performs R1**.

The old v1 rule "union of relations identified by A and B" is retired and must not be used.

---

## 24. Multiple relations between the same pair

A relation candidate is binary for IAA, but the same endpoint pair may support more than one explicit assertion in one evidence unit.

If so:

- candidate decision = `PRESENT`;
- add each assertion separately inside the candidate's `assertions` array.

Example:

`APT15 developed and deployed ToolX.`

One relation candidate pair may contain:

- `developed`
- `deployed`

Cohen's Îº still operates only on `PRESENT` / `ABSENT`.

Predicate-level comparison is separate.

---

## 25. Gate 3 v1.1

The pilot passes only if all of the following are true:

1. both annotation files validate structurally;
2. A and B used identical frozen candidate-universe hashes;
3. `kappa_entity >= 0.70`;
4. `kappa_relation >= 0.70`;
5. no unresolved protocol/schema integrity error remains.

The Gate is not rescued by a high Dice score if Îº is below threshold.

Likewise, Îº is always accompanied by prevalence and positive-agreement metrics to expose prevalence effects.

If either Îº fails:

- freeze the run as diagnostic;
- document disagreement classes;
- revise the guideline version;
- rerun the controlled three-report pilot;
- do not continue to the 25-report campaign.

---

## 26. Arbitration

### Entity arbitration

Occurs only after independent entity decisions are frozen and entity IAA is calculated.

The arbiter chooses the final `PRESENT` mention inventory using only:

- report text;
- v1.1 rules;
- A decision;
- B decision.

### Relation arbitration

Occurs only after independent R1 relation decisions are frozen and relation IAA is calculated.

For every disagreement record:

- report ID;
- candidate ID;
- A decision;
- B decision;
- final decision;
- short rationale;
- guideline section;
- whether a future guideline change is suggested.

The arbiter must not import external ontology knowledge.

---

## 27. Annotation record policy

The top-level field `annotator_id` identifies the annotator.

There is **no per-item `annotator` field** in v1.1.

Mention `proposal_source` is restricted to:

- `GLINER`
- `HUMAN_ADDED`

Do not write:

- `Annotator_A`
- `Annotator_B`

inside `proposal_source`.

The identity of who proposed a supplemental candidate is coordinator-internal metadata and is hidden from the other annotator.

---

## 28. Final checklist for annotators

Before marking an entity pass complete:

- every frozen mention candidate has PRESENT/ABSENT;
- the entire report was read;
- missing mentions were submitted in `new_mention_proposals`;
- no titles/headers/captions/reference URLs were used as threat evidence;
- no generic anaphoric noun phrase was accepted;
- offsets exactly slice the authoritative text.

Before marking relation review complete:

- every frozen relation candidate has PRESENT/ABSENT;
- PRESENT candidates contain at least one assertion;
- ABSENT candidates contain zero assertions;
- all evidence comes from the candidate's evidence unit;
- no external inference was added;
- semantic direction is correct;
- uncertainty/negation is recorded correctly.

---

## 29. What changed from v1

The complete rationale is recorded in:

`docs/WEEK4_ANNOTATION_V1_1_CHANGELOG.md`

The v1 pilot remains frozen as a diagnostic artifact and must not be overwritten.
