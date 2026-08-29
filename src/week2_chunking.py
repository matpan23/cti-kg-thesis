from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf
import yaml


SENTENCE_BOUNDARY_RE = re.compile(r"[.!?](?:[\"')\]]*)\s+")
WHITESPACE_RE = re.compile(r"\s+")


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def windows_extended_path(path: Path) -> str:
    absolute = path if path.is_absolute() else (Path.cwd() / path)
    absolute = absolute.resolve(strict=False)
    value = str(absolute)

    if os.name != "nt":
        return value
    if value.startswith("\\\\?\\"):
        return value
    if value.startswith("\\\\"):
        return "\\\\?\\UNC\\" + value.lstrip("\\")
    return "\\\\?\\" + value


def read_bytes_robust(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as first_error:
        if os.name != "nt":
            raise
        try:
            with open(windows_extended_path(path), "rb") as f:
                return f.read()
        except OSError:
            raise first_error


def read_zip_member_robust(zip_path: Path, member: str) -> bytes:
    target = windows_extended_path(zip_path) if os.name == "nt" else str(zip_path)
    normalized = member.replace("\\", "/")

    with zipfile.ZipFile(target, "r") as zf:
        try:
            return zf.read(normalized)
        except KeyError:
            names = {n.replace("\\", "/"): n for n in zf.namelist()}
            if normalized not in names:
                raise SystemExit(
                    f"Missing Panza member {member!r} in ZIP {zip_path}"
                )
            return zf.read(names[normalized])


def decode_panza(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="strict")
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def reconstruct_pdf_text(raw: bytes) -> tuple[str, list[dict]]:
    doc = pymupdf.open(stream=raw)
    try:
        fmt = str((doc.metadata or {}).get("format", "") or "")
        is_pdf = bool(getattr(doc, "is_pdf", False)) or fmt.upper().startswith("PDF")
        if not is_pdf:
            raise RuntimeError(f"Raw document is not recognized as PDF: {fmt!r}")

        parts: list[str] = []
        page_spans: list[dict] = []
        cursor = 0
        separator = "\n\f\n"

        for page_no, page in enumerate(doc, start=1):
            if page_no > 1:
                parts.append(separator)
                cursor += len(separator)

            page_text = page.get_text("text", sort=False) or ""
            start = cursor
            parts.append(page_text)
            cursor += len(page_text)

            page_spans.append({
                "page_number": page_no,
                "start": start,
                "end": cursor,
            })

        return "".join(parts), page_spans
    finally:
        doc.close()


def parse_panza_locator(row: dict, fallback_zip: Path) -> tuple[Path, str]:
    locator = (row.get("raw_locator") or "").strip()
    member = (row.get("source_archive_path") or "").strip().replace("\\", "/")

    zip_text = ""
    if "!" in locator:
        zip_text, locator_member = locator.split("!", 1)
        if not member:
            member = locator_member.replace("\\", "/")
    elif locator.lower().endswith(".zip"):
        zip_text = locator

    zip_path = Path(zip_text) if zip_text else fallback_zip

    if not member:
        raise SystemExit(
            f"Cannot recover Panza ZIP member for "
            f"{row.get('canonical_input_id','')}"
        )

    return zip_path, member


def reconstruct_document(row: dict, fallback_panza_zip: Path) -> tuple[str, list[dict], str]:
    collection = (row.get("collection") or "").strip().casefold()
    report_id = (row.get("canonical_input_id") or "").strip()
    expected_text_sha = (row.get("source_text_sha256") or "").strip().lower()

    if collection == "panza":
        zip_path, member = parse_panza_locator(row, fallback_panza_zip)
        raw = read_zip_member_robust(zip_path, member)

        expected_raw_sha = (row.get("source_document_sha256") or "").strip().lower()
        actual_raw_sha = sha256_bytes(raw)
        if expected_raw_sha and actual_raw_sha != expected_raw_sha:
            raise RuntimeError(
                f"Panza raw SHA-256 mismatch for {report_id}: "
                f"expected {expected_raw_sha}, got {actual_raw_sha}"
            )

        text = decode_panza(raw)
        page_spans: list[dict] = []
        source_method = "panza_zip_utf8"

    elif collection in {"aptnotes", "cybermonitor"}:
        raw_path = Path((row.get("raw_locator") or "").strip())
        raw = read_bytes_robust(raw_path)

        expected_sha1 = (row.get("source_document_sha1") or "").strip().lower()
        actual_sha1 = sha1_bytes(raw)
        if expected_sha1 and actual_sha1 != expected_sha1:
            raise RuntimeError(
                f"{collection} raw SHA-1 mismatch for {report_id}: "
                f"expected {expected_sha1}, got {actual_sha1}"
            )

        text, page_spans = reconstruct_pdf_text(raw)
        source_method = f"{collection}_raw_pdf_pymupdf_1.28.2"

    else:
        raise RuntimeError(f"Unsupported collection {collection!r}")

    actual_text_sha = sha256_text(text)
    if expected_text_sha and actual_text_sha != expected_text_sha:
        raise RuntimeError(
            f"Reconstructed text SHA-256 mismatch for {report_id}: "
            f"expected {expected_text_sha}, got {actual_text_sha}"
        )

    return text, page_spans, source_method


def candidate_positions_literal(
    text: str,
    literal: str,
    low: int,
    high: int,
) -> list[int]:
    out = []
    pos = text.find(literal, low, high)
    while pos != -1:
        out.append(pos + len(literal))
        pos = text.find(literal, pos + 1, high)
    return out


def candidate_positions_regex(
    text: str,
    regex: re.Pattern,
    low: int,
    high: int,
) -> list[int]:
    window = text[low:high]
    return [low + m.end() for m in regex.finditer(window)]


def choose_chunk_end(
    text: str,
    start: int,
    target_chars: int,
    min_chars: int,
    max_chars: int,
) -> tuple[int, str]:
    n = len(text)
    remaining = n - start

    if remaining <= max_chars:
        return n, "document_end"

    low = min(n, start + min_chars)
    ideal = min(n, start + target_chars)
    high = min(n, start + max_chars)

    strategies = [
        ("page_boundary", lambda: candidate_positions_literal(text, "\n\f\n", low, high)),
        ("paragraph_boundary", lambda: candidate_positions_literal(text, "\n\n", low, high)),
        ("sentence_boundary", lambda: candidate_positions_regex(text, SENTENCE_BOUNDARY_RE, low, high)),
        ("line_boundary", lambda: candidate_positions_literal(text, "\n", low, high)),
        ("whitespace_boundary", lambda: candidate_positions_regex(text, WHITESPACE_RE, low, high)),
    ]

    for boundary_type, finder in strategies:
        positions = finder()
        if positions:
            best = min(positions, key=lambda p: (abs(p - ideal), p > ideal, p))
            if best > start:
                return best, boundary_type

    return high, "hard_character_boundary"


def choose_next_start(
    text: str,
    current_start: int,
    current_end: int,
    overlap_chars: int,
    adjustment_window: int,
) -> int:
    desired = max(current_start + 1, current_end - overlap_chars)

    if desired >= current_end:
        return current_end

    high = min(current_end, desired + adjustment_window)
    for i in range(desired, high):
        if text[i].isspace():
            j = i
            while j < current_end and text[j].isspace():
                j += 1
            if j < current_end:
                return j

    return desired


def page_range_for_chunk(page_spans: list[dict], start: int, end: int) -> tuple[str, str]:
    if not page_spans:
        return "", ""

    touched = [
        p["page_number"]
        for p in page_spans
        if p["end"] > start and p["start"] < end
    ]
    if not touched:
        return "", ""
    return str(min(touched)), str(max(touched))


def chunk_document(
    report_id: str,
    text: str,
    page_spans: list[dict],
    cfg: dict,
) -> list[dict]:
    target = int(cfg["target_chars"])
    overlap = int(cfg["overlap_chars"])
    min_chars = int(cfg["min_chars"])
    max_chars = int(cfg["max_chars"])
    adjust = int(cfg["overlap_boundary_adjustment_chars"])

    chunks = []
    start = 0
    chunk_index = 0
    prev_end = None

    while start < len(text):
        end, boundary_type = choose_chunk_end(
            text,
            start,
            target,
            min_chars,
            max_chars,
        )

        if end <= start:
            raise RuntimeError(
                f"Non-progressing chunk boundary for {report_id}: {start} -> {end}"
            )

        chunk_index += 1
        chunk_text = text[start:end]
        page_start, page_end = page_range_for_chunk(page_spans, start, end)

        overlap_prev = 0 if prev_end is None else max(0, prev_end - start)

        chunks.append({
            "chunk_id": f"{report_id}::chunk-{chunk_index:05d}",
            "report_id": report_id,
            "chunk_index": chunk_index,
            "start_char": start,
            "end_char_exclusive": end,
            "char_length": end - start,
            "overlap_with_previous_chars": overlap_prev,
            "boundary_type": boundary_type,
            "page_start": page_start,
            "page_end": page_end,
            "chunk_sha256": sha256_text(chunk_text),
            "text": chunk_text,
        })

        if end >= len(text):
            break

        next_start = choose_next_start(
            text,
            start,
            end,
            overlap,
            adjust,
        )

        if next_start <= start:
            next_start = start + 1
        if next_start >= end:
            next_start = max(start + 1, end - min(overlap, end - start - 1))

        prev_end = end
        start = next_start

    return chunks


def validate_chunks(text: str, chunks: list[dict]) -> dict:
    if not chunks:
        return {
            "slice_failures": 0,
            "coverage_failures": 1 if text else 0,
            "first_start_ok": len(text) == 0,
            "last_end_ok": len(text) == 0,
            "max_gap": len(text),
        }

    slice_failures = 0
    coverage_failures = 0
    max_gap = 0

    for chunk in chunks:
        s = int(chunk["start_char"])
        e = int(chunk["end_char_exclusive"])
        if chunk["text"] != text[s:e]:
            slice_failures += 1

    if chunks[0]["start_char"] != 0:
        coverage_failures += 1

    if chunks[-1]["end_char_exclusive"] != len(text):
        coverage_failures += 1

    for prev, cur in zip(chunks, chunks[1:]):
        gap = int(cur["start_char"]) - int(prev["end_char_exclusive"])
        if gap > 0:
            coverage_failures += 1
            max_gap = max(max_gap, gap)

    return {
        "slice_failures": slice_failures,
        "coverage_failures": coverage_failures,
        "first_start_ok": chunks[0]["start_char"] == 0,
        "last_end_ok": chunks[-1]["end_char_exclusive"] == len(text),
        "max_gap": max_gap,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    seed = int(cfg["experiment"]["seed"])

    manifest_path = Path(cfg["paths"]["final_manifest"])
    output_dir = Path(cfg["paths"]["output_dir"])
    document_text_dir = output_dir / "document_text"
    output_dir.mkdir(parents=True, exist_ok=True)
    document_text_dir.mkdir(parents=True, exist_ok=True)

    rows = read_csv(manifest_path)
    expected_reports = int(cfg["validation"]["expected_reports"])
    if len(rows) != expected_reports:
        raise SystemExit(
            f"Expected {expected_reports} final reports, found {len(rows)}."
        )

    all_chunks = []
    document_rows = []
    page_rows = []

    source_counts = Counter()
    boundary_counts = Counter()
    chunks_per_report = []
    chunk_lengths = []
    overlaps = []

    raw_or_text_hash_failures = 0
    chunk_slice_failures = 0
    chunk_coverage_failures = 0

    panza_zip = Path(cfg["paths"]["panza_zip_fallback"])

    for idx, row in enumerate(rows, start=1):
        report_id = (row.get("canonical_input_id") or "").strip()

        try:
            text, page_spans, source_method = reconstruct_document(row, panza_zip)
        except Exception:
            raw_or_text_hash_failures += 1
            raise

        document_sha = sha256_text(text)

        snapshot_name = report_id.replace(":", "_") + ".txt"
        snapshot_path = document_text_dir / snapshot_name
        snapshot_path.write_text(text, encoding="utf-8")

        chunks = chunk_document(
            report_id,
            text,
            page_spans,
            cfg["chunking"],
        )
        validation = validate_chunks(text, chunks)

        chunk_slice_failures += int(validation["slice_failures"])
        chunk_coverage_failures += int(validation["coverage_failures"])

        if validation["slice_failures"] or validation["coverage_failures"]:
            raise RuntimeError(
                f"Chunk validation failed for {report_id}: {validation}"
            )

        for chunk in chunks:
            chunk.update({
                "collection": row.get("collection", ""),
                "publisher_raw": row.get("publisher_raw", ""),
                "date": row.get("date", ""),
                "title": row.get("title", ""),
                "document_sha256": document_sha,
            })
            all_chunks.append(chunk)
            boundary_counts[chunk["boundary_type"]] += 1
            chunk_lengths.append(int(chunk["char_length"]))
            if int(chunk["chunk_index"]) > 1:
                overlaps.append(int(chunk["overlap_with_previous_chars"]))

        for page in page_spans:
            page_rows.append({
                "report_id": report_id,
                "page_number": page["page_number"],
                "start_char": page["start"],
                "end_char_exclusive": page["end"],
            })

        document_rows.append({
            "report_id": report_id,
            "collection": row.get("collection", ""),
            "publisher_raw": row.get("publisher_raw", ""),
            "date": row.get("date", ""),
            "title": row.get("title", ""),
            "document_chars": len(text),
            "document_sha256": document_sha,
            "source_text_sha256_expected": row.get("source_text_sha256", ""),
            "source_method": source_method,
            "document_text_path": snapshot_path.as_posix(),
            "page_count": len(page_spans) if page_spans else "",
            "chunk_count": len(chunks),
            "first_chunk_start": chunks[0]["start_char"] if chunks else "",
            "last_chunk_end": chunks[-1]["end_char_exclusive"] if chunks else "",
            "slice_validation": "PASS",
            "coverage_validation": "PASS",
        })

        source_counts[row.get("collection", "")] += 1
        chunks_per_report.append(len(chunks))

        if idx % 50 == 0 or idx == len(rows):
            print(
                f"[{idx:03d}/{len(rows):03d}] reports chunked; "
                f"chunks so far={len(all_chunks)}"
            )

    write_jsonl(output_dir / "chunks.jsonl", all_chunks)

    chunk_manifest_rows = [
        {k: v for k, v in chunk.items() if k != "text"}
        for chunk in all_chunks
    ]
    write_csv(
        output_dir / "chunk_manifest.csv",
        chunk_manifest_rows,
        [
            "chunk_id",
            "report_id",
            "chunk_index",
            "collection",
            "publisher_raw",
            "date",
            "title",
            "start_char",
            "end_char_exclusive",
            "char_length",
            "overlap_with_previous_chars",
            "boundary_type",
            "page_start",
            "page_end",
            "chunk_sha256",
            "document_sha256",
        ],
    )

    write_csv(
        output_dir / "document_manifest.csv",
        document_rows,
        [
            "report_id",
            "collection",
            "publisher_raw",
            "date",
            "title",
            "document_chars",
            "document_sha256",
            "source_text_sha256_expected",
            "source_method",
            "document_text_path",
            "page_count",
            "chunk_count",
            "first_chunk_start",
            "last_chunk_end",
            "slice_validation",
            "coverage_validation",
        ],
    )

    write_csv(
        output_dir / "page_offsets.csv",
        page_rows,
        [
            "report_id",
            "page_number",
            "start_char",
            "end_char_exclusive",
        ],
    )

    rng = random.Random(seed)
    report_ids = sorted(r["report_id"] for r in document_rows)
    sample_report_ids = set(rng.sample(report_ids, min(20, len(report_ids))))
    by_report = defaultdict(list)
    for chunk in all_chunks:
        by_report[chunk["report_id"]].append(chunk)

    qa_rows = []
    for report_id in sorted(sample_report_ids):
        candidates = by_report[report_id]
        chosen = candidates[len(candidates) // 2]
        qa_rows.append({
            "report_id": report_id,
            "chunk_id": chosen["chunk_id"],
            "start_char": chosen["start_char"],
            "end_char_exclusive": chosen["end_char_exclusive"],
            "boundary_type": chosen["boundary_type"],
            "excerpt_first_250_chars": chosen["text"][:250].replace("\n", "\\n"),
            "offset_ok": "",
            "boundary_ok": "",
            "notes": "",
        })

    write_csv(
        output_dir / "manual_chunk_review_20.csv",
        qa_rows,
        [
            "report_id",
            "chunk_id",
            "start_char",
            "end_char_exclusive",
            "boundary_type",
            "excerpt_first_250_chars",
            "offset_ok",
            "boundary_ok",
            "notes",
        ],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "input_reports": len(rows),
        "collection_counts": dict(source_counts),
        "chunking": {
            "target_chars": int(cfg["chunking"]["target_chars"]),
            "overlap_chars_requested": int(cfg["chunking"]["overlap_chars"]),
            "min_chars": int(cfg["chunking"]["min_chars"]),
            "max_chars": int(cfg["chunking"]["max_chars"]),
            "overlap_boundary_adjustment_chars": int(
                cfg["chunking"]["overlap_boundary_adjustment_chars"]
            ),
            "boundary_priority": [
                "page",
                "paragraph",
                "sentence",
                "line",
                "whitespace",
                "hard character fallback",
            ],
        },
        "total_chunks": len(all_chunks),
        "chunks_per_report": {
            "min": min(chunks_per_report),
            "median": statistics.median(chunks_per_report),
            "mean": statistics.mean(chunks_per_report),
            "max": max(chunks_per_report),
        },
        "chunk_char_length": {
            "min": min(chunk_lengths),
            "median": statistics.median(chunk_lengths),
            "mean": statistics.mean(chunk_lengths),
            "max": max(chunk_lengths),
        },
        "actual_overlap_chars_nonfirst_chunks": {
            "min": min(overlaps) if overlaps else None,
            "median": statistics.median(overlaps) if overlaps else None,
            "mean": statistics.mean(overlaps) if overlaps else None,
            "max": max(overlaps) if overlaps else None,
        },
        "boundary_type_counts": dict(boundary_counts),
        "validation": {
            "raw_or_text_hash_failures": raw_or_text_hash_failures,
            "chunk_slice_failures": chunk_slice_failures,
            "chunk_coverage_failures": chunk_coverage_failures,
            "reports_with_full_coverage": len(rows),
        },
        "manual_chunk_review_sample": len(qa_rows),
        "important_note": (
            "All offsets are absolute character offsets in the immutable reconstructed "
            "document-text representation. Every chunk is validated as an exact "
            "text[start:end] slice and adjacent chunks are checked for zero gaps."
        ),
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK2_CHUNKING_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")


if __name__ == "__main__":
    main()
