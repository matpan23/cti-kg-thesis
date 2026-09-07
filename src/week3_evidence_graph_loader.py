from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

import yaml
from dotenv import load_dotenv
from neo4j import GraphDatabase


ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def as_int(v):
    if v is None or v == "":
        return None
    return int(v)


def as_float(v):
    if v is None or v == "":
        return None
    return float(v)


def batched(rows, size):
    batch = []
    for row in rows:
        batch.append(row)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def reconstruct_reports_from_chunks(chunks_by_report: dict, document_rows: dict) -> dict:
    """
    Reconstruct authoritative report text from frozen chunks.
    Fails on gaps, overlap disagreement, or document SHA mismatch.
    """
    out = {}

    for rid, chunks in chunks_by_report.items():
        chunks = sorted(chunks, key=lambda c: (int(c["start_char"]), int(c["chunk_index"])))
        expected_len = int(document_rows[rid]["document_chars"])
        chars = [None] * expected_len

        for c in chunks:
            start = int(c["start_char"])
            end = int(c["end_char_exclusive"])
            text = c["text"]

            if end - start != len(text):
                raise RuntimeError(
                    f"Chunk length mismatch while reconstructing {c['chunk_id']}: "
                    f"{end-start} offsets vs {len(text)} chars"
                )

            if sha256_text(text) != c["chunk_sha256"]:
                raise RuntimeError(f"Frozen chunk SHA mismatch: {c['chunk_id']}")

            for i, ch in enumerate(text, start):
                if chars[i] is not None and chars[i] != ch:
                    raise RuntimeError(
                        f"Overlapping frozen chunks disagree for report {rid} at absolute char {i}"
                    )
                chars[i] = ch

        missing = sum(ch is None for ch in chars)
        if missing:
            raise RuntimeError(f"Frozen chunks leave {missing} uncovered chars in report {rid}")

        text = "".join(chars)
        actual_sha = sha256_text(text)
        expected_sha = document_rows[rid]["document_sha256"]

        if actual_sha != expected_sha:
            raise RuntimeError(
                f"Reconstructed report SHA mismatch for {rid}: "
                f"actual={actual_sha} expected={expected_sha}"
            )

        out[rid] = text

    return out


def evidence_span_from_row(row, chunks, start_field, end_field, text_field):
    cid = row["chunk_id"]
    c = chunks[cid]
    start = int(row[start_field])
    end = int(row[end_field])
    cstart = int(c["start_char"])
    cend = int(c["end_char_exclusive"])

    if not (cstart <= start <= end <= cend):
        raise RuntimeError(f"Evidence span outside source chunk for {cid}")

    local_start = start - cstart
    local_end = end - cstart
    text = c["text"][local_start:local_end]

    if text != row[text_field]:
        raise RuntimeError(
            f"Evidence text mismatch for {cid} {row.get('local_id','')}: "
            f"chunk slice does not equal grounded text"
        )

    span_id = f"{row['report_id']}::SPAN::{start}:{end}"
    return {
        "span_id": span_id,
        "report_id": row["report_id"],
        "chunk_id": cid,
        "start_char": start,
        "end_char_exclusive": end,
        "text": text,
        "text_sha256": sha256_text(text),
    }


def run_query(driver, database, query, rows=None):
    kwargs = {"database_": database}
    if rows is not None:
        kwargs["rows"] = rows
    return driver.execute_query(query, **kwargs)


