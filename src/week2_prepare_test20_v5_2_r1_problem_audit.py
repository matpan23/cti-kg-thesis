from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

R1_DIR = Path("outputs/week2/extraction_test20_v5_2_grounding_r1")
RAW_PATH = Path("outputs/week2/extraction_test20_v5_2/raw_chunk_extractions.jsonl")
CHUNKS_PATH = Path("outputs/week2/extraction_test20_v4/test20_chunks.jsonl")
OUT_DIR = Path("outputs/week2/test20_v5_2_r1_problem_audit")


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path):
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_csv(path: Path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def source_from_report_id(report_id: str) -> str:
    if ":" in report_id:
        return report_id.split(":", 1)[0]
    return "UNKNOWN"


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    validation = read_csv(R1_DIR / "chunk_validation.csv")
    rejections = read_csv(R1_DIR / "item_rejections.csv")
    raws = read_jsonl(RAW_PATH)
    chunks = read_jsonl(CHUNKS_PATH)

    raw_by_chunk = {r["chunk_id"]: r for r in raws}
    chunk_by_id = {r["chunk_id"]: r for r in chunks}

    reasons_by_chunk = defaultdict(list)
    for r in rejections:
        reasons_by_chunk[r["chunk_id"]].append(
            f"{r['item_kind']}::{r['reason']}"
        )

    problem = [r for r in validation if r["status"] in {"INVALID", "VALID_EMPTY"}]
    problem.sort(key=lambda r: (r["status"], r["report_id"], r["chunk_id"]))

    rows = []
    for r in problem:
        cid = r["chunk_id"]
        raw = raw_by_chunk.get(cid, {})
        parsed = raw.get("parsed", {})
        chunk = chunk_by_id[cid]
        reason_counts = Counter(reasons_by_chunk.get(cid, []))

        rows.append({
            "report_id": r["report_id"],
            "source": source_from_report_id(r["report_id"]),
            "chunk_id": cid,
            "chunk_index": chunk.get("chunk_index", ""),
            "status": r["status"],
            "proposed_items": r["proposed_items"],
            "accepted_items": r["accepted_items"],
            "rejections": r["rejections"],
            "raw_entities": len(parsed.get("entities", [])),
            "raw_events": len(parsed.get("events", [])),
            "raw_entity_relations": len(parsed.get("entity_relations", [])),
            "raw_event_arguments": len(parsed.get("event_arguments", [])),
            "top_rejection_reasons": " || ".join(
                f"{count}x {name}" for name, count in reason_counts.most_common(8)
            ),
            "chunk_text": chunk["text"],
            "review_status_expected": "",
            "review_contains_extractable_cti": "",
            "review_notes": "",
        })

    write_csv(
        OUT_DIR / "test20_problem_chunks_47.csv",
        rows,
        [
            "report_id","source","chunk_id","chunk_index","status",
            "proposed_items","accepted_items","rejections",
            "raw_entities","raw_events","raw_entity_relations","raw_event_arguments",
            "top_rejection_reasons","chunk_text",
            "review_status_expected","review_contains_extractable_cti","review_notes",
        ],
    )

    # Compact reason table for INVALID chunks only.
    invalid_ids = {r["chunk_id"] for r in problem if r["status"] == "INVALID"}
    invalid_reason_counts = Counter()
    for r in rejections:
        if r["chunk_id"] in invalid_ids:
            invalid_reason_counts[(r["item_kind"], r["reason"])] += 1

    reason_rows = [
        {"count": count, "item_kind": kind, "reason": reason}
        for (kind, reason), count in invalid_reason_counts.most_common()
    ]
    write_csv(
        OUT_DIR / "invalid_rejection_reasons.csv",
        reason_rows,
        ["count","item_kind","reason"],
    )

    summary = {
        "problem_chunks_total": len(rows),
        "status_counts": dict(Counter(r["status"] for r in rows)),
        "source_counts": dict(Counter(r["source"] for r in rows)),
        "status_by_source": {
            src: dict(Counter(r["status"] for r in rows if r["source"] == src))
            for src in sorted({r["source"] for r in rows})
        },
        "instructions": {
            "review_status_expected": "YES if INVALID/VALID_EMPTY is a reasonable conservative final status; otherwise NO.",
            "review_contains_extractable_cti": "YES if the chunk contains at least one explicit CTI entity/event/assertion that the LLM layer should reasonably extract; otherwise NO.",
            "review_notes": "Brief explanation. Do not judge deterministic IOC coverage here unless the chunk is IOC-only.",
        },
    }

    (OUT_DIR / "problem_audit_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_TEST20_V5_2_R1_PROBLEM_AUDIT_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Review file: {OUT_DIR/'test20_problem_chunks_47.csv'}")
    print(f"Invalid reasons: {OUT_DIR/'invalid_rejection_reasons.csv'}")


if __name__ == "__main__":
    main()
