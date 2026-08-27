from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import yaml


ALLOWED = {"YES", "NO", "UNCERTAIN"}
FIELDS = [
    "is_correct_type",
    "is_correct_value",
    "is_relevant_cti_observable",
]


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def ratio(num: int, den: int):
    return None if den == 0 else num / den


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
            f"Expected {expected_rows} manually reviewed rows, found {len(rows)}."
        )

    counts = {field: Counter() for field in FIELDS}
    invalid = []

    for i, row in enumerate(rows, start=1):
        for field in FIELDS:
            value = (row.get(field) or "").strip().upper()
            if value not in ALLOWED:
                invalid.append({
                    "row": i,
                    "match_id": row.get("match_id", ""),
                    "field": field,
                    "value": value,
                })
            else:
                counts[field][value] += 1

    if invalid:
        (output_dir / "invalid_review_values.json").write_text(
            json.dumps(invalid, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        raise SystemExit(
            f"Manual IoC review is incomplete/invalid in {len(invalid)} cell(s). "
            f"See {output_dir / 'invalid_review_values.json'}."
        )

    type_yes = counts["is_correct_type"]["YES"]
    type_no = counts["is_correct_type"]["NO"]
    type_uncertain = counts["is_correct_type"]["UNCERTAIN"]

    value_yes = counts["is_correct_value"]["YES"]
    value_no = counts["is_correct_value"]["NO"]
    value_uncertain = counts["is_correct_value"]["UNCERTAIN"]

    rel_yes = counts["is_relevant_cti_observable"]["YES"]
    rel_no = counts["is_relevant_cti_observable"]["NO"]
    rel_uncertain = counts["is_relevant_cti_observable"]["UNCERTAIN"]

    joint_type_value_yes = 0
    joint_all_yes = 0
    any_uncertain = 0
    clearly_incorrect_extraction = 0

    by_type = {}

    for row in rows:
        t = row.get("ioc_type", "")
        if t not in by_type:
            by_type[t] = {
                "sampled": 0,
                "type_yes": 0,
                "value_yes": 0,
                "relevant_yes": 0,
            }
        by_type[t]["sampled"] += 1

        type_v = row["is_correct_type"].strip().upper()
        value_v = row["is_correct_value"].strip().upper()
        rel_v = row["is_relevant_cti_observable"].strip().upper()

        if type_v == "YES":
            by_type[t]["type_yes"] += 1
        if value_v == "YES":
            by_type[t]["value_yes"] += 1
        if rel_v == "YES":
            by_type[t]["relevant_yes"] += 1

        if type_v == "YES" and value_v == "YES":
            joint_type_value_yes += 1
        if type_v == "YES" and value_v == "YES" and rel_v == "YES":
            joint_all_yes += 1
        if "UNCERTAIN" in {type_v, value_v, rel_v}:
            any_uncertain += 1
        if type_v == "NO" or value_v == "NO":
            clearly_incorrect_extraction += 1

    by_type_rows = []
    for t in sorted(by_type):
        r = by_type[t]
        by_type_rows.append({
            "ioc_type": t,
            "sampled": r["sampled"],
            "type_yes": r["type_yes"],
            "value_yes": r["value_yes"],
            "relevant_yes": r["relevant_yes"],
            "type_yes_rate": ratio(r["type_yes"], r["sampled"]),
            "value_yes_rate": ratio(r["value_yes"], r["sampled"]),
            "relevant_yes_rate": ratio(r["relevant_yes"], r["sampled"]),
        })

    with (output_dir / "manual_ioc_review_by_type.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        fieldnames = [
            "ioc_type", "sampled", "type_yes", "value_yes", "relevant_yes",
            "type_yes_rate", "value_yes_rate", "relevant_yes_rate",
        ]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(by_type_rows)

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
        "quality_rates": {
            "type_precision_resolved_only": ratio(type_yes, type_yes + type_no),
            "type_precision_conservative_uncertain_as_not_correct": ratio(type_yes, len(rows)),
            "value_precision_resolved_only": ratio(value_yes, value_yes + value_no),
            "value_precision_conservative_uncertain_as_not_correct": ratio(value_yes, len(rows)),
            "joint_type_and_value_correct_rate": ratio(joint_type_value_yes, len(rows)),
            "relevant_cti_rate_resolved_only": ratio(rel_yes, rel_yes + rel_no),
            "relevant_cti_rate_overall": ratio(rel_yes, len(rows)),
            "joint_type_value_and_relevance_yes_rate": ratio(joint_all_yes, len(rows)),
        },
        "row_level_counts": {
            "joint_type_and_value_yes": joint_type_value_yes,
            "joint_all_three_yes": joint_all_yes,
            "rows_with_any_uncertain": any_uncertain,
            "rows_with_clear_type_or_value_error": clearly_incorrect_extraction,
        },
        "interpretation_note": (
            "This 30-row audit estimates the quality of deterministic syntactic extraction "
            "on sampled predicted matches. It is not a recall estimate, and CTI relevance "
            "is distinct from syntactic extraction correctness."
        ),
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK1_IOC_REVIEW_SUMMARY_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")


if __name__ == "__main__":
    main()
