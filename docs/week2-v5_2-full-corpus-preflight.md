# Week2 V5.2 â€” full-corpus zero-Azure preflight

This step does **not** call Azure and does **not** start the 24,570-chunk run.

It verifies:
- the 988-report / 24,570-chunk corpus;
- exact SHA-256 of `chunks.jsonl`;
- zero chunking validation failures;
- frozen V5.2 extraction parameters;
- frozen Grounding R1 parameters;
- R2/R3 automatic recovery remains disabled;
- Azure environment variables are present without printing their values;
- configured Azure deployment is still `cti-gpt41mini-standard`;
- destination output directories are absent or empty;
- the two already-frozen YAML files are copied byte-identically into `configs/`;
- likely extraction and Grounding R1 runner scripts are discovered from `src/`.

Run:

```powershell
python src\week2_preflight_v5_2_full_corpus.py `
  --config configs\week2_v5_2_full_corpus_preflight.yaml
```

Expected marker:

`WEEK2_V5_2_FULL_CORPUS_PREFLIGHT_OK`

Expected status:

`FULL_CORPUS_V5_2_PREFLIGHT_PASS_READY_FOR_EXPLICIT_SCALE_START`

Stop after the JSON. Do not start Azure extraction until `runner_discovery` has been reviewed.
