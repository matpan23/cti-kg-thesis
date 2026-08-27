from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import quote

import requests
import yaml


ALLOWED_REVIEW_VALUES = {"YES", "NO", "UNCERTAIN"}


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def validate_manual_review(path: Path, expected_rows: int, max_uncertain_rows: int) -> dict:
    rows = read_csv(path)
    if len(rows) != expected_rows:
        raise SystemExit(
            f"Expected {expected_rows} manual metadata-review rows, found {len(rows)}."
        )

    any_no = 0
    uncertain_rows = 0

    for idx, row in enumerate(rows, start=1):
        row_has_uncertain = False
        for field in ("vendor_ok", "date_ok", "title_ok"):
            value = (row.get(field) or "").strip().upper()
            if value not in ALLOWED_REVIEW_VALUES:
                raise SystemExit(
                    f"Invalid/incomplete manual review value at row {idx}, "
                    f"field {field}: {value!r}"
                )
            if value == "NO":
                any_no += 1
            if value == "UNCERTAIN":
                row_has_uncertain = True
        if row_has_uncertain:
            uncertain_rows += 1

    if any_no:
        raise SystemExit(
            f"Manual metadata QA contains {any_no} NO judgment(s). "
            "Resolve those before downloading."
        )

    if uncertain_rows > max_uncertain_rows:
        raise SystemExit(
            f"Manual metadata QA contains {uncertain_rows} rows with UNCERTAIN, "
            f"but max_uncertain_rows={max_uncertain_rows}."
        )

    return {
        "reviewed_rows": len(rows),
        "no_judgments": any_no,
        "rows_with_any_uncertain": uncertain_rows,
    }


def pinned_raw_url(repository: str, commit: str, repo_file_path: str) -> str:
    # quote each path component but preserve slashes
    encoded = "/".join(quote(part) for part in repo_file_path.split("/"))
    return f"https://raw.githubusercontent.com/{repository}/{commit}/{encoded}"


