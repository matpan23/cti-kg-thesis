from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
import yaml


README_ENTRY_RE = re.compile(
    r"\[\[([^\]]+)\]\s*(.*?)\]\(([^)]+)\).*?"
    r"\[:closed_book:\]\(([^)]+)\)",
    re.IGNORECASE,
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def collapse_ws(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def casefold_vendor(value: str) -> str:
    return collapse_ws(value).casefold()


def valid_sha1(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]{40}", (value or "").strip()))


def normalize_repo_path(value: str) -> str:
    value = unquote((value or "").strip()).replace("\\", "/")
    value = re.sub(r"/+", "/", value)
    return value.strip("/")


def folder_from_readme_target(target: str) -> str:
    """
    Examples:
      ../../blob/master/2024/2024.07.19.APT41_Has_Arisen_From_the_DUST
      /CyberMonitor/.../blob/master/2023/foo
    """
    target = normalize_repo_path(target)
    markers = [
        "blob/master/",
        "tree/master/",
    ]
    for marker in markers:
        if marker in target:
            return normalize_repo_path(target.split(marker, 1)[1])
    return ""


def repo_file_path_from_download_url(url: str) -> str:
    url = unquote((url or "").strip())
    parsed = urlparse(url)
    path = normalize_repo_path(parsed.path)

    # github.com/<owner>/<repo>/raw/master/<path>
    for marker in ("/raw/master/", "/raw/refs/heads/master/"):
        if marker.strip("/") in path:
            return normalize_repo_path(path.split(marker.strip("/"), 1)[1])

    # raw.githubusercontent.com/<owner>/<repo>/master/<path>
    if parsed.netloc.lower() == "raw.githubusercontent.com":
        parts = path.split("/")
        if len(parts) >= 4 and parts[2] == "master":
            return normalize_repo_path("/".join(parts[3:]))

    # Fallback: locate literal master path component.
    parts = path.split("/")
    if "master" in parts:
        i = parts.index("master")
        if i + 1 < len(parts):
            return normalize_repo_path("/".join(parts[i + 1:]))

    return ""


def dirname_repo_path(path: str) -> str:
    path = normalize_repo_path(path)
    if "/" not in path:
        return ""
    return path.rsplit("/", 1)[0]


def parse_readme(readme_text: str):
    folder_records = defaultdict(list)

    for line_no, line in enumerate(readme_text.splitlines(), start=1):
        m = README_ENTRY_RE.search(line)
        if not m:
            continue

        vendor = collapse_ws(m.group(1))
        title = collapse_ws(m.group(2))
        source_url = collapse_ws(m.group(3))
        folder_target = collapse_ws(m.group(4))
        folder = folder_from_readme_target(folder_target)
        if not folder:
            continue

        folder_records[folder].append({
            "vendor_raw": vendor,
            "title_from_readme": title,
            "source_url": source_url,
            "readme_line": line_no,
            "readme_folder": folder,
        })

    return folder_records


def fetch_bytes(session: requests.Session, url: str, timeout: int) -> bytes:
    r = session.get(url, timeout=timeout)
    r.raise_for_status()
    return r.content


def parse_date(value: str):
    value = collapse_ws(value)
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except Exception:
        return None


def load_existing_aptnotes_sha1(final_manifest: Path) -> set[str]:
    rows = read_csv(final_manifest)
    possible_cols = [
        "source_document_sha1",
        "document_sha1",
        "sha1",
        "source_sha1",
    ]

    col = None
    for candidate in possible_cols:
        if candidate in rows[0]:
            col = candidate
            break

    if col is None:
        raise SystemExit(
            "Could not find an APTnotes SHA-1 column in final cleaned corpus manifest. "
            f"Tried: {possible_cols}"
        )

    result = set()
    for row in rows:
        if (row.get("collection") or "").strip().casefold() != "aptnotes":
            continue
        value = (row.get(col) or "").strip().lower()
        if valid_sha1(value):
            result.add(value)

    if not result:
        raise SystemExit("No APTnotes SHA-1 values found in the final corpus manifest.")

    return result


def round_robin_by_vendor(rows: list[dict], target: int, seed: int) -> list[dict]:
    by_vendor = defaultdict(list)

    for row in rows:
        by_vendor[row["vendor_casefold"]].append(row)

    # Within each vendor prefer recent reports, then stable filename/SHA1.
    for vendor in by_vendor:
        by_vendor[vendor].sort(
            key=lambda r: (
                -(int(r["published_year"]) if r["published_year"] else 0),
                r["published"],
                r["filename"].casefold(),
                r["sha1"],
            )
        )

    vendors = sorted(by_vendor)
    rng = random.Random(seed)
    # Deterministic shuffle only to avoid alphabetical priority when target is reached mid-round.
    rng.shuffle(vendors)

    selected = []
    cursor = {v: 0 for v in vendors}

    while len(selected) < target:
        added = 0
        for vendor in vendors:
            i = cursor[vendor]
            if i >= len(by_vendor[vendor]):
                continue
            selected.append(by_vendor[vendor][i])
            cursor[vendor] += 1
            added += 1
            if len(selected) >= target:
                break
        if added == 0:
            break

    return selected


def manual_sample(selected: list[dict], n: int, seed: int) -> list[dict]:
    if len(selected) <= n:
        base = selected
    else:
        # Round-robin again to maximize publisher diversity in manual QA.
        base = round_robin_by_vendor(selected, n, seed)

    out = []
    for rank, row in enumerate(base, start=1):
        out.append({
            "review_rank": rank,
            "sha1": row["sha1"],
            "published": row["published"],
            "vendor_raw_from_readme": row["vendor_raw_from_readme"],
            "title_from_readme": row["title_from_readme"],
            "download_url": row["download_url"],
            "vendor_ok": "",
            "date_ok": "",
            "title_ok": "",
            "notes": "",
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    out_dir = Path(cfg["paths"]["output_dir"])
    raw_dir = Path(cfg["paths"]["raw_metadata_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    repo = cfg["source"]["repository"]
    commit = cfg["source"]["commit"]
    base_raw = f"https://raw.githubusercontent.com/{repo}/{commit}"

    index_url = f"{base_raw}/index.csv"
    readme_url = f"{base_raw}/README.md"

    session = requests.Session()
    session.headers.update({
        "User-Agent": "cti-kg-thesis/1.0 academic-research"
    })

    timeout = int(cfg["network"]["timeout_seconds"])

    print("Downloading pinned CyberMonitor metadata snapshot...")
    index_bytes = fetch_bytes(session, index_url, timeout)
    readme_bytes = fetch_bytes(session, readme_url, timeout)

    (raw_dir / "index.csv").write_bytes(index_bytes)
    (raw_dir / "README.md").write_bytes(readme_bytes)

    index_text = index_bytes.decode("utf-8-sig", errors="strict")
    readme_text = readme_bytes.decode("utf-8", errors="replace")

    index_rows = list(csv.DictReader(io.StringIO(index_text)))
    folder_records = parse_readme(readme_text)

    existing_aptnotes_sha1 = load_existing_aptnotes_sha1(
        Path(cfg["paths"]["final_manifest"])
    )

    # Exact duplicate groups inside CyberMonitor.
    by_sha1 = defaultdict(list)
    for i, raw in enumerate(index_rows, start=1):
        sha1 = (raw.get("SHA-1") or "").strip().lower()
        by_sha1[sha1].append(i)

    seen_sha1 = set()
    rows = []

    min_year = int(cfg["selection"]["minimum_year"])
    unknown_vendor_values = {
        casefold_vendor(x) for x in cfg["selection"]["unknown_vendor_values"]
    }

    for index_rank, raw in enumerate(index_rows, start=1):
        published = collapse_ws(raw.get("Published", ""))
        sha1 = (raw.get("SHA-1") or "").strip().lower()
        filename = collapse_ws(raw.get("Filename", ""))
        download_url = collapse_ws(raw.get("Download URL", ""))

        repo_file = repo_file_path_from_download_url(download_url)
        repo_dir = dirname_repo_path(repo_file)

        readme_matches = folder_records.get(repo_dir, [])
        unique_meta = {
            (
                collapse_ws(r["vendor_raw"]),
                collapse_ws(r["title_from_readme"]),
                collapse_ws(r["source_url"]),
            )
            for r in readme_matches
        }

        if len(unique_meta) == 1:
            meta = readme_matches[0]
            vendor = collapse_ws(meta["vendor_raw"])
            title = collapse_ws(meta["title_from_readme"])
            source_url = collapse_ws(meta["source_url"])
            readme_line = meta["readme_line"]
            metadata_status = "MATCHED_UNIQUE"
        elif len(unique_meta) > 1:
            vendor = ""
            title = ""
            source_url = ""
            readme_line = ""
            metadata_status = "AMBIGUOUS_README_FOLDER"
        else:
            vendor = ""
            title = ""
            source_url = ""
            readme_line = ""
            metadata_status = "NO_README_FOLDER_MATCH"

        dt = parse_date(published)
        year = dt.year if dt else None

        is_valid_sha1 = valid_sha1(sha1)
        is_first_sha1 = sha1 not in seen_sha1 if is_valid_sha1 else False
        if is_valid_sha1:
            seen_sha1.add(sha1)

        duplicate_group_size = len(by_sha1.get(sha1, [])) if is_valid_sha1 else 0
        exact_overlap_aptnotes = sha1 in existing_aptnotes_sha1 if is_valid_sha1 else False

        vendor_cf = casefold_vendor(vendor)
        vendor_known = bool(vendor_cf) and vendor_cf not in unknown_vendor_values

        eligible = (
            is_valid_sha1
            and is_first_sha1
            and not exact_overlap_aptnotes
            and metadata_status == "MATCHED_UNIQUE"
            and vendor_known
            and year is not None
            and year >= min_year
            and download_url.lower().endswith(".pdf")
        )

        rows.append({
            "index_rank": index_rank,
            "published": published,
            "published_year": year or "",
            "sha1": sha1,
            "sha1_valid": "YES" if is_valid_sha1 else "NO",
            "cybermonitor_sha1_group_size": duplicate_group_size,
            "is_first_row_for_sha1": "YES" if is_first_sha1 else "NO",
            "filename": filename,
            "download_url": download_url,
            "repo_file_path": repo_file,
            "repo_directory": repo_dir,
            "vendor_raw_from_readme": vendor,
            "vendor_casefold": vendor_cf,
            "title_from_readme": title,
            "original_source_url": source_url,
            "readme_line": readme_line,
            "readme_metadata_status": metadata_status,
            "exact_overlap_existing_aptnotes": "YES" if exact_overlap_aptnotes else "NO",
            "eligible_for_selection": "YES" if eligible else "NO",
        })

    eligible_rows = [r for r in rows if r["eligible_for_selection"] == "YES"]
    target = int(cfg["selection"]["target_reports"])
    seed = int(cfg["experiment"]["seed"])
    selected = round_robin_by_vendor(eligible_rows, target, seed)

    for rank, row in enumerate(selected, start=1):
        row["selection_rank"] = rank

    manual_rows = manual_sample(
        selected,
        int(cfg["manual_review"]["sample_size"]),
        seed,
    )

    inventory_fields = [
        "index_rank", "published", "published_year", "sha1", "sha1_valid",
        "cybermonitor_sha1_group_size", "is_first_row_for_sha1",
        "filename", "download_url", "repo_file_path", "repo_directory",
        "vendor_raw_from_readme", "vendor_casefold", "title_from_readme",
        "original_source_url", "readme_line", "readme_metadata_status",
        "exact_overlap_existing_aptnotes", "eligible_for_selection",
    ]
    write_csv(out_dir / "cybermonitor_inventory.csv", rows, inventory_fields)

    selection_fields = inventory_fields + ["selection_rank"]
    write_csv(out_dir / "cybermonitor_selected.csv", selected, selection_fields)

    write_csv(
        out_dir / "manual_cybermonitor_metadata_review_20.csv",
        manual_rows,
        [
            "review_rank", "sha1", "published", "vendor_raw_from_readme",
            "title_from_readme", "download_url",
            "vendor_ok", "date_ok", "title_ok", "notes",
        ],
    )

    # Publisher distribution for the eligible pool and selected subset.
    eligible_vendor_counts = Counter(r["vendor_raw_from_readme"] for r in eligible_rows)
    selected_vendor_counts = Counter(r["vendor_raw_from_readme"] for r in selected)

    vendor_rows = []
    vendors = sorted(
        set(eligible_vendor_counts) | set(selected_vendor_counts),
        key=str.casefold,
    )
    for vendor in vendors:
        vendor_rows.append({
            "vendor_raw_from_readme": vendor,
            "eligible_reports": eligible_vendor_counts[vendor],
            "selected_reports": selected_vendor_counts[vendor],
        })
    write_csv(
        out_dir / "vendor_distribution.csv",
        vendor_rows,
        ["vendor_raw_from_readme", "eligible_reports", "selected_reports"],
    )

    status_counts = Counter(r["readme_metadata_status"] for r in rows)
    exact_overlap_count = sum(
        r["exact_overlap_existing_aptnotes"] == "YES" for r in rows
    )
    internal_duplicate_extra = sum(
        1 for r in rows if r["sha1_valid"] == "YES" and r["is_first_row_for_sha1"] == "NO"
    )

    selected_years = [int(r["published_year"]) for r in selected if r["published_year"]]

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "source": {
            "repository": repo,
            "commit": commit,
            "index_url": index_url,
            "readme_url": readme_url,
            "index_sha256": sha256_bytes(index_bytes),
            "readme_sha256": sha256_bytes(readme_bytes),
        },
        "index_rows": len(rows),
        "valid_sha1_rows": sum(r["sha1_valid"] == "YES" for r in rows),
        "unique_valid_sha1_documents": len({
            r["sha1"] for r in rows if r["sha1_valid"] == "YES"
        }),
        "internal_duplicate_extra_rows": internal_duplicate_extra,
        "readme_metadata_status_counts": dict(status_counts),
        "exact_sha1_overlap_with_existing_aptnotes_rows": exact_overlap_count,
        "eligible_after_preselection_filters": len(eligible_rows),
        "eligible_distinct_vendors_casefold": len({
            r["vendor_casefold"] for r in eligible_rows
        }),
        "selection": {
            "target_reports": target,
            "selected_reports": len(selected),
            "selected_distinct_vendors_casefold": len({
                r["vendor_casefold"] for r in selected
            }),
            "year_min": min(selected_years) if selected_years else None,
            "year_max": max(selected_years) if selected_years else None,
            "method": "round_robin_by_vendor_recent_first_seed42",
        },
        "manual_metadata_review_sample": len(manual_rows),
        "important_note": (
            "This step downloads only pinned metadata (index.csv + README.md), not report PDFs. "
            "APTnotes exact SHA-1 overlaps are excluded before selection. Full combined "
            "deduplication must still be repeated after the CyberMonitor PDFs are downloaded."
        ),
    }

    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK1_CYBERMONITOR_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out_dir}")
    print(
        "\nNEXT_ACTION: review manual_cybermonitor_metadata_review_20.csv "
        "before downloading the selected PDFs."
    )


if __name__ == "__main__":
    main()
