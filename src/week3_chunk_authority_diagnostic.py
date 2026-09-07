from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHUNKS = ROOT / "outputs/week2/chunking_v1/chunks.jsonl"
DOCS = ROOT / "outputs/week2/chunking_v1/document_manifest.csv"
ENTITIES = ROOT / "outputs/week2/extraction_full_v5_2_grounding_r1/entity_mentions.csv"
EVENTS = ROOT / "outputs/week2/extraction_full_v5_2_grounding_r1/event_mentions.csv"
RELATIONS = ROOT / "outputs/week2/extraction_full_v5_2_grounding_r1/entity_relations.csv"
ARGUMENTS = ROOT / "outputs/week2/extraction_full_v5_2_grounding_r1/event_arguments.csv"

EXPECTED_CHUNKS_FILE_SHA256 = "38a06fc4d308eccd06f6fee84bf538a6ca44cbbb53279a1f4db17c37c7944d63"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def load_chunks():
    out = {}
    with CHUNKS.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            out[r["chunk_id"]] = r
    return out


def chunk_slice_ok(row, chunks, start_field, end_field, text_field):
    cid = row["chunk_id"]
    c = chunks.get(cid)
    if c is None:
        return False, "UNKNOWN_CHUNK"

    abs_start = int(row[start_field])
    abs_end = int(row[end_field])
    cstart = int(c["start_char"])
    cend = int(c["end_char_exclusive"])

    if not (cstart <= abs_start <= abs_end <= cend):
        return False, "OUTSIDE_CHUNK"

    ls = abs_start - cstart
    le = abs_end - cstart
    actual = c["text"][ls:le]
    expected = row[text_field]

    if actual != expected:
        return False, "TEXT_MISMATCH"

    return True, "PASS"


def main():
    chunks_sha = sha256_file(CHUNKS)
    chunks = load_chunks()

    summary = {
        "chunks_jsonl_sha256_actual": chunks_sha,
        "chunks_jsonl_sha256_expected": EXPECTED_CHUNKS_FILE_SHA256,
        "chunks_jsonl_frozen_match": chunks_sha == EXPECTED_CHUNKS_FILE_SHA256,
        "chunks_loaded": len(chunks),
    }

    # Document snapshot diagnostics only: not used as authority for grounded spans.
    doc_missing = []
    doc_hash_modes = Counter()
    doc_hash_mismatch_reports = []

    for r in read_csv(DOCS):
        p = ROOT / r["document_text_path"]
        if not p.exists():
            doc_missing.append(r["report_id"])
            continue

        raw = p.read_bytes()
        expected = r["document_sha256"]

        raw_sha = hashlib.sha256(raw).hexdigest()

        try:
            text_exact = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text_exact = raw.decode("utf-8", errors="replace")

        exact_sha = hashlib.sha256(text_exact.encode("utf-8")).hexdigest()
        lf_text = text_exact.replace("\r\n", "\n").replace("\r", "\n")
        lf_sha = hashlib.sha256(lf_text.encode("utf-8")).hexdigest()

        if raw_sha == expected:
            doc_hash_modes["RAW_BYTES_MATCH"] += 1
        elif exact_sha == expected:
            doc_hash_modes["UTF8_TEXT_EXACT_MATCH"] += 1
        elif lf_sha == expected:
            doc_hash_modes["LF_NORMALIZED_MATCH"] += 1
        else:
            doc_hash_modes["NO_MODE_MATCH"] += 1
            doc_hash_mismatch_reports.append(r["report_id"])

    summary["document_snapshot"] = {
        "missing_count": len(doc_missing),
        "missing_reports": doc_missing[:20],
        "hash_mode_counts": dict(doc_hash_modes),
        "unresolved_hash_mismatch_count": len(doc_hash_mismatch_reports),
        "unresolved_hash_mismatch_reports_sample": doc_hash_mismatch_reports[:20],
    }

    checks = [
        ("entity_mentions", ENTITIES, "absolute_start_char", "absolute_end_char_exclusive", "surface_text_original"),
        ("event_mentions", EVENTS, "absolute_start_char", "absolute_end_char_exclusive", "trigger_text_original"),
        ("entity_relations", RELATIONS, "evidence_absolute_start_char", "evidence_absolute_end_char_exclusive", "evidence_text_original"),
        ("event_arguments", ARGUMENTS, "evidence_absolute_start_char", "evidence_absolute_end_char_exclusive", "evidence_text_original"),
    ]

    all_pass = True

    for name, path, sf, ef, tf in checks:
        counts = Counter()
        examples = []
        total = 0

        for row in read_csv(path):
            total += 1
            ok, status = chunk_slice_ok(row, chunks, sf, ef, tf)
            counts[status] += 1
            if not ok:
                all_pass = False
                if len(examples) < 10:
                    c = chunks.get(row["chunk_id"])
                    examples.append({
                        "report_id": row["report_id"],
                        "chunk_id": row["chunk_id"],
                        "local_id": row.get("local_id"),
                        "status": status,
                        "chunk_start": None if c is None else c["start_char"],
                        "chunk_end": None if c is None else c["end_char_exclusive"],
                        "absolute_start": row[sf],
                        "absolute_end": row[ef],
                        "expected_text_prefix": row[tf][:160],
                    })

        summary[name] = {
            "total": total,
            "status_counts": dict(counts),
            "failure_examples": examples,
        }

    # For the Gate-2-relevant assertions specifically.
    assertion_failures = (
        summary["entity_relations"]["total"] - summary["entity_relations"]["status_counts"].get("PASS", 0)
        + summary["event_arguments"]["total"] - summary["event_arguments"]["status_counts"].get("PASS", 0)
    )
    summary["assertions_total"] = summary["entity_relations"]["total"] + summary["event_arguments"]["total"]
    summary["assertion_chunk_evidence_failures"] = assertion_failures
    summary["gate2_input_evidence_ready"] = (
        chunks_sha == EXPECTED_CHUNKS_FILE_SHA256 and assertion_failures == 0
    )

    out_dir = ROOT / "outputs/week3/chunk_authority_diagnostic"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    if summary["gate2_input_evidence_ready"]:
        print("WEEK3_CHUNK_AUTHORITY_DIAGNOSTIC_OK")
    else:
        print("WEEK3_CHUNK_AUTHORITY_DIAGNOSTIC_REVIEW_REQUIRED")

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
