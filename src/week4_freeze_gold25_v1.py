from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def as_int(x, default=0):
    try:
        if x is None or str(x).strip() == "":
            return default
        return int(float(str(x).strip()))
    except Exception:
        return default


def as_float(x, default=0.0):
    try:
        if x is None or str(x).strip() == "":
            return default
        return float(str(x).replace(",", ".").strip())
    except Exception:
        return default


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def burden(chunks: int, chars: int) -> str:
    if chunks <= 20 and chars <= 30000:
        return "LOW"
    if chunks <= 50 and chars <= 80000:
        return "MEDIUM"
    return "HIGH"


def replacement_row_from_features(feature: dict, old_row: dict, reason: str) -> dict:
    chunks = max(as_int(feature.get("chunk_count")), 1)
    chars = as_int(feature.get("document_chars"))
    assertions = as_int(feature.get("assertions"))
    distinct = as_int(feature.get("distinct_predicates"))
    multi = as_int(feature.get("eligible_multi_alias_cluster_count"))

    row = dict(old_row)
    row.update({
        "stratum": "B_RELATION_DENSE",
        "control_subtype": "",
        "report_id": feature.get("report_id", ""),
        "collection": feature.get("collection", ""),
        "vendor": feature.get("vendor", ""),
        "date": feature.get("date", ""),
        "title": feature.get("title", ""),
        "document_chars": str(chars),
        "chunk_count": str(as_int(feature.get("chunk_count"))),
        "grounded_chunks": str(as_int(feature.get("grounded_chunks"))),
        "failed_chunks": str(as_int(feature.get("failed_chunks"))),
        "entity_mentions": str(as_int(feature.get("entity_mentions"))),
        "event_mentions": str(as_int(feature.get("event_mentions"))),
        "entity_relations": str(as_int(feature.get("entity_relations"))),
        "event_arguments": str(as_int(feature.get("event_arguments"))),
        "assertions": str(assertions),
        "distinct_predicates": str(distinct),
        "accepted_items": str(as_int(feature.get("accepted_items"))),
        "assertions_per_chunk_v2": f"{assertions / chunks:.12f}",
        "predicate_diversity_per_chunk_v2": f"{distinct / chunks:.12f}",
        "multi_alias_clusters_per_10_chunks": f"{(multi * 10.0) / chunks:.12f}",
        "eligible_multi_alias_cluster_count": str(multi),
        "eligible_multi_alias_cluster_ids": feature.get("eligible_multi_alias_cluster_ids", ""),
        "eligible_multi_alias_cluster_names": feature.get("eligible_multi_alias_cluster_names", ""),
        "annotation_burden_v2": burden(as_int(feature.get("chunk_count")), chars),
        "selection_reason": (
            f"manual replacement after language audit; {reason} "
            f"assertions_per_chunk={assertions / chunks:.3f}; "
            f"predicate_diversity_per_chunk={distinct / chunks:.3f}"
        ),
    })
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = ROOT / args.config
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    candidates_path = ROOT / cfg["inputs"]["candidates_v2"]
    features_path = ROOT / cfg["inputs"]["report_features"]
    week3_freeze_path = ROOT / cfg["inputs"]["week3_freeze_receipt"]
    out_dir = ROOT / cfg["outputs"]["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    for p in [candidates_path, features_path, week3_freeze_path]:
        if not p.exists():
            raise FileNotFoundError(p)

    week3 = json.loads(week3_freeze_path.read_text(encoding="utf-8"))
    gate2 = week3.get("gate2", {})
    if not (
        week3.get("status") == "WEEK3_EVIDENCE_GRAPH_V1_FROZEN"
        and gate2.get("status") == "PASS"
        and float(gate2.get("assertion_evidence_coverage_percent", -1)) == 100.0
    ):
        raise RuntimeError("Week 3 frozen baseline / Gate 2 is not valid.")

    rows = read_csv(candidates_path)
    features = {r["report_id"]: r for r in read_csv(features_path)}

    repl = cfg["replacement"]
    gold_id = repl["gold_id"]
    old_id = repl["old_report_id"]
    new_id = repl["new_report_id"]

    matches = [r for r in rows if r["gold_id"] == gold_id]
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one {gold_id}, found {len(matches)}")

    old_row = matches[0]
    if old_row["report_id"] != old_id:
        raise RuntimeError(
            f"{gold_id} currently points to {old_row['report_id']}, expected {old_id}"
        )

    if new_id not in features:
        raise RuntimeError(f"Replacement report not found in report features: {new_id}")

    if any(r["report_id"] == new_id for r in rows):
        raise RuntimeError("Replacement report is already selected elsewhere.")

    new_feature = features[new_id]
    new_row = replacement_row_from_features(new_feature, old_row, repl["reason"])
    new_row["gold_id"] = gold_id
    new_row["stratum"] = repl["stratum"]

    final_rows = [new_row if r["gold_id"] == gold_id else dict(r) for r in rows]
    final_rows.sort(key=lambda r: int(r["gold_id"][1:]))

    # ------------------------------------------------------------------
    # Final freeze audit
    # ------------------------------------------------------------------
    problems = []
    cons = cfg["constraints"]

    if len(final_rows) != int(cons["total_reports"]):
        problems.append(f"Expected {cons['total_reports']} reports, found {len(final_rows)}")

    gold_ids = [r["gold_id"] for r in final_rows]
    report_ids = [r["report_id"] for r in final_rows]

    if len(set(gold_ids)) != len(final_rows):
        problems.append("Duplicate gold_id")
    if len(set(report_ids)) != len(final_rows):
        problems.append("Duplicate report_id")

    if old_id in report_ids:
        problems.append("Old Korean-language G17 report still present")
    if report_ids.count(new_id) != 1:
        problems.append("Replacement G17 report not present exactly once")

    expected_strata = {k: int(v) for k, v in cons["expected_strata"].items()}
    actual_strata = Counter(r["stratum"] for r in final_rows)
    if dict(actual_strata) != expected_strata:
        problems.append(f"Unexpected strata: {dict(actual_strata)}")

    controls = [r for r in final_rows if r["stratum"] == "C_SPARSE_CONTROL"]
    actual_control_types = Counter(r["control_subtype"] for r in controls)
    expected_control_types = {k: int(v) for k, v in cons["control_subtypes"].items()}
    if dict(actual_control_types) != expected_control_types:
        problems.append(f"Unexpected control subtypes: {dict(actual_control_types)}")

    vendors = Counter(r["vendor"] for r in final_rows)
    collections = Counter(r["collection"] for r in final_rows)

    for vendor, count in vendors.items():
        if count > int(cons["max_per_vendor"]):
            problems.append(f"Vendor cap violated: {vendor}={count}")

    for collection, count in collections.items():
        if count > int(cons["max_per_collection"]):
            problems.append(f"Collection cap violated: {collection}={count}")

    for r in final_rows:
        chunks = as_int(r["chunk_count"])
        chars = as_int(r["document_chars"])
        grounded = as_int(r["grounded_chunks"])
        failed = as_int(r["failed_chunks"])
        fail_ratio = failed / max(chunks, 1)

        if chunks > int(cons["max_chunks"]):
            problems.append(f"{r['gold_id']} chunks={chunks}")
        if chars > int(cons["max_document_chars"]):
            problems.append(f"{r['gold_id']} chars={chars}")
        if grounded <= 0:
            problems.append(f"{r['gold_id']} has no grounded chunks")
        if fail_ratio > float(cons["max_failed_chunk_ratio"]):
            problems.append(f"{r['gold_id']} failed_chunk_ratio={fail_ratio:.4f}")
        if r["annotation_burden_v2"] == "HIGH":
            problems.append(f"{r['gold_id']} has HIGH annotation burden")

        if r["stratum"] == "A_MULTI_ALIAS_CROSS_VENDOR":
            if as_int(r["eligible_multi_alias_cluster_count"]) <= 0:
                problems.append(f"{r['gold_id']} A-stratum lacks multi-alias clusters")

        if r["stratum"] == "B_RELATION_DENSE":
            b = cons["relation_dense"]
            if chunks < int(b["min_chunks"]):
                problems.append(f"{r['gold_id']} B-stratum chunks={chunks}")
            if as_int(r["assertions"]) < int(b["min_assertions"]):
                problems.append(f"{r['gold_id']} B-stratum assertions={r['assertions']}")
            if as_int(r["distinct_predicates"]) < int(b["min_distinct_predicates"]):
                problems.append(
                    f"{r['gold_id']} B-stratum distinct_predicates={r['distinct_predicates']}"
                )

        if r["stratum"] == "C_SPARSE_CONTROL":
            assertions = as_int(r["assertions"])
            subtype = r["control_subtype"]
            if subtype == "HARD_NEGATIVE" and assertions != 0:
                problems.append(f"{r['gold_id']} hard negative assertions={assertions}")
            if subtype == "SPARSE_POSITIVE" and not (1 <= assertions <= 10):
                problems.append(f"{r['gold_id']} sparse positive assertions={assertions}")

    titles = Counter(
        r["title"].strip().casefold()
        for r in final_rows
        if r["title"].strip()
    )
    dup_titles = [t for t, n in titles.items() if n > 1]
    if dup_titles:
        problems.append(f"Exact duplicate titles: {dup_titles}")

    if problems:
        print("WEEK4_GOLD25_V1_FREEZE_FAIL")
        for p in problems:
            print("PROBLEM:", p)
        raise SystemExit(1)

    # ------------------------------------------------------------------
    # Frozen artifacts
    # ------------------------------------------------------------------
    fieldnames = list(final_rows[0].keys())
    frozen_csv = out_dir / "gold25_frozen.csv"
    with frozen_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(final_rows)

    decisions_md = out_dir / "selection_decisions.md"
    decisions_md.write_text(
        f"""# Week 4 gold-set freeze decisions

## Frozen gold set

- Gold-set ID: `{cfg['gold_set_id']}`
- Source candidate selection: `week4-gold-selection-v2`
- Reports: 25
- Status: frozen after structural audit and targeted manual language/metadata review.

## G06 retained

- Gold ID: `G06`
- Report ID: `{cfg['manual_decisions']['G06']['report_id']}`
- Decision: **KEEP**
- Note: {cfg['manual_decisions']['G06']['note']}

No retroactive corpus metadata correction is performed.

## G17 replaced

- Previous report ID: `{old_id}`
- Replacement report ID: `{new_id}`
- Replacement title: `{new_row['title']}`
- Replacement vendor: `{new_row['vendor']}`
- Stratum preserved: `{new_row['stratum']}`
- Reason: {repl['reason']}

The previous report was structurally valid but predominantly Korean-language, which would introduce an avoidable language confound into a double-annotation gold set. The replacement is English, relation-dense, within the preferred annotation-size limits, and preserves the stratum.

## Reproducibility

The frozen CSV is generated deterministically from the v2 candidate selection plus the explicit G17 replacement above. Week 3 remains the frozen evidence-graph authority; this freeze performs no graph writes and no Azure calls.
""",
        encoding="utf-8",
    )

    frozen_hash = sha256_file(frozen_csv)
    decisions_hash = sha256_file(decisions_md)
    candidate_hash = sha256_file(candidates_path)
    features_hash = sha256_file(features_path)
    week3_hash = sha256_file(week3_freeze_path)
    cfg_hash = sha256_file(cfg_path)

    summary = {
        "reports": len(final_rows),
        "unique_vendors": len(vendors),
        "selected_by_vendor": dict(vendors),
        "selected_by_collection": dict(collections),
        "selected_by_stratum": dict(actual_strata),
        "control_subtypes": dict(actual_control_types),
        "annotation_burden": dict(Counter(r["annotation_burden_v2"] for r in final_rows)),
        "high_burden_reports": sum(1 for r in final_rows if r["annotation_burden_v2"] == "HIGH"),
        "max_chunks": max(as_int(r["chunk_count"]) for r in final_rows),
        "max_document_chars": max(as_int(r["document_chars"]) for r in final_rows),
        "g17_replacement": {
            "old_report_id": old_id,
            "new_report_id": new_id,
            "new_vendor": new_row["vendor"],
            "new_title": new_row["title"],
            "new_chunks": as_int(new_row["chunk_count"]),
            "new_assertions": as_int(new_row["assertions"]),
            "new_distinct_predicates": as_int(new_row["distinct_predicates"]),
            "new_annotation_burden": new_row["annotation_burden_v2"],
        },
    }

    receipt = {
        "status": "WEEK4_GOLD25_V1_FROZEN",
        "gold_set_id": cfg["gold_set_id"],
        "experiment_id": cfg["experiment_id"],
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_selection": "week4-gold-selection-v2",
        "week3_baseline": {
            "status": week3.get("status"),
            "gate2_status": gate2.get("status"),
            "assertion_evidence_coverage_percent": gate2.get(
                "assertion_evidence_coverage_percent"
            ),
        },
        "manual_decisions": {
            "G06": cfg["manual_decisions"]["G06"],
            "G17": repl,
        },
        "audit_status": "PASS",
        "problems": [],
        "summary": summary,
        "sha256": {
            "config": cfg_hash,
            "input_candidates_v2": candidate_hash,
            "input_report_features": features_hash,
            "week3_freeze_receipt": week3_hash,
            "gold25_frozen_csv": frozen_hash,
            "selection_decisions_md": decisions_hash,
        },
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    receipt_path = out_dir / "freeze_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    manifest_rows = [
        ("configs/week4_gold25_freeze_v1.yaml", cfg_hash),
        (str(candidates_path.relative_to(ROOT)).replace("\\", "/"), candidate_hash),
        (str(features_path.relative_to(ROOT)).replace("\\", "/"), features_hash),
        (str(week3_freeze_path.relative_to(ROOT)).replace("\\", "/"), week3_hash),
        (str(frozen_csv.relative_to(ROOT)).replace("\\", "/"), frozen_hash),
        (str(decisions_md.relative_to(ROOT)).replace("\\", "/"), decisions_hash),
        (str(receipt_path.relative_to(ROOT)).replace("\\", "/"), sha256_file(receipt_path)),
    ]

    manifest_path = out_dir / "artifact_hashes_sha256.csv"
    with manifest_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["artifact", "sha256"])
        w.writerows(manifest_rows)

    print("WEEK4_GOLD25_V1_FROZEN")
    print(json.dumps({
        "gold_set_id": cfg["gold_set_id"],
        "audit_status": "PASS",
        **summary,
        "gold25_frozen_sha256": frozen_hash,
        "freeze_receipt": str(receipt_path.relative_to(ROOT)).replace("\\", "/"),
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