CONSTRAINTS_AND_INDEXES = [
    "CREATE CONSTRAINT report_id_unique IF NOT EXISTS FOR (n:Report) REQUIRE n.report_id IS UNIQUE",
    "CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (n:Chunk) REQUIRE n.chunk_id IS UNIQUE",
    "CREATE CONSTRAINT evidence_span_id_unique IF NOT EXISTS FOR (n:EvidenceSpan) REQUIRE n.span_id IS UNIQUE",
    "CREATE CONSTRAINT entity_mention_id_unique IF NOT EXISTS FOR (n:EntityMention) REQUIRE n.mention_id IS UNIQUE",
    "CREATE CONSTRAINT event_mention_id_unique IF NOT EXISTS FOR (n:EventMention) REQUIRE n.mention_id IS UNIQUE",
    "CREATE CONSTRAINT relation_assertion_id_unique IF NOT EXISTS FOR (n:RelationAssertion) REQUIRE n.assertion_id IS UNIQUE",
    "CREATE INDEX report_collection_idx IF NOT EXISTS FOR (n:Report) ON (n.collection)",
    "CREATE INDEX entity_semantic_type_idx IF NOT EXISTS FOR (n:EntityMention) ON (n.semantic_type)",
    "CREATE INDEX event_type_idx IF NOT EXISTS FOR (n:EventMention) ON (n.event_type)",
    "CREATE INDEX assertion_kind_idx IF NOT EXISTS FOR (n:RelationAssertion) ON (n.assertion_kind)",
    "CREATE INDEX assertion_predicate_idx IF NOT EXISTS FOR (n:RelationAssertion) ON (n.predicate)",
]


REPORT_QUERY = """
UNWIND $rows AS row
MERGE (n:Report {report_id: row.report_id})
SET n.collection = row.collection,
    n.publisher_raw = row.publisher_raw,
    n.date = row.date,
    n.title = row.title,
    n.document_chars = row.document_chars,
    n.document_sha256 = row.document_sha256,
    n.source_text_sha256_expected = row.source_text_sha256_expected,
    n.source_method = row.source_method,
    n.document_text_path = row.document_text_path,
    n.page_count = row.page_count,
    n.chunk_count = row.chunk_count,
    n.slice_validation = row.slice_validation,
    n.coverage_validation = row.coverage_validation,
    n.text = row.text,
    n.text_sha256 = row.text_sha256,
    n.text_authority = row.text_authority,
    n.graph_schema_version = row.graph_schema_version
"""

CHUNK_QUERY = """
UNWIND $rows AS row
MATCH (r:Report {report_id: row.report_id})
MERGE (c:Chunk {chunk_id: row.chunk_id})
SET c.report_id = row.report_id,
    c.chunk_index = row.chunk_index,
    c.start_char = row.start_char,
    c.end_char_exclusive = row.end_char_exclusive,
    c.char_length = row.char_length,
    c.overlap_with_previous_chars = row.overlap_with_previous_chars,
    c.boundary_type = row.boundary_type,
    c.page_start = row.page_start,
    c.page_end = row.page_end,
    c.chunk_sha256 = row.chunk_sha256,
    c.text = row.text,
    c.collection = row.collection,
    c.publisher_raw = row.publisher_raw,
    c.date = row.date,
    c.title = row.title,
    c.document_sha256 = row.document_sha256,
    c.extraction_state = row.extraction_state,
    c.grounding_status = row.grounding_status,
    c.proposed_items = row.proposed_items,
    c.accepted_items = row.accepted_items,
    c.rejections = row.rejections,
    c.failure_type = row.failure_type,
    c.failure_details = row.failure_details,
    c.graph_schema_version = row.graph_schema_version
MERGE (r)-[:HAS_CHUNK]->(c)
"""

SPAN_QUERY = """
UNWIND $rows AS row
MERGE (s:EvidenceSpan {span_id: row.span_id})
ON CREATE SET
    s.report_id = row.report_id,
    s.start_char = row.start_char,
    s.end_char_exclusive = row.end_char_exclusive,
    s.text = row.text,
    s.text_sha256 = row.text_sha256,
    s.text_authority = row.text_authority,
    s.graph_schema_version = row.graph_schema_version
ON MATCH SET
    s.graph_schema_version = row.graph_schema_version
"""

CHUNK_SPAN_QUERY = """
UNWIND $rows AS row
MATCH (c:Chunk {chunk_id: row.chunk_id})
MATCH (s:EvidenceSpan {span_id: row.span_id})
MERGE (c)-[:HAS_EVIDENCE_SPAN]->(s)
"""

