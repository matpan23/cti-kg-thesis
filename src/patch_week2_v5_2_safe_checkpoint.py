from __future__ import annotations

from pathlib import Path
import py_compile
import shutil

TARGET = Path("src/week2_schemafree_extraction_v5_2.py")
BACKUP = Path("src/week2_schemafree_extraction_v5_2.py.pre_safe_checkpoint.bak")

OLD = '    prompt_hash = sha256_text(SYSTEM_PROMPT_V52)\n    workers = 1 if len(chunks) == 1 else int(cfg["run"]["max_workers"])\n\n    results = []\n    done = usable = bad = 0\n\n    with ThreadPoolExecutor(max_workers=workers) as pool:\n        futures = [\n            pool.submit(call_one, c, cfg, endpoint, key, deployment, prompt_hash)\n            for c in chunks\n        ]\n        for future in as_completed(futures):\n            r = future.result()\n            results.append(r)\n            done += 1\n            if r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}:\n                usable += 1\n            else:\n                bad += 1\n            if done % 10 == 0 or done == len(chunks):\n                print(\n                    f"[{done:04d}/{len(chunks):04d}] chunks completed; "\n                    f"usable={usable}; invalid_or_failed={bad}"\n                )\n\n    def keyfun(r):\n        if r["raw"] is not None:\n            return (r["raw"]["report_id"], int(r["raw"]["chunk_index"] or 0))\n        return (r["failure"]["report_id"], r["failure"]["chunk_id"])\n\n    results.sort(key=keyfun)\n\n    out = Path(cfg["paths"]["output_dir"])\n    out.mkdir(parents=True, exist_ok=True)\n'
NEW = '    prompt_hash = sha256_text(SYSTEM_PROMPT_V52)\n    workers = 1 if len(chunks) == 1 else int(cfg["run"]["max_workers"])\n\n    # SAFE full-corpus execution:\n    # - create output directory BEFORE Azure calls;\n    # - append every completed chunk result to a durable JSONL checkpoint;\n    # - on restart, load/deduplicate checkpoint rows and call Azure only for missing chunks;\n    # - keep the original final output format unchanged.\n    out = Path(cfg["paths"]["output_dir"])\n    out.mkdir(parents=True, exist_ok=True)\n    checkpoint_path = out / "checkpoint_results.jsonl"\n    checkpoint_state_path = out / "checkpoint_state.json"\n\n    def result_chunk_id(r):\n        if r.get("raw") is not None:\n            return str(r["raw"]["chunk_id"])\n        failure = r.get("failure") or {}\n        return str(failure.get("chunk_id", ""))\n\n    def checkpoint_load_dedup(path):\n        if not path.exists():\n            return []\n\n        loaded = []\n        bad_lines = 0\n        with path.open("r", encoding="utf-8-sig") as f:\n            for lineno, line in enumerate(f, start=1):\n                if not line.strip():\n                    continue\n                try:\n                    loaded.append(json.loads(line))\n                except json.JSONDecodeError:\n                    bad_lines += 1\n                    print(\n                        f"WARNING: ignoring malformed checkpoint line {lineno}; "\n                        "checkpoint will be rewritten with valid rows only."\n                    )\n\n        latest = {}\n        order = []\n        for r in loaded:\n            cid = result_chunk_id(r)\n            if not cid:\n                raise RuntimeError("Checkpoint row without chunk_id")\n            if cid not in latest:\n                order.append(cid)\n            latest[cid] = r\n\n        deduped = [latest[cid] for cid in order]\n\n        tmp = path.with_suffix(path.suffix + ".tmp")\n        with tmp.open("w", encoding="utf-8", newline="\\n") as f:\n            for r in deduped:\n                f.write(json.dumps(r, ensure_ascii=False) + "\\n")\n            f.flush()\n            os.fsync(f.fileno())\n        tmp.replace(path)\n\n        if bad_lines:\n            print(f"CHECKPOINT_REPAIRED: malformed_lines_removed={bad_lines}")\n        return deduped\n\n    results = checkpoint_load_dedup(checkpoint_path)\n    checkpoint_ids = {result_chunk_id(r) for r in results}\n\n    input_ids = [str(c["chunk_id"]) for c in chunks]\n    if len(input_ids) != len(set(input_ids)):\n        raise RuntimeError("Duplicate chunk_id in input chunks")\n\n    unknown_checkpoint_ids = checkpoint_ids - set(input_ids)\n    if unknown_checkpoint_ids:\n        raise RuntimeError(\n            "Checkpoint contains chunk IDs outside current input/config scope: "\n            + ", ".join(sorted(unknown_checkpoint_ids)[:10])\n        )\n\n    pending_chunks = [c for c in chunks if str(c["chunk_id"]) not in checkpoint_ids]\n\n    done = len(results)\n    usable = sum(\n        1 for r in results\n        if r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}\n    )\n    bad = done - usable\n    api_calls_this_process = 0\n\n    print(\n        f"SAFE_RESUME_STATE: checkpoint_loaded={done}; "\n        f"pending={len(pending_chunks)}; total={len(chunks)}"\n    )\n\n    checkpoint_state_path.write_text(\n        json.dumps(\n            {\n                "status": "RUNNING",\n                "chunks_total": len(chunks),\n                "checkpoint_loaded": done,\n                "pending_at_process_start": len(pending_chunks),\n                "api_calls_this_process": 0,\n            },\n            ensure_ascii=False,\n            indent=2,\n        ),\n        encoding="utf-8",\n    )\n\n    with checkpoint_path.open("a", encoding="utf-8", newline="\\n") as checkpoint_f:\n        with ThreadPoolExecutor(max_workers=workers) as pool:\n            futures = [\n                pool.submit(call_one, c, cfg, endpoint, key, deployment, prompt_hash)\n                for c in pending_chunks\n            ]\n            for future in as_completed(futures):\n                r = future.result()\n\n                checkpoint_f.write(json.dumps(r, ensure_ascii=False) + "\\n")\n                checkpoint_f.flush()\n                os.fsync(checkpoint_f.fileno())\n\n                results.append(r)\n                done += 1\n                api_calls_this_process += int(r.get("api", 0))\n\n                if r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}:\n                    usable += 1\n                else:\n                    bad += 1\n\n                if done % 10 == 0 or done == len(chunks):\n                    print(\n                        f"[{done:04d}/{len(chunks):04d}] chunks completed; "\n                        f"usable={usable}; invalid_or_failed={bad}; "\n                        f"api_calls_this_process={api_calls_this_process}"\n                    )\n\n    def keyfun(r):\n        if r["raw"] is not None:\n            report_id = str(r["raw"]["report_id"])\n            chunk_id = str(r["raw"]["chunk_id"])\n            raw_index = r["raw"].get("chunk_index")\n        else:\n            report_id = str(r["failure"]["report_id"])\n            chunk_id = str(r["failure"]["chunk_id"])\n            raw_index = None\n\n        try:\n            idx = int(raw_index) if raw_index not in (None, "") else int(chunk_id.rsplit("chunk-", 1)[1])\n        except (ValueError, TypeError, IndexError):\n            idx = 10**12\n\n        return (report_id, idx, chunk_id)\n\n    results.sort(key=keyfun)\n\n    checkpoint_state_path.write_text(\n        json.dumps(\n            {\n                "status": "ALL_CHUNKS_COMPLETED_IN_MEMORY_AND_CHECKPOINT",\n                "chunks_total": len(chunks),\n                "checkpoint_loaded_at_process_start": len(checkpoint_ids),\n                "api_calls_this_process": api_calls_this_process,\n                "results_available": len(results),\n                "usable": usable,\n                "invalid_or_failed": bad,\n                "checkpoint_path": str(checkpoint_path),\n            },\n            ensure_ascii=False,\n            indent=2,\n        ),\n        encoding="utf-8",\n    )\n'

