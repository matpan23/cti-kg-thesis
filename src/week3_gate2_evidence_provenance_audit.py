from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs/week3/evidence_graph_v1"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT_DIR / "gate2_audit.json"

SCHEMA_VERSION = "week3-evidence-graph-v1"
EXPECTED = {
    "reports": 988,
    "chunks": 24570,
    "entity_mentions": 256960,
    "event_mentions": 66856,
    "assertions": 87850,
    "entity_relations": 32079,
    "event_arguments": 55771,
    "evidenced_by_all_items": 411666,
}


def scalar(driver, database, query: str, **params):
    result = driver.execute_query(query, database_=database, **params)
    if not result.records:
        raise RuntimeError("Query returned no records")
    rec = result.records[0]
    return rec[0]


def main():
    load_dotenv(ROOT / ".env")

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD")

    if not password or password.startswith("CHANGE_ME"):
        raise RuntimeError("Set NEO4J_PASSWORD in .env before running this script.")

    database = "neo4j"
    checks = {}
    problems = []

    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        driver.verify_connectivity()

        checks["reports"] = scalar(
            driver, database,
            "MATCH (n:Report {graph_schema_version:$v}) RETURN count(n)",
            v=SCHEMA_VERSION,
        )
        checks["chunks"] = scalar(
            driver, database,
            "MATCH (n:Chunk {graph_schema_version:$v}) RETURN count(n)",
            v=SCHEMA_VERSION,
        )
        checks["entity_mentions"] = scalar(
            driver, database,
            "MATCH (n:EntityMention {graph_schema_version:$v}) RETURN count(n)",
            v=SCHEMA_VERSION,
        )
        checks["event_mentions"] = scalar(
            driver, database,
            "MATCH (n:EventMention {graph_schema_version:$v}) RETURN count(n)",
            v=SCHEMA_VERSION,
        )
        checks["assertions"] = scalar(
            driver, database,
            "MATCH (n:RelationAssertion {graph_schema_version:$v}) RETURN count(n)",
            v=SCHEMA_VERSION,
        )
        checks["entity_relations"] = scalar(
            driver, database,
            """MATCH (n:RelationAssertion {
                   graph_schema_version:$v,
                   assertion_kind:'ENTITY_RELATION'
               })
               RETURN count(n)""",
            v=SCHEMA_VERSION,
        )
        checks["event_arguments"] = scalar(
            driver, database,
            """MATCH (n:RelationAssertion {
                   graph_schema_version:$v,
                   assertion_kind:'EVENT_ARGUMENT'
               })
               RETURN count(n)""",
            v=SCHEMA_VERSION,
        )

        checks["assertions_with_exactly_one_source_chunk"] = scalar(
            driver, database,
            """
            MATCH (a:RelationAssertion {graph_schema_version:$v})
            OPTIONAL MATCH (c:Chunk)-[:HAS_ASSERTION]->(a)
            WITH a, count(c) AS n
            WHERE n = 1
            RETURN count(a)
            """,
            v=SCHEMA_VERSION,
        )
        checks["assertions_with_exactly_one_subject"] = scalar(
            driver, database,
            """
            MATCH (a:RelationAssertion {graph_schema_version:$v})
            OPTIONAL MATCH (a)-[:SUBJECT]->(s)
            WITH a, count(s) AS n
            WHERE n = 1
            RETURN count(a)
            """,
            v=SCHEMA_VERSION,
        )
        checks["assertions_with_exactly_one_object"] = scalar(
            driver, database,
            """
            MATCH (a:RelationAssertion {graph_schema_version:$v})
            OPTIONAL MATCH (a)-[:OBJECT]->(o)
            WITH a, count(o) AS n
            WHERE n = 1
            RETURN count(a)
            """,
            v=SCHEMA_VERSION,
        )
        checks["assertions_with_exactly_one_evidence_span"] = scalar(
            driver, database,
            """
            MATCH (a:RelationAssertion {graph_schema_version:$v})
            OPTIONAL MATCH (a)-[:EVIDENCED_BY]->(e:EvidenceSpan)
            WITH a, count(e) AS n
            WHERE n = 1
            RETURN count(a)
            """,
            v=SCHEMA_VERSION,
        )

        checks["assertions_with_complete_provenance_path"] = scalar(
            driver, database,
            """
            MATCH (r:Report)-[:HAS_CHUNK]->(c:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)
            MATCH (a)-[:EVIDENCED_BY]->(e:EvidenceSpan)
            MATCH (c)-[:HAS_EVIDENCE_SPAN]->(e)
            WHERE a.graph_schema_version = $v
              AND c.graph_schema_version = $v
              AND r.graph_schema_version = $v
              AND e.graph_schema_version = $v
              AND a.report_id = r.report_id
              AND a.report_id = c.report_id
              AND a.chunk_id = c.chunk_id
              AND e.report_id = r.report_id
            RETURN count(DISTINCT a)
            """,
            v=SCHEMA_VERSION,
        )

        checks["assertions_with_exact_chunk_slice_evidence"] = scalar(
            driver, database,
            """
            MATCH (c:Chunk)-[:HAS_ASSERTION]->(a:RelationAssertion)-[:EVIDENCED_BY]->(e:EvidenceSpan)
            MATCH (c)-[:HAS_EVIDENCE_SPAN]->(e)
            WHERE a.graph_schema_version = $v
              AND e.start_char >= c.start_char
              AND e.end_char_exclusive <= c.end_char_exclusive
              AND substring(
                    c.text,
                    e.start_char - c.start_char,
                    e.end_char_exclusive - e.start_char
                  ) = e.text
              AND a.evidence_absolute_start_char = e.start_char
              AND a.evidence_absolute_end_char_exclusive = e.end_char_exclusive
              AND a.evidence_text_original = e.text
            RETURN count(DISTINCT a)
            """,
            v=SCHEMA_VERSION,
        )

        checks["entity_relations_with_correct_endpoint_types"] = scalar(
            driver, database,
            """
            MATCH (a:RelationAssertion {
                graph_schema_version:$v,
                assertion_kind:'ENTITY_RELATION'
            })
            MATCH (a)-[:SUBJECT]->(s:EntityMention)
            MATCH (a)-[:OBJECT]->(o:EntityMention)
            RETURN count(DISTINCT a)
            """,
            v=SCHEMA_VERSION,
        )

        checks["event_arguments_with_correct_endpoint_types"] = scalar(
            driver, database,
            """
            MATCH (a:RelationAssertion {
                graph_schema_version:$v,
                assertion_kind:'EVENT_ARGUMENT'
            })
            MATCH (a)-[:SUBJECT]->(s:EventMention)
            MATCH (a)-[:OBJECT]->(o:EntityMention)
            RETURN count(DISTINCT a)
            """,
            v=SCHEMA_VERSION,
        )

        checks["accepted_items_with_exactly_one_evidence"] = scalar(
            driver, database,
            """
            MATCH (n)
            WHERE n.graph_schema_version = $v
              AND (n:EntityMention OR n:EventMention OR n:RelationAssertion)
            OPTIONAL MATCH (n)-[:EVIDENCED_BY]->(e:EvidenceSpan)
            WITH n, count(e) AS evidence_count
            WHERE evidence_count = 1
            RETURN count(n)
            """,
            v=SCHEMA_VERSION,
        )

        checks["evidenced_by_relationships"] = scalar(
            driver, database,
            """
            MATCH (n)-[r:EVIDENCED_BY]->(e:EvidenceSpan)
            WHERE n.graph_schema_version = $v
            RETURN count(r)
            """,
            v=SCHEMA_VERSION,
        )

        checks["chunks_grounded"] = scalar(
            driver, database,
            """
            MATCH (c:Chunk {graph_schema_version:$v, extraction_state:'GROUNDED'})
            RETURN count(c)
            """,
            v=SCHEMA_VERSION,
        )
        checks["chunks_failed_upstream"] = scalar(
            driver, database,
            """
            MATCH (c:Chunk {graph_schema_version:$v, extraction_state:'FAILED_UPSTREAM'})
            RETURN count(c)
            """,
            v=SCHEMA_VERSION,
        )
        checks["failed_upstream_with_no_accepted_items"] = scalar(
            driver, database,
            """
            MATCH (c:Chunk {graph_schema_version:$v, extraction_state:'FAILED_UPSTREAM'})
            WHERE NOT (c)-[:HAS_ENTITY_MENTION]->()
              AND NOT (c)-[:HAS_EVENT_MENTION]->()
              AND NOT (c)-[:HAS_ASSERTION]->()
            RETURN count(c)
            """,
            v=SCHEMA_VERSION,
        )

    expected_pairs = {
        "reports": EXPECTED["reports"],
        "chunks": EXPECTED["chunks"],
        "entity_mentions": EXPECTED["entity_mentions"],
        "event_mentions": EXPECTED["event_mentions"],
        "assertions": EXPECTED["assertions"],
        "entity_relations": EXPECTED["entity_relations"],
        "event_arguments": EXPECTED["event_arguments"],
        "assertions_with_exactly_one_source_chunk": EXPECTED["assertions"],
        "assertions_with_exactly_one_subject": EXPECTED["assertions"],
        "assertions_with_exactly_one_object": EXPECTED["assertions"],
        "assertions_with_exactly_one_evidence_span": EXPECTED["assertions"],
        "assertions_with_complete_provenance_path": EXPECTED["assertions"],
        "assertions_with_exact_chunk_slice_evidence": EXPECTED["assertions"],
        "entity_relations_with_correct_endpoint_types": EXPECTED["entity_relations"],
        "event_arguments_with_correct_endpoint_types": EXPECTED["event_arguments"],
        "accepted_items_with_exactly_one_evidence": EXPECTED["evidenced_by_all_items"],
        "evidenced_by_relationships": EXPECTED["evidenced_by_all_items"],
        "chunks_grounded": 24536,
        "chunks_failed_upstream": 34,
        "failed_upstream_with_no_accepted_items": 34,
    }

    for key, expected_value in expected_pairs.items():
        actual = checks.get(key)
        if actual != expected_value:
            problems.append(f"{key}: actual={actual}, expected={expected_value}")

    assertion_coverage = (
        checks["assertions_with_exact_chunk_slice_evidence"] / EXPECTED["assertions"]
        if EXPECTED["assertions"] else 0.0
    )

    summary = {
        "status": "PASS" if not problems else "FAIL",
        "experiment_id": "week3-evidence-graph-v1",
        "schema_version": SCHEMA_VERSION,
        "gate": "GATE_2_EVIDENCE_PROVENANCE",
        "assertion_evidence_coverage": assertion_coverage,
        "assertion_evidence_coverage_percent": assertion_coverage * 100.0,
        "checks": checks,
        "problems": problems,
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    OUT_FILE.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    if problems:
        print("WEEK3_GATE2_EVIDENCE_PROVENANCE_FAIL")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        raise SystemExit(1)

    print("WEEK3_GATE2_EVIDENCE_PROVENANCE_PASS")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
