# V5.2 SAFE runner patch

This patch edits the existing `src/week2_schemafree_extraction_v5_2.py` in place and first creates:

`src/week2_schemafree_extraction_v5_2.py.pre_safe_checkpoint.bak`

It makes zero Azure calls.

It fixes the heterogeneous sort key and adds:
- durable per-chunk `checkpoint_results.jsonl`;
- `fsync` after every completed chunk;
- automatic resume that skips already checkpointed chunk IDs;
- repair of malformed/truncated checkpoint lines;
- `checkpoint_state.json` with per-process API-call count;
- output-directory creation before any Azure call.

## Step 1 â€” patch only

```powershell
python src\patch_week2_v5_2_safe_checkpoint.py
```

Expected marker:

`WEEK2_V5_2_SAFE_RUNNER_PATCH_OK`

Stop there.

## Step 2 â€” only after Step 1 is checked

A 3-chunk smoke config is included and writes to a separate directory:

`configs/week2_v5_2_safe_runner_smoke3.yaml`

First run:

```powershell
python src\week2_schemafree_extraction_v5_2.py `
  --config configs\week2_v5_2_safe_runner_smoke3.yaml `
  --max-chunks 3
```

Second identical run should show:

`SAFE_RESUME_STATE: checkpoint_loaded=3; pending=0; total=3`

and `checkpoint_state.json` should report `api_calls_this_process = 0`.
