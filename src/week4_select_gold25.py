from __future__ import annotations

import argparse
import csv
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def truthy(value) -> bool:
    return str(value or "").strip().casefold() in {"1", "true", "yes", "y", "si", "sì"}


def as_int(value, default=0) -> int:
    try:
        if value is None or str(value).strip() == "":
            return default
        return int(float(str(value).strip()))
    except Exception:
        return default


def nz(value, fallback=""):
    value = str(value or "").strip()
    return value if value else fallback


def scalar_map(records, key="report_id"):
    out = {}
    for rec in records:
        d = dict(rec)
        rid = d.pop(key)
        out[rid] = d
    return out


def balanced_pick(candidates, n, vendor_cap, collection_cap):
    """Deterministic greedy selection with controlled relaxation."""
    chosen = []
    chosen_ids = set()
    vendor_counts = Counter()
    collection_counts = Counter()

    passes = [
        (vendor_cap, collection_cap),
        (max(vendor_cap + 1, 3), max(collection_cap + 2, 7)),
        (10**9, 10**9),
    ]

    for vcap, ccap in passes:
        for r in candidates:
            if len(chosen) >= n:
                break
            rid = r["report_id"]
            if rid in chosen_ids:
                continue
            vendor = r["vendor"]
            collection = r["collection"]
            if vendor_counts[vendor] >= vcap:
                continue
            if collection_counts[collection] >= ccap:
                continue
            chosen.append(r)
            chosen_ids.add(rid)
            vendor_counts[vendor] += 1
            collection_counts[collection] += 1
        if len(chosen) >= n:
            break

    return chosen


