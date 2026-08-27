from __future__ import annotations

import csv
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict, deque
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

import yaml

CONFIG_PATH = Path("configs/week1_aptnotes.yaml")


def download_bytes(url: str, timeout: int = 60) -> bytes:
    req = Request(
        url,
        headers={
            "User-Agent": "cti-kg-thesis/1.0 (+academic research; APTnotes metadata acquisition)"
        },
    )
    with urlopen(req, timeout=timeout) as response:
        return response.read()


def parse_date(value: str) -> datetime:
    value = (value or "").strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    return datetime.min


def safe_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def is_eligible(row: dict, cfg: dict) -> tuple[bool, str]:
    filename = (row.get("Filename") or "").strip()
    link = (row.get("Link") or "").strip()
    source = (row.get("Source") or "").strip()
    title = (row.get("Title") or "").strip()
    year = safe_int((row.get("Year") or "").strip())

    if not filename or not link or not source or not title:
        return False, "missing_required_metadata"

    min_year = cfg["selection"].get("min_year")
    max_year = cfg["selection"].get("max_year")
    if min_year is not None and year is not None and year < int(min_year):
        return False, "before_min_year"
    if max_year is not None and year is not None and year > int(max_year):
        return False, "after_max_year"

    excluded_ext = {e.lower() for e in cfg["selection"].get("exclude_extensions", [])}
    suffix = Path(filename).suffix.lower()
    if suffix and suffix in excluded_ext:
        return False, f"excluded_extension:{suffix}"

    return True, "eligible"


