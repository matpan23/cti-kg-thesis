from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import yaml

ALLOWED = {"YES", "NO", "UNCERTAIN"}
FIELDS = ["vendor_ok", "date_ok", "title_ok"]

def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    review_path = Path(cfg["paths"]["manual_review_csv"])
    output_dir = Path(cfg["paths"]["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    expected_rows = int(cfg["validation"]["expected_rows"])
    rows = read_csv(review_path)

    if len(rows) != expected_rows:
        raise SystemExit(
            f"Expected {expected_rows} review rows, found {len(rows)}."
        )

    counts = {field: Counter() for field in FIELDS}
    invalid = []

    for i, row in enumerate(rows, start=1):
        for field in FIELDS:
            value = (row.get(field) or "").strip().upper()
            if value not in ALLOWED:
                invalid.append({
                    "row": i,
                    "review_rank": row.get("review_rank", ""),
                    "sha1": row.get("sha1", ""),
                    "field": field,
                    "value": value,
                })
            else:
                counts[field][value] += 1

    if invalid:
        invalid_path = output_dir / "invalid_review_values.json"
        invalid_path.write_text(
            json.dumps(invalid, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        raise SystemExit(
            f"Manual metadata review contains {len(invalid)} invalid/incomplete "
            f"cell(s). See {invalid_path}."
        )

    rows_with_any_no = 0
    rows_with_any_uncertain = 0
    rows_all_yes = 0
    flagged_rows = []

    for row in rows:
        values = {field: row[field].strip().upper() for field in FIELDS}

        if all(v == "YES" for v in values.values()):
            rows_all_yes += 1
        if any(v == "NO" for v in values.values()):
            rows_with_any_no += 1
        if any(v == "UNCERTAIN" for v in values.values()):
            rows_with_any_uncertain += 1

        if not all(v == "YES" for v in values.values()):
            flagged_rows.append({
                "review_rank": row.get("review_rank", ""),
                "sha1": row.get("sha1", ""),
                "published": row.get("published", ""),
                "vendor_raw_from_readme": row.get("vendor_raw_from_readme", ""),
                "title_from_readme": row.get("title_from_readme", ""),
                "vendor_ok": values["vendor_ok"],
                "date_ok": values["date_ok"],
                "title_ok": values["title_ok"],
                "notes": row.get("notes", ""),
            })

    if flagged_rows:
        with (output_dir / "flagged_metadata_rows.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            fieldnames = [
                "review_rank", "sha1", "published", "vendor_raw_from_readme",
                "title_from_readme", "vendor_ok", "date_ok", "title_ok", "notes",
            ]
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(flagged_rows)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": cfg["experiment"]["seed"],
        "review_file": str(review_path),
        "reviewed_rows": len(rows),
        "field_counts": {
            field: {
                "YES": counts[field]["YES"],
                "NO": counts[field]["NO"],
                "UNCERTAIN": counts[field]["UNCERTAIN"],
            }
            for field in FIELDS
        },
        "row_level_counts": {
            "rows_all_yes": rows_all_yes,
            "rows_with_any_no": rows_with_any_no,
            "rows_with_any_uncertain": rows_with_any_uncertain,
            "flagged_rows_total": len(flagged_rows),
        },
        "preflight_status": (
            "PASS_ALL_YES"
            if rows_all_yes == len(rows)
            else "REVIEW_FLAGGED_ROWS_BEFORE_DOWNLOAD"
        ),
        "important_note": (
            "This script validates completion and summarizes manual metadata QA. "
            "Any NO or UNCERTAIN row should be inspected before the 700-report "
            "CyberMonitor download is started."
        ),
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK1_CYBERMONITOR_METADATA_REVIEW_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")

if __name__ == "__main__":
    main()
