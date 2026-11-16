from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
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


def norm(s):
    return str(s or "").strip()


def preferred(r, lim):
    chunks = as_int(r["chunk_count"])
    chars = as_int(r["document_chars"])
    grounded = as_int(r["grounded_chunks"])
    failed = as_int(r["failed_chunks"])
    fail_ratio = failed / max(chunks, 1)
    return (
        chunks <= int(lim["max_chunks"])
        and chars <= int(lim["max_document_chars"])
        and grounded > 0
        and fail_ratio <= float(lim["max_failed_chunk_ratio"])
    )


def annotation_burden(r):
    chunks = as_int(r["chunk_count"])
    chars = as_int(r["document_chars"])
    if chunks <= 20 and chars <= 30000:
        return "LOW"
    if chunks <= 50 and chars <= 80000:
        return "MEDIUM"
    return "HIGH"


def enrich(r):
    x = dict(r)
    chunks = max(as_int(r["chunk_count"]), 1)
    assertions = as_int(r["assertions"])
    distinct_predicates = as_int(r["distinct_predicates"])
    multi = as_int(r["eligible_multi_alias_cluster_count"])
    entity_mentions = as_int(r["entity_mentions"])
    event_mentions = as_int(r["event_mentions"])
    accepted = as_int(r["accepted_items"])

    x["chunks_i"] = chunks
    x["assertions_i"] = assertions
    x["distinct_predicates_i"] = distinct_predicates
    x["multi_i"] = multi
    x["mentions_i"] = entity_mentions + event_mentions
    x["accepted_i"] = accepted
    x["assertions_per_chunk_v2"] = assertions / chunks
    x["predicate_diversity_per_chunk_v2"] = distinct_predicates / chunks
    x["multi_alias_clusters_per_10_chunks"] = (multi * 10.0) / chunks
    x["accepted_items_per_chunk_v2"] = accepted / chunks
    x["annotation_burden_v2"] = annotation_burden(r)
    return x


def can_add(r, vendor_counts, collection_counts, caps):
    return (
        vendor_counts[r["vendor"]] < int(caps["max_per_vendor"])
        and collection_counts[r["collection"]] < int(caps["max_per_collection"])
    )