def round_robin_by_source_recent(rows: list[dict], target: int, seed: int) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[(row.get("Source") or "").strip()].append(row)

    for source in groups:
        groups[source].sort(
            key=lambda r: (
                parse_date(r.get("Date", "")),
                (r.get("Filename") or "").casefold(),
            ),
            reverse=True,
        )

    # Deterministic but seed-aware ordering of sources.
    sources = sorted(groups.keys(), key=str.casefold)
    rng = random.Random(seed)
    rng.shuffle(sources)

    queues = {source: deque(groups[source]) for source in sources}
    selected = []
    while len(selected) < target:
        progressed = False
        for source in sources:
            q = queues[source]
            if q and len(selected) < target:
                selected.append(q.popleft())
                progressed = True
        if not progressed:
            break
    return selected


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    if not CONFIG_PATH.exists():
        raise SystemExit(f"Missing config: {CONFIG_PATH}")

    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    exp = cfg["experiment"]
    acquisition = cfg["acquisition"]
    selection = cfg["selection"]

    seed = int(exp["seed"])
    metadata_dir = Path(acquisition["metadata_dir"])
    output_dir = Path(acquisition["output_dir"])
    metadata_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_url = acquisition["aptnotes_csv_url"]
    json_url = acquisition["aptnotes_json_url"]

    print("Downloading official APTnotes metadata...")
    csv_bytes = download_bytes(csv_url)
    json_bytes = download_bytes(json_url)

    csv_path = metadata_dir / "APTnotes.csv"
    json_path = metadata_dir / "APTnotes.json"
    csv_path.write_bytes(csv_bytes)
    json_path.write_bytes(json_bytes)

    metadata_hashes = {
        "APTnotes.csv_sha256": hashlib.sha256(csv_bytes).hexdigest(),
        "APTnotes.json_sha256": hashlib.sha256(json_bytes).hexdigest(),
    }

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    eligible = []
    excluded = []
    for idx, row in enumerate(rows, start=1):
        row = dict(row)
        row["_index_row"] = idx
        ok, reason = is_eligible(row, cfg)
        row["_eligibility_reason"] = reason
        if ok:
            eligible.append(row)
        else:
            excluded.append(row)

    strategy = selection["strategy"]
    target = int(selection["target_reports"])
    if strategy != "round_robin_by_source_recent":
        raise SystemExit(f"Unsupported strategy: {strategy}")

    selected = round_robin_by_source_recent(eligible, target, seed)

    selected_ids = set()
    for rank, row in enumerate(selected, start=1):
        key = (row.get("Filename", ""), row.get("SHA-1", ""), row.get("Link", ""))
        selected_ids.add(key)
        row["_selection_rank"] = rank

    candidate_rows = []
    for row in rows:
        key = (row.get("Filename", ""), row.get("SHA-1", ""), row.get("Link", ""))
        eligible_flag, reason = is_eligible(row, cfg)
        candidate_rows.append({
            "selected": "YES" if key in selected_ids else "NO",
            "selection_rank": next((r.get("_selection_rank") for r in selected if (
                r.get("Filename", ""), r.get("SHA-1", ""), r.get("Link", "")
            ) == key), ""),
            "eligibility": "ELIGIBLE" if eligible_flag else "EXCLUDED",
            "eligibility_reason": reason,
            "Filename": row.get("Filename", ""),
            "Title": row.get("Title", ""),
            "Source": row.get("Source", ""),
            "Link": row.get("Link", ""),
            "SHA-1": row.get("SHA-1", ""),
            "Date": row.get("Date", ""),
            "Year": row.get("Year", ""),
        })

    selected_rows = []
    for row in selected:
        selected_rows.append({
            "selection_rank": row["_selection_rank"],
            "Filename": row.get("Filename", ""),
            "Title": row.get("Title", ""),
            "Source": row.get("Source", ""),
            "Link": row.get("Link", ""),
            "SHA-1": row.get("SHA-1", ""),
            "Date": row.get("Date", ""),
            "Year": row.get("Year", ""),
        })

    common_fields = [
        "selected", "selection_rank", "eligibility", "eligibility_reason",
        "Filename", "Title", "Source", "Link", "SHA-1", "Date", "Year"
    ]
    write_csv(output_dir / "aptnotes_all_candidates.csv", candidate_rows, common_fields)

    selected_fields = ["selection_rank", "Filename", "Title", "Source", "Link", "SHA-1", "Date", "Year"]
    write_csv(output_dir / "aptnotes_selected_candidates.csv", selected_rows, selected_fields)

    source_counts = Counter((r.get("Source") or "").strip() for r in selected)
    year_counts = Counter((r.get("Year") or "").strip() for r in selected)

    source_rows = [
        {"source": source, "selected_reports": count}
        for source, count in sorted(source_counts.items(), key=lambda kv: (-kv[1], kv[0].casefold()))
    ]
    write_csv(output_dir / "aptnotes_selected_source_counts.csv", source_rows, ["source", "selected_reports"])

    # Manual metadata review sample, deterministic.
    rng = random.Random(seed)
    review_pool = selected_rows.copy()
    rng.shuffle(review_pool)
    review = review_pool[: min(20, len(review_pool))]
    review_rows = []
    for row in review:
        review_rows.append({
            **row,
            "vendor_ok": "",
            "date_ok": "",
            "title_ok": "",
            "notes": "",
        })
    write_csv(
        output_dir / "manual_aptnotes_metadata_review_20.csv",
        review_rows,
        selected_fields + ["vendor_ok", "date_ok", "title_ok", "notes"],
    )

    summary = {
        "experiment_id": exp["id"],
        "seed": seed,
        "source": "APTnotes official data repository",
        "metadata_urls": {
            "csv": csv_url,
            "json": json_url,
        },
        "metadata_hashes": metadata_hashes,
        "index_entries_total": len(rows),
        "eligible_entries": len(eligible),
        "excluded_entries": len(excluded),
        "selection_strategy": strategy,
        "target_reports": target,
        "selected_reports": len(selected),
        "distinct_sources_selected": len(source_counts),
        "selected_year_counts": dict(sorted(year_counts.items())),
        "top_selected_sources": source_rows[:20],
        "important_note": (
            "No threat report was downloaded in this step. This step freezes the official "
            "metadata snapshot and creates a deterministic, source-diverse candidate list."
        ),
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("WEEK1_APTNOTES_PREPARE_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Outputs written to: {output_dir}")
    print("\nNEXT_ACTION: review the summary and the 20-row metadata sample before downloading reports.")


if __name__ == "__main__":
    main()
