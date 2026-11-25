"""Week 5 — full-corpus v6.1 re-extraction with the Azure OpenAI Batch API (engineer, 2026-11-25).

The frozen v6.1 runner (week5_schemafree_extraction_v6.py) is NOT modified. This script:
  prepare  build JSONL request files with exactly the runner's request (same system prompt v6.1, same
           user message, same structured-output schema as client.beta.chat.completions.parse, temperature 0,
           seed 42); custom_id = chunk_id; files split at <= 180 MB and <= 100,000 requests.
  probe    find the endpoint that serves /batches (Foundry project endpoints do not) and record it.
  submit   upload the files (purpose=batch) and create one batch per file (24h window, global batch deployment).
  status   print the state of every batch.
  watch    every 5 min: print states and submit pending files when fewer than --max-active are running.
  collect  download outputs, parse each response with the same Pydantic schema, localize with the runner's
           own localize(), and write rows to <output_dir>/checkpoint_results.jsonl in the runner's checkpoint
           format. Then run the frozen runner with the same config: it resumes from the checkpoint, calls the
           standard deployment only for chunks missing from the batch output, and writes the usual raw outputs.
State and request files: <output_dir>/../batch/. Run on Windows (.venv), needs network and .env.
Usage:
  python src/week5_extraction_v6_batch.py prepare --config configs/week5_extraction_v6_full.yaml [--limit 20]
  python src/week5_extraction_v6_batch.py probe   --config ...
  python src/week5_extraction_v6_batch.py submit  --config ...
  python src/week5_extraction_v6_batch.py status  --config ...
  python src/week5_extraction_v6_batch.py collect --config ...
  python src/week5_schemafree_extraction_v6.py --config configs/week5_extraction_v6_full.yaml
"""
from __future__ import annotations
import argparse, json, os, time
from pathlib import Path
import yaml
from dotenv import load_dotenv
from openai import OpenAI
from openai.lib._parsing._completions import type_to_response_format_param

import week5_schemafree_extraction_v6 as R
from week5_extraction_prompt_v6 import SYSTEM_PROMPT_V6
from week2_extraction_schema_v5_2 import ChunkExtractionOutput

MAX_BYTES = 180 * 1024 * 1024
MAX_REQ = 100_000
PER_FILE_DEFAULT = 4000   # ~14M prompt tokens per file (3.5k/chunk on Gold25): 2 active files stay under a 50M enqueued-token quota
ACTIVE = ("validating", "in_progress", "finalizing", "cancelling")
BATCH_DIR = None

def user_message(chunk, units):
    # identical to week5_schemafree_extraction_v6.call_one
    return (
        f"REPORT_ID: {chunk['report_id']}\n"
        f"CHUNK_ID: {chunk['chunk_id']}\n"
        f"EVIDENCE_UNIT_COUNT: {len(units)}\n\n"
        "Extract only explicit evidence-graph items. Preserve complete multi-line entity mentions and "
        "emit an entity relation for every explicitly stated entity-to-entity relation (V6 policy).\n\n"
        "----- EVIDENCE UNITS START -----\n"
        f"{R.render_units(units)}\n"
        "----- EVIDENCE UNITS END -----"
    )

def setup(config):
    cfg = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
    out = R.ROOT / cfg["paths"]["output_dir"]; bdir = out.parent / "batch"; bdir.mkdir(parents=True, exist_ok=True)
    return cfg, out, bdir

def candidate_bases():
    """The .env endpoint may be a Foundry *project* endpoint (.../api/projects/<p>), where chat completions
    and file upload work but /batches answers 404. Batch jobs live on the resource endpoint."""
    load_dotenv(R.ROOT / ".env")
    ep = os.environ.get("AZURE_OPENAI_BATCH_ENDPOINT") or os.environ["AZURE_OPENAI_ENDPOINT"]
    ep = ep.rstrip("/"); out = []
    if os.environ.get("AZURE_OPENAI_BATCH_ENDPOINT"): out.append(ep)
    root = ep.split("/api/projects/")[0]
    host = root.split("//")[1].split(".")[0]
    out += [root, f"https://{host}.openai.azure.com", f"https://{host}.cognitiveservices.azure.com", ep]
    seen = []; [seen.append(x) for x in out if x not in seen]
    return seen