def pick(candidates, n, used_ids, vendor_counts, collection_counts, caps):
    chosen = []
    for r in candidates:
        if len(chosen) >= n:
            break
        if r["report_id"] in used_ids:
            continue
        if not can_add(r, vendor_counts, collection_counts, caps):
            continue

        chosen.append(r)
        used_ids.add(r["report_id"])
        vendor_counts[r["vendor"]] += 1
        collection_counts[r["collection"]] += 1

    if len(chosen) < n:
        raise RuntimeError(
            f"Could select only {len(chosen)} of requested {n} under global caps."
        )
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    input_path = ROOT / cfg["inputs"]["report_selection_features"]
    out_dir = ROOT / cfg["outputs"]["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    if not input_path.exists():
        raise FileNotFoundError(input_path)

    raw = read_csv(input_path)
    reports = [enrich(r) for r in raw]
    lim = cfg["selection"]["preferred_limits"]
    caps = cfg["selection"]["global_balance"]

    pref = [r for r in reports if preferred(r, lim)]

    if len(pref) < 25:
        raise RuntimeError(f"Preferred pool too small: {len(pref)}")

    used_ids = set()
    vendor_counts = Counter()
    collection_counts = Counter()

    # ----------------------------------------------------------
    # A: Multi-alias cross-vendor.
    # Rank by multi-alias information per annotation unit first,
    # then relation density, then absolute cluster count.
    # ----------------------------------------------------------
    a_candidates = [
        r for r in pref
        if r["multi_i"] > 0 and r["assertions_i"] > 0
    ]
    a_candidates.sort(
        key=lambda r: (
            -r["multi_alias_clusters_per_10_chunks"],
            -r["assertions_per_chunk_v2"],
            -r["multi_i"],
            -r["predicate_diversity_per_chunk_v2"],
            r["chunks_i"],
            r["vendor"].casefold(),
            r["report_id"],
        )
    )

    n_a = int(cfg["selection"]["strata"]["multi_alias_cross_vendor"])
    sel_a = pick(
        a_candidates, n_a, used_ids, vendor_counts, collection_counts, caps
    )

    # ----------------------------------------------------------
    # B: Relation-dense, but not selected by raw assertion count.
    # Require at least 5 chunks so the stratum is not dominated by
    # tiny news snippets.
    # ----------------------------------------------------------
    bcfg = cfg["selection"]["relation_dense"]
    b_candidates = [
        r for r in pref
        if r["report_id"] not in used_ids
        and r["chunks_i"] >= int(bcfg["min_chunks"])
        and r["assertions_i"] >= int(bcfg["min_assertions"])
        and r["distinct_predicates_i"] >= int(bcfg["min_distinct_predicates"])
    ]
    b_candidates.sort(
        key=lambda r: (
            -r["assertions_per_chunk_v2"],
            -r["predicate_diversity_per_chunk_v2"],
            -r["distinct_predicates_i"],
            r["chunks_i"],
            r["vendor"].casefold(),
            r["report_id"],
        )
    )

    n_b = int(cfg["selection"]["strata"]["relation_dense"])
    sel_b = pick(
        b_candidates, n_b, used_ids, vendor_counts, collection_counts, caps
    )

    # ----------------------------------------------------------
    # C: Three sparse controls.
    # One genuine hard negative + two sparse positive cases.
    # This avoids the v1 problem where all 5 controls had zero
    # assertions.
    # ----------------------------------------------------------
    ccfg = cfg["selection"]["sparse_controls"]
    c_pool = [
        r for r in pref
        if r["report_id"] not in used_ids
        and r["chunks_i"] <= int(ccfg["max_chunks"])
    ]

    hard_neg = [
        r for r in c_pool
        if r["assertions_i"] == 0
        and r["mentions_i"] <= int(ccfg["hard_negative_max_mentions"])
    ]
    hard_neg.sort(
        key=lambda r: (
            r["mentions_i"],
            r["accepted_i"],
            r["chunks_i"],
            r["vendor"].casefold(),
            r["report_id"],
        )
    )

    hard_n = int(ccfg["hard_negative_count"])
    sel_c_neg = pick(
        hard_neg, hard_n, used_ids, vendor_counts, collection_counts, caps
    )

    sparse_pos = [
        r for r in c_pool
        if r["report_id"] not in used_ids
        and 1 <= r["assertions_i"] <= int(ccfg["sparse_positive_max_assertions"])
        and 1 <= r["accepted_i"] <= int(ccfg["sparse_positive_max_accepted_items"])
    ]
    sparse_pos.sort(
        key=lambda r: (
            r["accepted_items_per_chunk_v2"],
            r["assertions_i"],
            r["accepted_i"],
            r["chunks_i"],
            r["vendor"].casefold(),
            r["report_id"],
        )
    )

    sparse_n = int(ccfg["sparse_positive_count"])
    sel_c_pos = pick(
        sparse_pos, sparse_n, used_ids, vendor_counts, collection_counts, caps
    )

    selected = []
    for stratum, sub, rows in [
        ("A_MULTI_ALIAS_CROSS_VENDOR", "", sel_a),
        ("B_RELATION_DENSE", "", sel_b),
        ("C_SPARSE_CONTROL", "HARD_NEGATIVE", sel_c_neg),
        ("C_SPARSE_CONTROL", "SPARSE_POSITIVE", sel_c_pos),
    ]:
        for r in rows:
            x = dict(r)
            x["stratum"] = stratum
            x["control_subtype"] = sub

            if stratum == "A_MULTI_ALIAS_CROSS_VENDOR":
                x["selection_reason"] = (
                    f"multi_alias_clusters={r['multi_i']}; "
                    f"clusters_per_10_chunks={r['multi_alias_clusters_per_10_chunks']:.3f}; "
                    f"assertions_per_chunk={r['assertions_per_chunk_v2']:.3f}"
                )
            elif stratum == "B_RELATION_DENSE":
                x["selection_reason"] = (
                    f"assertions_per_chunk={r['assertions_per_chunk_v2']:.3f}; "
                    f"predicate_diversity_per_chunk={r['predicate_diversity_per_chunk_v2']:.3f}; "
                    f"assertions={r['assertions_i']}"
                )
            elif sub == "HARD_NEGATIVE":
                x["selection_reason"] = (
                    f"hard negative control; assertions=0; mentions={r['mentions_i']}; "
                    f"chunks={r['chunks_i']}"
                )
            else:
                x["selection_reason"] = (
                    f"sparse positive control; assertions={r['assertions_i']}; "
                    f"accepted_items={r['accepted_i']}; chunks={r['chunks_i']}"
                )
            selected.append(x)

    expected = int(cfg["selection"]["total_reports"])
    if len(selected) != expected:
        raise RuntimeError(f"Selected {len(selected)}, expected {expected}")

    order = {
        "A_MULTI_ALIAS_CROSS_VENDOR": 0,
        "B_RELATION_DENSE": 1,
        "C_SPARSE_CONTROL": 2,
    }
    selected.sort(key=lambda r: (order[r["stratum"]], r["report_id"]))

    for i, r in enumerate(selected, 1):
        r["gold_id"] = f"G{i:02d}"

    # ----------------------------------------------------------
    # Alternate pool for manual replacements.
    # ----------------------------------------------------------
    alternate_rows = []
    for label, candidates in [
        ("A_MULTI_ALIAS_CROSS_VENDOR", a_candidates),
        ("B_RELATION_DENSE", b_candidates),
        ("C_SPARSE_CONTROL_HARD_NEGATIVE", hard_neg),
        ("C_SPARSE_CONTROL_SPARSE_POSITIVE", sparse_pos),
    ]:
        added = 0
        for r in candidates:
            if r["report_id"] in used_ids:
                continue
            x = dict(r)
            x["alternate_for"] = label
            alternate_rows.append(x)
            added += 1
            if added >= 15:
                break

    # ----------------------------------------------------------
    # Outputs.
    # ----------------------------------------------------------
    out_fields = [
        "gold_id", "stratum", "control_subtype",
        "report_id", "collection", "vendor", "date", "title",
        "document_chars", "chunk_count", "grounded_chunks", "failed_chunks",
        "entity_mentions", "event_mentions", "entity_relations", "event_arguments",
        "assertions", "distinct_predicates", "accepted_items",
        "assertions_per_chunk_v2", "predicate_diversity_per_chunk_v2",
        "multi_alias_clusters_per_10_chunks",
        "eligible_multi_alias_cluster_count",
        "eligible_multi_alias_cluster_ids",
        "eligible_multi_alias_cluster_names",
        "annotation_burden_v2", "selection_reason",
    ]

    selected_path = out_dir / "gold25_candidates_v2.csv"
    with selected_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_fields)
        w.writeheader()
        for r in selected:
            w.writerow({k: r.get(k, "") for k in out_fields})

    manual_fields = [
        "gold_id", "stratum", "control_subtype", "report_id",
        "collection", "vendor", "title", "chunk_count",
        "document_chars", "assertions", "annotation_burden_v2",
        "manual_keep", "manual_reason", "manual_notes"
    ]
    manual_path = out_dir / "manual_review_25_v2.csv"
    with manual_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=manual_fields)
        w.writeheader()
        for r in selected:
            w.writerow({
                k: r.get(k, "") for k in manual_fields
            })

    alt_fields = [
        "alternate_for", "report_id", "collection", "vendor", "title",
        "chunk_count", "document_chars", "assertions", "distinct_predicates",
        "eligible_multi_alias_cluster_count",
        "assertions_per_chunk_v2",
        "predicate_diversity_per_chunk_v2",
        "multi_alias_clusters_per_10_chunks",
        "annotation_burden_v2"
    ]
    alt_path = out_dir / "replacement_pool_v2.csv"
    with alt_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=alt_fields)
        w.writeheader()
        for r in alternate_rows:
            w.writerow({k: r.get(k, "") for k in alt_fields})

    burden_counts = Counter(r["annotation_burden_v2"] for r in selected)
    stratum_counts = Counter(r["stratum"] for r in selected)
    subtype_counts = Counter(
        r["control_subtype"] for r in selected if r["control_subtype"]
    )

    summary = {
        "status": "WEEK4_GOLD25_V2_CANDIDATES_OK",
        "experiment_id": cfg["experiment_id"],
        "seed": cfg["seed"],
        "supersedes": "week4-gold-selection-v1 (diagnostic only; not frozen)",
        "preferred_pool": {
            "definition": "<=50 chunks, <=80000 chars, grounded_chunks>0, failed_chunk_ratio<=0.10",
            "reports": len(pref),
        },
        "selection_design": {
            "multi_alias_cross_vendor": len(sel_a),
            "relation_dense": len(sel_b),
            "sparse_controls": len(sel_c_neg) + len(sel_c_pos),
            "sparse_control_subtypes": dict(subtype_counts),
            "note": (
                "10/12/3 is an operational design for this run. "
                "All selected reports are restricted to the preferred annotation pool. "
                "The thesis plan prescribes 25 vendor-balanced reports with oversampling "
                "of multi-alias clusters, but not exact quotas."
            ),
        },
        "selected_reports": len(selected),
        "selected_by_stratum": dict(stratum_counts),
        "selected_by_collection": dict(Counter(r["collection"] for r in selected)),
        "selected_by_vendor": dict(Counter(r["vendor"] for r in selected)),
        "unique_vendors_selected": len({r["vendor"] for r in selected}),
        "annotation_burden": dict(burden_counts),
        "high_burden_reports": sum(1 for r in selected if r["annotation_burden_v2"] == "HIGH"),
        "max_chunks_selected": max(r["chunks_i"] for r in selected),
        "max_document_chars_selected": max(as_int(r["document_chars"]) for r in selected),
        "multi_alias_clusters_covered_by_A": len({
            cid
            for r in sel_a
            for cid in norm(r["eligible_multi_alias_cluster_ids"]).split("|")
            if cid
        }),
        "files": {
            "candidates": str(selected_path.relative_to(ROOT)).replace("\\", "/"),
            "manual_review": str(manual_path.relative_to(ROOT)).replace("\\", "/"),
            "replacement_pool": str(alt_path.relative_to(ROOT)).replace("\\", "/"),
        },
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("WEEK4_GOLD25_V2_CANDIDATES_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
