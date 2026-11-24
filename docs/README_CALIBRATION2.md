# Deterministic V2.1 — Calibration Round 2 preparation

This patch deliberately separates **sampling** from **freezing the expected key**.

## Why

CAL2 must be:
- fresh;
- disjoint from run1, CAL1 and the already frozen final 200;
- annotated with explicit subject/object endpoints;
- given an expected key frozen **before** either annotator sees the package.

## Step 1 — prepare CAL2 candidate set

Neo4j must be running.

```powershell
python src/week4b_v2_prepare_calibration2_v2_1.py
```

Expected:

```text
PASS CAL2 PREP
pairs=24
overlap=0
STATUS: NOT SENDABLE YET
```

The important file is:

```text
outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration2-prep/
CAL2_expected_key_TO_FREEZE.csv
```

Do **not** send it to A or B.

Fill only:
- `expected_label`
- `expected_rationale`

Then freeze.

## Step 2 — freeze + build annotator packages

```powershell
python src/week4b_v2_freeze_calibration2_v2_1.py `
  --expected-key outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration2-prep/CAL2_expected_key_TO_FREEZE.csv
```

Only after this command are the A/B packages sendable.

## Important

The final 200 evaluation pairs remain unchanged and unseen.
They will be enriched with subject/object only after CAL2 passes.
