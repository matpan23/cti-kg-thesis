from __future__ import annotations

import argparse
import csv
import hashlib
import json
import mimetypes
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests
import yaml
from bs4 import BeautifulSoup


ALLOWED_REVIEW_VALUES = {"YES", "NO", "UNCERTAIN"}
USER_AGENT = "cti-kg-thesis/1.0 (+academic research; APTnotes corpus acquisition)"

MIME_EXTENSIONS = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "text/plain": ".txt",
    "text/html": ".html",
    "application/rtf": ".rtf",
    "text/rtf": ".rtf",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}


def sanitize_filename(value: str, max_len: int = 140) -> str:
    value = (value or "").strip()
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", " ", value).strip(" .")
    if not value:
        value = "unnamed"
    return value[:max_len]


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_expected_sha1(value: str) -> str:
    return (value or "").strip().lower()


def load_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def validate_manual_review(review_path: Path) -> dict:
    rows = load_csv(review_path)
    if len(rows) != 20:
        raise SystemExit(
            f"Manual review must contain exactly 20 rows; found {len(rows)} in {review_path}"
        )

    cols = ["source_ok", "date_ok", "title_ok"]
    counts = {col: Counter() for col in cols}

    for i, row in enumerate(rows, start=1):
        for col in cols:
            value = (row.get(col) or "").strip().upper()
            if value not in ALLOWED_REVIEW_VALUES:
                raise SystemExit(
                    f"Manual review incomplete/invalid at row {i}, column {col}: {value!r}. "
                    f"Allowed values: {sorted(ALLOWED_REVIEW_VALUES)}"
                )
            counts[col][value] += 1

    return {
        col: {key: counts[col].get(key, 0) for key in ["YES", "NO", "UNCERTAIN"]}
        for col in cols
    }


def extract_box_direct_url(html: str) -> Optional[str]:
    """
    Reimplements the public APTnotes tools strategy, with extra fallbacks.

    Official APTnotes tools parse Box's preview page and use the
    '/app-api/enduserapp/shared-item' structure to recover sharedName + itemID.
    """

    # Strategy 1: legacy structure used by the official APTnotes tool.
    try:
        soup = BeautifulSoup(html, "lxml")
        scripts = soup.find_all("script")
        for script in reversed(scripts):
            text = script.string or script.get_text() or ""
            if "/app-api/enduserapp/shared-item" not in text:
                continue

            # Look for assignment fragments that may contain a JSON object.
            for section in text.split(";"):
                if "/app-api/enduserapp/shared-item" not in section or "=" not in section:
                    continue
                rhs = section.split("=", 1)[1].strip()
                try:
                    obj = json.loads(rhs)
                except Exception:
                    continue
                api = obj.get("/app-api/enduserapp/shared-item")
                if isinstance(api, dict):
                    shared_name = api.get("sharedName")
                    item_id = api.get("itemID")
                    if shared_name and item_id:
                        return (
                            "https://app.box.com/index.php"
                            f"?rm=box_download_shared_file&shared_name={shared_name}&file_id=f_{item_id}"
                        )
    except Exception:
        pass

    # Strategy 2: current/alternate JSON snippets in page source.
    patterns = [
        (
            r'"sharedName"\s*:\s*"([^"]+)"',
            r'"itemID"\s*:\s*"?(\d+)"?',
        ),
        (
            r'\\"sharedName\\"\s*:\s*\\"([^\\"]+)\\"',
            r'\\"itemID\\"\s*:\s*\\"?(\d+)\\"?',
        ),
    ]
    for p_shared, p_item in patterns:
        m_shared = re.search(p_shared, html)
        m_item = re.search(p_item, html)
        if m_shared and m_item:
            shared_name = m_shared.group(1)
            item_id = m_item.group(1)
            return (
                "https://app.box.com/index.php"
                f"?rm=box_download_shared_file&shared_name={shared_name}&file_id=f_{item_id}"
            )

    return None