def annotation_burden(chunk_count: int, document_chars: int):
    if chunk_count <= 20 and document_chars <= 30000:
        return "LOW"
    if chunk_count <= 50 and document_chars <= 80000:
        return "MEDIUM"
    return "HIGH"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    out_dir = ROOT / cfg["outputs"]["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    cluster_path = ROOT / cfg["inputs"]["cluster_attestation"]
    alias_path = ROOT / cfg["inputs"]["alias_matches"]
    freeze_path = ROOT / cfg["inputs"]["week3_freeze_receipt"]

    for p in [cluster_path, alias_path, freeze_path]:
        if not p.exists():
            raise FileNotFoundError(p)

    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    gate2 = freeze.get("gate2", {})
    if not (
        freeze.get("status") == "WEEK3_EVIDENCE_GRAPH_V1_FROZEN"
        and gate2.get("status") == "PASS"
        and float(gate2.get("assertion_evidence_coverage_percent", -1)) == 100.0
    ):
        raise RuntimeError("Week 3 frozen baseline / Gate 2 is not valid.")

    # ------------------------------------------------------------------
    # Week 1: define eligible multi-alias cross-vendor clusters.
    # ------------------------------------------------------------------
    attestation = read_csv(cluster_path)
    eligible_clusters = {}

    for r in attestation:
        cluster_id = nz(r.get("reference_cluster_id"))
        if not cluster_id:
            continue

        attested = truthy(r.get("attested"))
        distinct_aliases = as_int(r.get("distinct_aliases_attested"))
        distinct_vendors = as_int(r.get("distinct_vendors_canonical"))
        multi_alias = truthy(r.get("multi_alias_case")) or distinct_aliases >= 2

        if attested and distinct_vendors >= 2 and multi_alias:
            eligible_clusters[cluster_id] = {
                "reference_cluster_id": cluster_id,
                "canonical_name": nz(r.get("canonical_name")),
                "distinct_aliases_attested": distinct_aliases,
                "distinct_reports": as_int(r.get("distinct_reports")),
                "distinct_vendors_canonical": distinct_vendors,
                "canonical_vendors": nz(r.get("canonical_vendors")),
            }

    alias_matches = read_csv(alias_path)
    report_alias = defaultdict(lambda: {
        "eligible_clusters": set(),
        "eligible_cluster_names": set(),
        "alias_matches": 0,
        "canonical_vendors": Counter(),
    })

    for r in alias_matches:
        rid = nz(r.get("report_id"))
        if not rid:
            continue

        report_alias[rid]["alias_matches"] += 1

        cv = nz(r.get("canonical_vendor"))
        if cv:
            report_alias[rid]["canonical_vendors"][cv] += 1

        cid = nz(r.get("reference_cluster_id"))
        if cid in eligible_clusters:
            report_alias[rid]["eligible_clusters"].add(cid)
            name = eligible_clusters[cid]["canonical_name"]
            if name:
                report_alias[rid]["eligible_cluster_names"].add(name)

    # ------------------------------------------------------------------
    # Neo4j: report metadata + richness counts.
    # ------------------------------------------------------------------
    load_dotenv(ROOT / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD missing from .env")

    db = cfg["neo4j"].get("database", "neo4j")
    schema = cfg["neo4j"]["schema_version"]

    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        driver.verify_connectivity()

        report_records = driver.execute_query(
            """
            MATCH (r:Report {graph_schema_version:$v})
            RETURN r.report_id AS report_id, properties(r) AS props
            ORDER BY report_id
            """,
            v=schema, database_=db
        ).records

        chunk_records = driver.execute_query(
            """
            MATCH (r:Report {graph_schema_version:$v})-[:HAS_CHUNK]->(c:Chunk)
            RETURN r.report_id AS report_id,
                   count(c) AS chunk_count,
                   sum(CASE WHEN c.extraction_state = 'GROUNDED' THEN 1 ELSE 0 END) AS grounded_chunks,
                   sum(CASE WHEN c.extraction_state = 'FAILED_UPSTREAM' THEN 1 ELSE 0 END) AS failed_chunks
            """,
            v=schema, database_=db
        ).records

        entity_records = driver.execute_query(
            """
            MATCH (r:Report {graph_schema_version:$v})-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(m:EntityMention)
            RETURN r.report_id AS report_id, count(m) AS entity_mentions
            """,
            v=schema, database_=db
        ).records

        event_records = driver.execute_query(
            """
            MATCH (r:Report {graph_schema_version:$v})-[:HAS_CHUNK]->(:Chunk)-[:HAS_EVENT_MENTION]->(m:EventMention)
            RETURN r.report_id AS report_id, count(m) AS event_mentions
            """,
            v=schema, database_=db
        ).records

        assertion_records = driver.execute_query(
            """
            MATCH (r:Report {graph_schema_version:$v})-[:HAS_CHUNK]->(:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)
            RETURN r.report_id AS report_id,
                   count(a) AS assertions,
                   sum(CASE WHEN a.assertion_kind='ENTITY_RELATION' THEN 1 ELSE 0 END) AS entity_relations,
                   sum(CASE WHEN a.assertion_kind='EVENT_ARGUMENT' THEN 1 ELSE 0 END) AS event_arguments,
                   count(DISTINCT a.predicate) AS distinct_predicates
            """,
            v=schema, database_=db
        ).records

    chunks = scalar_map(chunk_records)
    entities = scalar_map(entity_records)
    events = scalar_map(event_records)
    assertions = scalar_map(assertion_records)

    reports = []

    for rec in report_records:
        rid = rec["report_id"]
        props = dict(rec["props"])

        ainfo = report_alias.get(rid)
        if ainfo and ainfo["canonical_vendors"]:
            vendor = ainfo["canonical_vendors"].most_common(1)[0][0]
        else:
            vendor = nz(
                props.get("publisher_normalized"),
                nz(props.get("publisher_raw"), "UNKNOWN")
            )

        collection = nz(props.get("collection"), "UNKNOWN")
        title = nz(props.get("title"))
        date = nz(props.get("date"))
        document_chars = as_int(props.get("document_chars"))

        c = chunks.get(rid, {})
        e = entities.get(rid, {})
        ev = events.get(rid, {})
        a = assertions.get(rid, {})

        chunk_count = as_int(c.get("chunk_count"))
        entity_mentions = as_int(e.get("entity_mentions"))
        event_mentions = as_int(ev.get("event_mentions"))
        assertion_count = as_int(a.get("assertions"))
        entity_relations = as_int(a.get("entity_relations"))
        event_arguments = as_int(a.get("event_arguments"))
        distinct_predicates = as_int(a.get("distinct_predicates"))

        accepted_items = entity_mentions + event_mentions + assertion_count
        assertion_density = assertion_count / max(chunk_count, 1)
        mention_density = (entity_mentions + event_mentions) / max(chunk_count, 1)

        info = report_alias.get(rid, {})
        eligible = sorted(info.get("eligible_clusters", set()))
        eligible_names = sorted(info.get("eligible_cluster_names", set()))

        reports.append({
            "report_id": rid,
            "collection": collection,
            "vendor": vendor,
            "date": date,
            "title": title,
            "document_chars": document_chars,
            "chunk_count": chunk_count,
            "grounded_chunks": as_int(c.get("grounded_chunks")),
            "failed_chunks": as_int(c.get("failed_chunks")),
            "entity_mentions": entity_mentions,
            "event_mentions": event_mentions,
            "entity_relations": entity_relations,
            "event_arguments": event_arguments,
            "assertions": assertion_count,
            "distinct_predicates": distinct_predicates,
            "accepted_items": accepted_items,
            "assertions_per_chunk": assertion_density,
            "mentions_per_chunk": mention_density,
            "eligible_multi_alias_cluster_count": len(eligible),
            "eligible_multi_alias_cluster_ids": "|".join(eligible),
            "eligible_multi_alias_cluster_names": "|".join(eligible_names),
            "week1_alias_match_occurrences": as_int(info.get("alias_matches")),
            "annotation_burden": annotation_burden(chunk_count, document_chars),
        })

    if len(reports) != 988:
        raise RuntimeError(f"Expected 988 Week-3 reports, found {len(reports)}")

    # ------------------------------------------------------------------
    # Operational 10 / 10 / 5 stratification.
    # This is an explicit methodological choice for this run, not a quota
    # prescribed by the thesis plan.
    # ------------------------------------------------------------------
    scfg = cfg["selection"]
    n_a = int(scfg["multi_alias_cross_vendor"])
    n_b = int(scfg["relation_rich"])
    n_c = int(scfg["generic_low_entity"])
    vendor_cap = int(scfg["max_per_vendor_primary"])
    collection_cap = int(scfg["max_per_collection_primary"])

    a_candidates = [r for r in reports if r["eligible_multi_alias_cluster_count"] > 0]
    a_candidates.sort(
        key=lambda r: (
            -r["eligible_multi_alias_cluster_count"],
            -r["assertions"],
            -r["distinct_predicates"],
            r["vendor"].casefold(),
            r["report_id"],
        )
    )
    selected_a = balanced_pick(a_candidates, n_a, vendor_cap, collection_cap)

    used = {r["report_id"] for r in selected_a}

    b_candidates = [r for r in reports if r["report_id"] not in used]
    b_candidates.sort(
        key=lambda r: (
            -r["assertions"],
            -r["distinct_predicates"],
            -r["assertions_per_chunk"],
            -r["entity_mentions"],
            r["report_id"],
        )
    )
    selected_b = balanced_pick(b_candidates, n_b, vendor_cap, collection_cap)
    used.update(r["report_id"] for r in selected_b)

    # Low-entity/generic: prefer genuinely sparse reports, not reports made
    # sparse by upstream extraction failure.
    c_candidates = [
        r for r in reports
        if r["report_id"] not in used
        and r["grounded_chunks"] > 0
        and (r["failed_chunks"] / max(r["chunk_count"], 1)) <= 0.10
    ]
    c_candidates.sort(
        key=lambda r: (
            r["accepted_items"] / max(r["chunk_count"], 1),
            r["assertions"],
            r["entity_mentions"] + r["event_mentions"],
            r["accepted_items"],
            r["chunk_count"],
            r["report_id"],
        )
    )
    selected_c = balanced_pick(c_candidates, n_c, vendor_cap, collection_cap)

    selected = []
    for label, rows in [
        ("A_MULTI_ALIAS_CROSS_VENDOR", selected_a),
        ("B_RELATION_RICH", selected_b),
        ("C_GENERIC_LOW_ENTITY", selected_c),
    ]:
        for r in rows:
            x = dict(r)
            x["stratum"] = label
            if label == "A_MULTI_ALIAS_CROSS_VENDOR":
                x["selection_reason"] = (
                    f"{x['eligible_multi_alias_cluster_count']} eligible Week-1 multi-alias "
                    f"cross-vendor cluster(s); assertions={x['assertions']}"
                )
            elif label == "B_RELATION_RICH":
                x["selection_reason"] = (
                    f"relation-rich report; assertions={x['assertions']}; "
                    f"distinct_predicates={x['distinct_predicates']}; "
                    f"assertions_per_chunk={x['assertions_per_chunk']:.3f}"
                )
            else:
                x["selection_reason"] = (
                    f"low extraction density; accepted_items={x['accepted_items']}; "
                    f"chunks={x['chunk_count']}; "
                    f"items_per_chunk={x['accepted_items']/max(x['chunk_count'],1):.3f}"
                )
            selected.append(x)

    if len(selected) != int(scfg["total_reports"]):
        raise RuntimeError(
            f"Selection produced {len(selected)} reports; expected {scfg['total_reports']}"
        )

    # Stable gold IDs.
    selected.sort(key=lambda r: (
        {"A_MULTI_ALIAS_CROSS_VENDOR": 0, "B_RELATION_RICH": 1, "C_GENERIC_LOW_ENTITY": 2}[r["stratum"]],
        r["report_id"]
    ))
    for i, r in enumerate(selected, 1):
        r["gold_id"] = f"G{i:02d}"

    fields = [
        "gold_id", "stratum", "report_id", "collection", "vendor", "date", "title",
        "document_chars", "chunk_count", "grounded_chunks", "failed_chunks",
        "entity_mentions", "event_mentions", "entity_relations", "event_arguments",
        "assertions", "distinct_predicates", "accepted_items",
        "assertions_per_chunk", "mentions_per_chunk",
        "eligible_multi_alias_cluster_count",
        "eligible_multi_alias_cluster_ids",
        "eligible_multi_alias_cluster_names",
        "week1_alias_match_occurrences",
        "annotation_burden", "selection_reason",
    ]

    candidates_path = out_dir / "gold25_candidates.csv"
    with candidates_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in selected:
            w.writerow({k: r[k] for k in fields})

    review_fields = [
        "gold_id", "stratum", "report_id", "collection", "vendor", "title",
        "annotation_burden", "manual_keep", "manual_reason", "manual_notes"
    ]
    review_path = out_dir / "manual_review_25.csv"
    with review_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=review_fields)
        w.writeheader()
        for r in selected:
            w.writerow({
                "gold_id": r["gold_id"],
                "stratum": r["stratum"],
                "report_id": r["report_id"],
                "collection": r["collection"],
                "vendor": r["vendor"],
                "title": r["title"],
                "annotation_burden": r["annotation_burden"],
                "manual_keep": "",
                "manual_reason": "",
                "manual_notes": "",
            })

    # Save all report stats for reproducibility / replacement selection.
    stats_path = out_dir / "report_selection_features.csv"
    stats_fields = [k for k in reports[0].keys()]
    with stats_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=stats_fields)
        w.writeheader()
        w.writerows(reports)

    summary = {
        "status": "WEEK4_GOLD25_CANDIDATES_OK",
        "experiment_id": cfg["experiment_id"],
        "seed": cfg["seed"],
        "selection_design": {
            "note": (
                "10/10/5 is an operational stratification chosen for this run. "
                "The thesis plan requires 25 vendor-balanced reports and oversampling "
                "of Week-1 multi-alias clusters, but does not prescribe exact stratum quotas."
            ),
            "multi_alias_cross_vendor": n_a,
            "relation_rich": n_b,
            "generic_low_entity": n_c,
        },
        "week1_eligible_multi_alias_cross_vendor_clusters": len(eligible_clusters),
        "candidate_pool_reports": len(reports),
        "selected_reports": len(selected),
        "selected_by_stratum": dict(Counter(r["stratum"] for r in selected)),
        "selected_by_collection": dict(Counter(r["collection"] for r in selected)),
        "selected_by_vendor": dict(Counter(r["vendor"] for r in selected)),
        "annotation_burden": dict(Counter(r["annotation_burden"] for r in selected)),
        "unique_vendors_selected": len({r["vendor"] for r in selected}),
        "unique_eligible_multi_alias_clusters_covered": len({
            cid
            for r in selected_a
            for cid in r["eligible_multi_alias_cluster_ids"].split("|")
            if cid
        }),
        "files": {
            "gold25_candidates": str(candidates_path.relative_to(ROOT)).replace("\\", "/"),
            "manual_review_25": str(review_path.relative_to(ROOT)).replace("\\", "/"),
            "report_selection_features": str(stats_path.relative_to(ROOT)).replace("\\", "/"),
        },
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("WEEK4_GOLD25_CANDIDATES_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
