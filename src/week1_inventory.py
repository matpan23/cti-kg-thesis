from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import yaml

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def decode_text(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def first_nonempty_line(text: str) -> str:
    for line in text.splitlines():
        value = line.strip()
        if value:
            return value
    return ""


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Week 1 corpus inventory and exact deduplication")
    parser.add_argument("--config", default="configs/week1_inventory.yaml")
    args = parser.parse_args()

    config_path = Path(args.config)
    cfg = load_config(config_path)

    seed = int(cfg["experiment"]["seed"])
    source_zip = Path(cfg["input"]["source_zip"])
    archive_root = cfg["input"].get("archive_root", "reports-Panza")
    output_dir = Path(cfg["output"]["directory"])
    sample_size = int(cfg["output"].get("manual_review_sample_size", 20))

    if not source_zip.exists():
        raise SystemExit(
            f"Input ZIP not found: {source_zip}\n"
            "Copy reports-Panza.zip into corpus/source/ or update configs/week1_inventory.yaml."
        )

    report_dirs: dict[str, list[zipfile.ZipInfo]] = defaultdict(list)

    with zipfile.ZipFile(source_zip) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")
            # Expected: reports-Panza/<vendor>/<YYYY-MM-DD>/<uuid>/<file>
            if len(parts) < 5 or parts[0] != archive_root:
                continue
            vendor, date, report_id = parts[1], parts[2], parts[3]
            if not UUID_RE.match(report_id):
                continue
            report_dir = "/".join(parts[:4])
            report_dirs[report_dir].append(info)

        inventory_rows: list[dict] = []
        missing_primary: list[dict] = []
        hashes: dict[str, list[str]] = defaultdict(list)

        for report_dir in sorted(report_dirs):
            infos = report_dirs[report_dir]
            parts = report_dir.split("/")
            vendor, path_date, report_id = parts[1], parts[2], parts[3]
            primary_name = f"{report_dir}/{report_id}.txt"
            primary = next((i for i in infos if i.filename == primary_name), None)

            if primary is None:
                missing_primary.append(
                    {
                        "report_id": report_id,
                        "vendor": vendor,
                        "path_date": path_date,
                        "report_dir": report_dir,
                        "available_files": [Path(i.filename).name for i in infos],
                    }
                )
                continue

            raw = zf.read(primary)
            text = decode_text(raw)
            sha256 = hashlib.sha256(raw).hexdigest()
            hashes[sha256].append(primary.filename)

            inventory_rows.append(
                {
                    "report_id": report_id,
                    "vendor": vendor,
                    "path_date": path_date,
                    "title_candidate": first_nonempty_line(text),
                    "chars": len(text),
                    "words": word_count(text),
                    "bytes": len(raw),
                    "sha256": sha256,
                    "archive_path": primary.filename,
                    "exact_duplicate": False,
                    "exact_duplicate_group": "",
                }
            )

    duplicate_groups = []
    duplicate_lookup: dict[str, str] = {}
    group_number = 0
    for sha256, paths in sorted(hashes.items()):
        if len(paths) <= 1:
            continue
        group_number += 1
        group_id = f"exact-{group_number:03d}"
        duplicate_groups.append(
            {
                "group_id": group_id,
                "sha256": sha256,
                "count": len(paths),
                "paths": paths,
            }
        )
        for path in paths:
            duplicate_lookup[path] = group_id

    for row in inventory_rows:
        group_id = duplicate_lookup.get(row["archive_path"])
        if group_id:
            row["exact_duplicate"] = True
            row["exact_duplicate_group"] = group_id

    vendor_counts = Counter(row["vendor"] for row in inventory_rows)
    path_date_counts = Counter(row["path_date"] for row in inventory_rows)
    chars = [int(row["chars"]) for row in inventory_rows]
    words = [int(row["words"]) for row in inventory_rows]
    duplicate_extra_files = sum(group["count"] - 1 for group in duplicate_groups)
    unique_after_exact = len(inventory_rows) - duplicate_extra_files

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "source_zip": str(source_zip),
        "report_directories": len(report_dirs),
        "primary_raw_reports": len(inventory_rows),
        "missing_primary_reports": len(missing_primary),
        "distinct_vendors": len(vendor_counts),
        "exact_duplicate_groups": len(duplicate_groups),
        "exact_duplicate_extra_files": duplicate_extra_files,
        "unique_reports_after_exact_dedup": unique_after_exact,
        "characters": {
            "min": min(chars) if chars else 0,
            "median": statistics.median(chars) if chars else 0,
            "mean": statistics.mean(chars) if chars else 0,
            "max": max(chars) if chars else 0,
        },
        "words": {
            "min": min(words) if words else 0,
            "median": statistics.median(words) if words else 0,
            "mean": statistics.mean(words) if words else 0,
            "max": max(words) if words else 0,
        },
        "date_range": {
            "min": min(path_date_counts) if path_date_counts else None,
            "max": max(path_date_counts) if path_date_counts else None,
        },
        "gate1_report_count_target": 300,
        "gate1_count_pass_exact_stage": unique_after_exact >= 300,
    }

    vendor_rows = [
        {"vendor": vendor, "reports": count}
        for vendor, count in sorted(vendor_counts.items(), key=lambda x: (-x[1], x[0]))
    ]

    rng = random.Random(seed)
    sample = inventory_rows.copy()
    rng.shuffle(sample)
    sample = sample[: min(sample_size, len(sample))]
    manual_review_rows = [
        {
            "report_id": row["report_id"],
            "vendor": row["vendor"],
            "path_date": row["path_date"],
            "title_candidate": row["title_candidate"],
            "archive_path": row["archive_path"],
            "vendor_ok": "",
            "date_ok": "",
            "title_ok": "",
            "notes": "",
        }
        for row in sample
    ]

    write_csv(
        output_dir / "inventory.csv",
        inventory_rows,
        [
            "report_id",
            "vendor",
            "path_date",
            "title_candidate",
            "chars",
            "words",
            "bytes",
            "sha256",
            "archive_path",
            "exact_duplicate",
            "exact_duplicate_group",
        ],
    )
    write_csv(output_dir / "vendor_counts.csv", vendor_rows, ["vendor", "reports"])
    write_csv(
        output_dir / "manual_metadata_review_20.csv",
        manual_review_rows,
        [
            "report_id",
            "vendor",
            "path_date",
            "title_candidate",
            "archive_path",
            "vendor_ok",
            "date_ok",
            "title_ok",
            "notes",
        ],
    )
    write_json(output_dir / "summary.json", summary)
    write_json(output_dir / "exact_duplicate_groups.json", duplicate_groups)
    write_json(output_dir / "missing_primary_reports.json", missing_primary)

    print("WEEK1_INVENTORY_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")

    if not summary["gate1_count_pass_exact_stage"]:
        print(
            "\nGATE1_COUNT_WARNING: fewer than 300 unique reports remain after exact deduplication. "
            "The corpus must be expanded before Week 2."
        )


if __name__ == "__main__":
    main()