def infer_extension(filename: str, content_type: str, final_url: str) -> str:
    # Preserve an existing useful extension first.
    suffix = Path(filename).suffix.lower()
    if suffix and len(suffix) <= 8:
        return suffix

    mime = (content_type or "").split(";", 1)[0].strip().lower()
    if mime in MIME_EXTENSIONS:
        return MIME_EXTENSIONS[mime]

    # Try URL path.
    url_suffix = Path(urlparse(final_url).path).suffix.lower()
    if url_suffix and len(url_suffix) <= 8:
        return url_suffix

    guessed = mimetypes.guess_extension(mime) if mime else None
    return guessed or ""


def request_with_retries(
    session: requests.Session,
    url: str,
    *,
    timeout: int,
    retries: int,
    backoff_seconds: float,
    stream: bool = False,
) -> requests.Response:
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(
                url,
                timeout=timeout,
                allow_redirects=True,
                stream=stream,
                headers={"User-Agent": USER_AGENT},
            )
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                wait = backoff_seconds * (2 ** (attempt - 1))
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_error = exc
            if attempt >= retries:
                raise
            wait = backoff_seconds * (2 ** (attempt - 1))
            time.sleep(wait)
    raise last_error  # pragma: no cover


def existing_verified_file(year_dir: Path, expected_sha1: str) -> Optional[Path]:
    if not year_dir.exists():
        return None
    for path in year_dir.iterdir():
        if not path.is_file() or path.suffix == ".part":
            continue
        try:
            if sha1_file(path) == expected_sha1:
                return path
        except OSError:
            continue
    return None


