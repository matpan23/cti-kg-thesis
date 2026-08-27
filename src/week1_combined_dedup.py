from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import yaml
import pymupdf
from datasketch import MinHash


TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._:/-][a-z0-9]+)*", re.IGNORECASE)
VALID_NEAR_DECISIONS = {"DUPLICATE", "NOT_DUPLICATE", "UNCERTAIN"}
VALID_HUMAN_USABLE = {"YES", "NO"}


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


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def decode_text(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="strict"), "utf-8-sig"
    try:
        return raw.decode("utf-8", errors="strict"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    return TOKEN_RE.findall(text)


def make_shingles(tokens: list[str], k: int) -> set[str]:
    if not tokens:
        return set()
    if len(tokens) < k:
        return {" ".join(tokens)}
    return {" ".join(tokens[i:i+k]) for i in range(len(tokens) - k + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a) + len(b) - inter
    return inter / union if union else 0.0


def containment(a: set[str], b: set[str]) -> tuple[float, float]:
    if not a or not b:
        return 0.0, 0.0
    inter = len(a & b)
    return inter / len(a), inter / len(b)


def make_minhash(shingle_set: set[str], num_perm: int, seed: int) -> MinHash:
    mh = MinHash(num_perm=num_perm, seed=seed)
    # update_batch is materially faster than calling update() one shingle at a time.
    values = [s.encode("utf-8") for s in sorted(shingle_set)]
    if values:
        mh.update_batch(values)
    return mh


def parse_iso_date(value: str) -> tuple[int, int, int]:
    value = (value or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", value)
    if not m:
        return (9999, 12, 31)
    return tuple(map(int, m.groups()))


def choose_panza_near_keep(row: dict) -> tuple[str, str]:
    a = (
        parse_iso_date(row.get("date_a", "")),
        row.get("archive_path_a", ""),
        row.get("report_id_a", ""),
    )
    b = (
        parse_iso_date(row.get("date_b", "")),
        row.get("archive_path_b", ""),
        row.get("report_id_b", ""),
    )
    if a <= b:
        return row["report_id_a"], row["report_id_b"]
    return row["report_id_b"], row["report_id_a"]


def clean_panza_manifest(exact_manifest: list[dict], near_review: list[dict]) -> tuple[list[dict], list[dict]]:
    valid_ids = {r["report_id"] for r in exact_manifest}
    excluded: set[str] = set()
    log: list[dict] = []

    for i, row in enumerate(near_review, start=1):
        decision = (row.get("human_decision") or "").strip().upper()
        if not decision:
            raise SystemExit(
                f"Panza near-duplicate review row {i} is incomplete. "
                "Fill human_decision before combined deduplication."
            )
        if decision not in VALID_NEAR_DECISIONS:
            raise SystemExit(f"Unsupported Panza human_decision at row {i}: {decision}")

        a, b = row.get("report_id_a", ""), row.get("report_id_b", "")
        if a not in valid_ids or b not in valid_ids:
            raise SystemExit(f"Panza review row {i} references an unknown report.")

        kept = excluded_id = ""
        if decision == "DUPLICATE":
            kept, excluded_id = choose_panza_near_keep(row)
            excluded.add(excluded_id)

        log.append({
            "report_id_a": a,
            "report_id_b": b,
            "human_decision": decision,
            "kept_report_id": kept,
            "excluded_report_id": excluded_id,
            "policy": "earliest_path_date_then_archive_path" if decision == "DUPLICATE" else "keep_both",
            "notes": row.get("notes", ""),
        })

    cleaned = [r for r in exact_manifest if r["report_id"] not in excluded]
    return cleaned, log



def windows_extended_path(path: Path) -> str:
    """
    Return an extended-length absolute Windows path.

    This bypasses several Win32 path parsing edge cases while leaving
    non-Windows platforms unchanged.
    """
    absolute = path if path.is_absolute() else (Path.cwd() / path)
    absolute = absolute.resolve(strict=False)
    value = str(absolute)

    if os.name != "nt":
        return value

    if value.startswith("\\\\?\\"):
        return value
    if value.startswith("\\\\"):
        # UNC path: \\server\share -> \\?\UNC\server\share
        return "\\\\?\\UNC\\" + value.lstrip("\\")
    return "\\\\?\\" + value


def read_bytes_robust(path: Path) -> bytes:
    """
    Read a file using the normal Python path first and, on Windows path
    parsing errors, retry through the extended-length Win32 namespace.
    """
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



def reextract_pdf_text_bytes(raw_source_path: Path) -> bytes:
    """Reproduce the exact APTnotes Step C text representation from raw PDF bytes."""
    raw = read_bytes_robust(raw_source_path)
    if not raw.startswith(b"%PDF-"):
        raise OSError(f"Raw source is not PDF by magic bytes: {raw_source_path}")

    doc = fitz.open(stream=raw, filetype="pdf")
    parts = []
    separator = "\\n\\f\\n"
    try:
        for page_no, page in enumerate(doc, start=1):
            page_text = page.get_text("text", sort=False) or ""
            if page_no > 1:
                parts.append(separator)
            parts.append(page_text)
    finally:
        doc.close()
    return "".join(parts).encode("utf-8")


def locate_text_snapshot_by_hash(
    stored_path: Path,
    document_sha1: str,
    expected_text_sha256: str,
    raw_source_path: Path,
) -> tuple[Path, bytes, str]:
    """
    Resolve an APTnotes text snapshot without trusting the CSV path blindly.

    Resolution order:
      1. stored manifest path;
      2. same path through Windows extended-path handling;
      3. deterministic search under outputs/week1 for a filename containing
         the first 12 chars of the document SHA-1;
      4. deterministic re-extraction from the immutable raw PDF bytes.

    A candidate is accepted only if its SHA-256 matches the manifest value
    when that value is available.
    """
    errors = []

    # First attempt: exact stored path.
    try:
        data = read_bytes_robust(stored_path)
        actual = sha256_bytes(data)
        if expected_text_sha256 and actual != expected_text_sha256:
            raise RuntimeError(
                f"text SHA-256 mismatch at stored path: expected "
                f"{expected_text_sha256}, got {actual}"
            )
        return stored_path, data, "manifest_path"
    except Exception as exc:
        errors.append(f"stored_path={type(exc).__name__}: {exc}")

    # Fallback: find the immutable text snapshot by document hash prefix.
    hash_prefix = document_sha1[:12]
    search_root = Path("outputs/week1")
    candidates = []

    if search_root.exists():
        try:
            for candidate in search_root.rglob(f"*__{hash_prefix}__*.txt"):
                if candidate.is_file():
                    candidates.append(candidate)
        except OSError as exc:
            errors.append(f"hash_search={type(exc).__name__}: {exc}")

    # Prefer the original extraction tree, then repair tree, then any other match.
    def candidate_priority(p: Path):
        s = p.as_posix().lower()
        if "/aptnotes_text/text/" in s:
            return (0, s)
        if "/aptnotes_text_repair/text/" in s:
            return (1, s)
        return (2, s)

    for candidate in sorted(candidates, key=candidate_priority):
        try:
            data = read_bytes_robust(candidate)
            actual = sha256_bytes(data)
            if expected_text_sha256 and actual != expected_text_sha256:
                continue
            return candidate, data, "sha1_prefix_fallback"
        except OSError as exc:
            errors.append(f"{candidate}={type(exc).__name__}: {exc}")

    # Final fallback: reconstruct the exact Step C text bytes from the raw PDF.
    try:
        data = reextract_pdf_text_bytes(raw_source_path)
        actual = sha256_bytes(data)
        if expected_text_sha256 and actual != expected_text_sha256:
            raise RuntimeError(
                f"re-extracted text SHA-256 mismatch: expected "
                f"{expected_text_sha256}, got {actual}"
            )
        return raw_source_path, data, "raw_pdf_reextraction"
    except Exception as exc:
        errors.append(f"raw_reextract={type(exc).__name__}: {exc}")

    raise SystemExit(
        "Unable to recover APTnotes text snapshot for "
        f"{document_sha1}. Stored path: {stored_path}. Raw source: {raw_source_path}. "
        + " | ".join(errors)
    )


def extract_aptnotes_text_from_raw_pdf(
    raw_path: Path,
    expected_document_sha1: str,
) -> tuple[bytes, int, dict]:
    """
    Regenerate a text snapshot directly from immutable APTnotes raw bytes.

    IMPORTANT:
    Some historical APTnotes files contain harmless bytes before the PDF header.
    Example observed in the corpus:
        <html>...</html>%PDF-1.5...

    Therefore V5 does NOT require raw.startswith(b"%PDF-").
    The authoritative format test is whether PyMuPDF can open the verified bytes
    as a PDF document.

    Exact V5 text representation:
      - PyMuPDF page.get_text("text", sort=False)
      - page separator: "\n\f\n"
      - UTF-8 bytes
    """
    raw = read_bytes_robust(raw_path)

    actual_sha1 = hashlib.sha1(raw).hexdigest()
    expected = (expected_document_sha1 or "").strip().lower()
    if expected and actual_sha1 != expected:
        raise SystemExit(
            f"APTnotes raw SHA-1 mismatch for {raw_path}: "
            f"expected {expected}, got {actual_sha1}"
        )

    pdf_marker_offset = raw.find(b"%PDF-")

    try:
        # Let MuPDF inspect the actual byte stream. This accepts valid historical
        # PDFs that contain a short non-PDF prefix before the PDF header.
        doc = pymupdf.open(stream=raw)
    except Exception as exc:
        raise SystemExit(
            f"PyMuPDF cannot open APTnotes raw document {raw_path}: "
            f"{type(exc).__name__}: {exc}. "
            f"PDF marker offset={pdf_marker_offset}"
        )

    try:
        is_pdf = bool(getattr(doc, "is_pdf", False))
        metadata_format = (doc.metadata or {}).get("format", "")

        if not is_pdf and not str(metadata_format).upper().startswith("PDF"):
            raise SystemExit(
                f"APTnotes raw document opens in PyMuPDF but is not recognized as PDF: "
                f"{raw_path}; format={metadata_format!r}; marker_offset={pdf_marker_offset}"
            )

        parts: list[str] = []
        separator = "\n\f\n"

        for page_no, page in enumerate(doc, start=1):
            page_text = page.get_text("text", sort=False) or ""
            if page_no > 1:
                parts.append(separator)
            parts.append(page_text)

        page_count = len(doc)
    finally:
        doc.close()

    diagnostics = {
        "pdf_marker_offset": pdf_marker_offset,
        "has_prefix_before_pdf_header": pdf_marker_offset > 0,
        "pymupdf_recognized_pdf": True,
        "pymupdf_format": metadata_format,
    }

    return "".join(parts).encode("utf-8"), page_count, diagnostics


def build_aptnotes_usable(
    unique_manifest: list[dict],
    entry_manifest: list[dict],
    quality_review: list[dict],
    repair_manifest: list[dict],
    regenerated_dir: Path,
) -> tuple[list[dict], list[dict], dict]:
    """
    Build APTnotes usable text uniformly from the immutable raw PDFs.

    Previous Step C/repair text hashes are retained as audit information only.
    """
    review_by_sha1 = {}
    for row in quality_review:
        sha1 = (row.get("document_sha1") or "").strip().lower()
        human = (row.get("human_usable") or "").strip().upper()
        if human not in VALID_HUMAN_USABLE:
            raise SystemExit(
                f"APTnotes manual_text_quality_review.csv is incomplete for {sha1}: "
                f"human_usable={human!r}. Expected YES or NO."
            )
        review_by_sha1[sha1] = row

    repair_by_sha1 = {
        (r.get("document_sha1") or "").strip().lower(): r
        for r in repair_manifest
    }

    entry_by_sha1_rank = {}
    entries_by_sha1 = defaultdict(list)
    for row in entry_manifest:
        sha1 = (row.get("document_sha1") or "").strip().lower()
        entries_by_sha1[sha1].append(row)
        entry_by_sha1_rank[(sha1, str(row.get("selection_rank", "")))] = row

    regenerated_dir.mkdir(parents=True, exist_ok=True)

    usable = []
    exclusions = []
    audit = Counter()

    for row in unique_manifest:
        sha1 = (row.get("document_sha1") or "").strip().lower()
        status = (row.get("status") or "").strip()
        rep_rank = str(row.get("representative_selection_rank", ""))

        entry = entry_by_sha1_rank.get((sha1, rep_rank))
        if entry is None and entries_by_sha1.get(sha1):
            entry = sorted(
                entries_by_sha1[sha1],
                key=lambda r: int(r.get("selection_rank") or 999999),
            )[0]
        entry = entry or {}

        previous_text_sha256 = ""
        final_status = ""

        if status == "EXTRACTED_OK":
            previous_text_sha256 = (row.get("text_sha256") or "").strip().lower()
            final_status = "USABLE_REGENERATED_FROM_RAW"
        else:
            review = review_by_sha1.get(sha1)
            if review is None:
                raise SystemExit(
                    f"APTnotes problem document {sha1} has no row in "
                    "manual_text_quality_review.csv."
                )

            human = (review.get("human_usable") or "").strip().upper()
            if human == "NO":
                exclusions.append({
                    "document_sha1": sha1,
                    "representative_title": row.get("representative_title", ""),
                    "representative_source": row.get("representative_source", ""),
                    "original_status": status,
                    "human_usable": human,
                    "reason": review.get("notes", "") or "excluded by manual quality review",
                })
                audit["manual_quality_excluded"] += 1
                continue

            repair = repair_by_sha1.get(sha1)
            if repair is None:
                raise SystemExit(
                    f"APTnotes document {sha1} is marked human_usable=YES "
                    "but has no repair-manifest row."
                )

            repair_status = (repair.get("repair_status") or "").strip()
            if repair_status != "REPAIRED_EXTRACTED_OK":
                raise SystemExit(
                    f"APTnotes document {sha1} is marked usable but "
                    f"repair_status={repair_status!r}, not REPAIRED_EXTRACTED_OK."
                )

            previous_text_sha256 = (repair.get("text_sha256") or "").strip().lower()
            final_status = "USABLE_REGENERATED_FROM_RAW_AFTER_REPAIR_REVIEW"

        raw_path = Path((row.get("source_file") or "").strip())
        data, page_count, raw_pdf_diag = extract_aptnotes_text_from_raw_pdf(raw_path, sha1)
        current_sha256 = sha256_bytes(data)

        snapshot_path = regenerated_dir / f"{sha1}.txt"
        snapshot_path.write_bytes(data)

        if previous_text_sha256:
            if current_sha256 == previous_text_sha256:
                previous_hash_match = "YES"
                audit["previous_text_hash_match"] += 1
            else:
                previous_hash_match = "NO"
                audit["previous_text_hash_mismatch"] += 1
        else:
            previous_hash_match = "NOT_AVAILABLE"
            audit["previous_text_hash_not_available"] += 1

        if raw_pdf_diag["pdf_marker_offset"] == 0:
            audit["pdf_header_at_byte_0"] += 1
        elif raw_pdf_diag["pdf_marker_offset"] > 0:
            audit["pdf_with_prefix_before_header"] += 1
        else:
            audit["pdf_marker_not_found_but_opened_by_pymupdf"] += 1

        usable.append({
            "collection": "aptnotes",
            "collection_report_id": sha1,
            "canonical_input_id": f"AN:{sha1}",
            "publisher_raw": entry.get(
                "Source_raw", row.get("representative_source", "")
            ),
            "publisher_normalized": entry.get(
                "Source_canonical", row.get("representative_source", "")
            ),
            "date": entry.get("Date", ""),
            "year": entry.get("Year", ""),
            "title": entry.get("Title", row.get("representative_title", "")),
            "raw_locator": row.get("source_file", ""),
            "source_archive_path": "",
            "source_document_sha1": sha1,
            "source_document_sha256": "",
            "source_text_path": snapshot_path.as_posix(),
            "source_text_sha256": current_sha256,
            "input_status": final_status,
            "path_resolution": "uniform_raw_pdf_regeneration_v4",
            "page_count": page_count,
            "pdf_marker_offset": raw_pdf_diag["pdf_marker_offset"],
            "has_prefix_before_pdf_header": (
                "YES" if raw_pdf_diag["has_prefix_before_pdf_header"] else "NO"
            ),
            "pymupdf_format": raw_pdf_diag["pymupdf_format"],
            "previous_text_sha256": previous_text_sha256,
            "previous_text_sha256_match": previous_hash_match,

            # Internal-only field used by this process. It is intentionally omitted
            # from CSV manifests by extrasaction="ignore".
            "_text_for_similarity": data.decode("utf-8", errors="strict"),
        })
        audit["usable_regenerated"] += 1

    return usable, exclusions, dict(audit)


def representative_sort_key(row: dict) -> tuple:
    # If two snapshots are byte-identical, prefer APTnotes metadata because it has
    # curated title/source/date fields; provenance of every duplicate is still retained.
    collection_priority = {"aptnotes": 0, "panza": 1}
    return (
        collection_priority.get(row["collection"], 9),
        row.get("date", "") or "9999-99-99",
        row["canonical_input_id"],
    )


def safe_file_component(value: str, max_len: int = 80) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (value or "").strip())
    value = re.sub(r"\s+", " ", value).strip(" .")
    return (value or "unnamed")[:max_len]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    seed = int(cfg["experiment"]["seed"])
    paths = cfg["paths"]
    method = cfg["method"]
    thresholds = cfg["thresholds"]

    output_dir = Path(paths["output_dir"])
    snapshot_dir = output_dir / "text_snapshots"
    review_dir = output_dir / "review_pairs"
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    # -------------------------
    # 1. Reconstruct Panza = 95
    # -------------------------
    panza_zip = Path(paths["panza_zip"])
    panza_exact = read_csv(Path(paths["panza_exact_manifest"]))
    panza_review = read_csv(Path(paths["panza_near_review"]))
    panza_clean, panza_resolution_log = clean_panza_manifest(panza_exact, panza_review)

    panza_rows = []
    with zipfile.ZipFile(panza_zip, "r") as zf:
        names = set(zf.namelist())
        for row in panza_clean:
            archive_path = (row.get("archive_path") or "").replace("\\", "/")
            if archive_path not in names:
                raise SystemExit(f"Panza archive path missing from ZIP: {archive_path}")
            raw = zf.read(archive_path)

            expected_raw_sha = (row.get("sha256") or "").strip().lower()
            actual_raw_sha = sha256_bytes(raw)
            if expected_raw_sha and expected_raw_sha != actual_raw_sha:
                raise SystemExit(
                    f"Panza raw SHA-256 mismatch for {row['report_id']}: "
                    f"expected {expected_raw_sha}, got {actual_raw_sha}"
                )

            text, encoding = decode_text(raw)
            snapshot_bytes = text.encode("utf-8")
            snapshot_sha = sha256_bytes(snapshot_bytes)
            snapshot_path = snapshot_dir / "panza" / f"{row['report_id']}.txt"
            snapshot_path.parent.mkdir(parents=True, exist_ok=True)
            snapshot_path.write_bytes(snapshot_bytes)

            panza_rows.append({
                "collection": "panza",
                "collection_report_id": row["report_id"],
                "canonical_input_id": f"PZ:{row['report_id']}",
                "publisher_raw": row.get("vendor", ""),
                "publisher_normalized": row.get("vendor", "").strip().casefold(),
                "date": row.get("path_date", ""),
                "year": (row.get("path_date", "") or "")[:4],
                "title": row.get("title_candidate", ""),
                "raw_locator": f"{panza_zip.as_posix()}!{archive_path}",
                "source_archive_path": archive_path,
                "source_document_sha1": "",
                "source_document_sha256": actual_raw_sha,
                "source_text_path": snapshot_path.as_posix(),
                "source_text_sha256": snapshot_sha,
                "input_status": f"USABLE_PANZA_{encoding}",
                "path_resolution": "generated_combined_snapshot",
                "page_count": "",
                "pdf_marker_offset": "",
                "has_prefix_before_pdf_header": "NOT_APPLICABLE",
                "pymupdf_format": "",
                "previous_text_sha256": "",
                "previous_text_sha256_match": "NOT_APPLICABLE",

                # Internal-only field; not written to CSV.
                "_text_for_similarity": text,
            })

    # ----------------------------
    # 2. Reconstruct APTnotes = 258
    # ----------------------------
    apt_unique = read_csv(Path(paths["aptnotes_unique_manifest"]))
    apt_entries = read_csv(Path(paths["aptnotes_entry_manifest"]))
    apt_quality = read_csv(Path(paths["aptnotes_quality_review"]))
    apt_repair = read_csv(Path(paths["aptnotes_repair_manifest"]))

    apt_regenerated_dir = snapshot_dir / "aptnotes"
    apt_rows, apt_exclusions, apt_regeneration_audit = build_aptnotes_usable(
        apt_unique,
        apt_entries,
        apt_quality,
        apt_repair,
        apt_regenerated_dir,
    )

    combined = panza_rows + apt_rows

    # ------------------------------------
    # 3. Exact dedup on text snapshot bytes
    # ------------------------------------
    by_text_hash = defaultdict(list)
    for row in combined:
        by_text_hash[row["source_text_sha256"]].append(row)

    exact_groups = []
    exact_kept = []
    exact_dropped = []
    exact_group_id = 0

    for text_hash, rows in sorted(by_text_hash.items()):
        ordered = sorted(rows, key=representative_sort_key)
        representative = ordered[0]
        exact_kept.append(representative)

        if len(ordered) > 1:
            exact_group_id += 1
            group_id = f"combined-exact-{exact_group_id:03d}"
            exact_groups.append({
                "group_id": group_id,
                "text_sha256": text_hash,
                "count": len(ordered),
                "representative_id": representative["canonical_input_id"],
                "member_ids": ";".join(r["canonical_input_id"] for r in ordered),
                "collections": ";".join(sorted({r["collection"] for r in ordered})),
                "publishers": ";".join(sorted({r["publisher_raw"] for r in ordered})),
                "titles": " || ".join(r["title"].replace("\n", " ") for r in ordered),
            })
            for dropped in ordered[1:]:
                exact_dropped.append({
                    "group_id": group_id,
                    "text_sha256": text_hash,
                    "kept_id": representative["canonical_input_id"],
                    "excluded_id": dropped["canonical_input_id"],
                    "kept_collection": representative["collection"],
                    "excluded_collection": dropped["collection"],
                    "policy": "prefer_aptnotes_metadata_then_date_then_id",
                })

    exact_kept.sort(key=lambda r: r["canonical_input_id"])

    # ----------------------------------------
    # 4. Shingling + MinHash + exact Jaccard
    # ----------------------------------------
    k = int(method["shingle_size_words"])
    num_perm = int(method["num_minhash_permutations"])
    candidate_threshold = float(thresholds["candidate_jaccard"])
    likely_threshold = float(thresholds["likely_near_duplicate_jaccard"])
    strong_threshold = float(thresholds["strong_near_duplicate_jaccard"])

    docs = {}
    for row in exact_kept:
        text = row.get("_text_for_similarity")
        if text is None:
            raise SystemExit(
                f"Internal text cache missing for {row['canonical_input_id']}. "
                "V6 never reopens combined text snapshots during similarity computation."
            )

        tokens = normalize_tokens(text)
        shingle_set = make_shingles(tokens, k)
        docs[row["canonical_input_id"]] = {
            "row": row,
            "text": text,
            "characters": len(text),
            "tokens": len(tokens),
            "shingles": shingle_set,
            "minhash": make_minhash(shingle_set, num_perm, seed),
        }

    ids = sorted(docs)
    pair_rows = []
    all_scores = []

    for i, a_id in enumerate(ids):
        a = docs[a_id]
        for b_id in ids[i+1:]:
            b = docs[b_id]
            exact = jaccard(a["shingles"], b["shingles"])
            all_scores.append(exact)

            # Candidate generation is deliberately based on exact shingle Jaccard at this
            # corpus size. MinHash is still calculated and recorded as the scalable estimator.
            if exact < candidate_threshold:
                continue

            est = float(a["minhash"].jaccard(b["minhash"]))
            cont_a, cont_b = containment(a["shingles"], b["shingles"])

            if exact >= strong_threshold:
                classification = "STRONG_NEAR_DUPLICATE"
            elif exact >= likely_threshold:
                classification = "LIKELY_NEAR_DUPLICATE"
            else:
                classification = "CANDIDATE"

            ar, br = a["row"], b["row"]
            pair_id = f"pair-{len(pair_rows)+1:04d}"
            pair_rows.append({
                "pair_id": pair_id,
                "report_id_a": a_id,
                "collection_a": ar["collection"],
                "publisher_a": ar["publisher_raw"],
                "date_a": ar["date"],
                "title_a": ar["title"],
                "text_path_a": ar["source_text_path"],
                "characters_a": a["characters"],
                "report_id_b": b_id,
                "collection_b": br["collection"],
                "publisher_b": br["publisher_raw"],
                "date_b": br["date"],
                "title_b": br["title"],
                "text_path_b": br["source_text_path"],
                "characters_b": b["characters"],
                "minhash_similarity": round(est, 6),
                "exact_jaccard": round(exact, 6),
                "containment_a_in_b": round(cont_a, 6),
                "containment_b_in_a": round(cont_b, 6),
                "classification": classification,
            })

    pair_rows.sort(
        key=lambda r: (
            -float(r["exact_jaccard"]),
            -max(float(r["containment_a_in_b"]), float(r["containment_b_in_a"])),
            r["report_id_a"],
            r["report_id_b"],
        )
    )

    # Re-number after sorting, and create easy-to-open review text copies.
    manual_rows = []
    for idx, row in enumerate(pair_rows, start=1):
        row = dict(row)
        row["pair_id"] = f"pair-{idx:04d}"

        a_review = review_dir / f"{row['pair_id']}__A__{safe_file_component(row['report_id_a'])}.txt"
        b_review = review_dir / f"{row['pair_id']}__B__{safe_file_component(row['report_id_b'])}.txt"

        # Avoid reopening the combined snapshots on Windows. The exact text used
        # for similarity is already in memory, so review copies are materialized
        # directly from that same text.
        a_review.write_text(
            docs[row["report_id_a"]]["text"],
            encoding="utf-8",
            newline="",
        )
        b_review.write_text(
            docs[row["report_id_b"]]["text"],
            encoding="utf-8",
            newline="",
        )

        manual_rows.append({
            **row,
            "review_file_a": a_review.as_posix(),
            "review_file_b": b_review.as_posix(),
            "human_decision": "",
            "notes": "",
        })

    likely_pairs = [r for r in pair_rows if float(r["exact_jaccard"]) >= likely_threshold]
    strong_pairs = [r for r in pair_rows if float(r["exact_jaccard"]) >= strong_threshold]

    manifest_fields = [
        "collection", "collection_report_id", "canonical_input_id",
        "publisher_raw", "publisher_normalized", "date", "year", "title",
        "raw_locator", "source_archive_path", "source_document_sha1",
        "source_document_sha256", "source_text_path", "source_text_sha256",
        "input_status", "path_resolution", "page_count",
        "pdf_marker_offset", "has_prefix_before_pdf_header", "pymupdf_format",
        "previous_text_sha256", "previous_text_sha256_match",
    ]
    write_csv(output_dir / "combined_pre_exact_manifest.csv", combined, manifest_fields)
    write_csv(output_dir / "combined_exact_deduplicated_manifest.csv", exact_kept, manifest_fields)
    write_csv(
        output_dir / "panza_prior_duplicate_resolution_log.csv",
        panza_resolution_log,
        [
            "report_id_a", "report_id_b", "human_decision", "kept_report_id",
            "excluded_report_id", "policy", "notes",
        ],
    )
    write_csv(
        output_dir / "aptnotes_quality_exclusions.csv",
        apt_exclusions,
        [
            "document_sha1", "representative_title", "representative_source",
            "original_status", "human_usable", "reason",
        ],
    )
    write_csv(
        output_dir / "combined_exact_duplicate_groups.csv",
        exact_groups,
        [
            "group_id", "text_sha256", "count", "representative_id",
            "member_ids", "collections", "publishers", "titles",
        ],
    )
    write_csv(
        output_dir / "combined_exact_duplicate_resolution_log.csv",
        exact_dropped,
        [
            "group_id", "text_sha256", "kept_id", "excluded_id",
            "kept_collection", "excluded_collection", "policy",
        ],
    )

    pair_fields = [
        "pair_id",
        "report_id_a", "collection_a", "publisher_a", "date_a", "title_a",
        "text_path_a", "characters_a",
        "report_id_b", "collection_b", "publisher_b", "date_b", "title_b",
        "text_path_b", "characters_b",
        "minhash_similarity", "exact_jaccard",
        "containment_a_in_b", "containment_b_in_a", "classification",
    ]
    write_csv(output_dir / "combined_near_duplicate_pairs.csv", pair_rows, pair_fields)
    write_csv(
        output_dir / "manual_combined_near_duplicate_review.csv",
        manual_rows,
        pair_fields + ["review_file_a", "review_file_b", "human_decision", "notes"],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "inputs": {
            "panza_after_prior_exact_dedup": len(panza_exact),
            "panza_after_prior_manual_near_dedup": len(panza_rows),
            "aptnotes_unique_sha1_documents": len(apt_unique),
            "aptnotes_usable_text_documents": len(apt_rows),
            "aptnotes_manual_quality_exclusions": len(apt_exclusions),
        },
        "combined_pre_exact_reports": len(combined),
        "combined_exact_duplicate_groups": len(exact_groups),
        "combined_exact_duplicate_extra_reports": len(exact_dropped),
        "reports_after_combined_exact_dedup": len(exact_kept),
        "pairwise_comparisons": len(ids) * (len(ids) - 1) // 2,
        "method": {
            "normalization": "NFKC + lowercase + generic tokenization",
            "shingle_size_words": k,
            "minhash_permutations": num_perm,
            "candidate_generation": "exact shingle Jaccard at current corpus size",
            "minhash_role": "recorded scalable similarity estimator",
        },
        "thresholds": {
            "candidate_jaccard": candidate_threshold,
            "likely_near_duplicate_jaccard": likely_threshold,
            "strong_near_duplicate_jaccard": strong_threshold,
        },
        "near_duplicate_candidate_pairs": len(pair_rows),
        "likely_near_duplicate_pairs": len(likely_pairs),
        "strong_near_duplicate_pairs": len(strong_pairs),
        "exact_jaccard_all_pairs": {
            "median": statistics.median(all_scores) if all_scores else 0.0,
            "mean": statistics.mean(all_scores) if all_scores else 0.0,
            "max": max(all_scores) if all_scores else 0.0,
        },
        "gate1_report_count_target": int(cfg["gate"]["minimum_reports_after_dedup"]),
        "gate1_count_status": (
            "PENDING_NEAR_DUPLICATE_REVIEW"
            if pair_rows
            else ("PASS" if len(exact_kept) >= int(cfg["gate"]["minimum_reports_after_dedup"]) else "FAIL")
        ),
        "similarity_text_handling": {
            "strategy": "in-memory text cache; no filesystem reopen during exact/near similarity",
            "reason": "avoid Windows path reopening errors after successful snapshot materialization"
        },
        "aptnotes_text_regeneration": {
            "strategy": "regenerate every usable APTnotes document from immutable raw PDF bytes",
            "pymupdf_version": pymupdf.VersionBind,
            "page_extraction": "page.get_text('text', sort=False)",
            "page_separator": "\\n\\f\\n",
            "audit_counts": apt_regeneration_audit,
        },
        "important_note": (
            "Near-duplicate candidates are never removed automatically. "
            "The Gate 1 report-count decision is final only after manual review and finalization."
        ),
    }

    write_json(output_dir / "summary.json", summary)

    print("WEEK1_COMBINED_DEDUP_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")
    print("\nNEXT_ACTION: inspect the summary and manual_combined_near_duplicate_review.csv before finalizing.")


if __name__ == "__main__":
    main()
