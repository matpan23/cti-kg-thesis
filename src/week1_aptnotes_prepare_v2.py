from __future__ import annotations

import csv
import hashlib
import json
import random
import re
from collections import Counter, defaultdict, deque
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

import yaml

CONFIG_PATH = Path("configs/week1_aptnotes_v2.yaml")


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


def collapse_ws(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def source_key(value: str) -> str:
    """
    Conservative normalization only:
    - trim/collapse whitespace
    - case-insensitive comparison

    We intentionally DO NOT merge semantically different organization names
    (e.g. subsidiaries, renamed vendors, partner organizations).
    """
    return collapse_ws(value).casefold()


def choose_display_variant(variants: list[str]) -> str:
    """
    Choose a stable human-readable representative for a case-insensitive group.
    Prefer the most frequent raw spelling; break ties lexicographically.
    """
    counts = Counter(collapse_ws(v) for v in variants if collapse_ws(v))
    if not counts:
        return ""
    max_count = max(counts.values())
    best = sorted(v for v, c in counts.items() if c == max_count)
    return best[0]


def is_eligible(row: dict, cfg: dict) -> tuple[bool, str]:
    filename = collapse_ws(row.get("Filename", ""))
    link = collapse_ws(row.get("Link", ""))
    source = collapse_ws(row.get("Source", ""))
    title = collapse_ws(row.get("Title", ""))
    year = safe_int(collapse_ws(row.get("Year", "")))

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
        groups[row["_source_key"]].append(row)

    for key in groups:
        groups[key].sort(
            key=lambda r: (
                parse_date(r.get("Date", "")),
                collapse_ws(r.get("Filename", "")).casefold(),
            ),
            reverse=True,
        )

    keys = sorted(groups.keys())
    rng = random.Random(seed)
    rng.shuffle(keys)

    queues = {key: deque(groups[key]) for key in keys}
    selected = []
    while len(selected) < target:
        progressed = False
        for key in keys:
            if queues[key] and len(selected) < target:
                selected.append(queues[key].popleft())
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
        rows = [dict(r) for r in csv.DictReader(f)]

    # Build conservative case-insensitive source groups.
    variants_by_key = defaultdict(list)
    for row in rows:
        raw_source = collapse_ws(row.get("Source", ""))
        key = source_key(raw_source)
        if key:
            variants_by_key[key].append(raw_source)

    canonical_source = {
        key: choose_display_variant(variants)
        for key, variants in variants_by_key.items()
    }

    eligible = []
    excluded = []
    for idx, row in enumerate(rows, start=1):
        raw_source = collapse_ws(row.get("Source", ""))
        key = source_key(raw_source)
        row["_index_row"] = idx
        row["_source_raw"] = raw_source
        row["_source_key"] = key
        row["_source_canonical"] = canonical_source.get(key, raw_source)
        ok, reason = is_eligible(row, cfg)
        row["_eligibility_reason"] = reason
        if ok:
            eligible.append(row)
        else:
            excluded.append(row)

    target = int(selection["target_reports"])
    strategy = selection["strategy"]
    if strategy != "round_robin_by_source_recent":
        raise SystemExit(f"Unsupported strategy: {strategy}")

    selected = round_robin_by_source_recent(eligible, target, seed)

    selected_key_to_rank = {}
    for rank, row in enumerate(selected, start=1):
        row["_selection_rank"] = rank
        unique_key = (
            row.get("Filename", ""),
            row.get("SHA-1", ""),
            row.get("Link", ""),
            row["_index_row"],
        )
        selected_key_to_rank[unique_key] = rank

    candidate_rows = []
    for idx, row in enumerate(rows, start=1):
        raw_source = collapse_ws(row.get("Source", ""))
        key = source_key(raw_source)
        eligible_flag, reason = is_eligible(row, cfg)
        unique_key = (row.get("Filename", ""), row.get("SHA-1", ""), row.get("Link", ""), idx)
        rank = selected_key_to_rank.get(unique_key, "")
        candidate_rows.append({
            "selected": "YES" if rank != "" else "NO",
            "selection_rank": rank,
            "eligibility": "ELIGIBLE" if eligible_flag else "EXCLUDED",
            "eligibility_reason": reason,
            "Filename": row.get("Filename", ""),
            "Title": row.get("Title", ""),
            "Source_raw": raw_source,
            "Source_canonical": canonical_source.get(key, raw_source),
            "Source_key": key,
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
            "Source_raw": row["_source_raw"],
            "Source_canonical": row["_source_canonical"],
            "Source_key": row["_source_key"],
            "Link": row.get("Link", ""),
            "SHA-1": row.get("SHA-1", ""),
            "Date": row.get("Date", ""),
            "Year": row.get("Year", ""),
        })

    candidate_fields = [
        "selected", "selection_rank", "eligibility", "eligibility_reason",
        "Filename", "Title", "Source_raw", "Source_canonical", "Source_key",
        "Link", "SHA-1", "Date", "Year"
    ]
    write_csv(output_dir / "aptnotes_all_candidates.csv", candidate_rows, candidate_fields)

    selected_fields = [
        "selection_rank", "Filename", "Title",
        "Source_raw", "Source_canonical", "Source_key",
        "Link", "SHA-1", "Date", "Year"
    ]
    write_csv(output_dir / "aptnotes_selected_candidates.csv", selected_rows, selected_fields)

    selected_source_counts = Counter(r["Source_key"] for r in selected_rows)
    source_count_rows = []
    for key, count in sorted(selected_source_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        source_count_rows.append({
            "Source_key": key,
            "Source_canonical": canonical_source.get(key, key),
            "selected_reports": count,
        })
    write_csv(
        output_dir / "aptnotes_selected_source_counts.csv",
        source_count_rows,
        ["Source_key", "Source_canonical", "selected_reports"],
    )

    variant_rows = []
    for key, variants in sorted(variants_by_key.items()):
        counts = Counter(variants)
        for variant, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].casefold())):
            variant_rows.append({
                "Source_key": key,
                "Source_canonical": canonical_source[key],
                "Source_raw_variant": variant,
                "occurrences_in_index": count,
            })
    write_csv(
        output_dir / "aptnotes_source_variants.csv",
        variant_rows,
        ["Source_key", "Source_canonical", "Source_raw_variant", "occurrences_in_index"],
    )

    rng = random.Random(seed)
    review_pool = selected_rows.copy()
    rng.shuffle(review_pool)
    review = review_pool[: min(20, len(review_pool))]
    review_rows = []
    for row in review:
        review_rows.append({
            **row,
            "source_ok": "",
            "date_ok": "",
            "title_ok": "",
            "notes": "",
        })
    write_csv(
        output_dir / "manual_aptnotes_metadata_review_20.csv",
        review_rows,
        selected_fields + ["source_ok", "date_ok", "title_ok", "notes"],
    )

    year_counts = Counter((r.get("Year") or "").strip() for r in selected)

    raw_source_distinct = len({collapse_ws(r.get("Source", "")) for r in eligible if collapse_ws(r.get("Source", ""))})
    normalized_source_distinct = len({r["_source_key"] for r in eligible if r["_source_key"]})
    selected_normalized_source_distinct = len({r["_source_key"] for r in selected if r["_source_key"]})

    variant_group_count = sum(
        1 for key, variants in variants_by_key.items()
        if len(set(variants)) > 1
    )

    summary = {
        "experiment_id": exp["id"],
        "seed": seed,
        "source": "APTnotes official data repository",
        "metadata_urls": {"csv": csv_url, "json": json_url},
        "metadata_hashes": metadata_hashes,
        "index_entries_total": len(rows),
        "eligible_entries": len(eligible),
        "excluded_entries": len(excluded),
        "selection_strategy": strategy,
        "target_reports": target,
        "selected_reports": len(selected),
        "source_normalization": "strip + whitespace collapse + casefold only",
        "distinct_sources_raw_eligible": raw_source_distinct,
        "distinct_sources_normalized_eligible": normalized_source_distinct,
        "case_variant_groups_detected": variant_group_count,
        "distinct_sources_selected_normalized": selected_normalized_source_distinct,
        "selected_year_counts": dict(sorted(year_counts.items())),
        "top_selected_sources": source_count_rows[:20],
        "important_note": (
            "No threat report was downloaded. V2 fixes the V1 source-count inflation caused by "
            "case-only variants such as 'CISA'/'cisa' and uses normalized source keys for round-robin selection."
        ),
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK1_APTNOTES_PREPARE_V2_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Outputs written to: {output_dir}")
    print("\nNEXT_ACTION: inspect this V2 summary before any report download.")


if __name__ == "__main__":
    main()
