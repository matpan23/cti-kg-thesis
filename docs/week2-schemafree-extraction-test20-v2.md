# Week 2 â€” Schema-free extraction Test20 V2

V1 demonstrated that asking the LLM to count exact character offsets is unreliable. V2 keeps the extraction schema-free but moves span localization to deterministic Python code.

The LLM outputs exact copied `surface_form`, `trigger_surface`, and `evidence_text`; Python then locates those exact strings in the immutable chunk and derives chunk-relative and absolute document offsets. No fuzzy repair is performed. Ambiguous or non-exact evidence is rejected.

## Prepare

```powershell
pip install -r requirements-week2-extraction-test20-v2.txt
pip freeze > requirements-lock.txt
python src/week2_schemafree_extraction_test20_v2.py --config configs/week2_extraction_test20_v2.yaml --prepare-only
```

Expected: `20 reports`, `310 chunks`.

## Mandatory smoke

```powershell
python src/week2_schemafree_extraction_test20_v2.py --config configs/week2_extraction_test20_v2.yaml --run --max-chunks 1
```

Do not start the full run unless the smoke reports `valid_chunks = 1` and `invalid_or_failed_chunks = 0`.

## Full run

```powershell
python src/week2_schemafree_extraction_test20_v2.py --config configs/week2_extraction_test20_v2.yaml --run
```

The full run uses four workers to reduce wall-clock time.
