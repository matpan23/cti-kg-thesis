from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import fitz
import yaml


def load_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_pdf_by_magic(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


def sanitize(value: str, max_len: int = 90) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (value or "").strip())
    value = re.sub(r"\s+", " ", value).strip(" .")
    return (value or "unnamed")[:max_len]


def extract_pdf_text(pdf_path: Path):
    doc = fitz.open(pdf_path)
    sep = "\n\f\n"
    parts = []
    offset = 0
    page_rows = []
    diag_rows = []

    for pno, page in enumerate(doc, start=1):
        txt = page.get_text("text", sort=False) or ""
        if pno > 1:
            parts.append(sep)
            offset += len(sep)

        start = offset
        parts.append(txt)
        offset += len(txt)
        end = offset

        images = page.get_images(full=True)
        page_rows.append({
            "page_number": pno,
            "start_offset": start,
            "end_offset": end,
            "characters": len(txt),
            "non_whitespace_characters": len(re.sub(r"\s", "", txt)),
        })
        diag_rows.append({
            "page_number": pno,
            "characters": len(txt),
            "non_whitespace_characters": len(re.sub(r"\s", "", txt)),
            "embedded_images": len(images),
        })

    count = len(doc)
    doc.close()
    return "".join(parts), page_rows, diag_rows, count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    review_csv = Path(cfg["paths"]["manual_review_csv"])
    out_dir = Path(cfg["paths"]["output_dir"])
    text_dir = Path(cfg["paths"]["text_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    text_dir.mkdir(parents=True, exist_ok=True)

    min_chars = int(cfg["quality"]["minimum_text_characters"])
    min_non_ws = int(cfg["quality"]["minimum_non_whitespace_characters"])

    rows = load_csv(review_csv)
    repaired = []
    diagnostics = []
    page_offsets = []
    counts = Counter()

    for row in rows:
        src = Path((row.get("source_file") or "").strip())
        sha1 = (row.get("document_sha1") or "").strip()
        rank = int(row.get("representative_selection_rank") or 0)
        status = (row.get("status") or "").strip()

        result = {
            "document_sha1": sha1,
            "representative_selection_rank": rank,
            "representative_title": row.get("representative_title", ""),
            "representative_source": row.get("representative_source", ""),
            "source_file": src.as_posix(),
            "original_status": status,
            "magic_pdf": "YES" if is_pdf_by_magic(src) else "NO",
            "page_count": "",
            "characters": "",
            "non_whitespace_characters": "",
            "text_sha256": "",
            "text_path": "",
            "repair_status": "",
            "error": "",
        }

        if not src.exists():
            result["repair_status"] = "FAILED"
            result["error"] = "source file missing"
            repaired.append(result)
            counts["FAILED"] += 1
            continue

        # Unsupported-format rows: trust file signature, not filename suffix.
        if status == "UNSUPPORTED_FORMAT":
            if not is_pdf_by_magic(src):
                result["repair_status"] = "NOT_PDF_BY_MAGIC"
                repaired.append(result)
                counts["NOT_PDF_BY_MAGIC"] += 1
                continue

            try:
                text, pages, diag, page_count = extract_pdf_text(src)
                non_ws = len(re.sub(r"\s", "", text))
                year = src.parent.name
                out_year = text_dir / sanitize(year)
                out_year.mkdir(parents=True, exist_ok=True)
                out_path = out_year / f"{rank:04d}__{sha1[:12]}__recovered_magic_pdf.txt"
                data = text.encode("utf-8")
                out_path.write_bytes(data)

                qstatus = (
                    "REPAIRED_EXTRACTED_OK"
                    if len(text) >= min_chars and non_ws >= min_non_ws
                    else "REPAIRED_LOW_TEXT"
                )

                result.update({
                    "page_count": page_count,
                    "characters": len(text),
                    "non_whitespace_characters": non_ws,
                    "text_sha256": sha256_bytes(data),
                    "text_path": out_path.as_posix(),
                    "repair_status": qstatus,
                })
                counts[qstatus] += 1

                for p in pages:
                    page_offsets.append({
                        "document_sha1": sha1,
                        "text_path": out_path.as_posix(),
                        **p,
                    })
                for d in diag:
                    diagnostics.append({
                        "document_sha1": sha1,
                        "selection_rank": rank,
                        "title": row.get("representative_title", ""),
                        "original_status": status,
                        **d,
                    })
            except Exception as exc:
                result["repair_status"] = "FAILED"
                result["error"] = f"{type(exc).__name__}: {exc}"
                counts["FAILED"] += 1

        elif status == "REVIEW_REQUIRED_LOW_TEXT":
            # Diagnose only. No OCR in this step.
            try:
                text, pages, diag, page_count = extract_pdf_text(src)
                non_ws = len(re.sub(r"\s", "", text))
                result.update({
                    "page_count": page_count,
                    "characters": len(text),
                    "non_whitespace_characters": non_ws,
                    "repair_status": "OCR_REVIEW_REQUIRED",
                })
                counts["OCR_REVIEW_REQUIRED"] += 1
                for d in diag:
                    diagnostics.append({
                        "document_sha1": sha1,
                        "selection_rank": rank,
                        "title": row.get("representative_title", ""),
                        "original_status": status,
                        **d,
                    })
            except Exception as exc:
                result["repair_status"] = "FAILED"
                result["error"] = f"{type(exc).__name__}: {exc}"
                counts["FAILED"] += 1
        else:
            result["repair_status"] = "SKIPPED_UNEXPECTED_STATUS"
            counts["SKIPPED_UNEXPECTED_STATUS"] += 1

        repaired.append(result)

    fields = [
        "document_sha1", "representative_selection_rank", "representative_title",
        "representative_source", "source_file", "original_status", "magic_pdf",
        "page_count", "characters", "non_whitespace_characters",
        "text_sha256", "text_path", "repair_status", "error",
    ]
    write_csv(out_dir / "repair_manifest.csv", repaired, fields)

    write_csv(
        out_dir / "page_diagnostics.csv",
        diagnostics,
        [
            "document_sha1", "selection_rank", "title", "original_status",
            "page_number", "characters", "non_whitespace_characters", "embedded_images",
        ],
    )

    write_csv(
        out_dir / "recovered_page_offsets.csv",
        page_offsets,
        [
            "document_sha1", "text_path", "page_number", "start_offset",
            "end_offset", "characters", "non_whitespace_characters",
        ],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "input_problem_documents": len(rows),
        "status_counts": dict(counts),
        "ocr_used": False,
        "important_note": (
            "Files ending in .0 are checked by PDF magic bytes (%PDF-) instead of filename extension. "
            "The low-text PDF is diagnosed only; OCR is intentionally deferred."
        ),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("WEEK1_APTNOTES_TEXT_REPAIR_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Outputs written to: {out_dir}")


if __name__ == "__main__":
    main()