ENTITY_QUERY = """
UNWIND $rows AS row
MATCH (c:Chunk {chunk_id: row.chunk_id})
MATCH (s:EvidenceSpan {span_id: row.span_id})
MERGE (m:EntityMention {mention_id: row.mention_id})
SET m.report_id = row.report_id,
    m.chunk_id = row.chunk_id,
    m.local_id = row.local_id,
    m.surface_form = row.surface_form,
    m.surface_text_original = row.surface_text_original,
    m.semantic_type = row.semantic_type,
    m.mention_unit_ids_model = row.mention_unit_ids_model,
    m.mention_unit_ids_resolved = row.mention_unit_ids_resolved,
    m.mention_window_mode = row.mention_window_mode,
    m.mention_window_extra_units = row.mention_window_extra_units,
    m.mention_match_mode = row.mention_match_mode,
    m.evidence_unit_ids_model = row.evidence_unit_ids_model,
    m.evidence_unit_ids_resolved = row.evidence_unit_ids_resolved,
    m.evidence_resolution_mode = row.evidence_resolution_mode,
    m.evidence_extra_unit_count = row.evidence_extra_unit_count,
    m.evidence_text_original = row.evidence_text_original,
    m.chunk_start_char = row.chunk_start_char,
    m.chunk_end_char_exclusive = row.chunk_end_char_exclusive,
    m.absolute_start_char = row.absolute_start_char,
    m.absolute_end_char_exclusive = row.absolute_end_char_exclusive,
    m.confidence = row.confidence,
    m.source_experiment = row.source_experiment,
    m.prompt_version = row.prompt_version,
    m.prompt_sha256 = row.prompt_sha256,
    m.deployment = row.deployment,
    m.grounding_experiment = row.grounding_experiment,
    m.graph_schema_version = row.graph_schema_version
MERGE (c)-[:HAS_ENTITY_MENTION]->(m)
MERGE (m)-[:EVIDENCED_BY]->(s)
"""

EVENT_QUERY = """
UNWIND $rows AS row
MATCH (c:Chunk {chunk_id: row.chunk_id})
MATCH (s:EvidenceSpan {span_id: row.span_id})
MERGE (m:EventMention {mention_id: row.mention_id})
SET m.report_id = row.report_id,
    m.chunk_id = row.chunk_id,
    m.local_id = row.local_id,
    m.trigger_surface = row.trigger_surface,
    m.trigger_text_original = row.trigger_text_original,
    m.event_type = row.event_type,
    m.mention_unit_ids_model = row.mention_unit_ids_model,
    m.mention_unit_ids_resolved = row.mention_unit_ids_resolved,
    m.mention_window_mode = row.mention_window_mode,
    m.mention_window_extra_units = row.mention_window_extra_units,
    m.mention_match_mode = row.mention_match_mode,
    m.evidence_unit_ids_model = row.evidence_unit_ids_model,
    m.evidence_unit_ids_resolved = row.evidence_unit_ids_resolved,
    m.evidence_resolution_mode = row.evidence_resolution_mode,
    m.evidence_extra_unit_count = row.evidence_extra_unit_count,
    m.evidence_text_original = row.evidence_text_original,
    m.chunk_start_char = row.chunk_start_char,
    m.chunk_end_char_exclusive = row.chunk_end_char_exclusive,
    m.absolute_start_char = row.absolute_start_char,
    m.absolute_end_char_exclusive = row.absolute_end_char_exclusive,
    m.confidence = row.confidence,
    m.source_experiment = row.source_experiment,
    m.prompt_version = row.prompt_version,
    m.prompt_sha256 = row.prompt_sha256,
    m.deployment = row.deployment,
    m.grounding_experiment = row.grounding_experiment,
    m.graph_schema_version = row.graph_schema_version
MERGE (c)-[:HAS_EVENT_MENTION]->(m)
MERGE (m)-[:EVIDENCED_BY]->(s)
"""