def download_one(row: dict, cfg: dict, session: requests.Session) -> dict:
    rank = int(row["selection_rank"])
    year = (row.get("Year") or "unknown").strip() or "unknown"
    source = (row.get("Source_canonical") or row.get("Source_raw") or "unknown").strip()
    filename_meta = (row.get("Filename") or f"report_{rank}").strip()
    link = (row.get("Link") or "").strip()
    expected_sha1 = normalize_expected_sha1(row.get("SHA-1", ""))

    raw_root = Path(cfg["paths"]["raw_dir"])
    year_dir = raw_root / sanitize_filename(year)
    year_dir.mkdir(parents=True, exist_ok=True)

    result = {
        "selection_rank": rank,
        "Year": year,
        "Date": row.get("Date", ""),
        "Title": row.get("Title", ""),
        "Source_raw": row.get("Source_raw", ""),
        "Source_canonical": row.get("Source_canonical", ""),
        "Filename_metadata": filename_meta,
        "Box_link": link,
        "expected_sha1": expected_sha1,
        "status": "",
        "download_method": "",
        "http_status": "",
        "content_type": "",
        "bytes": "",
        "actual_sha1": "",
        "local_path": "",
        "final_url": "",
        "error": "",
    }

    if not link or not expected_sha1:
        result["status"] = "INVALID_METADATA"
        result["error"] = "Missing Box link or SHA-1"
        return result

    existing = existing_verified_file(year_dir, expected_sha1)
    if existing:
        result["status"] = "EXISTING_VERIFIED"
        result["download_method"] = "local_sha1_reuse"
        result["actual_sha1"] = expected_sha1
        result["bytes"] = existing.stat().st_size
        result["local_path"] = existing.as_posix()
        return result

    timeout = int(cfg["network"]["timeout_seconds"])
    retries = int(cfg["network"]["retries"])
    backoff = float(cfg["network"]["backoff_seconds"])

    try:
        preview = request_with_retries(
            session, link, timeout=timeout, retries=retries, backoff_seconds=backoff
        )
        result["http_status"] = preview.status_code

        direct_url = extract_box_direct_url(preview.text)
        if direct_url:
            candidate_urls = [("aptnotes_box_parser", direct_url)]
        else:
            # Public Box shared links often support a download query parameter.
            separator = "&" if "?" in link else "?"
            candidate_urls = [("box_download_query_fallback", f"{link}{separator}download=1")]

        last_mismatch = None
        for method, file_url in candidate_urls:
            try:
                response = request_with_retries(
                    session,
                    file_url,
                    timeout=timeout,
                    retries=retries,
                    backoff_seconds=backoff,
                    stream=True,
                )
                content_type = response.headers.get("Content-Type", "")
                extension = infer_extension(filename_meta, content_type, response.url)

                stem = sanitize_filename(Path(filename_meta).stem if Path(filename_meta).suffix else filename_meta)
                source_part = sanitize_filename(source, max_len=60)
                final_name = f"{rank:04d}__{source_part}__{stem}{extension}"
                final_path = year_dir / final_name
                part_path = final_path.with_suffix(final_path.suffix + ".part")

                h = hashlib.sha1()
                total = 0
                with part_path.open("wb") as f:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        f.write(chunk)
                        h.update(chunk)
                        total += len(chunk)

                actual_sha1 = h.hexdigest()
                result["download_method"] = method
                result["content_type"] = content_type
                result["bytes"] = total
                result["actual_sha1"] = actual_sha1
                result["final_url"] = response.url

                if actual_sha1 != expected_sha1:
                    part_path.unlink(missing_ok=True)
                    last_mismatch = (
                        f"SHA-1 mismatch: expected {expected_sha1}, got {actual_sha1}"
                    )
                    continue

                os.replace(part_path, final_path)
                result["status"] = "DOWNLOADED_VERIFIED"
                result["local_path"] = final_path.as_posix()
                return result

            except Exception as inner_exc:
                last_mismatch = f"{type(inner_exc).__name__}: {inner_exc}"
                continue

        result["status"] = "DOWNLOAD_FAILED"
        result["error"] = last_mismatch or "No valid download method succeeded"
        return result

    except Exception as exc:
        result["status"] = "DOWNLOAD_FAILED"
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    selected_csv = Path(cfg["paths"]["selected_csv"])
    review_csv = Path(cfg["paths"]["manual_review_csv"])
    output_dir = Path(cfg["paths"]["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    review_summary = validate_manual_review(review_csv)
    print("MANUAL_REVIEW_PREFLIGHT_OK")
    print(json.dumps(review_summary, indent=2))

    rows = load_csv(selected_csv)
    rows.sort(key=lambda r: int(r["selection_rank"]))

    limit = cfg["download"].get("limit")
    if limit is not None:
        rows = rows[: int(limit)]

    print(f"Starting APTnotes acquisition for {len(rows)} selected reports...")

    session = requests.Session()
    results = []
    pause = float(cfg["network"].get("pause_between_reports_seconds", 0.5))

    for index, row in enumerate(rows, start=1):
        result = download_one(row, cfg, session)
        results.append(result)
        print(
            f"[{index:03d}/{len(rows):03d}] rank={result['selection_rank']} "
            f"status={result['status']} source={result['Source_canonical']}"
        )
        if result["error"]:
            print(f"    error: {result['error']}")
        if pause > 0 and index < len(rows):
            time.sleep(pause)

    fields = [
        "selection_rank", "Year", "Date", "Title",
        "Source_raw", "Source_canonical", "Filename_metadata", "Box_link",
        "expected_sha1", "status", "download_method", "http_status",
        "content_type", "bytes", "actual_sha1", "local_path", "final_url", "error",
    ]
    write_csv(output_dir / "download_manifest.csv", results, fields)

    success_statuses = {"DOWNLOADED_VERIFIED", "EXISTING_VERIFIED"}
    successful = [r for r in results if r["status"] in success_statuses]
    failures = [r for r in results if r["status"] not in success_statuses]
    write_csv(output_dir / "successful_reports.csv", successful, fields)
    write_csv(output_dir / "failures.csv", failures, fields)

    status_counts = Counter(r["status"] for r in results)
    content_type_counts = Counter(
        (r["content_type"] or "").split(";", 1)[0].strip().lower()
        for r in successful
        if r["content_type"]
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "config": str(cfg_path),
        "requested_reports": len(rows),
        "successful_verified_reports": len(successful),
        "failed_reports": len(failures),
        "status_counts": dict(status_counts),
        "manual_review_summary": review_summary,
        "content_type_counts": dict(content_type_counts),
        "raw_dir": cfg["paths"]["raw_dir"],
        "sha1_verification_required": True,
        "important_note": (
            "A file counts as successfully acquired only when its downloaded bytes match "
            "the SHA-1 published in the official APTnotes index."
        ),
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nWEEK1_APTNOTES_DOWNLOAD_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Outputs written to: {output_dir}")


if __name__ == "__main__":
    main()
