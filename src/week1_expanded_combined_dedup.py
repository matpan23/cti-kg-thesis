from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import statistics
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pymupdf
import yaml
from datasketch import MinHash


TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._:/-][a-z0-9]+)*", re.IGNORECASE)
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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def normalize_tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    return TOKEN_RE.findall(text)


def normalize_title(title: str) -> str:
    title = unicodedata.normalize("NFKC", title or "").casefold()
    title = re.sub(r"[^a-z0-9]+", " ", title)
    return re.sub(r"\s+", " ", title).strip()


def make_shingles(tokens: list[str], k: int) -> set[str]:
    if not tokens:
        return set()
    if len(tokens) < k:
        return {" ".join(tokens)}
    return {" ".join(tokens[i:i+k]) for i in range(len(tokens) - k + 1)}


def exact_jaccard(a: set[str], b: set[str]) -> float:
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


def make_minhash(shingles: set[str], num_perm: int, seed: int) -> MinHash:
    mh = MinHash(num_perm=num_perm, seed=seed)
    values = [s.encode("utf-8") for s in sorted(shingles)]
    if values:
        mh.update_batch(values)
    return mh


def read_text_snapshot(path: Path, expected_sha256: str) -> tuple[str, bytes]:
    if not path.exists():
        raise SystemExit(f"Missing text snapshot: {path}")
    data = path.read_bytes()
    actual = sha256_bytes(data)
    expected = (expected_sha256 or "").strip().lower()
    if expected and actual != expected:
        raise SystemExit(
            f"Text SHA-256 mismatch for {path}: expected {expected}, got {actual}"
        )
    return data.decode("utf-8", errors="strict"), data


def representative_sort_key(row: dict) -> tuple:
    # Preserve the metadata source policy used in the earlier combined corpus,
    # extended deterministically for CyberMonitor.
    priority = {"aptnotes": 0, "cybermonitor": 1, "panza": 2}
    return (
        priority.get((row.get("collection") or "").strip().casefold(), 9),
        row.get("date", "") or "9999-99-99",
        row.get("canonical_input_id", ""),
    )


def safe_component(value: str, max_len: int = 90) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value or "")
    value = re.sub(r"\s+", " ", value).strip(" .")
    return (value or "unnamed")[:max_len]


