from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import random
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf
import yaml
from iocsearcher.searcher import Searcher


SELECTED_IOC_TYPES_DEFAULT = {
    "url",
    "fqdn",
    "ip4",
    "ip6",
    "ip4Net",
    "md5",
    "sha1",
    "sha256",
    "email",
    "cve",
    "onionAddress",
    "packageName",
    "ttp",
    "registry",
    "arn",
}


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


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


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


def decode_panza(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="strict"), "utf-8-sig"
    try:
        return raw.decode("utf-8", errors="strict"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def reconstruct_pdf_text(raw: bytes) -> tuple[str, int, int]:
    """
    Reproduce the exact final expanded-corpus text representation:
      - PyMuPDF open on raw verified bytes
      - page.get_text("text", sort=False)
      - separator \n\f\n
    Returns text, page_count, PDF marker offset.
    """
    pdf_marker_offset = raw.find(b"%PDF-")
    try:
        doc = pymupdf.open(stream=raw)
    except Exception as exc:
        raise RuntimeError(
            f"PyMuPDF cannot open document: {type(exc).__name__}: {exc}; "
            f"PDF marker offset={pdf_marker_offset}"
        )

    try:
        metadata_format = (doc.metadata or {}).get("format", "")
        if not bool(getattr(doc, "is_pdf", False)) and not str(metadata_format).upper().startswith("PDF"):
            raise RuntimeError(
                f"PyMuPDF did not recognize the document as PDF: format={metadata_format!r}"
            )

        parts: list[str] = []
        separator = "\n\f\n"
        for page_no, page in enumerate(doc, start=1):
            text = page.get_text("text", sort=False) or ""
            if page_no > 1:
                parts.append(separator)
            parts.append(text)
        return "".join(parts), len(doc), pdf_marker_offset
    finally:
        doc.close()


def reconstruct_text(row: dict, panza_zip: zipfile.ZipFile) -> tuple[str, dict]:
    """
    Reconstruct from immutable raw sources only.
    Never reopen previous text snapshots.

    Supported collections:
      - Panza: ZIP member, SHA-256 verified
      - APTnotes: raw PDF, SHA-1 verified
      - CyberMonitor: raw PDF, SHA-1 verified

    The reconstructed UTF-8 text SHA-256 must match source_text_sha256 from the
    authoritative 988-report final manifest.
    """
    collection = (row.get("collection") or "").strip().casefold()
    report_id = (row.get("canonical_input_id") or "").strip()
    expected_text_sha256 = (row.get("source_text_sha256") or "").strip().lower()

    if collection == "panza":
        archive_path = (row.get("source_archive_path") or "").replace("\\", "/")
        if not archive_path:
            raise RuntimeError("Panza row has empty source_archive_path.")

        raw = panza_zip.read(archive_path)

        expected_raw_sha256 = (row.get("source_document_sha256") or "").strip().lower()
        actual_raw_sha256 = sha256_bytes(raw)
        if expected_raw_sha256 and actual_raw_sha256 != expected_raw_sha256:
            raise RuntimeError(
                f"Panza raw SHA-256 mismatch for {report_id}: "
                f"expected {expected_raw_sha256}, got {actual_raw_sha256}"
            )

        text, encoding = decode_panza(raw)
        details = {
            "reconstruction_method": f"panza_zip_{encoding}",
            "page_count": "",
            "pdf_marker_offset": "",
        }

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

        text, page_count, marker_offset = reconstruct_pdf_text(raw)
        details = {
            "reconstruction_method": f"{collection}_raw_pdf_pymupdf",
            "page_count": page_count,
            "pdf_marker_offset": marker_offset,
        }

    else:
        raise RuntimeError(f"Unsupported collection: {collection!r}")

    actual_text_sha256 = sha256_bytes(text.encode("utf-8"))
    if expected_text_sha256 and actual_text_sha256 != expected_text_sha256:
        raise RuntimeError(
            f"Reconstructed text SHA-256 mismatch for {report_id}: "
            f"expected {expected_text_sha256}, got {actual_text_sha256}"
        )

    details["text_sha256"] = actual_text_sha256
    return text, details


def search_all_matches(searcher: Searcher, text: str):
    """
    Prefer iocsearcher >= 3.x search_matches. Fall back to the older search_raw API.
    Normalize the result to dicts with name/value/raw/start/defanged.
    """
    if hasattr(searcher, "search_matches"):
        matches = searcher.search_matches(text)
        normalized = []
        for m in matches:
            normalized.append({
                "ioc_type": m.name,
                "normalized_value": m.value,
                "raw_value": m.raw_value,
                "start_offset": int(m.start_offset),
                "defanged": bool(getattr(m, "defanged", m.raw_value != m.value)),
            })
        return normalized, "search_matches"

    if hasattr(searcher, "search_raw"):
        matches = searcher.search_raw(text)
        normalized = []
        for item in matches:
            name, value, start, raw = item[:4]
            normalized.append({
                "ioc_type": name,
                "normalized_value": value,
                "raw_value": raw,
                "start_offset": int(start),
                "defanged": raw != value,
            })
        return normalized, "search_raw_compat"

    raise RuntimeError("Installed iocsearcher exposes neither search_matches nor search_raw.")


def context_slice(text: str, start: int, end: int, radius: int) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    return text[left:right].replace("\r", "\\r").replace("\n", "\\n")


def stratified_smoke(rows: list[dict], limit: int, seed: int) -> list[dict]:
    if limit is None or limit >= len(rows):
        return rows

    rng = random.Random(seed)
    by_collection = defaultdict(list)
    for r in rows:
        by_collection[r.get("collection", "unknown")].append(r)

    for group in by_collection.values():
        rng.shuffle(group)

    collections = sorted(by_collection)
    selected = []
    while len(selected) < limit:
        progressed = False
        for c in collections:
            if by_collection[c] and len(selected) < limit:
                selected.append(by_collection[c].pop())
                progressed = True
        if not progressed:
            break
    return selected


def make_manual_review_sample(matches: list[dict], sample_size: int, seed: int) -> list[dict]:
    if not matches:
        return []

    rng = random.Random(seed)
    by_type = defaultdict(list)
    for row in matches:
        by_type[row["ioc_type"]].append(row)

    for group in by_type.values():
        rng.shuffle(group)

    types = sorted(by_type)
    sample = []
    seen_ids = set()

    # Round-robin across types first, to avoid a sample made only of domains/URLs.
    while len(sample) < min(sample_size, len(matches)):
        progressed = False
        for t in types:
            while by_type[t]:
                candidate = by_type[t].pop()
                key = candidate["match_id"]
                if key not in seen_ids:
                    sample.append(candidate)
                    seen_ids.add(key)
                    progressed = True
                    break
            if len(sample) >= sample_size:
                break
        if not progressed:
            break

    review = []
    for row in sample:
        review.append({
            **row,
            "is_correct_type": "",
            "is_correct_value": "",
            "is_relevant_cti_observable": "",
            "notes": "",
        })
    return review


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    seed = int(cfg["experiment"]["seed"])
    manifest_path = Path(cfg["paths"]["final_manifest"])
    panza_zip_path = Path(cfg["paths"]["panza_zip"])
    output_dir = Path(cfg["paths"]["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = read_csv(manifest_path)
    expected_count = int(cfg["validation"]["expected_manifest_reports"])
    if len(rows) != expected_count:
        raise SystemExit(
            f"Final manifest count mismatch: expected {expected_count}, found {len(rows)}."
        )

    limit = cfg["run"].get("report_limit")
    if limit is not None:
        rows_to_process = stratified_smoke(rows, int(limit), seed)
    else:
        rows_to_process = rows

    selected_types = set(cfg["ioc"].get("selected_types") or SELECTED_IOC_TYPES_DEFAULT)
    context_radius = int(cfg["ioc"]["context_radius_chars"])

    searcher = Searcher()
    iocsearcher_version = importlib.metadata.version("iocsearcher")

    match_rows = []
    report_rows = []
    all_type_counts = Counter()
    selected_type_counts = Counter()
    reconstruction_counts = Counter()
    offset_failures = 0
    api_mode_counts = Counter()

    with zipfile.ZipFile(panza_zip_path, "r") as panza_zip:
        for idx, row in enumerate(rows_to_process, start=1):
            report_id = row["canonical_input_id"]
            text, reconstruction = reconstruct_text(row, panza_zip)
            reconstruction_counts[reconstruction["reconstruction_method"]] += 1

            raw_matches, api_mode = search_all_matches(searcher, text)
            api_mode_counts[api_mode] += 1

            report_selected = 0
            for match in raw_matches:
                all_type_counts[match["ioc_type"]] += 1
                if match["ioc_type"] not in selected_types:
                    continue

                start = int(match["start_offset"])
                raw_value = str(match["raw_value"])
                end = start + len(raw_value)
                slice_ok = 0 <= start <= end <= len(text) and text[start:end] == raw_value

                if not slice_ok:
                    offset_failures += 1

                report_selected += 1
                selected_type_counts[match["ioc_type"]] += 1
                match_rows.append({
                    "match_id": "",  # assigned after deterministic sort
                    "report_id": report_id,
                    "collection": row["collection"],
                    "publisher": row.get("publisher_raw", ""),
                    "date": row.get("date", ""),
                    "title": row.get("title", ""),
                    "ioc_type": match["ioc_type"],
                    "normalized_value": match["normalized_value"],
                    "raw_value": raw_value,
                    "defanged": "YES" if match["defanged"] else "NO",
                    "start_offset": start,
                    "end_offset": end,
                    "offset_validation": "PASS" if slice_ok else "FAIL",
                    "context": context_slice(text, start, end, context_radius),
                    "text_sha256": reconstruction["text_sha256"],
                })

            report_rows.append({
                "report_id": report_id,
                "collection": row["collection"],
                "publisher": row.get("publisher_raw", ""),
                "date": row.get("date", ""),
                "title": row.get("title", ""),
                "characters": len(text),
                "all_iocsearcher_matches": len(raw_matches),
                "selected_cti_matches": report_selected,
                "reconstruction_method": reconstruction["reconstruction_method"],
                "text_sha256": reconstruction["text_sha256"],
            })
            print(
                f"[{idx:03d}/{len(rows_to_process):03d}] "
                f"{report_id} selected_matches={report_selected}"
            )

    match_rows.sort(
        key=lambda r: (
            r["report_id"],
            int(r["start_offset"]),
            r["ioc_type"],
            str(r["normalized_value"]),
        )
    )
    for i, row in enumerate(match_rows, start=1):
        row["match_id"] = f"iocm-{i:07d}"

    match_fields = [
        "match_id", "report_id", "collection", "publisher", "date", "title",
        "ioc_type", "normalized_value", "raw_value", "defanged",
        "start_offset", "end_offset", "offset_validation", "context", "text_sha256",
    ]
    write_csv(output_dir / "ioc_matches.csv", match_rows, match_fields)

    # One row per normalized type/value pair, with cross-report/vendor counts.
    grouped = defaultdict(list)
    for row in match_rows:
        grouped[(row["ioc_type"], str(row["normalized_value"]))].append(row)

    unique_rows = []
    for (ioc_type, value), group in sorted(grouped.items()):
        unique_rows.append({
            "ioc_type": ioc_type,
            "normalized_value": value,
            "occurrences": len(group),
            "distinct_reports": len({r["report_id"] for r in group}),
            "distinct_publishers": len({r["publisher"] for r in group if r["publisher"]}),
            "reports": ";".join(sorted({r["report_id"] for r in group})),
            "publishers": ";".join(sorted({r["publisher"] for r in group if r["publisher"]})),
            "defanged_occurrences": sum(1 for r in group if r["defanged"] == "YES"),
        })
    write_csv(
        output_dir / "ioc_unique_values.csv",
        unique_rows,
        [
            "ioc_type", "normalized_value", "occurrences", "distinct_reports",
            "distinct_publishers", "reports", "publishers", "defanged_occurrences",
        ],
    )

    type_rows = [
        {"ioc_type": t, "occurrences": c}
        for t, c in selected_type_counts.most_common()
    ]
    write_csv(output_dir / "ioc_type_counts.csv", type_rows, ["ioc_type", "occurrences"])

    write_csv(
        output_dir / "report_ioc_counts.csv",
        report_rows,
        [
            "report_id", "collection", "publisher", "date", "title", "characters",
            "all_iocsearcher_matches", "selected_cti_matches",
            "reconstruction_method", "text_sha256",
        ],
    )

    review_rows = make_manual_review_sample(
        match_rows,
        int(cfg["manual_review"]["sample_size"]),
        seed,
    )
    write_csv(
        output_dir / "manual_ioc_review_30.csv",
        review_rows,
        match_fields
        + ["is_correct_type", "is_correct_value", "is_relevant_cti_observable", "notes"],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "config": str(cfg_path),
        "final_manifest_reports": len(rows),
        "reports_processed": len(rows_to_process),
        "run_mode": "SMOKE" if limit is not None else "FULL",
        "iocsearcher_version": iocsearcher_version,
        "iocsearcher_api_modes": dict(api_mode_counts),
        "pymupdf_version": pymupdf.VersionBind,
        "selected_ioc_types": sorted(selected_types),
        "total_iocsearcher_matches_all_types": sum(all_type_counts.values()),
        "selected_cti_observable_occurrences": len(match_rows),
        "unique_selected_type_value_pairs": len(unique_rows),
        "reports_with_at_least_one_selected_match": sum(
            1 for r in report_rows if int(r["selected_cti_matches"]) > 0
        ),
        "offset_validation_failures": offset_failures,
        "selected_type_counts": dict(selected_type_counts),
        "all_iocsearcher_type_counts": dict(all_type_counts),
        "reconstruction_counts": dict(reconstruction_counts),
        "manual_review_sample_size": len(review_rows),
        "important_notes": [
            "This is deterministic pre-extraction on the final 988-report corpus before any LLM.",
            "Offsets refer to the exact text representation frozen by expanded global dedup V2.",
            "iocsearcher extracts syntactic indicators/cyber observables and does not by itself prove maliciousness.",
            "Overlapping matches of different types are retained (e.g. FQDN inside a URL).",
        ],
    }
    write_json(output_dir / "summary.json", summary)

    print("\nWEEK1_EXPANDED_IOC_EXTRACTION_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")


if __name__ == "__main__":
    main()
