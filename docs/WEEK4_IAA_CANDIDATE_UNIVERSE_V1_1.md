# Week 4 â€” IAA Candidate Universe Specification v1.1

**Universe version:** `week4-iaa-candidate-universe-v1.1`

This document makes the candidate spaces used for Cohen's Îº explicit and reproducible.

---

## 1. Why this specification exists

The v1 pilot defined relation candidates from the union of relations produced by A and B.

That construction has a structural problem: by definition it contains no candidate for which both annotators say "relation absent". Therefore `n00 = 0`, and Cohen's Îº is not a defensible Gate metric for relation presence.

v1.1 fixes this by freezing candidate universes **before the binary decisions used by Îº**.

---

## 2. Entity universe

### 2.1 Base universe `U_E0`

Input:

- authoritative report text;
- public GLiNER untyped proposal file.

Remove from the public file before annotation:

- GLiNER semantic label;
- GLiNER confidence/model score;
- internal audit fields.

Exact-deduplicate proposals by the tuple:

`(start_char, end_char_exclusive, surface)`

No fuzzy, semantic or boundary merging is allowed.

Sort by:

1. `start_char`
2. `end_char_exclusive`
3. `surface`

Assign stable IDs:

`<gold_id>-MC0001`, `<gold_id>-MC0002`, ...

This produces `U_E0`.

### 2.2 Human supplement

During E1, A and B may independently submit missing spans.

After both E1 files are frozen:

- concatenate A and B new proposals;
- verify exact slicing against authoritative text;
- remove proposer identity;
- exact-deduplicate against `U_E0` and against one another using the same tuple;
- append only genuinely new exact spans;
- assign the next stable candidate IDs.

No automatic boundary correction is performed.

If A proposed `the group` and B proposed `group`, they remain two distinct candidates unless their exact offsets/surface are identical. The v1.1 boundary rule determines which one each annotator should mark PRESENT during E2.

The final entity universe is:

`U_E = U_E0 âˆª supplement`

### 2.3 Final entity decisions

Every `candidate_id` in `U_E` must have exactly one A decision and one B decision.

Allowed values:

- `PRESENT`
- `ABSENT`

No post-hoc fuzzy alignment is used for Îº.

---

## 3. Entity universe hash

Create the public universe object with:

- `universe_version`
- `gold_id`
- `report_id`
- `document_sha256`
- ordered `candidates`

Serialize as canonical UTF-8 JSON:

- keys sorted;
- separators `(',', ':')`;
- `ensure_ascii=False`;
- no indentation.

`SHA256(canonical_json_bytes)` is `entity_candidate_universe_sha256`.

A and B must carry the same hash.

---

## 4. Evidence units for relation candidates

The authoritative implementation is:

`src/week4_build_iaa_candidate_universe_v1_1.py`

algorithm:

`sentence_units_v1_1`

The implementation:

- preserves absolute character offsets;
- never normalizes the report text;
- treats blank-line paragraph boundaries as hard boundaries;
- uses `.`, `?`, `!` as sentence terminators when followed by whitespace/end;
- preserves closing quotes/brackets after terminal punctuation;
- avoids splitting on a frozen abbreviation set and technical strings;
- treats a non-empty paragraph with no sentence terminator as one evidence unit.

The script and its SHA256 are recorded in each universe receipt.

Do not substitute another sentence splitter mid-pilot.

---

## 5. Relation universe `U_R`

Relation-universe creation starts only from the **arbiter-frozen accepted mention inventory**.

For each report:

1. generate frozen evidence units;
2. map every accepted mention to exactly one containing evidence unit;
3. fail if a mention is not fully contained in exactly one evidence unit;
4. within each evidence unit, enumerate every unordered pair of distinct accepted mentions;
5. exclude pairs whose mention spans overlap;
6. canonicalize endpoint order by candidate ID;
7. sort candidates by:
   - evidence unit start;
   - endpoint 1 start;
   - endpoint 2 start;
   - endpoint candidate IDs;
8. assign:
   - `<gold_id>-RC0001`
   - `<gold_id>-RC0002`
   - ...

A relation candidate is therefore:

`(report_id, evidence_unit_id, endpoint_1_candidate_id, endpoint_2_candidate_id)`

No predicate is used to define candidate identity.

No observed human relation decision is used to decide whether the pair enters `U_R`.

---

## 6. Relation universe hash

Hash the canonical public relation-universe JSON exactly as for the entity universe.

The resulting value is:

`relation_candidate_universe_sha256`

A and B must carry the same non-null hash before relation IAA is valid.

---

## 7. Binary relation decision

For each `relation_candidate_id`:

### PRESENT

At least one explicit relation between the two endpoints is stated inside that evidence unit.

The relation may be:

- ASSERTED
- HEDGED
- NEGATED

### ABSENT

The endpoints only co-occur, are independently mentioned, or a relation would require inference/coreference/external knowledge.

A PRESENT candidate contains one or more assertion records.

An ABSENT candidate contains zero assertion records.

---

## 8. Cohen's Îº

For entity and relation presence:

|            | B PRESENT | B ABSENT |
|------------|-----------|----------|
| A PRESENT  | n11       | n10      |
| A ABSENT   | n01       | n00      |

`N = n11+n10+n01+n00`

`Po = (n11+n00)/N`

`pA = (n11+n10)/N`

`pB = (n11+n01)/N`

`Pe = pA*pB + (1-pA)*(1-pB)`

`Îº = (Po-Pe)/(1-Pe)`

If `Pe == 1`, Îº is undefined and the pilot must be flagged rather than silently assigning a value.

Gate values are pooled across G09, G11 and G24 at candidate level.

Per-report Îº is diagnostic.

---

## 9. Metrics that must accompany Îº

Entity:

- candidate counts;
- n11/n10/n01/n00;
- Îº;
- PRESENT/PRESENT Dice;
- Jaccard;
- GLiNER-base candidate count;
- human-supplement candidate count.

Relation:

- candidate counts;
- n11/n10/n01/n00;
- Îº;
- prevalence;
- PRESENT/PRESENT Dice;
- Jaccard;
- direction agreement on n11;
- assertion-status agreement;
- normalized predicate surface exact agreement;
- arbiter semantic predicate agreement.

This prevents a single scalar from hiding prevalence or positive-disagreement problems.

---

## 10. Prohibited shortcuts

Do not:

- build `U_E` only from final accepted mentions;
- build `U_R` from the union of relations A/B happened to annotate;
- use fuzzy matching to manufacture agreement after annotation;
- add candidates after seeing relation decisions;
- change the sentence splitter after one annotator starts;
- use GLiNER labels or scores as gold;
- use MITRE/Malpedia to decide annotation presence.