ENTITY_REL_QUERY = """
UNWIND $rows AS row
MATCH (c:Chunk {chunk_id: row.chunk_id})
MATCH (s:EvidenceSpan {span_id: row.span_id})
MATCH (sub:EntityMention {mention_id: row.subject_mention_id})
MATCH (obj:EntityMention {mention_id: row.object_mention_id})
MERGE (a:RelationAssertion {assertion_id: row.assertion_id})
SET a.report_id = row.report_id,
    a.chunk_id = row.chunk_id,
    a.local_id = row.local_id,
    a.assertion_kind = 'ENTITY_RELATION',
    a.predicate = row.predicate,
    a.subject_surface = row.subject_surface,
    a.object_surface = row.object_surface,
    a.evidence_unit_ids_model = row.evidence_unit_ids_model,
    a.evidence_unit_ids_resolved = row.evidence_unit_ids_resolved,
    a.evidence_resolution_mode = row.evidence_resolution_mode,
    a.evidence_extra_unit_count = row.evidence_extra_unit_count,
    a.evidence_text_original = row.evidence_text_original,
    a.evidence_absolute_start_char = row.evidence_absolute_start_char,
    a.evidence_absolute_end_char_exclusive = row.evidence_absolute_end_char_exclusive,
    a.confidence = row.confidence,
    a.source_experiment = row.source_experiment,
    a.prompt_version = row.prompt_version,
    a.prompt_sha256 = row.prompt_sha256,
    a.deployment = row.deployment,
    a.grounding_experiment = row.grounding_experiment,
    a.graph_schema_version = row.graph_schema_version
MERGE (c)-[:HAS_ASSERTION]->(a)
MERGE (a)-[:SUBJECT]->(sub)
MERGE (a)-[:OBJECT]->(obj)
MERGE (a)-[:EVIDENCED_BY]->(s)
"""