def request_bytes(
    session: requests.Session,
    url: str,
    timeout: int,
    retries: int,
) -> tuple[bytes, int, str]:
    last_exc = None

    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout)
            status = response.status_code
            response.raise_for_status()
            return response.content, status, response.headers.get("content-type", "")
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(2 ** (attempt - 1))

    raise RuntimeError(
        f"Failed GET after {retries} attempt(s): {url}: "
        f"{type(last_exc).__name__}: {last_exc}"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    selected_path = Path(cfg["paths"]["selected_csv"])
    review_path = Path(cfg["paths"]["manual_review_csv"])
    raw_root = Path(cfg["paths"]["raw_pdf_dir"])
    output_dir = Path(cfg["paths"]["output_dir"])

    raw_root.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    review_summary = validate_manual_review(
        review_path,
        int(cfg["validation"]["expected_manual_review_rows"]),
        int(cfg["validation"]["max_uncertain_rows"]),
    )

    rows = read_csv(selected_path)
    expected_selected = int(cfg["validation"]["expected_selected_rows"])
    if len(rows) != expected_selected:
        raise SystemExit(
            f"Expected {expected_selected} rows in selected CSV, found {len(rows)}."
        )

    run_limit = int(cfg["download"]["run_limit"])
    if run_limit <= 0 or run_limit > len(rows):
        run_limit = len(rows)

    work = rows[:run_limit]

    repository = cfg["source"]["repository"]
    commit = cfg["source"]["commit"]
    timeout = int(cfg["network"]["timeout_seconds"])
    retries = int(cfg["network"]["retries"])
    pause = float(cfg["network"]["pause_seconds_between_downloads"])

    session = requests.Session()
    session.headers.update({
        "User-Agent": "cti-kg-thesis/1.0 academic-research cybermonitor-download"
    })

    manifest = []
    successes = []
    failures = []

    counters = {
        "DOWNLOADED_VERIFIED": 0,
        "EXISTING_VERIFIED": 0,
        "FAILED": 0,
    }

    for idx, row in enumerate(work, start=1):
        expected_sha1 = (row.get("sha1") or "").strip().lower()
        year = str(row.get("published_year") or "unknown").strip() or "unknown"
        repo_file_path = (row.get("repo_file_path") or "").strip()

        if len(expected_sha1) != 40 or not repo_file_path:
            record = {
                "selection_rank": row.get("selection_rank", ""),
                "sha1": expected_sha1,
                "published": row.get("published", ""),
                "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                "title_from_readme": row.get("title_from_readme", ""),
                "repo_file_path": repo_file_path,
                "pinned_download_url": "",
                "local_raw_path": "",
                "status": "FAILED",
                "http_status": "",
                "content_type": "",
                "downloaded_bytes": 0,
                "actual_sha1": "",
                "error": "invalid expected SHA-1 or missing repo_file_path",
            }
            manifest.append(record)
            failures.append(record)
            counters["FAILED"] += 1
            continue

        local_path = raw_root / year / f"{expected_sha1}.pdf"
        local_path.parent.mkdir(parents=True, exist_ok=True)

        pinned_url = pinned_raw_url(repository, commit, repo_file_path)

        # Resume safely: only trust an existing file if its SHA-1 matches.
        if local_path.exists():
            existing_bytes = local_path.read_bytes()
            existing_sha1 = sha1_bytes(existing_bytes)
            if existing_sha1 == expected_sha1:
                record = {
                    "selection_rank": row.get("selection_rank", ""),
                    "sha1": expected_sha1,
                    "published": row.get("published", ""),
                    "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                    "title_from_readme": row.get("title_from_readme", ""),
                    "repo_file_path": repo_file_path,
                    "pinned_download_url": pinned_url,
                    "local_raw_path": str(local_path),
                    "status": "EXISTING_VERIFIED",
                    "http_status": "",
                    "content_type": "",
                    "downloaded_bytes": len(existing_bytes),
                    "actual_sha1": existing_sha1,
                    "error": "",
                }
                manifest.append(record)
                successes.append(record)
                counters["EXISTING_VERIFIED"] += 1
                print(
                    f"[{idx:03d}/{len(work):03d}] EXISTING_VERIFIED "
                    f"{expected_sha1} {row.get('vendor_raw_from_readme','')}"
                )
                continue

        try:
            data, http_status, content_type = request_bytes(
                session, pinned_url, timeout, retries
            )
            actual_sha1 = sha1_bytes(data)

            if actual_sha1 != expected_sha1:
                raise RuntimeError(
                    f"SHA-1 mismatch: expected {expected_sha1}, got {actual_sha1}"
                )

            temp_path = local_path.with_suffix(".pdf.part")
            temp_path.write_bytes(data)
            temp_path.replace(local_path)

            record = {
                "selection_rank": row.get("selection_rank", ""),
                "sha1": expected_sha1,
                "published": row.get("published", ""),
                "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                "title_from_readme": row.get("title_from_readme", ""),
                "repo_file_path": repo_file_path,
                "pinned_download_url": pinned_url,
                "local_raw_path": str(local_path),
                "status": "DOWNLOADED_VERIFIED",
                "http_status": http_status,
                "content_type": content_type,
                "downloaded_bytes": len(data),
                "actual_sha1": actual_sha1,
                "error": "",
            }
            manifest.append(record)
            successes.append(record)
            counters["DOWNLOADED_VERIFIED"] += 1

            print(
                f"[{idx:03d}/{len(work):03d}] DOWNLOADED_VERIFIED "
                f"{expected_sha1} {row.get('vendor_raw_from_readme','')}"
            )

        except Exception as exc:
            record = {
                "selection_rank": row.get("selection_rank", ""),
                "sha1": expected_sha1,
                "published": row.get("published", ""),
                "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                "title_from_readme": row.get("title_from_readme", ""),
                "repo_file_path": repo_file_path,
                "pinned_download_url": pinned_url,
                "local_raw_path": str(local_path),
                "status": "FAILED",
                "http_status": "",
                "content_type": "",
                "downloaded_bytes": 0,
                "actual_sha1": "",
                "error": f"{type(exc).__name__}: {exc}",
            }
            manifest.append(record)
            failures.append(record)
            counters["FAILED"] += 1
            print(
                f"[{idx:03d}/{len(work):03d}] FAILED "
                f"{expected_sha1}: {type(exc).__name__}: {exc}"
            )

        if pause:
            time.sleep(pause)

    fields = [
        "selection_rank",
        "sha1",
        "published",
        "vendor_raw_from_readme",
        "title_from_readme",
        "repo_file_path",
        "pinned_download_url",
        "local_raw_path",
        "status",
        "http_status",
        "content_type",
        "downloaded_bytes",
        "actual_sha1",
        "error",
    ]

    write_csv(output_dir / "download_manifest.csv", manifest, fields)
    write_csv(output_dir / "successful_reports.csv", successes, fields)
    write_csv(output_dir / "failures.csv", failures, fields)

    successful_verified = (
        counters["DOWNLOADED_VERIFIED"] + counters["EXISTING_VERIFIED"]
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": cfg["experiment"]["seed"],
        "source": {
            "repository": repository,
            "commit": commit,
        },
        "manual_metadata_review_preflight": review_summary,
        "selected_csv_rows": len(rows),
        "requested_this_run": len(work),
        "download_status_counts": counters,
        "successful_verified": successful_verified,
        "failed": counters["FAILED"],
        "all_requested_verified": successful_verified == len(work),
        "raw_pdf_dir": str(raw_root),
        "important_note": (
            "Every retained PDF is accepted only if SHA-1(downloaded bytes) equals "
            "the SHA-1 published in the pinned CyberMonitor index. Existing files "
            "are reused only after the same verification."
        ),
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if failures:
        print("\nWEEK1_CYBERMONITOR_DOWNLOAD_COMPLETED_WITH_FAILURES")
    else:
        print("\nWEEK1_CYBERMONITOR_DOWNLOAD_OK")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")


if __name__ == "__main__":
    main()
