from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DEFAULT_KEYS = [
    Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration/private/system_key_PRIVATE.csv"),
    Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/private/system_key_PRIVATE.csv"),
]
DEFAULT_OUT = Path("outputs/week4/week4b/week4b-v2-endpoint-bridge-v1")

FIELDS = [
    "assertion_id",
    "report_id",
    "chunk_id",
    "local_id",
    "assertion_kind",
    "subject_surface",
    "predicate",
    "object_surface",
    "evidence_absolute_start_char",
    "evidence_absolute_end_char_exclusive",
    "evidence_text_original",
]

QUERY = """
UNWIND $ids AS wanted_id
MATCH (a:RelationAssertion {assertion_id: wanted_id})
RETURN
  a.assertion_id AS assertion_id,
  a.report_id AS report_id,
  a.chunk_id AS chunk_id,
  a.local_id AS local_id,
  a.assertion_kind AS assertion_kind,
  a.subject_surface AS subject_surface,
  a.predicate AS predicate,
  a.object_surface AS object_surface,
  a.evidence_absolute_start_char AS evidence_absolute_start_char,
  a.evidence_absolute_end_char_exclusive AS evidence_absolute_end_char_exclusive,
  a.evidence_text_original AS evidence_text_original
ORDER BY assertion_id
"""

def s(v: Any) -> str:
    return "" if v is None else str(v).strip()

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def read_ids(paths: list[Path]) -> tuple[list[str], dict]:
    ids = set()
    per_file = {}
    for p in paths:
        if not p.exists():
            raise SystemExit(f"ERROR: missing private key: {p}")
        local = set()
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            for col in ("assertion_id_a", "assertion_id_b"):
                aid = s(r.get(col))
                if aid:
                    ids.add(aid)
                    local.add(aid)
        per_file[str(p)] = {
            "rows": len(rows),
            "distinct_assertion_ids": len(local),
            "sha256": sha256_file(p),
        }
    return sorted(ids), per_file

def batched(xs, n=500):
    for i in range(0, len(xs), n):
        yield xs[i:i+n]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--private-key", action="append", type=Path, dest="private_keys",
                    help="Can be repeated. Defaults to calibration + evaluation private keys.")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--database", default=os.getenv("NEO4J_DATABASE", "neo4j"))
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    key_paths = args.private_keys or DEFAULT_KEYS
    target_ids, key_meta = read_ids(key_paths)

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        raise SystemExit("ERROR: NEO4J_PASSWORD missing from .env/environment")

    print("WEEK4B V2 NEO4J ENDPOINT EXPORT")
    print("=" * 100)
    print(f"target_assertion_ids={len(target_ids)}")
    print(f"neo4j_uri={uri}")
    print(f"database={args.database}")
    print("mode=READ_ONLY")

    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        driver.verify_connectivity()
        print("neo4j_connectivity=PASS")

        if args.check_only:
            with driver.session(database=args.database) as session:
                n = session.run(
                    "MATCH (a:RelationAssertion) WHERE a.assertion_id IN $ids RETURN count(a) AS n",
                    ids=target_ids[: min(25, len(target_ids))]
                ).single()["n"]
            print(f"sample_lookup={n}/{min(25, len(target_ids))}")
            print("PASS CHECK-ONLY: no output files written.")
            return

        found = {}
        with driver.session(database=args.database) as session:
            for batch in batched(target_ids, 500):
                for rec in session.run(QUERY, ids=batch):
                    row = {k: rec.get(k) for k in FIELDS}
                    aid = s(row["assertion_id"])
                    if aid in found:
                        raise SystemExit(f"ERROR: duplicate RelationAssertion assertion_id in Neo4j: {aid}")
                    found[aid] = row
    finally:
        driver.close()

    missing = [x for x in target_ids if x not in found]
    extra = [x for x in found if x not in set(target_ids)]

    empty_subject = [x for x,r in found.items() if not s(r.get("subject_surface"))]
    empty_object = [x for x,r in found.items() if not s(r.get("object_surface"))]
    empty_predicate = [x for x,r in found.items() if not s(r.get("predicate"))]
    empty_evidence = [x for x,r in found.items() if not s(r.get("evidence_text_original"))]
    wrong_kind = [x for x,r in found.items() if s(r.get("assertion_kind")) != "ENTITY_RELATION"]

    print(f"found={len(found)}/{len(target_ids)}")
    print(f"missing={len(missing)}")
    print(f"empty_subject={len(empty_subject)}")
    print(f"empty_object={len(empty_object)}")
    print(f"empty_predicate={len(empty_predicate)}")
    print(f"empty_evidence={len(empty_evidence)}")
    print(f"wrong_assertion_kind={len(wrong_kind)}")

    if extra:
        raise SystemExit(f"ERROR: unexpected extra assertion IDs: {len(extra)}")

    if missing or empty_subject or empty_object or empty_predicate or empty_evidence or wrong_kind:
        print("\nFAIL COVERAGE/QUALITY")
        if missing:
            print("First missing assertion IDs:")
            for x in missing[:30]:
                print(" -", x)
        if wrong_kind:
            print("First wrong-kind assertion IDs:")
            for x in wrong_kind[:10]:
                print(" -", x)
        raise SystemExit(2)

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "assertion_endpoints_frozen.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for aid in target_ids:
            row = found[aid]
            w.writerow({k: row.get(k) for k in FIELDS})

    receipt = {
        "artifact": "week4b_v2_endpoint_bridge_from_week3_neo4j",
        "mode": "READ_ONLY",
        "source": "Week3 frozen Neo4j RelationAssertion layer",
        "neo4j_uri": uri,
        "database": args.database,
        "private_keys": key_meta,
        "target_assertion_ids": len(target_ids),
        "found_assertion_ids": len(found),
        "missing_assertion_ids": len(missing),
        "empty_subject": len(empty_subject),
        "empty_object": len(empty_object),
        "empty_predicate": len(empty_predicate),
        "empty_evidence": len(empty_evidence),
        "wrong_assertion_kind": len(wrong_kind),
        "output_csv": str(csv_path),
        "output_csv_sha256": sha256_file(csv_path),
        "status": "PASS",
    }
    receipt_path = out / "endpoint_bridge_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("\nPASS ENDPOINT BRIDGE")
    print(f"CSV: {csv_path}")
    print(f"CSV_SHA256: {receipt['output_csv_sha256']}")
    print(f"RECEIPT: {receipt_path}")

if __name__ == "__main__":
    main()
