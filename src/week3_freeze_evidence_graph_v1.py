from __future__ import annotations

import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "week3" / "evidence_graph_v1"
OUT.mkdir(parents=True, exist_ok=True)

SCHEMA_VERSION = "week3-evidence-graph-v1"

EXPECTED_NODE_COUNTS = {
    "Report": 988,
    "Chunk": 24570,
    "EvidenceSpan": 368902,
    "EntityMention": 256960,
    "EventMention": 66856,
    "RelationAssertion": 87850,
}

EXPECTED_REL_COUNTS = {
    "HAS_CHUNK": 24570,
    "HAS_EVIDENCE_SPAN": 386132,
    "HAS_ENTITY_MENTION": 256960,
    "HAS_EVENT_MENTION": 66856,
    "HAS_ASSERTION": 87850,
    "SUBJECT": 87850,
    "OBJECT": 87850,
    "EVIDENCED_BY": 411666,
}

EXPECTED_GATE2 = {
    "status": "PASS",
    "assertion_evidence_coverage_percent": 100.0,
}

UPSTREAM = {
    "week2_chunks_jsonl_sha256": "38a06fc4d308eccd06f6fee84bf538a6ca44cbbb53279a1f4db17c37c7944d63",
    "week2_grounding_manifest_sha256": "29c9c884d3f1387f359a04b2095ade7c1b442c63ad29d15c7029747e07e9caa9",
    "week2_freeze_status": "WEEK2_FULL_CORPUS_V5_2_GROUNDING_R1_FROZEN",
    "source_experiment": "week2-schemafree-extraction-full-v5-2",
    "prompt_version": "week2-schemafree-cti-v5-2-multiline-mentions",
    "prompt_sha256": "8b0425f6f14a0e9f11440052a5c257c506131b8d0dcc3719d0f0e6734c2f39f4",
    "deployment": "cti-gpt41mini-standard",
    "grounding_experiment": "week2-v5-2-grounding-r1-full-corpus",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def scalar(driver, database: str, query: str, **params):
    result = driver.execute_query(query, database_=database, **params)
    return result.records[0][0]


def main():
    load_dotenv(ROOT / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD")
    database = "neo4j"

    if not password or password.startswith("CHANGE_ME"):
        raise RuntimeError("Set NEO4J_PASSWORD in .env")

    gate2_path = OUT / "gate2_audit.json"
    if not gate2_path.exists():
        raise FileNotFoundError(
            f"Missing {gate2_path}. Run week3_gate2_evidence_provenance_audit.py first."
        )

    gate2 = json.loads(gate2_path.read_text(encoding="utf-8"))
    if gate2.get("status") != EXPECTED_GATE2["status"]:
        raise RuntimeError(f"Gate2 status is not PASS: {gate2.get('status')}")
    if float(gate2.get("assertion_evidence_coverage_percent", -1)) != 100.0:
        raise RuntimeError("Gate2 assertion evidence coverage is not 100%")

    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        driver.verify_connectivity()

        node_counts = {}
        for label in EXPECTED_NODE_COUNTS:
            node_counts[label] = scalar(
                driver,
                database,
                f"MATCH (n:{label} {{graph_schema_version:$v}}) RETURN count(n)",
                v=SCHEMA_VERSION,
            )

        rel_counts = {}
        for rel in EXPECTED_REL_COUNTS:
            rel_counts[rel] = scalar(
                driver,
                database,
                f"""
                MATCH (a)-[r:{rel}]->(b)
                WHERE
                  (a.graph_schema_version = $v OR b.graph_schema_version = $v)
                RETURN count(r)
                """,
                v=SCHEMA_VERSION,
            )

        constraints = [
            dict(r)
            for r in driver.execute_query(
                "SHOW CONSTRAINTS YIELD name, type, entityType, labelsOrTypes, properties, ownedIndex "
                "RETURN name, type, entityType, labelsOrTypes, properties, ownedIndex "
                "ORDER BY name",
                database_=database,
            ).records
        ]

        indexes = [
            dict(r)
            for r in driver.execute_query(
                "SHOW INDEXES YIELD name, type, entityType, labelsOrTypes, properties, state, populationPercent "
                "RETURN name, type, entityType, labelsOrTypes, properties, state, populationPercent "
                "ORDER BY name",
                database_=database,
            ).records
        ]

    problems = []
    for k, expected in EXPECTED_NODE_COUNTS.items():
        if node_counts.get(k) != expected:
            problems.append(f"node {k}: actual={node_counts.get(k)}, expected={expected}")
    for k, expected in EXPECTED_REL_COUNTS.items():
        if rel_counts.get(k) != expected:
            problems.append(f"relationship {k}: actual={rel_counts.get(k)}, expected={expected}")

    non_online = [i["name"] for i in indexes if i.get("state") != "ONLINE"]
    if non_online:
        problems.append(f"indexes_not_online={non_online}")

    graph_stats = {
        "status": "PASS" if not problems else "FAIL",
        "experiment_id": "week3-evidence-graph-v1",
        "schema_version": SCHEMA_VERSION,
        "node_counts": node_counts,
        "relationship_counts": rel_counts,
        "constraints": constraints,
        "indexes": indexes,
        "indexes_all_online": not non_online,
        "gate2_status": gate2.get("status"),
        "gate2_assertion_evidence_coverage_percent": gate2.get(
            "assertion_evidence_coverage_percent"
        ),
        "azure_calls_made": 0,
        "graph_writes_made": 0,
        "problems": problems,
    }
    stats_path = OUT / "graph_stats.json"
    stats_path.write_text(json.dumps(graph_stats, indent=2, ensure_ascii=False), encoding="utf-8")

    if problems:
        print("WEEK3_FREEZE_PREFLIGHT_FAIL")
        print(json.dumps(graph_stats, indent=2, ensure_ascii=False))
        raise SystemExit(1)

    incident_path = OUT / "evidence_span_overlap_incident.md"
    incident_path.write_text(
        """# Week 3 — EvidenceSpan overlap provenance incident

During the first Gate 2 audit, 1,653 of 87,850 assertions did not have a complete
`source Chunk -> HAS_EVIDENCE_SPAN -> EvidenceSpan` path, although every assertion
already had exactly one `EVIDENCED_BY` edge and correct endpoints.

Diagnosis found 1,252 missing unique `(chunk_id, span_id)` ownership pairs.
The cause was loader-side deduplication of `EvidenceSpan` nodes by absolute report
offset while retaining only one chunk ownership edge for spans occurring in
overlapping chunks.

The loader was patched so that:

- `EvidenceSpan` nodes remain deduplicated by absolute report span;
- `HAS_EVIDENCE_SPAN` is materialized for every unique `(chunk_id, span_id)` pair;
- writes remain idempotent via `MERGE`.

After the patch:

- EvidenceSpan nodes: 368,902
- unique Chunk/EvidenceSpan pairs: 386,132
- HAS_EVIDENCE_SPAN relationships: 386,132
- assertions with complete provenance path: 87,850 / 87,850
- assertions with exact chunk-slice evidence: 87,850 / 87,850
- Gate 2 assertion evidence coverage: 100%
""",
        encoding="utf-8",
    )

    candidate_files = [
        ROOT / "src" / "week3_evidence_graph_loader.py",
        ROOT / "src" / "week3_gate2_evidence_provenance_audit.py",
        ROOT / "configs" / "week3_evidence_graph_v1.yaml",
        gate2_path,
        stats_path,
        incident_path,
    ]

    missing = [str(p) for p in candidate_files if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing freeze artifacts: " + ", ".join(missing))

    manifest_path = OUT / "artifact_hashes_sha256.csv"
    rows = []
    for p in candidate_files:
        rows.append({
            "relative_path": str(p.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha256_file(p),
            "bytes": p.stat().st_size,
        })

    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["relative_path", "sha256", "bytes"])
        w.writeheader()
        w.writerows(rows)

    manifest_sha = sha256_file(manifest_path)

    receipt = {
        "status": "WEEK3_EVIDENCE_GRAPH_V1_FROZEN",
        "experiment_id": "week3-evidence-graph-v1",
        "schema_version": SCHEMA_VERSION,
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "gate2": {
            "status": gate2["status"],
            "assertion_evidence_coverage": gate2["assertion_evidence_coverage"],
            "assertion_evidence_coverage_percent": gate2["assertion_evidence_coverage_percent"],
            "assertions_with_complete_provenance_path": gate2["checks"]["assertions_with_complete_provenance_path"],
            "assertions_with_exact_chunk_slice_evidence": gate2["checks"]["assertions_with_exact_chunk_slice_evidence"],
        },
        "patched_full_loader_idempotence": {
            "status": "PASS",
            "node_counts": node_counts,
            "relationship_counts": rel_counts,
            "evidence_spans_unique": 368902,
            "chunk_evidence_span_pairs_unique": 386132,
        },
        "upstream_week2": UPSTREAM,
        "artifact_manifest": str(manifest_path.relative_to(ROOT)).replace("\\", "/"),
        "artifact_manifest_sha256": manifest_sha,
        "graph_stats": str(stats_path.relative_to(ROOT)).replace("\\", "/"),
        "incident_record": str(incident_path.relative_to(ROOT)).replace("\\", "/"),
        "azure_calls_made": 0,
        "graph_writes_made_by_freeze": 0,
    }

    receipt_path = OUT / "freeze_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

    print("WEEK3_EVIDENCE_GRAPH_V1_FROZEN")
    print(json.dumps(receipt, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
