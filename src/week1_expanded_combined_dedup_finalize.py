from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml


VALID = {"DUPLICATE", "NOT_DUPLICATE", "UNCERTAIN"}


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


class DSU:
    def __init__(self, ids):
        self.parent = {x: x for x in ids}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def representative_key(row: dict) -> tuple:
    priority = {"aptnotes": 0, "cybermonitor": 1, "panza": 2}
    return (
        priority.get((row.get("collection") or "").strip().casefold(), 9),
        row.get("date", "") or "9999-99-99",
        row.get("canonical_input_id", ""),
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    output_dir = Path(cfg["paths"]["output_dir"])

    manifest_path = output_dir / "expanded_exact_deduplicated_manifest.csv"
    review_path = output_dir / "manual_expanded_near_duplicate_review.csv"

    manifest = read_csv(manifest_path)
    review = read_csv(review_path)

    by_id = {r["canonical_input_id"]: r for r in manifest}
    dsu = DSU(by_id.keys())

    decisions = []
    for idx, row in enumerate(review, start=1):
        decision = (row.get("human_decision") or "").strip().upper()
        if decision not in VALID:
            raise SystemExit(
                f"Review row {idx} has invalid/incomplete human_decision={decision!r}. "
                f"Use one of {sorted(VALID)}."
            )

        a, b = row["report_id_a"], row["report_id_b"]
        if a not in by_id or b not in by_id:
            raise SystemExit(
                f"Review row {idx} references an unknown expanded corpus id."
            )

        if decision == "DUPLICATE":
            dsu.union(a, b)

        decisions.append({
            "pair_id": row.get("pair_id", ""),
            "report_id_a": a,
            "report_id_b": b,
            "human_decision": decision,
            "exact_jaccard": row.get("exact_jaccard", ""),
            "notes": row.get("notes", ""),
        })

    components = defaultdict(list)
    for rid in by_id:
        components[dsu.find(rid)].append(rid)

    excluded = set()
    groups = []
    group_num = 0

    for comp in components.values():
        if len(comp) <= 1:
            continue

        group_num += 1
        rows = sorted((by_id[rid] for rid in comp), key=representative_key)
        kept = rows[0]
        dropped = rows[1:]

        excluded.update(r["canonical_input_id"] for r in dropped)

        groups.append({
            "near_duplicate_group_id": f"expanded-manual-near-{group_num:04d}",
            "size": len(rows),
            "kept_id": kept["canonical_input_id"],
            "excluded_ids": ";".join(r["canonical_input_id"] for r in dropped),
            "member_ids": ";".join(r["canonical_input_id"] for r in rows),
            "policy": (
                "prefer_aptnotes_then_cybermonitor_then_panza_then_date_then_id"
            ),
        })

    cleaned = [
        r for r in manifest
        if r["canonical_input_id"] not in excluded
    ]

    fields = list(manifest[0].keys()) if manifest else []
    write_csv(
        output_dir / "final_expanded_cleaned_corpus_manifest.csv",
        cleaned,
        fields,
    )
    write_csv(
        output_dir / "expanded_near_duplicate_decision_log.csv",
        decisions,
        [
            "pair_id",
            "report_id_a",
            "report_id_b",
            "human_decision",
            "exact_jaccard",
            "notes",
        ],
    )
    write_csv(
        output_dir / "expanded_manual_near_duplicate_groups.csv",
        groups,
        [
            "near_duplicate_group_id",
            "size",
            "kept_id",
            "excluded_ids",
            "member_ids",
            "policy",
        ],
    )

    minimum = int(cfg["gate"]["minimum_reports_after_dedup"])
    collection_counts = dict(Counter(r["collection"] for r in cleaned))

    summary = {
        "experiment_id": cfg["experiment"]["id"] + "-finalized",
        "reports_after_expanded_exact_dedup": len(manifest),
        "manual_duplicate_pairs_confirmed": sum(
            r["human_decision"] == "DUPLICATE" for r in decisions
        ),
        "manual_not_duplicate_pairs": sum(
            r["human_decision"] == "NOT_DUPLICATE" for r in decisions
        ),
        "manual_uncertain_pairs": sum(
            r["human_decision"] == "UNCERTAIN" for r in decisions
        ),
        "reports_excluded_by_manual_near_dedup": len(excluded),
        "final_usable_reports_after_dedup": len(cleaned),
        "collection_counts_final": collection_counts,
        "gate1_report_count_target": minimum,
        "gate1_report_count_pass": len(cleaned) >= minimum,
        "important_note": (
            "This result closes only the report-count half of Gate 1. "
            "The cross-vendor exact alias-density experiment must now be rerun "
            "using final_expanded_cleaned_corpus_manifest.csv."
        ),
    }

    (output_dir / "final_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK1_EXPANDED_DEDUP_FINALIZE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(
        "Final expanded manifest: "
        f"{output_dir / 'final_expanded_cleaned_corpus_manifest.csv'}"
    )


if __name__ == "__main__":
    main()
