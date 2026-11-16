# Week 4 v1.2 â€” Calibration Guide

**Calibration ID:** `week4-calibration-v1.2`

This exercise must be completed independently before the v1.2 pilot.

It is **not** part of Gate 3 and it does not modify the old v1.1 pilot.

## What to do

For each of the 24 items in `CALIBRATION_RESPONSE.json`:

1. read the short context;
2. consider only the candidate string shown;
3. change `UNREVIEWED` to:
   - `PRESENT`, or
   - `ABSENT`;
4. optionally add a short note.

Do not use external knowledge and do not discuss answers with the other annotator.

## Pass rule

To qualify for the pilot:

- at least **22/24** answers correct overall;
- at least **3/4** correct in each of the six rule families.

The answer key is not included in your package.

## Why this exists

The v1.1 pilot did not fail because of offsets or file corruption. It failed mainly because
the two annotators applied different inclusion policies to:

- scaffolding;
- generic technical concepts;
- nested fragments;
- reporting/reference material.

v1.2 therefore checks interpretation **before** another full pilot run.
