from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

import pymupdf
import yaml


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def extract_text(raw: bytes, sep: str):
    doc = pymupdf.open(stream=raw)
    try:
        fmt = str((doc.metadata or {}).get("format", "") or "")
        if not bool(getattr(doc, "is_pdf", False)) and not fmt.upper().startswith("PDF"):
            raise RuntimeError(f"Document not recognized as PDF: {fmt!r}")

        parts, offsets = [], []
        cursor = 0
        for page_no, page in enumerate(doc, start=1):
            if page_no > 1:
                parts.append(sep)
                cursor += len(sep)
            page_text = page.get_text("text", sort=False) or ""
            start = cursor
            parts.append(page_text)
            cursor += len(page_text)
            offsets.append({
                "page_number": page_no,
                "start_offset": start,
                "end_offset": cursor,
                "page_text_chars": len(page_text),
                "page_non_whitespace_chars": sum(not c.isspace() for c in page_text),
            })
        return "".join(parts), offsets, len(doc)
    finally:
        doc.close()


def classify_quality(page_count: int, non_ws: int, cfg: dict):
    min_total = int(cfg["min_total_non_whitespace_chars"])
    sparse_pages_min = int(cfg["sparse_pages_min"])
    min_per_page = float(cfg["min_non_whitespace_chars_per_page"])

    if non_ws < min_total:
        return "REVIEW_REQUIRED_LOW_TEXT", f"non_whitespace_chars={non_ws} < {min_total}"

    if page_count >= sparse_pages_min:
        per_page = non_ws / page_count if page_count else 0
        if per_page < min_per_page:
            return (
                "REVIEW_REQUIRED_SPARSE_TEXT",
                f"non_whitespace_chars_per_page={per_page:.2f} < {min_per_page}",
            )

    return "EXTRACTED_OK", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    input_csv = Path(cfg["paths"]["successful_downloads_csv"])
    out_dir = Path(cfg["paths"]["output_dir"])
    text_dir = out_dir / "text"
    out_dir.mkdir(parents=True, exist_ok=True)
    text_dir.mkdir(parents=True, exist_ok=True)

    rows = read_csv(input_csv)
    expected = int(cfg["validation"]["expected_verified_reports"])
    if len(rows) != expected:
        raise SystemExit(f"Expected {expected} verified reports, found {len(rows)}.")

    allowed = {"DOWNLOADED_VERIFIED", "EXISTING_VERIFIED"}
    for i, row in enumerate(rows, start=1):
        if (row.get("status") or "").strip() not in allowed:
            raise SystemExit(f"Unexpected download status at row {i}: {row.get('status')!r}")

    sep = cfg["extraction"]["page_separator"]
    qcfg = cfg["quality"]

    manifest, page_rows, manual_rows = [], [], []
    status_counts = Counter()
    chars_list, non_ws_list, words_list, pages_list = [], [], [], []
    raw_sha1_failures = 0
    offset_validation_failures = 0
    extraction_failures = 0

    for idx, row in enumerate(rows, start=1):
        sha1 = (row.get("sha1") or "").strip().lower()
        raw_path = Path((row.get("local_raw_path") or "").strip())
        base = {
            "selection_rank": row.get("selection_rank", ""),
            "sha1": sha1,
            "published": row.get("published", ""),
            "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
            "title_from_readme": row.get("title_from_readme", ""),
            "repo_file_path": row.get("repo_file_path", ""),
            "local_raw_path": str(raw_path),
        }

        try:
            raw = raw_path.read_bytes()
            actual_sha1 = sha1_bytes(raw)
            if actual_sha1 != sha1:
                raw_sha1_failures += 1
                raise RuntimeError(f"Raw SHA-1 mismatch: expected {sha1}, got {actual_sha1}")

            text, offsets, page_count = extract_text(raw, sep)
            text_chars = len(text)
            non_ws = sum(not c.isspace() for c in text)
            word_count = len(text.split())
            text_sha256 = sha256_text(text)

            for p in offsets:
                if int(p["end_offset"]) - int(p["start_offset"]) != int(p["page_text_chars"]):
                    offset_validation_failures += 1
                    raise RuntimeError(f"Page offset validation failed for page {p['page_number']}")

            status, reason = classify_quality(page_count, non_ws, qcfg)
            text_path = text_dir / f"{sha1}.txt"
            text_path.write_text(text, encoding="utf-8")

            status_counts[status] += 1
            chars_list.append(text_chars)
            non_ws_list.append(non_ws)
            words_list.append(word_count)
            pages_list.append(page_count)

            manifest.append({
                **base,
                "actual_raw_sha1": actual_sha1,
                "text_path": str(text_path),
                "text_sha256": text_sha256,
                "page_count": page_count,
                "text_chars": text_chars,
                "non_whitespace_chars": non_ws,
                "word_count": word_count,
                "non_whitespace_chars_per_page": round(non_ws / page_count, 3) if page_count else 0,
                "quality_status": status,
                "quality_reason": reason,
                "error": "",
            })

            for p in offsets:
                page_rows.append({"sha1": sha1, **p})

            if status != "EXTRACTED_OK":
                manual_rows.append({
                    "sha1": sha1,
                    "published": row.get("published", ""),
                    "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                    "title_from_readme": row.get("title_from_readme", ""),
                    "page_count": page_count,
                    "non_whitespace_chars": non_ws,
                    "word_count": word_count,
                    "quality_status": status,
                    "quality_reason": reason,
                    "local_raw_path": str(raw_path),
                    "text_path": str(text_path),
                    "human_usable": "",
                    "human_reason": "",
                })

            print(f"[{idx:03d}/{len(rows):03d}] {status} pages={page_count} chars={text_chars} sha1={sha1}")

        except Exception as exc:
            extraction_failures += 1
            status_counts["EXTRACTION_ERROR"] += 1
            manifest.append({
                **base,
                "actual_raw_sha1": "",
                "text_path": "",
                "text_sha256": "",
                "page_count": "",
                "text_chars": "",
                "non_whitespace_chars": "",
                "word_count": "",
                "non_whitespace_chars_per_page": "",
                "quality_status": "EXTRACTION_ERROR",
                "quality_reason": "",
                "error": f"{type(exc).__name__}: {exc}",
            })
            manual_rows.append({
                "sha1": sha1,
                "published": row.get("published", ""),
                "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                "title_from_readme": row.get("title_from_readme", ""),
                "page_count": "",
                "non_whitespace_chars": "",
                "word_count": "",
                "quality_status": "EXTRACTION_ERROR",
                "quality_reason": "",
                "local_raw_path": str(raw_path),
                "text_path": "",
                "human_usable": "",
                "human_reason": f"{type(exc).__name__}: {exc}",
            })
            print(f"[{idx:03d}/{len(rows):03d}] EXTRACTION_ERROR sha1={sha1}: {type(exc).__name__}: {exc}")

    write_csv(
        out_dir / "cybermonitor_text_manifest.csv",
        manifest,
        [
            "selection_rank", "sha1", "published", "vendor_raw_from_readme",
            "title_from_readme", "repo_file_path", "local_raw_path", "actual_raw_sha1",
            "text_path", "text_sha256", "page_count", "text_chars",
            "non_whitespace_chars", "word_count", "non_whitespace_chars_per_page",
            "quality_status", "quality_reason", "error",
        ],
    )

    write_csv(
        out_dir / "cybermonitor_page_offsets.csv",
        page_rows,
        [
            "sha1", "page_number", "start_offset", "end_offset",
            "page_text_chars", "page_non_whitespace_chars",
        ],
    )

    write_csv(
        out_dir / "manual_text_quality_review.csv",
        manual_rows,
        [
            "sha1", "published", "vendor_raw_from_readme", "title_from_readme",
            "page_count", "non_whitespace_chars", "word_count", "quality_status",
            "quality_reason", "local_raw_path", "text_path", "human_usable",
            "human_reason",
        ],
    )

    review_required = (
        status_counts["REVIEW_REQUIRED_LOW_TEXT"]
        + status_counts["REVIEW_REQUIRED_SPARSE_TEXT"]
        + status_counts["EXTRACTION_ERROR"]
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": cfg["experiment"]["seed"],
        "input_verified_reports": len(rows),
        "status_counts": dict(status_counts),
        "extracted_ok": status_counts["EXTRACTED_OK"],
        "review_required_total": review_required,
        "raw_sha1_failures": raw_sha1_failures,
        "offset_validation_failures": offset_validation_failures,
        "extraction_failures": extraction_failures,
        "quality_thresholds": qcfg,
        "descriptive_stats_successfully_extracted": {
            "page_count_median": statistics.median(pages_list) if pages_list else None,
            "page_count_min": min(pages_list) if pages_list else None,
            "page_count_max": max(pages_list) if pages_list else None,
            "text_chars_median": statistics.median(chars_list) if chars_list else None,
            "non_whitespace_chars_median": statistics.median(non_ws_list) if non_ws_list else None,
            "word_count_median": statistics.median(words_list) if words_list else None,
        },
        "important_note": (
            "No OCR is performed automatically. Flagged low/sparse-text or extraction-error "
            "documents are written to manual_text_quality_review.csv. Raw PDFs are reverified "
            "by SHA-1 and text snapshots receive SHA-256 provenance."
        ),
    }

    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("\nWEEK1_CYBERMONITOR_TEXT_EXTRACT_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out_dir}")
    print("\nNEXT_ACTION: inspect manual_text_quality_review.csv if review_required_total > 0.")


if __name__ == "__main__":
    main()
