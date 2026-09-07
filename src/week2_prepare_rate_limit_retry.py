
from __future__ import annotations

import argparse
import csv
import json
import shutil
from collections import Counter
from pathlib import Path

EXPECTED_TOTAL = 24570
EXPECTED_INITIAL_RAW = 24536
EXPECTED_INITIAL_FAILURES = 34

def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL at {path}:{n}: {exc}") from exc
    return rows

def write_jsonl_atomic(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
    tmp.replace(path)

def result_chunk_id(row: dict) -> str:
    raw = row.get("raw")
    if raw is not None:
        return str(raw["chunk_id"])
    failure = row.get("failure") or {}
    return str(failure.get("chunk_id", ""))

def next_backup_path(out: Path) -> Path:
    i = 1
    while True:
        p = out / f"checkpoint_results_before_rate_limit_retry_{i:02d}.jsonl"
        if not p.exists():
            return p
        i += 1

def count_csv_data_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--output-dir",
        default="outputs/week2/extraction_full_v5_2",
        help="Existing V5.2 full-corpus output directory",
    )
    args = ap.parse_args()

    out = Path(args.output_dir)
    checkpoint = out / "checkpoint_results.jsonl"
    raw_path = out / "raw_chunk_extractions.jsonl"
    failures_path = out / "failures.csv"

    for p in (checkpoint, raw_path, failures_path):
        if not p.exists():
            raise SystemExit(f"Required file not found: {p}")

    rows = read_jsonl(checkpoint)
    ids = [result_chunk_id(r) for r in rows]

    if len(rows) != EXPECTED_TOTAL:
        raise SystemExit(
            f"Checkpoint row count mismatch before retry preparation: "
            f"{len(rows)} != {EXPECTED_TOTAL}"
        )
    if any(not cid for cid in ids):
        raise SystemExit("Checkpoint contains a row without chunk_id")
    if len(ids) != len(set(ids)):
        raise SystemExit("Checkpoint contains duplicate chunk_id values")

    raw_count = sum(1 for line in raw_path.open("r", encoding="utf-8-sig") if line.strip())
    failure_csv_count = count_csv_data_rows(failures_path)

    if raw_count != EXPECTED_INITIAL_RAW:
        raise SystemExit(
            f"Raw extraction row count mismatch before first selective retry: "
            f"{raw_count} != {EXPECTED_INITIAL_RAW}"
        )
    if failure_csv_count != EXPECTED_INITIAL_FAILURES:
        raise SystemExit(
            f"Failure CSV count mismatch before first selective retry: "
            f"{failure_csv_count} != {EXPECTED_INITIAL_FAILURES}"
        )

    failure_rows = [r for r in rows if r.get("status") == "FAILED"]
    failure_types = Counter(
        (r.get("failure") or {}).get("failure_type", "UNKNOWN")
        for r in failure_rows
    )

    expected_breakdown = {
        "RateLimitError": 18,
        "BadRequestError": 14,
        "ContentFilterFinishReasonError": 2,
    }
    if dict(failure_types) != expected_breakdown:
        raise SystemExit(
            "Failure-type breakdown differs from the reviewed full run.\n"
            f"observed={dict(failure_types)}\n"
            f"expected={expected_breakdown}"
        )

    retryable = [
        r for r in failure_rows
        if (r.get("failure") or {}).get("failure_type") == "RateLimitError"
    ]
    terminal = [
        r for r in failure_rows
        if (r.get("failure") or {}).get("failure_type") != "RateLimitError"
    ]

    retry_ids = {result_chunk_id(r) for r in retryable}
    terminal_ids = {result_chunk_id(r) for r in terminal}

    if retry_ids & terminal_ids:
        raise SystemExit("A chunk_id appears in both retryable and terminal failure sets")

    backup = next_backup_path(out)
    shutil.copy2(checkpoint, backup)

    kept = [r for r in rows if result_chunk_id(r) not in retry_ids]
    if len(kept) != 24552:
        raise SystemExit(f"Unexpected checkpoint size after removal: {len(kept)}")

    write_jsonl_atomic(checkpoint, kept)

    verify = read_jsonl(checkpoint)
    verify_ids = [result_chunk_id(r) for r in verify]
    remaining_rate_limits = [
        r for r in verify
        if r.get("status") == "FAILED"
        and (r.get("failure") or {}).get("failure_type") == "RateLimitError"
    ]
    remaining_terminal = [r for r in verify if r.get("status") == "FAILED"]

    if len(verify) != 24552:
        raise SystemExit(f"Prepared checkpoint should contain 24552 rows, found {len(verify)}")
    if len(verify_ids) != len(set(verify_ids)):
        raise SystemExit("Prepared checkpoint contains duplicate chunk_id values")
    if remaining_rate_limits:
        raise SystemExit("RateLimitError rows remain in prepared checkpoint")
    if len(remaining_terminal) != 16:
        raise SystemExit(
            f"Expected 16 terminal content-filter failures to remain, found {len(remaining_terminal)}"
        )

    summary = {
        "experiment_id": "week2-v5-2-full-corpus-selective-rate-limit-retry-prepare",
        "status": "RATE_LIMIT_RETRY_PREPARED_ZERO_AZURE",
        "azure_calls_made": 0,
        "checkpoint_before": 24570,
        "checkpoint_after": 24552,
        "pending_retry_chunks": 18,
        "retry_failure_type": "RateLimitError",
        "retry_chunk_ids": sorted(retry_ids),
        "terminal_failures_preserved": 16,
        "terminal_failure_types_preserved": {
            "BadRequestError": 14,
            "ContentFilterFinishReasonError": 2,
        },
        "backup_checkpoint": str(backup).replace("\\", "/"),
        "prepared_checkpoint": str(checkpoint).replace("\\", "/"),
        "expected_resume_state": {
            "checkpoint_loaded": 24552,
            "pending": 18,
            "total": 24570,
        },
    }

    summary_path = out / "rate_limit_retry_prepare_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_V5_2_RATE_LIMIT_RETRY_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