EVENT_ARG_QUERY = """
UNWIND $rows AS row
MATCH (c:Chunk {chunk_id: row.chunk_id})
MATCH (s:EvidenceSpan {span_id: row.span_id})
MATCH (ev:EventMention {mention_id: row.event_mention_id})
MATCH (obj:EntityMention {mention_id: row.argument_mention_id})
MERGE (a:RelationAssertion {assertion_id: row.assertion_id})
SET a.report_id = row.report_id,
    a.chunk_id = row.chunk_id,
    a.local_id = row.local_id,
    a.assertion_kind = 'EVENT_ARGUMENT',
    a.predicate = row.predicate,
    a.subject_surface = row.event_trigger_surface,
    a.object_surface = row.argument_surface,
    a.evidence_unit_ids_model = row.evidence_unit_ids_model,
    a.evidence_unit_ids_resolved = row.evidence_unit_ids_resolved,
    a.evidence_resolution_mode = row.evidence_resolution_mode,
    a.evidence_extra_unit_count = row.evidence_extra_unit_count,
    a.evidence_text_original = row.evidence_text_original,
    a.evidence_absolute_start_char = row.evidence_absolute_start_char,
    a.evidence_absolute_end_char_exclusive = row.evidence_absolute_end_char_exclusive,
    a.confidence = row.confidence,
    a.source_experiment = row.source_experiment,
    a.prompt_version = row.prompt_version,
    a.prompt_sha256 = row.prompt_sha256,
    a.deployment = row.deployment,
    a.grounding_experiment = row.grounding_experiment,
    a.graph_schema_version = row.graph_schema_version
MERGE (c)-[:HAS_ASSERTION]->(a)
MERGE (a)-[:SUBJECT]->(ev)
MERGE (a)-[:OBJECT]->(obj)
MERGE (a)-[:EVIDENCED_BY]->(s)
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--max-reports", type=int, default=None)
    args = ap.parse_args()

    cfg_path = ROOT / args.config
    cfg = load_yaml(cfg_path)

    load_dotenv(ROOT / ".env")
    uri = os.getenv(cfg["neo4j"]["uri_env"], "bolt://localhost:7687")
    user = os.getenv(cfg["neo4j"]["user_env"], "neo4j")
    password = os.getenv(cfg["neo4j"]["password_env"])
    database = cfg["neo4j"]["database"]
    batch_size = int(cfg["neo4j"]["batch_size"])

    if not password or password.startswith("CHANGE_ME"):
        raise RuntimeError("NEO4J_PASSWORD missing/placeholder in .env")

    I = {k: ROOT / v for k, v in cfg["inputs"].items()}
    for name, p in I.items():
        if not p.exists():
            raise FileNotFoundError(f"Missing input {name}: {p}")

    # Frozen input identity.
    if sha256_file(I["chunks_jsonl"]) != cfg["expected"]["chunks_jsonl_sha256"]:
        raise RuntimeError("Frozen chunks.jsonl SHA-256 mismatch")
    if sha256_file(I["grounding_artifact_manifest"]) != cfg["expected"]["grounding_manifest_sha256"]:
        raise RuntimeError("Frozen Grounding R1 artifact manifest SHA-256 mismatch")

    extraction_summary = json.loads(I["extraction_summary"].read_text(encoding="utf-8-sig"))
    grounding_summary = json.loads(I["grounding_summary"].read_text(encoding="utf-8-sig"))
    freeze_receipt = json.loads(I["grounding_freeze_receipt"].read_text(encoding="utf-8-sig"))

    # Metadata.
    documents = {r["report_id"]: r for r in read_csv(I["document_manifest"])}
    if len(documents) != cfg["expected"]["reports"]:
        raise RuntimeError("Unexpected document_manifest report count")

    # Frozen chunks.
    chunks = {}
    chunks_by_report = defaultdict(list)
    with I["chunks_jsonl"].open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            c = json.loads(line)
            chunks[c["chunk_id"]] = c
            chunks_by_report[c["report_id"]].append(c)

    if len(chunks) != cfg["expected"]["chunks"]:
        raise RuntimeError("Unexpected frozen chunk count")

    # Deterministic scope selection.
    selected_report_ids = sorted(documents)
    if args.max_reports is not None:
        selected_report_ids = selected_report_ids[: args.max_reports]
    selected = set(selected_report_ids)

    # Reconstruct authoritative report text only for selected scope.
    selected_docs = {rid: documents[rid] for rid in selected_report_ids}
    selected_chunks_by_report = {rid: chunks_by_report[rid] for rid in selected_report_ids}
    report_texts = reconstruct_reports_from_chunks(selected_chunks_by_report, selected_docs)

    validation = {
        r["chunk_id"]: r
        for r in read_csv(I["chunk_validation"])
        if r["report_id"] in selected
    }
    failures = {
        r["chunk_id"]: r
        for r in read_csv(I["extraction_failures"])
        if r["report_id"] in selected
    }

    source_experiment = extraction_summary["experiment_id"]
    prompt_version = extraction_summary["prompt_version"]
    prompt_sha = extraction_summary["prompt_sha256"]
    deployment = extraction_summary["deployment"]
    grounding_experiment = grounding_summary["experiment_id"]
    schema_version = cfg["experiment"]["schema_version"]

    report_rows = []
    for rid in selected_report_ids:
        r = documents[rid]
        text = report_texts[rid]
        report_rows.append({
            "report_id": rid,
            "collection": r["collection"],
            "publisher_raw": r["publisher_raw"],
            "date": r["date"],
            "title": r["title"],
            "document_chars": int(r["document_chars"]),
            "document_sha256": r["document_sha256"],
            "source_text_sha256_expected": r["source_text_sha256_expected"],
            "source_method": r["source_method"],
            "document_text_path": r["document_text_path"],
            "page_count": as_int(r["page_count"]),
            "chunk_count": int(r["chunk_count"]),
            "slice_validation": r["slice_validation"],
            "coverage_validation": r["coverage_validation"],
            "text": text,
            "text_sha256": sha256_text(text),
            "text_authority": cfg["graph"]["report_text_authority"],
            "graph_schema_version": schema_version,
        })

    chunk_rows = []
    for rid in selected_report_ids:
        for c in sorted(chunks_by_report[rid], key=lambda x: int(x["chunk_index"])):
            v = validation.get(c["chunk_id"])
            f = failures.get(c["chunk_id"])
            if (v is None) == (f is None):
                raise RuntimeError(
                    f"Chunk {c['chunk_id']} must have exactly one of grounded validation or upstream failure"
                )
            chunk_rows.append({
                "chunk_id": c["chunk_id"],
                "report_id": rid,
                "chunk_index": int(c["chunk_index"]),
                "start_char": int(c["start_char"]),
                "end_char_exclusive": int(c["end_char_exclusive"]),
                "char_length": int(c["char_length"]),
                "overlap_with_previous_chars": int(c["overlap_with_previous_chars"]),
                "boundary_type": c["boundary_type"],
                "page_start": c["page_start"],
                "page_end": c["page_end"],
                "chunk_sha256": c["chunk_sha256"],
                "text": c["text"],
                "collection": c["collection"],
                "publisher_raw": c["publisher_raw"],
                "date": c["date"],
                "title": c["title"],
                "document_sha256": c["document_sha256"],
                "extraction_state": "GROUNDED" if v else "FAILED_UPSTREAM",
                "grounding_status": v["status"] if v else None,
                "proposed_items": int(v["proposed_items"]) if v else None,
                "accepted_items": int(v["accepted_items"]) if v else None,
                "rejections": int(v["rejections"]) if v else None,
                "failure_type": f["failure_type"] if f else None,
                "failure_details": f["details"] if f else None,
                "graph_schema_version": schema_version,
            })

    # Build mention/assertion rows and deduplicated evidence spans.
    spans = {}
    span_chunk_pairs = {}
    entity_rows = []
    event_rows = []
    relation_rows = []
    argument_rows = []

    for r in read_csv(I["entity_mentions"]):
        if r["report_id"] not in selected:
            continue
        s = evidence_span_from_row(
            r, chunks, "absolute_start_char", "absolute_end_char_exclusive", "surface_text_original"
        )
        s["text_authority"] = cfg["graph"]["evidence_text_authority"]
        s["graph_schema_version"] = schema_version
        prev = spans.get(s["span_id"])
        if prev and prev["text_sha256"] != s["text_sha256"]:
            raise RuntimeError(f"EvidenceSpan collision with different text: {s['span_id']}")
        spans[s["span_id"]] = s
        span_chunk_pairs[(s["chunk_id"], s["span_id"])] = {
            "chunk_id": s["chunk_id"],
            "span_id": s["span_id"],
        }

        entity_rows.append({
            **r,
            "mention_id": f"{r['chunk_id']}::ENTITY::{r['local_id']}",
            "span_id": s["span_id"],
            "mention_window_extra_units": as_int(r["mention_window_extra_units"]),
            "evidence_extra_unit_count": as_int(r["evidence_extra_unit_count"]),
            "chunk_start_char": as_int(r["chunk_start_char"]),
            "chunk_end_char_exclusive": as_int(r["chunk_end_char_exclusive"]),
            "absolute_start_char": as_int(r["absolute_start_char"]),
            "absolute_end_char_exclusive": as_int(r["absolute_end_char_exclusive"]),
            "confidence": as_float(r["confidence"]),
            "source_experiment": source_experiment,
            "prompt_version": prompt_version,
            "prompt_sha256": prompt_sha,
            "deployment": deployment,
            "grounding_experiment": grounding_experiment,
            "graph_schema_version": schema_version,
        })

    for r in read_csv(I["event_mentions"]):
        if r["report_id"] not in selected:
            continue
        s = evidence_span_from_row(
            r, chunks, "absolute_start_char", "absolute_end_char_exclusive", "trigger_text_original"
        )
        s["text_authority"] = cfg["graph"]["evidence_text_authority"]
        s["graph_schema_version"] = schema_version
        prev = spans.get(s["span_id"])
        if prev and prev["text_sha256"] != s["text_sha256"]:
            raise RuntimeError(f"EvidenceSpan collision with different text: {s['span_id']}")
        spans[s["span_id"]] = s
        span_chunk_pairs[(s["chunk_id"], s["span_id"])] = {
            "chunk_id": s["chunk_id"],
            "span_id": s["span_id"],
        }

        event_rows.append({
            **r,
            "mention_id": f"{r['chunk_id']}::EVENT::{r['local_id']}",
            "span_id": s["span_id"],
            "mention_window_extra_units": as_int(r["mention_window_extra_units"]),
            "evidence_extra_unit_count": as_int(r["evidence_extra_unit_count"]),
            "chunk_start_char": as_int(r["chunk_start_char"]),
            "chunk_end_char_exclusive": as_int(r["chunk_end_char_exclusive"]),
            "absolute_start_char": as_int(r["absolute_start_char"]),
            "absolute_end_char_exclusive": as_int(r["absolute_end_char_exclusive"]),
            "confidence": as_float(r["confidence"]),
            "source_experiment": source_experiment,
            "prompt_version": prompt_version,
            "prompt_sha256": prompt_sha,
            "deployment": deployment,
            "grounding_experiment": grounding_experiment,
            "graph_schema_version": schema_version,
        })

    entity_ids = {r["mention_id"] for r in entity_rows}
    event_ids = {r["mention_id"] for r in event_rows}

    for r in read_csv(I["entity_relations"]):
        if r["report_id"] not in selected:
            continue
        s = evidence_span_from_row(
            r,
            chunks,
            "evidence_absolute_start_char",
            "evidence_absolute_end_char_exclusive",
            "evidence_text_original",
        )
        s["text_authority"] = cfg["graph"]["evidence_text_authority"]
        s["graph_schema_version"] = schema_version
        prev = spans.get(s["span_id"])
        if prev and prev["text_sha256"] != s["text_sha256"]:
            raise RuntimeError(f"EvidenceSpan collision with different text: {s['span_id']}")
        spans[s["span_id"]] = s
        span_chunk_pairs[(s["chunk_id"], s["span_id"])] = {
            "chunk_id": s["chunk_id"],
            "span_id": s["span_id"],
        }

        sub = f"{r['chunk_id']}::ENTITY::{r['subject_entity_local_id']}"
        obj = f"{r['chunk_id']}::ENTITY::{r['object_entity_local_id']}"
        if sub not in entity_ids or obj not in entity_ids:
            raise RuntimeError(f"Unresolved EntityRelation endpoint: {r['chunk_id']}::{r['local_id']}")

        relation_rows.append({
            **r,
            "assertion_id": f"{r['chunk_id']}::ENTITY_RELATION::{r['local_id']}",
            "span_id": s["span_id"],
            "subject_mention_id": sub,
            "object_mention_id": obj,
            "predicate": r["relation_label"],
            "evidence_extra_unit_count": as_int(r["evidence_extra_unit_count"]),
            "evidence_absolute_start_char": as_int(r["evidence_absolute_start_char"]),
            "evidence_absolute_end_char_exclusive": as_int(r["evidence_absolute_end_char_exclusive"]),
            "confidence": as_float(r["confidence"]),
            "source_experiment": source_experiment,
            "prompt_version": prompt_version,
            "prompt_sha256": prompt_sha,
            "deployment": deployment,
            "grounding_experiment": grounding_experiment,
            "graph_schema_version": schema_version,
        })

    for r in read_csv(I["event_arguments"]):
        if r["report_id"] not in selected:
            continue
        s = evidence_span_from_row(
            r,
            chunks,
            "evidence_absolute_start_char",
            "evidence_absolute_end_char_exclusive",
            "evidence_text_original",
        )
        s["text_authority"] = cfg["graph"]["evidence_text_authority"]
        s["graph_schema_version"] = schema_version
        prev = spans.get(s["span_id"])
        if prev and prev["text_sha256"] != s["text_sha256"]:
            raise RuntimeError(f"EvidenceSpan collision with different text: {s['span_id']}")
        spans[s["span_id"]] = s
        span_chunk_pairs[(s["chunk_id"], s["span_id"])] = {
            "chunk_id": s["chunk_id"],
            "span_id": s["span_id"],
        }

        ev = f"{r['chunk_id']}::EVENT::{r['event_local_id']}"
        obj = f"{r['chunk_id']}::ENTITY::{r['argument_entity_local_id']}"
        if ev not in event_ids or obj not in entity_ids:
            raise RuntimeError(f"Unresolved EventArgument endpoint: {r['chunk_id']}::{r['local_id']}")

        argument_rows.append({
            **r,
            "assertion_id": f"{r['chunk_id']}::EVENT_ARGUMENT::{r['local_id']}",
            "span_id": s["span_id"],
            "event_mention_id": ev,
            "argument_mention_id": obj,
            "predicate": r["role_label"],
            "evidence_extra_unit_count": as_int(r["evidence_extra_unit_count"]),
            "evidence_absolute_start_char": as_int(r["evidence_absolute_start_char"]),
            "evidence_absolute_end_char_exclusive": as_int(r["evidence_absolute_end_char_exclusive"]),
            "confidence": as_float(r["confidence"]),
            "source_experiment": source_experiment,
            "prompt_version": prompt_version,
            "prompt_sha256": prompt_sha,
            "deployment": deployment,
            "grounding_experiment": grounding_experiment,
            "graph_schema_version": schema_version,
        })

    span_rows = list(spans.values())
    chunk_span_rows = list(span_chunk_pairs.values())

    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        driver.verify_connectivity()

        for q in CONSTRAINTS_AND_INDEXES:
            run_query(driver, database, q)

        for rows, query in [
            (report_rows, REPORT_QUERY),
            (chunk_rows, CHUNK_QUERY),
            (span_rows, SPAN_QUERY),
            (chunk_span_rows, CHUNK_SPAN_QUERY),
            (entity_rows, ENTITY_QUERY),
            (event_rows, EVENT_QUERY),
            (relation_rows, ENTITY_REL_QUERY),
            (argument_rows, EVENT_ARG_QUERY),
        ]:
            for b in batched(rows, batch_size):
                run_query(driver, database, query, b)

        counts = {}
        for label in ["Report", "Chunk", "EvidenceSpan", "EntityMention", "EventMention", "RelationAssertion"]:
            rec = run_query(
                driver,
                database,
                f"MATCH (n:{label}) WHERE n.graph_schema_version = $schema RETURN count(n) AS c".replace(
                    "$schema", f"'{schema_version}'"
                ),
            ).records[0]
            counts[label] = rec["c"]

        rel_counts = {}
        for rel in ["HAS_CHUNK", "HAS_EVIDENCE_SPAN", "HAS_ENTITY_MENTION", "HAS_EVENT_MENTION", "HAS_ASSERTION", "SUBJECT", "OBJECT", "EVIDENCED_BY"]:
            rec = run_query(
                driver,
                database,
                f"MATCH ()-[r:{rel}]->() RETURN count(r) AS c",
            ).records[0]
            rel_counts[rel] = rec["c"]

    mode = "full" if args.max_reports is None else f"smoke_{args.max_reports}_reports"
    out_dir = ROOT / cfg["outputs"]["directory"]
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"loader_summary_{mode}.json"

    summary = {
        "status": "WEEK3_EVIDENCE_GRAPH_LOAD_OK",
        "experiment_id": cfg["experiment"]["id"],
        "schema_version": schema_version,
        "scope": mode,
        "selected_reports": len(selected_report_ids),
        "input_counts_selected": {
            "reports": len(report_rows),
            "chunks": len(chunk_rows),
            "entity_mentions": len(entity_rows),
            "event_mentions": len(event_rows),
            "entity_relations": len(relation_rows),
            "event_arguments": len(argument_rows),
            "assertions_total": len(relation_rows) + len(argument_rows),
            "evidence_spans_unique": len(span_rows),
            "chunk_evidence_span_pairs_unique": len(chunk_span_rows),
        },
        "neo4j_counts_after_load": counts,
        "neo4j_relationship_counts_after_load": rel_counts,
        "week2_provenance": {
            "chunks_jsonl_sha256": cfg["expected"]["chunks_jsonl_sha256"],
            "grounding_manifest_sha256": cfg["expected"]["grounding_manifest_sha256"],
            "freeze_status": freeze_receipt["status"],
            "source_experiment": source_experiment,
            "prompt_version": prompt_version,
            "prompt_sha256": prompt_sha,
            "deployment": deployment,
            "grounding_experiment": grounding_experiment,
        },
        "azure_calls_made": 0,
    }

    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("WEEK3_EVIDENCE_GRAPH_LOAD_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