def main():
    if not TARGET.exists():
        raise SystemExit(f"Target not found: {TARGET}")

    text = TARGET.read_text(encoding="utf-8")

    if "SAFE_RESUME_STATE: checkpoint_loaded=" in text:
        py_compile.compile(str(TARGET), doraise=True)
        print("WEEK2_V5_2_SAFE_RUNNER_PATCH_ALREADY_APPLIED_OK")
        print(f"target={TARGET}")
        print(f"backup={BACKUP}")
        print("azure_calls_made=0")
        return

    occurrences = text.count(OLD)
    if occurrences != 1:
        raise SystemExit(
            f"Expected the vulnerable main block exactly once, found {occurrences}. "
            "No file was modified."
        )

    if not BACKUP.exists():
        shutil.copy2(TARGET, BACKUP)

    TARGET.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")

    try:
        py_compile.compile(str(TARGET), doraise=True)
    except Exception:
        shutil.copy2(BACKUP, TARGET)
        raise

    print("WEEK2_V5_2_SAFE_RUNNER_PATCH_OK")
    print(f"target={TARGET}")
    print(f"backup={BACKUP}")
    print("features=homogeneous_sort,durable_checkpoint,automatic_resume,checkpoint_repair,output_precreation")
    print("azure_calls_made=0")

if __name__ == "__main__":
    main()