def client(base=None):
    load_dotenv(R.ROOT / ".env")
    if base is None and BATCH_DIR is not None:
        base = json.loads((BATCH_DIR / "batch_state.json").read_text(encoding="utf-8")).get("base_url")
    if not base: raise SystemExit("No working batch endpoint recorded: run the 'probe' command first")
    return OpenAI(base_url=f"{base}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=5)

def probe(bdir):
    """GET /batches on each candidate base URL; record the first one that answers 200 (prints no secret)."""
    st = json.loads((bdir / "batch_state.json").read_text(encoding="utf-8"))
    for base in candidate_bases():
        try:
            c = OpenAI(base_url=f"{base}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=0, timeout=30)
            c.batches.list(limit=1)
            print("OK  ", base); st["base_url"] = base
            (bdir / "batch_state.json").write_text(json.dumps(st, indent=1), encoding="utf-8"); return
        except Exception as exc:
            print("FAIL", base, type(exc).__name__, str(exc)[:160])
    raise SystemExit("No candidate endpoint accepts /batches. Set AZURE_OPENAI_BATCH_ENDPOINT in .env to the resource endpoint.")

def prepare(cfg, bdir, limit, per_file=PER_FILE_DEFAULT):
    load_dotenv(R.ROOT / ".env")
    dep = os.environ["AZURE_OPENAI_BATCH_DEPLOYMENT"]
    chunks = R.read_jsonl(R.ROOT / cfg["paths"]["input_chunks"])
    if limit: chunks = chunks[:limit]
    rf = type_to_response_format_param(ChunkExtractionOutput)
    files, cur, size, n = [], None, 0, 0
    for ch in chunks:
        units = R.make_units(ch["text"])
        body = {"model": dep, "messages": [{"role": "system", "content": SYSTEM_PROMPT_V6}, {"role": "user", "content": user_message(ch, units)}],
                "response_format": rf, "temperature": float(cfg["generation"]["temperature"]), "seed": int(cfg["experiment"]["seed"])}
        line = json.dumps({"custom_id": ch["chunk_id"], "method": "POST", "url": "/v1/chat/completions", "body": body}, ensure_ascii=False) + "\n"
        b = len(line.encode("utf-8"))
        if cur is None or size + b > MAX_BYTES or n >= min(MAX_REQ, per_file):
            if cur: cur.close()
            p = bdir / f"requests_{len(files):02d}.jsonl"; files.append(p.name); cur = open(p, "w", encoding="utf-8", newline="\n"); size = n = 0
        cur.write(line); size += b; n += 1
    cur.close()
    for stale in bdir.glob("requests_*.jsonl"):
        if stale.name not in files: stale.unlink()
    old = bdir / "batch_state.json"
    prev = json.loads(old.read_text(encoding="utf-8")) if old.exists() else {}
    if any(f.get("batch_id") for f in prev.get("files", [])): raise SystemExit("batches already submitted for this config: refusing to re-prepare")
    state = {"base_url": prev.get("base_url"), "deployment": dep, "chunks": len(chunks), "files": [{"name": f} for f in files],
             "prompt_sha256": R.sha256_text(SYSTEM_PROMPT_V6), "limit": limit}
    (bdir / "batch_state.json").write_text(json.dumps(state, indent=1), encoding="utf-8")
    print(f"PREPARED {len(chunks)} requests in {len(files)} files:", [(f, round((bdir / f).stat().st_size / 2**20, 1)) for f in files])

def submit(bdir, max_active=2):
    """Idempotent: submits pending files while fewer than max_active batches are queued/running.
    Re-run it whenever a batch completes (the deployment has an enqueued-token quota)."""
    st = json.loads((bdir / "batch_state.json").read_text(encoding="utf-8")); c = client()
    active = 0
    for f in st["files"]:
        if f.get("batch_id") and c.batches.retrieve(f["batch_id"]).status in ACTIVE: active += 1
    for f in st["files"]:
        if f.get("batch_id"): continue
        if active >= max_active:
            print(f"WAIT: {active} batches active; re-run submit when one completes"); break
        up = c.files.create(file=open(bdir / f["name"], "rb"), purpose="batch",
                            extra_body={"expires_after": {"seconds": 1209600, "anchor": "created_at"}})
        while c.files.retrieve(up.id).status not in ("processed", "error"): time.sleep(5)
        b = c.batches.create(input_file_id=up.id, endpoint="/chat/completions", completion_window="24h")
        f.update(file_id=up.id, batch_id=b.id, submitted_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        (bdir / "batch_state.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
        print("SUBMITTED", f["name"], b.id, b.status); active += 1
    print("pending files:", sum(1 for f in st["files"] if not f.get("batch_id")), "of", len(st["files"]))

def status(bdir):
    st = json.loads((bdir / "batch_state.json").read_text(encoding="utf-8")); c = client()
    for f in st["files"]:
        if not f.get("batch_id"): print(f["name"], "NOT SUBMITTED"); continue
        b = c.batches.retrieve(f["batch_id"]); rc = b.request_counts
        print(f["name"], b.id, b.status, f"completed={rc.completed} failed={rc.failed} total={rc.total}" if rc else "", b.errors or "")

def watch(bdir, max_active, every=300):
    """Loop until every file has a completed batch: print status, submit pending files when a slot frees.
    Stops (exit 1) if a batch ends failed/expired/cancelled. Safe to interrupt and restart."""
    while True:
        st = json.loads((bdir / "batch_state.json").read_text(encoding="utf-8")); c = client()
        states = []
        for f in st["files"]:
            if not f.get("batch_id"): states.append("pending"); continue
            b = c.batches.retrieve(f["batch_id"]); states.append(b.status)
            if b.status in ("failed", "expired", "cancelled"):
                print(time.strftime("%H:%M"), f["name"], b.id, b.status, b.errors); raise SystemExit(1)
        print(time.strftime("%H:%M"), dict((k, states.count(k)) for k in sorted(set(states))), flush=True)
        if all(x == "completed" for x in states):
            print("ALL BATCHES COMPLETED: run collect"); return
        if "pending" in states: submit(bdir, max_active)
        time.sleep(every)

def collect(cfg, out, bdir):
    st = json.loads((bdir / "batch_state.json").read_text(encoding="utf-8")); c = client()
    chunks = {ch["chunk_id"]: ch for ch in R.read_jsonl(R.ROOT / cfg["paths"]["input_chunks"])}
    prompt_hash = R.sha256_text(SYSTEM_PROMPT_V6); rows, errors = [], []
    for f in st["files"]:
        b = c.batches.retrieve(f["batch_id"])
        if b.status != "completed": raise SystemExit(f"{f['name']} batch {b.id} is {b.status}; wait for completed")
        for fid, kind in ((b.output_file_id, "out"), (b.error_file_id, "err")):
            if not fid: continue
            txt = c.files.content(fid).text
            (bdir / f"{Path(f['name']).stem}_{kind}.jsonl").write_text(txt, encoding="utf-8")
            for line in txt.splitlines():
                if not line.strip(): continue
                o = json.loads(line); cid = o["custom_id"]; resp = o.get("response") or {}
                if o.get("error") or resp.get("status_code") != 200:
                    errors.append({"chunk_id": cid, "error": o.get("error") or resp.get("body")}); continue
                body = resp["body"]; msg = body["choices"][0]["message"]
                if msg.get("refusal") or not msg.get("content"):
                    errors.append({"chunk_id": cid, "error": f"refusal={msg.get('refusal')!r}"}); continue
                ch = chunks[cid]
                try:
                    parsed = ChunkExtractionOutput.model_validate_json(msg["content"])
                except Exception as exc:
                    errors.append({"chunk_id": cid, "error": f"{type(exc).__name__}: {exc}"[:500]}); continue
                localized, rejections = R.localize(ch, parsed)
                u = body.get("usage") or {}; pt, ct = int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))
                raw = {"report_id": ch["report_id"], "chunk_id": cid, "chunk_index": ch.get("chunk_index"),
                       "chunk_start_absolute": ch["start_char"], "chunk_end_absolute": ch["end_char_exclusive"],
                       "chunk_sha256": ch.get("chunk_sha256", ""), "prompt_version": cfg["prompt"]["version"],
                       "prompt_sha256": prompt_hash, "deployment_requested": st["deployment"], "model_returned": body.get("model", ""),
                       "seed": int(cfg["experiment"]["seed"]), "temperature": float(cfg["generation"]["temperature"]),
                       "latency_seconds": None, "batch_id": b.id, "prompt_tokens": pt, "completion_tokens": ct,
                       "validation_status": localized["status"], "validation_errors": [r["reason"] for r in rejections],
                       "parsed": parsed.model_dump(mode="json")}
                rows.append({"status": localized["status"], "raw": raw, "localized": localized, "rejections": rejections,
                             "pt": pt, "ct": ct, "api": 1, "failure": None})
    out.mkdir(parents=True, exist_ok=True); cp = out / "checkpoint_results.jsonl"
    if cp.exists(): raise SystemExit(f"{cp} already exists: refusing to overwrite")
    with open(cp, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (bdir / "batch_errors.json").write_text(json.dumps(errors, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"COLLECTED ok={len(rows)} errors={len(errors)} of {st['chunks']}; checkpoint -> {cp}")
    print("Next: python src/week5_schemafree_extraction_v6.py --config <same config>  (re-runs only the missing chunks)")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prepare", "probe", "submit", "status", "watch", "collect"])
    ap.add_argument("--config", required=True); ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--per-file", type=int, default=PER_FILE_DEFAULT); ap.add_argument("--max-active", type=int, default=2); a = ap.parse_args()
    cfg, out, bdir = setup(a.config)
    global BATCH_DIR; BATCH_DIR = bdir; load_dotenv(R.ROOT / ".env")
    {"prepare": lambda: prepare(cfg, bdir, a.limit, a.per_file), "probe": lambda: probe(bdir), "submit": lambda: submit(bdir, a.max_active),
     "status": lambda: status(bdir), "watch": lambda: watch(bdir, a.max_active), "collect": lambda: collect(cfg, out, bdir)}[a.cmd]()

if __name__ == "__main__":
    main()