def windows_extended_path(path: Path) -> str:
    """Return an absolute extended-length Windows path."""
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
    """
    Normal file read first; on Windows OSError retry through the extended Win32
    namespace. V2 uses this only on immutable RAW sources.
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


def decode_panza_text(raw: bytes) -> tuple[str, str]:
    """Reproduce the exact Panza V6 decoding."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="strict"), "utf-8-sig"
    try:
        return raw.decode("utf-8", errors="strict"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def extract_pdf_text_from_raw(
    raw: bytes,
    *,
    expected_document_sha1: str = "",
) -> tuple[str, int, dict]:
    """
    Reproduce the APTnotes/CyberMonitor representation used previously:
      - PyMuPDF 1.28.2
      - page.get_text("text", sort=False)
      - page separator "\\n\\f\\n"
      - UTF-8 text

    PyMuPDF inspects the byte stream directly, preserving the V5/V6 handling of
    historical PDFs that have harmless bytes before the %PDF marker.
    """
    expected_sha1 = (expected_document_sha1 or "").strip().lower()
    if expected_sha1:
        actual_sha1 = hashlib.sha1(raw).hexdigest()
        if actual_sha1 != expected_sha1:
            raise SystemExit(
                f"Raw PDF SHA-1 mismatch: expected {expected_sha1}, got {actual_sha1}"
            )

    pdf_marker_offset = raw.find(b"%PDF-")

    try:
        doc = pymupdf.open(stream=raw)
    except Exception as exc:
        raise SystemExit(
            f"PyMuPDF cannot open verified raw document: "
            f"{type(exc).__name__}: {exc}; PDF marker offset={pdf_marker_offset}"
        )

    try:
        fmt = str((doc.metadata or {}).get("format", "") or "")
        is_pdf = bool(getattr(doc, "is_pdf", False)) or fmt.upper().startswith("PDF")
        if not is_pdf:
            raise SystemExit(
                f"Raw document opened but is not recognized as PDF; format={fmt!r}"
            )

        parts: list[str] = []
        separator = "\n\f\n"

        for page_no, page in enumerate(doc, start=1):
            if page_no > 1:
                parts.append(separator)
            parts.append(page.get_text("text", sort=False) or "")

        text = "".join(parts)
        page_count = len(doc)
    finally:
        doc.close()

    return text, page_count, {
        "pdf_marker_offset": pdf_marker_offset,
        "has_prefix_before_pdf_header": pdf_marker_offset > 0,
        "pymupdf_format": fmt,
    }


def parse_panza_raw_locator(
    row: dict,
    panza_zip_fallback: Path,
) -> tuple[Path, str]:
    locator = (row.get("raw_locator") or "").strip()
    archive_member = (
        row.get("source_archive_path") or ""
    ).strip().replace("\\", "/")

    zip_path_text = ""
    if "!" in locator:
        zip_path_text, locator_member = locator.split("!", 1)
        if not archive_member:
            archive_member = locator_member
    elif locator.lower().endswith(".zip"):
        zip_path_text = locator

    zip_path = Path(zip_path_text) if zip_path_text else panza_zip_fallback

    if not archive_member:
        raise SystemExit(
            f"Cannot recover Panza ZIP member for "
            f"{row.get('canonical_input_id','')}"
        )

    return zip_path, archive_member


def read_zip_member_robust(zip_path: Path, archive_member: str) -> bytes:
    target = windows_extended_path(zip_path) if os.name == "nt" else str(zip_path)
    normalized = archive_member.replace("\\", "/")

    with zipfile.ZipFile(target, "r") as zf:
        try:
            return zf.read(normalized)
        except KeyError:
            names = {name.replace("\\", "/"): name for name in zf.namelist()}
            if normalized not in names:
                raise SystemExit(
                    f"Panza archive member missing: {archive_member} in {zip_path}"
                )
            return zf.read(names[normalized])


def verify_expected_text_hash(
    *,
    text: str,
    expected_text_sha256: str,
    label: str,
) -> str:
    actual = sha256_bytes(text.encode("utf-8"))
    expected = (expected_text_sha256 or "").strip().lower()

    if expected and actual != expected:
        raise SystemExit(
            f"Reconstructed text SHA-256 mismatch for {label}: "
            f"expected {expected}, got {actual}. "
            "V2 pins PyMuPDF==1.28.2; if this happens, stop rather than "
            "silently changing the authoritative text representation."
        )

    return actual


def load_baseline_corpus(
    path: Path,
    regenerated_dir: Path,
    panza_zip_fallback: Path,
) -> tuple[list[dict], dict, list[dict]]:
    """
    Reconstruct the frozen 353-report baseline directly from immutable raw
    sources. Old baseline source_text_path files are NEVER reopened.
    """
    rows = read_csv(path)
    regenerated_dir.mkdir(parents=True, exist_ok=True)

    loaded = []
    audit_rows = []
    counters = Counter()

    for idx, row in enumerate(rows, start=1):
        collection = (row.get("collection") or "").strip().casefold()
        rid = row.get("canonical_input_id", "")
        expected_text_sha256 = (
            row.get("source_text_sha256") or ""
        ).strip().lower()
        previous_text_path = (row.get("source_text_path") or "").strip()

        if collection == "panza":
            zip_path, archive_member = parse_panza_raw_locator(
                row,
                panza_zip_fallback,
            )
            raw = read_zip_member_robust(zip_path, archive_member)

            expected_raw_sha256 = (
                row.get("source_document_sha256") or ""
            ).strip().lower()
            actual_raw_sha256 = sha256_bytes(raw)
            if expected_raw_sha256 and actual_raw_sha256 != expected_raw_sha256:
                raise SystemExit(
                    f"Panza raw SHA-256 mismatch for {rid}: "
                    f"expected {expected_raw_sha256}, got {actual_raw_sha256}"
                )

            text, encoding = decode_panza_text(raw)
            reconstructed_sha256 = verify_expected_text_hash(
                text=text,
                expected_text_sha256=expected_text_sha256,
                label=rid,
            )
            page_count = row.get("page_count", "")
            raw_resolution = f"{zip_path.as_posix()}!{archive_member}"
            new_path_resolution = "expanded_v2_reconstructed_from_panza_zip"
            counters["panza_reconstructed"] += 1

        elif collection == "aptnotes":
            raw_path = Path((row.get("raw_locator") or "").strip())
            raw = read_bytes_robust(raw_path)

            expected_raw_sha1 = (
                row.get("source_document_sha1") or ""
            ).strip().lower()
            actual_raw_sha1 = hashlib.sha1(raw).hexdigest()
            if expected_raw_sha1 and actual_raw_sha1 != expected_raw_sha1:
                raise SystemExit(
                    f"APTnotes raw SHA-1 mismatch for {rid}: "
                    f"expected {expected_raw_sha1}, got {actual_raw_sha1}"
                )

            text, page_count, _pdf_diag = extract_pdf_text_from_raw(
                raw,
                expected_document_sha1=expected_raw_sha1,
            )
            reconstructed_sha256 = verify_expected_text_hash(
                text=text,
                expected_text_sha256=expected_text_sha256,
                label=rid,
            )
            encoding = "utf-8-pymupdf-1.28.2"
            raw_resolution = raw_path.as_posix()
            new_path_resolution = (
                "expanded_v2_reconstructed_from_aptnotes_raw_pdf"
            )
            counters["aptnotes_reconstructed"] += 1

        else:
            raise SystemExit(
                f"Unsupported baseline collection {collection!r} for {rid}"
            )

        snapshot_path = (
            regenerated_dir
            / collection
            / f"{safe_component(rid, 120)}.txt"
        )
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_text(text, encoding="utf-8")

        r = dict(row)
        r["source_text_path"] = snapshot_path.as_posix()
        r["source_text_sha256"] = reconstructed_sha256
        r["path_resolution"] = new_path_resolution
        r["_text_for_similarity"] = text
        r["_text_chars"] = len(text)
        r["_text_bytes"] = len(text.encode("utf-8"))
        loaded.append(r)

        audit_rows.append({
            "canonical_input_id": rid,
            "collection": collection,
            "previous_source_text_path": previous_text_path,
            "reconstructed_source_text_path": snapshot_path.as_posix(),
            "expected_text_sha256": expected_text_sha256,
            "reconstructed_text_sha256": reconstructed_sha256,
            "text_sha256_match": "YES",
            "raw_resolution": raw_resolution,
            "reconstruction_method": new_path_resolution,
            "encoding_or_extractor": encoding,
            "page_count": page_count,
        })

        if idx % 50 == 0 or idx == len(rows):
            print(
                f"[baseline {idx:03d}/{len(rows):03d}] "
                "raw reconstructed + text hash verified"
            )

    audit = {
        "baseline_manifest_rows": len(rows),
        "baseline_old_text_snapshots_reopened": 0,
        "baseline_reconstructed_from_raw": len(loaded),
        "baseline_reconstructed_text_hash_verified": len(loaded),
        "baseline_collections": dict(Counter(
            (r.get("collection") or "").strip() for r in loaded
        )),
        "reconstruction_counts": dict(counters),
        "strategy": (
            "V2 raw-source reconstruction + in-memory similarity; "
            "old baseline .txt snapshot paths are never reopened"
        ),
    }
    return loaded, audit, audit_rows


def load_cybermonitor_usable(
    text_manifest_path: Path,
    manual_review_path: Path,
    regenerated_dir: Path,
) -> tuple[list[dict], list[dict], dict, list[dict]]:
    """
    Reconstruct CyberMonitor usable text directly from the verified raw PDFs.
    Previous CyberMonitor .txt snapshots are NEVER reopened.
    """
    manifest = read_csv(text_manifest_path)
    review = read_csv(manual_review_path)
    regenerated_dir.mkdir(parents=True, exist_ok=True)

    review_by_sha1 = {}
    for i, row in enumerate(review, start=1):
        sha1 = (row.get("sha1") or "").strip().lower()
        human = (row.get("human_usable") or "").strip().upper()
        if human not in VALID_HUMAN_USABLE:
            raise SystemExit(
                f"CyberMonitor manual quality review row {i} is incomplete/invalid: "
                f"sha1={sha1}, human_usable={human!r}. Expected YES or NO."
            )
        review_by_sha1[sha1] = row

    usable = []
    exclusions = []
    audit_rows = []
    counts = Counter()

    for idx, row in enumerate(manifest, start=1):
        sha1 = (row.get("sha1") or "").strip().lower()
        status = (row.get("quality_status") or "").strip()

        if status == "EXTRACTED_OK":
            final_usable = True
            final_status = "USABLE_CYBERMONITOR_EXTRACTED_OK"

        elif status in {
            "REVIEW_REQUIRED_LOW_TEXT",
            "REVIEW_REQUIRED_SPARSE_TEXT",
            "EXTRACTION_ERROR",
        }:
            review_row = review_by_sha1.get(sha1)
            if review_row is None:
                raise SystemExit(
                    f"CyberMonitor flagged report {sha1} has no manual review row."
                )

            human = (review_row.get("human_usable") or "").strip().upper()
            final_usable = human == "YES"
            final_status = (
                "USABLE_CYBERMONITOR_MANUAL_YES"
                if final_usable
                else "EXCLUDED_CYBERMONITOR_MANUAL_NO"
            )

            if not final_usable:
                exclusions.append({
                    "sha1": sha1,
                    "published": row.get("published", ""),
                    "publisher_raw": row.get("vendor_raw_from_readme", ""),
                    "title": row.get("title_from_readme", ""),
                    "quality_status": status,
                    "quality_reason": row.get("quality_reason", ""),
                    "human_usable": human,
                    "human_reason": review_row.get("human_reason", ""),
                })
                counts["manual_excluded"] += 1
                continue
        else:
            raise SystemExit(
                f"Unsupported CyberMonitor quality_status for {sha1}: {status!r}"
            )

        raw_path = Path((row.get("local_raw_path") or "").strip())
        raw = read_bytes_robust(raw_path)
        actual_raw_sha1 = hashlib.sha1(raw).hexdigest()

        if actual_raw_sha1 != sha1:
            raise SystemExit(
                f"CyberMonitor raw SHA-1 mismatch for {sha1}: got {actual_raw_sha1}"
            )

        text, page_count, pdf_diag = extract_pdf_text_from_raw(
            raw,
            expected_document_sha1=sha1,
        )

        previous_text_sha256 = (
            row.get("text_sha256") or ""
        ).strip().lower()
        reconstructed_sha256 = verify_expected_text_hash(
            text=text,
            expected_text_sha256=previous_text_sha256,
            label=f"CM:{sha1}",
        )

        snapshot_path = regenerated_dir / f"{sha1}.txt"
        snapshot_path.write_text(text, encoding="utf-8")

        usable.append({
            "collection": "cybermonitor",
            "collection_report_id": sha1,
            "canonical_input_id": f"CM:{sha1}",
            "publisher_raw": row.get("vendor_raw_from_readme", ""),
            "publisher_normalized": (
                row.get("vendor_raw_from_readme", "") or ""
            ).strip().casefold(),
            "date": row.get("published", ""),
            "year": (row.get("published", "") or "")[:4],
            "title": row.get("title_from_readme", ""),
            "raw_locator": str(raw_path),
            "source_archive_path": row.get("repo_file_path", ""),
            "source_document_sha1": sha1,
            "source_document_sha256": "",
            "source_text_path": snapshot_path.as_posix(),
            "source_text_sha256": reconstructed_sha256,
            "input_status": final_status,
            "path_resolution": (
                "expanded_v2_reconstructed_from_cybermonitor_raw_pdf"
            ),
            "page_count": page_count,
            "pdf_marker_offset": pdf_diag["pdf_marker_offset"],
            "has_prefix_before_pdf_header": (
                "YES" if pdf_diag["has_prefix_before_pdf_header"] else "NO"
            ),
            "pymupdf_format": pdf_diag["pymupdf_format"],
            "previous_text_sha256": previous_text_sha256,
            "previous_text_sha256_match": "YES",
            "_text_for_similarity": text,
            "_text_chars": len(text),
            "_text_bytes": len(text.encode("utf-8")),
        })

        audit_rows.append({
            "canonical_input_id": f"CM:{sha1}",
            "collection": "cybermonitor",
            "previous_source_text_path": row.get("text_path", ""),
            "reconstructed_source_text_path": snapshot_path.as_posix(),
            "expected_text_sha256": previous_text_sha256,
            "reconstructed_text_sha256": reconstructed_sha256,
            "text_sha256_match": "YES",
            "raw_resolution": raw_path.as_posix(),
            "reconstruction_method": (
                "expanded_v2_reconstructed_from_cybermonitor_raw_pdf"
            ),
            "encoding_or_extractor": "utf-8-pymupdf-1.28.2",
            "page_count": page_count,
        })
        counts["usable_reconstructed"] += 1

        if idx % 100 == 0 or idx == len(manifest):
            print(
                f"[cybermonitor {idx:03d}/{len(manifest):03d}] "
                f"raw checked / usable reconstructed={len(usable)}"
            )

    expected_flagged = {
        (r.get("sha1") or "").strip().lower()
        for r in manifest
        if (r.get("quality_status") or "").strip() != "EXTRACTED_OK"
    }
    reviewed = set(review_by_sha1)

    missing_review = sorted(expected_flagged - reviewed)
    extra_review = sorted(reviewed - expected_flagged)

    if missing_review:
        raise SystemExit(
            f"Flagged CyberMonitor documents missing review: {missing_review[:5]}"
        )
    if extra_review:
        raise SystemExit(
            f"Manual CyberMonitor review contains unexpected SHA-1 values: "
            f"{extra_review[:5]}"
        )

    audit = {
        "cybermonitor_text_manifest_rows": len(manifest),
        "cybermonitor_flagged_rows": len(expected_flagged),
        "cybermonitor_manual_review_rows": len(review),
        "cybermonitor_usable_reports": len(usable),
        "cybermonitor_excluded_by_manual_review": len(exclusions),
        "cybermonitor_raw_sha1_verified": len(usable),
        "cybermonitor_reconstructed_text_sha256_verified": len(usable),
        "cybermonitor_old_text_snapshots_reopened": 0,
        "counts": dict(counts),
        "strategy": (
            "V2 raw-PDF reconstruction + in-memory similarity; "
            "previous CyberMonitor .txt snapshots are never reopened"
        ),
    }

    return usable, exclusions, audit, audit_rows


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
    review_dir = output_dir / "review_pairs"
    output_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    regenerated_root = output_dir / "text_snapshots_v2"

    baseline, baseline_audit, baseline_reconstruction_rows = load_baseline_corpus(
        Path(paths["baseline_final_manifest"]),
        regenerated_root / "baseline",
        Path(paths["panza_zip_fallback"]),
    )
    cybermonitor, cyber_exclusions, cyber_audit, cyber_reconstruction_rows = (
        load_cybermonitor_usable(
            Path(paths["cybermonitor_text_manifest"]),
            Path(paths["cybermonitor_quality_review"]),
            regenerated_root / "cybermonitor",
        )
    )

    combined = baseline + cybermonitor

    expected_baseline = int(cfg["validation"]["expected_baseline_reports"])
    expected_cyber = int(cfg["validation"]["expected_cybermonitor_usable_reports"])
    expected_total = int(cfg["validation"]["expected_pre_exact_total"])

    if len(baseline) != expected_baseline:
        raise SystemExit(
            f"Expected baseline={expected_baseline}, found {len(baseline)}."
        )
    if len(cybermonitor) != expected_cyber:
        raise SystemExit(
            f"Expected usable CyberMonitor={expected_cyber}, found {len(cybermonitor)}."
        )
    if len(combined) != expected_total:
        raise SystemExit(
            f"Expected pre-exact total={expected_total}, found {len(combined)}."
        )

    # -------------------------------------------------
    # 1. Exact duplicate detection on text SHA-256
    # -------------------------------------------------
    by_hash = defaultdict(list)
    for row in combined:
        by_hash[(row.get("source_text_sha256") or "").strip().lower()].append(row)

    exact_groups = []
    exact_resolution = []
    exact_kept = []

    group_num = 0
    for text_hash, members in sorted(by_hash.items()):
        ordered = sorted(members, key=representative_sort_key)
        kept = ordered[0]
        exact_kept.append(kept)

        if len(ordered) > 1:
            group_num += 1
            gid = f"expanded-exact-{group_num:04d}"
            exact_groups.append({
                "group_id": gid,
                "text_sha256": text_hash,
                "count": len(ordered),
                "representative_id": kept["canonical_input_id"],
                "member_ids": ";".join(r["canonical_input_id"] for r in ordered),
                "collections": ";".join(sorted({r["collection"] for r in ordered})),
                "publishers": ";".join(sorted({r["publisher_raw"] for r in ordered})),
                "titles": " || ".join(
                    (r.get("title") or "").replace("\n", " ") for r in ordered
                ),
            })

            for dropped in ordered[1:]:
                exact_resolution.append({
                    "group_id": gid,
                    "text_sha256": text_hash,
                    "kept_id": kept["canonical_input_id"],
                    "excluded_id": dropped["canonical_input_id"],
                    "kept_collection": kept["collection"],
                    "excluded_collection": dropped["collection"],
                    "kept_publisher": kept["publisher_raw"],
                    "excluded_publisher": dropped["publisher_raw"],
                    "policy": "prefer_aptnotes_then_cybermonitor_then_panza_then_date_then_id",
                })

    exact_kept.sort(key=lambda r: r["canonical_input_id"])

    # -------------------------------------------------
    # 2. Shingles + MinHash screening + exact Jaccard
    # -------------------------------------------------
    k = int(method["shingle_size_words"])
    num_perm = int(method["num_minhash_permutations"])
    minhash_screen = float(thresholds["minhash_screen_similarity"])
    candidate_threshold = float(thresholds["candidate_exact_jaccard"])
    likely_threshold = float(thresholds["likely_near_duplicate_jaccard"])
    strong_threshold = float(thresholds["strong_near_duplicate_jaccard"])

    docs = {}
    ids = []

    for row in exact_kept:
        rid = row["canonical_input_id"]
        text = row["_text_for_similarity"]
        tokens = normalize_tokens(text)
        shingles = make_shingles(tokens, k)
        mh = make_minhash(shingles, num_perm, seed)

        docs[rid] = {
            "row": row,
            "text": text,
            "tokens": len(tokens),
            "shingles": shingles,
            "minhash": mh,
            "title_norm": normalize_title(row.get("title", "")),
        }
        ids.append(rid)

    ids.sort()
    signatures = np.vstack([docs[rid]["minhash"].hashvalues for rid in ids])

    screened_pairs = set()
    minhash_scanned = 0

    for i in range(len(ids) - 1):
        sims = np.mean(signatures[i + 1:] == signatures[i], axis=1)
        minhash_scanned += len(sims)
        js = np.where(sims >= minhash_screen)[0]
        for j_rel in js.tolist():
            screened_pairs.add((i, i + 1 + int(j_rel)))

    # Deterministic safety net: same normalized title always gets exact Jaccard,
    # even if MinHash screening does not select the pair.
    by_title = defaultdict(list)
    for i, rid in enumerate(ids):
        t = docs[rid]["title_norm"]
        if t:
            by_title[t].append(i)

    title_safety_pairs = 0
    for indices in by_title.values():
        if len(indices) < 2:
            continue
        for pos, i in enumerate(indices):
            for j in indices[pos + 1:]:
                pair = (i, j)
                if pair not in screened_pairs:
                    title_safety_pairs += 1
                screened_pairs.add(pair)

    pair_rows = []
    evaluated_scores = []

    for i, j in sorted(screened_pairs):
        a_id, b_id = ids[i], ids[j]
        a, b = docs[a_id], docs[b_id]

        exact = exact_jaccard(a["shingles"], b["shingles"])
        evaluated_scores.append(exact)

        if exact < candidate_threshold:
            continue

        est = float(np.mean(signatures[i] == signatures[j]))
        cont_a, cont_b = containment(a["shingles"], b["shingles"])

        if exact >= strong_threshold:
            classification = "STRONG_NEAR_DUPLICATE"
        elif exact >= likely_threshold:
            classification = "LIKELY_NEAR_DUPLICATE"
        else:
            classification = "CANDIDATE"

        ar, br = a["row"], b["row"]
        pair_rows.append({
            "pair_id": "",
            "report_id_a": a_id,
            "collection_a": ar["collection"],
            "publisher_a": ar["publisher_raw"],
            "date_a": ar["date"],
            "title_a": ar["title"],
            "text_path_a": ar["source_text_path"],
            "characters_a": len(a["text"]),
            "report_id_b": b_id,
            "collection_b": br["collection"],
            "publisher_b": br["publisher_raw"],
            "date_b": br["date"],
            "title_b": br["title"],
            "text_path_b": br["source_text_path"],
            "characters_b": len(b["text"]),
            "minhash_similarity": round(est, 6),
            "exact_jaccard": round(exact, 6),
            "containment_a_in_b": round(cont_a, 6),
            "containment_b_in_a": round(cont_b, 6),
            "classification": classification,
            "same_normalized_title": (
                "YES"
                if a["title_norm"] and a["title_norm"] == b["title_norm"]
                else "NO"
            ),
        })

    pair_rows.sort(
        key=lambda r: (
            -float(r["exact_jaccard"]),
            -max(float(r["containment_a_in_b"]), float(r["containment_b_in_a"])),
            r["report_id_a"],
            r["report_id_b"],
        )
    )

    manual_rows = []
    for idx, row in enumerate(pair_rows, start=1):
        row = dict(row)
        row["pair_id"] = f"pair-{idx:04d}"

        a_file = review_dir / (
            f"{row['pair_id']}__A__{safe_component(row['report_id_a'])}.txt"
        )
        b_file = review_dir / (
            f"{row['pair_id']}__B__{safe_component(row['report_id_b'])}.txt"
        )

        a_file.write_text(docs[row["report_id_a"]]["text"], encoding="utf-8")
        b_file.write_text(docs[row["report_id_b"]]["text"], encoding="utf-8")

        manual_rows.append({
            **row,
            "review_file_a": a_file.as_posix(),
            "review_file_b": b_file.as_posix(),
            "human_decision": "",
            "notes": "",
        })

    # -------------------------------------------------
    # 3. Write reproducible artifacts
    # -------------------------------------------------
    manifest_fields = [
        "collection",
        "collection_report_id",
        "canonical_input_id",
        "publisher_raw",
        "publisher_normalized",
        "date",
        "year",
        "title",
        "raw_locator",
        "source_archive_path",
        "source_document_sha1",
        "source_document_sha256",
        "source_text_path",
        "source_text_sha256",
        "input_status",
        "path_resolution",
        "page_count",
        "pdf_marker_offset",
        "has_prefix_before_pdf_header",
        "pymupdf_format",
        "previous_text_sha256",
        "previous_text_sha256_match",
    ]

    reconstruction_audit_rows = (
        baseline_reconstruction_rows + cyber_reconstruction_rows
    )
    write_csv(
        output_dir / "raw_reconstruction_audit.csv",
        reconstruction_audit_rows,
        [
            "canonical_input_id",
            "collection",
            "previous_source_text_path",
            "reconstructed_source_text_path",
            "expected_text_sha256",
            "reconstructed_text_sha256",
            "text_sha256_match",
            "raw_resolution",
            "reconstruction_method",
            "encoding_or_extractor",
            "page_count",
        ],
    )

    write_csv(
        output_dir / "expanded_pre_exact_manifest.csv",
        combined,
        manifest_fields,
    )
    write_csv(
        output_dir / "expanded_exact_deduplicated_manifest.csv",
        exact_kept,
        manifest_fields,
    )
    write_csv(
        output_dir / "cybermonitor_quality_exclusions.csv",
        cyber_exclusions,
        [
            "sha1",
            "published",
            "publisher_raw",
            "title",
            "quality_status",
            "quality_reason",
            "human_usable",
            "human_reason",
        ],
    )
    write_csv(
        output_dir / "expanded_exact_duplicate_groups.csv",
        exact_groups,
        [
            "group_id",
            "text_sha256",
            "count",
            "representative_id",
            "member_ids",
            "collections",
            "publishers",
            "titles",
        ],
    )
    write_csv(
        output_dir / "expanded_exact_duplicate_resolution_log.csv",
        exact_resolution,
        [
            "group_id",
            "text_sha256",
            "kept_id",
            "excluded_id",
            "kept_collection",
            "excluded_collection",
            "kept_publisher",
            "excluded_publisher",
            "policy",
        ],
    )

    pair_fields = [
        "pair_id",
        "report_id_a",
        "collection_a",
        "publisher_a",
        "date_a",
        "title_a",
        "text_path_a",
        "characters_a",
        "report_id_b",
        "collection_b",
        "publisher_b",
        "date_b",
        "title_b",
        "text_path_b",
        "characters_b",
        "minhash_similarity",
        "exact_jaccard",
        "containment_a_in_b",
        "containment_b_in_a",
        "classification",
        "same_normalized_title",
    ]

    write_csv(
        output_dir / "expanded_near_duplicate_pairs.csv",
        pair_rows,
        pair_fields,
    )
    write_csv(
        output_dir / "manual_expanded_near_duplicate_review.csv",
        manual_rows,
        pair_fields
        + ["review_file_a", "review_file_b", "human_decision", "notes"],
    )

    likely = [
        r for r in pair_rows
        if float(r["exact_jaccard"]) >= likely_threshold
    ]
    strong = [
        r for r in pair_rows
        if float(r["exact_jaccard"]) >= strong_threshold
    ]

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "input_audit": {
            "baseline": baseline_audit,
            "cybermonitor": cyber_audit,
        },
        "combined_pre_exact_reports": len(combined),
        "collection_counts_pre_exact": dict(Counter(
            r["collection"] for r in combined
        )),
        "combined_exact_duplicate_groups": len(exact_groups),
        "combined_exact_duplicate_extra_reports": len(exact_resolution),
        "reports_after_expanded_exact_dedup": len(exact_kept),
        "collection_counts_after_exact": dict(Counter(
            r["collection"] for r in exact_kept
        )),
        "near_duplicate_method": {
            "normalization": "NFKC + lowercase + generic tokenization",
            "shingle_size_words": k,
            "minhash_permutations": num_perm,
            "pair_screening": (
                "exhaustive all-pairs MinHash estimate; exact Jaccard only for "
                "screened pairs; same-normalized-title pairs are an additional "
                "deterministic safety net"
            ),
            "minhash_screen_similarity": minhash_screen,
            "candidate_exact_jaccard": candidate_threshold,
            "likely_near_duplicate_jaccard": likely_threshold,
            "strong_near_duplicate_jaccard": strong_threshold,
        },
        "pairwise_minhash_comparisons": minhash_scanned,
        "pairs_screened_for_exact_jaccard": len(screened_pairs),
        "title_safety_pairs_added": title_safety_pairs,
        "near_duplicate_candidate_pairs": len(pair_rows),
        "likely_near_duplicate_pairs": len(likely),
        "strong_near_duplicate_pairs": len(strong),
        "exact_jaccard_among_screened_pairs": {
            "evaluated_pairs": len(evaluated_scores),
            "median": statistics.median(evaluated_scores) if evaluated_scores else None,
            "mean": statistics.mean(evaluated_scores) if evaluated_scores else None,
            "max": max(evaluated_scores) if evaluated_scores else None,
        },
        "gate1_report_count_target": int(cfg["gate"]["minimum_reports_after_dedup"]),
        "gate1_count_status": (
            "PENDING_NEAR_DUPLICATE_REVIEW"
            if pair_rows
            else (
                "PASS"
                if len(exact_kept) >= int(cfg["gate"]["minimum_reports_after_dedup"])
                else "FAIL"
            )
        ),
        "important_note": (
            "V2 reconstructs all analytical text from immutable raw sources and keeps it in memory; old .txt snapshots are never reopened. This stage evaluates only corpus deduplication/report count. "
            "Gate 1 cross-vendor density must be rerun on the finalized expanded "
            "manifest. Near-duplicate candidates are never removed automatically."
        ),
    }

    write_json(output_dir / "summary.json", summary)

    print("WEEK1_EXPANDED_DEDUP_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")
    print(
        "\nNEXT_ACTION: inspect manual_expanded_near_duplicate_review.csv "
        "if near_duplicate_candidate_pairs > 0, then run the finalize script."
    )


if __name__ == "__main__":
    main()
