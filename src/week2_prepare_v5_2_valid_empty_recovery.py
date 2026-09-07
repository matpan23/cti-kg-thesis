from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import yaml


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL at {path}:{n}: {exc}") from exc
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    audit = read_csv(Path(cfg["paths"]["human_confirmed_audit"]))
    chunks = read_jsonl(Path(cfg["paths"]["test20_chunks"]))
    chunk_by_id = {c["chunk_id"]: c for c in chunks}

    targets = [
        r for r in audit
        if r["status"] == "VALID_EMPTY"
        and r["review_status_expected"].strip().upper() == "NO"
        and r["review_contains_extractable_cti"].strip().upper() == "YES"
    ]

    expected = int(cfg["targeting"]["expected_target_count"])
    if len(targets) != expected:
        raise RuntimeError(
            f"Expected {expected} human-confirmed VALID_EMPTY semantic omissions, found {len(targets)}."
        )

    missing = [r["chunk_id"] for r in targets if r["chunk_id"] not in chunk_by_id]
    if missing:
        raise RuntimeError(f"Target chunk IDs missing from Test20 chunks: {missing}")

    selected = []
    manifest = []
    for r in sorted(targets, key=lambda x: (x["report_id"], int(x["chunk_index"]))):
        c = dict(chunk_by_id[r["chunk_id"]])
        c["recovery_origin_status"] = "VALID_EMPTY"
        c["recovery_reason"] = r["review_notes"]
        selected.append(c)

        manifest.append({
            "report_id": r["report_id"],
            "source": r["source"],
            "chunk_id": r["chunk_id"],
            "chunk_index": r["chunk_index"],
            "recovery_origin_status": "VALID_EMPTY",
            "human_confirmed_semantic_omission": "YES",
            "review_notes": r["review_notes"],
        })

    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    write_jsonl(out / "recovery_chunks.jsonl", selected)
    write_csv(
        out / "recovery_manifest.csv",
        manifest,
        [
            "report_id","source","chunk_id","chunk_index",
            "recovery_origin_status","human_confirmed_semantic_omission","review_notes",
        ],
    )

    result = {
        "experiment_id": cfg["experiment"]["id"],
        "source_audit": str(cfg["paths"]["human_confirmed_audit"]),
        "source_test20_chunks": str(cfg["paths"]["test20_chunks"]),
        "recovery_target_count": len(selected),
        "expected_target_count": expected,
        "target_rule": (
            "status=VALID_EMPTY AND review_status_expected=NO "
            "AND review_contains_extractable_cti=YES"
        ),
        "azure_calls_made": 0,
    }

    (out / "prepare_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_V5_2_VALID_EMPTY_RECOVERY_PREPARE_OK")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"Targets: {out/'recovery_chunks.jsonl'}")
    print(f"Manifest: {out/'recovery_manifest.csv'}")


if __name__ == "__main__":
    main()
