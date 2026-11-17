# Week4b v2 — Step 6: blind 300-pair evaluation sample

## Goal

Build the frozen evaluation sample required by the v2 plan:

- **200 fused pairs**;
- **100 nearby non-fused pairs**;
- raw predicates from the **400-key head**;
- one source sentence for each raw predicate;
- final pair order shuffled;
- annotator package fully blind to the system decision.

No new LLM or Azure calls are made.

## Important operationalization

For the 200 fused pairs, the script samples **distinct normalized keys assigned
to the same validated canonical ID**, then shows a representative raw predicate
for each key.

This is stricter than sampling arbitrary raw strings from the same canonical:
it evaluates actual Step 4 semantic canonicalization instead of allowing the
sample to be dominated by raw strings that had already collapsed during
deterministic Step 1 normalization.

The 200 fused normalized-key pairs are sampled uniformly at random with seed 42.

For the 100 nearby non-fused pairs, the script reuses the frozen Step 4
definition embeddings and takes the highest-cosine pairs whose validated
canonical IDs differ.

The displayed raw predicate for each selected normalized key is the
highest-frequency raw predicate with a source example available in
`predicate_counts.csv`.

## Inputs

```text
outputs/week4/week4b/week4b-v2-step3-qa/definitions_validated.csv
outputs/week4/week4b/week4b-v2-step4-qa/raw_to_canonical_v2_validated.csv
outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv
outputs/week4/week4b/week4b-v2-step4/_checkpoints/definition_embeddings.npz
outputs/week4/week4b/week4b-v2-step4/_checkpoints/embedding_manifest.json
```

## Commands

```powershell
python src/test_week4b_v2_step6.py
python src/week4b_v2_step6.py --check-only
python src/week4b_v2_step6.py
```

## Outputs

```text
outputs/week4/week4b/week4b-v2-step6/
├── blind/
│   ├── step6_blind_300.csv
│   ├── annotator_A.csv
│   ├── annotator_B.csv
│   └── ANNOTATION_INSTRUCTIONS.txt
├── private/
│   └── step6_system_key_PRIVATE.csv
├── annotator_A_package.zip
├── annotator_B_package.zip
├── metrics_step6.json
└── run_config.json
```

### Send to annotators

Send **only**:

```text
annotator_A_package.zip
annotator_B_package.zip
```

Do **not** send:

```text
private/step6_system_key_PRIVATE.csv
metrics_step6.json
run_config.json
```

The private key contains whether the system fused the pair, normalized keys,
canonical IDs and definition similarity.

## Annotation question

> Do the two predicates express the same relation, with the same subject/object
> roles and the same direction, regardless of tense, modality, and uncertainty?

Allowed labels:

```text
SAME
DIFFERENT
```

## Freeze Git

After checking the generated sample:

```powershell
git add src/week4b_v2_step6.py
git add src/test_week4b_v2_step6.py
git add configs/week4b_v2_step6.json
git add docs/README_WEEK4B_V2_STEP6.md
git add outputs/week4/week4b/week4b-v2-step6/

git commit -m "week4b-v2: build blind predicate canonicalization evaluation sample"
```

After this, do not regenerate the 300-pair sample unless there is a reproducible
technical error. Step 7 will annotate this exact frozen sample.
