from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]


def sha256_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_cfg(path: str):
    p = ROOT / path
    if not p.exists():
        raise FileNotFoundError(p)
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def validate_frozen_inputs(cfg):
    gold_path = ROOT / cfg["inputs"]["gold25_frozen"]
    receipt_path = ROOT / cfg["inputs"]["gold25_freeze_receipt"]
    entity_gate_path = ROOT / cfg["inputs"]["pilot_entity_gate_receipt"]
    relation_gate_path = ROOT / cfg["inputs"]["pilot_relation_gate_receipt"]

    for p in [gold_path, receipt_path, entity_gate_path, relation_gate_path]:
        if not p.exists():
            raise FileNotFoundError(p)

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    expected = receipt["sha256"]["gold25_frozen_csv"]
    actual = sha256_bytes(gold_path)
    if actual != expected:
        raise RuntimeError(
            f"gold25_frozen.csv SHA mismatch: actual={actual} expected={expected}"
        )

    if receipt.get("status") != "WEEK4_GOLD25_V1_FROZEN":
        raise RuntimeError("Gold25 freeze receipt is not in frozen PASS state")

    entity_gate = json.loads(entity_gate_path.read_text(encoding="utf-8"))
    if entity_gate.get("gate3_entity_status") != "PASS":
        raise RuntimeError("Pilot v1.2 entity Gate 3 is not PASS")
    if float(entity_gate.get("kappa_entity_final_frozen", -1)) < 0.70:
        raise RuntimeError("Pilot entity kappa below 0.70")

    relation_gate = json.loads(relation_gate_path.read_text(encoding="utf-8"))
    # Different receipt generations used either gate3_status or nested values.
    relation_pass = (
        relation_gate.get("gate3_status") == "PASS"
        or relation_gate.get("relation_presence_gate") == "PASS"
        or float(relation_gate.get("relation_presence_kappa", relation_gate.get("kappa_relation_final_frozen", -1))) >= 0.70
    )
    if not relation_pass:
        # Final relation receipt in this project contains a status + hashes; fall back
        # to the canonical README-independent invariant only when the kappa field exists.
        raise RuntimeError("Pilot v1.2 relation Gate 3 could not be verified as PASS")

    rows = read_csv(gold_path)
    if len(rows) != 25:
        raise RuntimeError(f"Expected 25 frozen reports, got {len(rows)}")
    if len({r["gold_id"] for r in rows}) != 25:
        raise RuntimeError("Duplicate gold_id in frozen Gold25")
    if len({r["report_id"] for r in rows}) != 25:
        raise RuntimeError("Duplicate report_id in frozen Gold25")

    pilot = set(cfg["pilot_gold_ids"])
    remaining = [r for r in rows if r["gold_id"] not in pilot]
    if len(remaining) != 22:
        raise RuntimeError(
            f"Expected 22 non-pilot reports after excluding {sorted(pilot)}, got {len(remaining)}"
        )
    return gold_path, receipt_path, entity_gate_path, relation_gate_path, remaining


def fetch_authoritative_reports(remaining):
    load_dotenv(ROOT / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD missing from .env")

    report_ids = [r["report_id"] for r in remaining]

    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        driver.verify_connectivity()
        records = driver.execute_query(
            """
            MATCH (r:Report)
            WHERE r.report_id IN $report_ids
              AND r.graph_schema_version = 'week3-evidence-graph-v1'
            RETURN
                r.report_id AS report_id,
                r.text AS text,
                r.text_sha256 AS text_sha256,
                r.document_sha256 AS document_sha256,
                r.text_authority AS text_authority,
                r.coverage_validation AS coverage_validation,
                r.slice_validation AS slice_validation,
                r.document_chars AS document_chars
            ORDER BY report_id
            """,
            report_ids=report_ids,
            database_="neo4j",
        ).records

    authority = {rec["report_id"]: dict(rec) for rec in records}
    missing = sorted(set(report_ids) - set(authority))
    if missing:
        raise RuntimeError(f"Week-3 Report authority missing for: {missing}")
    return authority


def validate_authority(remaining, authority):
    problems = []
    validated = []

    for row in remaining:
        auth = authority[row["report_id"]]
        text = auth.get("text")

        if not isinstance(text, str) or not text:
            problems.append(f"{row['gold_id']}: authoritative text empty")
            continue

        actual_sha = sha256_text(text)
        text_sha = str(auth.get("text_sha256") or "").strip()
        document_sha = str(auth.get("document_sha256") or "").strip()

        if actual_sha != text_sha:
            problems.append(
                f"{row['gold_id']}: actual text SHA != text_sha256"
            )
        if text_sha != document_sha:
            problems.append(
                f"{row['gold_id']}: text_sha256 != document_sha256"
            )
        if str(auth.get("text_authority") or "").strip() != "RECONSTRUCTED_FROM_FROZEN_CHUNKS":
            problems.append(
                f"{row['gold_id']}: unexpected text_authority={auth.get('text_authority')}"
            )
        if str(auth.get("coverage_validation") or "").strip() != "PASS":
            problems.append(
                f"{row['gold_id']}: coverage_validation={auth.get('coverage_validation')}"
            )
        if str(auth.get("slice_validation") or "").strip() != "PASS":
            problems.append(
                f"{row['gold_id']}: slice_validation={auth.get('slice_validation')}"
            )
        if int(auth.get("document_chars") or 0) != len(text):
            problems.append(
                f"{row['gold_id']}: document_chars graph={auth.get('document_chars')} len={len(text)}"
            )
        if int(row["document_chars"]) != len(text):
            problems.append(
                f"{row['gold_id']}: frozen Gold25 document_chars={row['document_chars']} len={len(text)}"
            )

        out = dict(row)
        out.update({
            "document_sha256": document_sha,
            "text_sha256": text_sha,
            "text_authority": str(auth.get("text_authority") or "").strip(),
            "coverage_validation": str(auth.get("coverage_validation") or "").strip(),
            "slice_validation": str(auth.get("slice_validation") or "").strip(),
            "_text": text,
        })
        validated.append(out)

    if problems:
        raise RuntimeError("\n".join(problems))
    return validated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--config",
        default="configs/week4_gold25_remaining22_stage1_v1_2.yaml",
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-only", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = ap.parse_args()

    cfg = load_cfg(args.config)
    gold_path, freeze_receipt_path, entity_gate_path, relation_gate_path, remaining = validate_frozen_inputs(cfg)
    authority = fetch_authoritative_reports(remaining)
    validated = validate_authority(remaining, authority)

    print(
        f"INPUT PASS: Gold25=25 | pilot=3 | remaining=22 | "
        f"authoritative_texts={len(validated)} | hashes+offset authority PASS"
    )
    print("READ-ONLY NEO4J PASS: zero graph writes | zero Azure calls")

    if args.check_only:
        print("CHECK-ONLY PASS: zero writes")
        return

    out_root = ROOT / cfg["outputs"]["root"]
    input_dir = out_root / "input"
    input_dir.mkdir(parents=True, exist_ok=True)

    manifest_rows = []
    for row in sorted(validated, key=lambda x: x["gold_id"]):
        filename = f"{row['gold_id']}__{row['report_id'].replace(':', '_')}.txt"
        p = input_dir / filename
        p.write_bytes(row["_text"].encode("utf-8"))
        written_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if written_sha != row["document_sha256"]:
            raise RuntimeError(f"{row['gold_id']}: written text SHA mismatch")

        manifest_rows.append({
            "gold_id": row["gold_id"],
            "report_id": row["report_id"],
            "stratum": row["stratum"],
            "control_subtype": row.get("control_subtype", ""),
            "collection": row["collection"],
            "vendor": row["vendor"],
            "date": row["date"],
            "title": row["title"],
            "document_chars": row["document_chars"],
            "chunk_count": row["chunk_count"],
            "document_sha256": row["document_sha256"],
            "text_sha256": row["text_sha256"],
            "text_authority": row["text_authority"],
            "coverage_validation": row["coverage_validation"],
            "slice_validation": row["slice_validation"],
            "campaign_role": "TO_ANNOTATE_REMAINING22",
            "text_file": str(p.relative_to(ROOT)).replace("\\", "/"),
        })

    manifest_path = out_root / "campaign_manifest.csv"
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        w.writeheader()
        w.writerows(manifest_rows)

    receipt = {
        "status": "WEEK4_GOLD25_REMAINING22_V1_2_SETUP_PASS",
        "experiment_id": cfg["experiment_id"],
        "gold_set_id": cfg["gold_set_id"],
        "protocol_id": cfg["protocol_id"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "pilot_gold_ids_excluded": list(cfg["pilot_gold_ids"]),
        "reports_to_annotate": 22,
        "gold25_frozen_sha256": sha256_bytes(gold_path),
        "campaign_manifest_sha256": sha256_bytes(manifest_path),
        "text_authority": "week3-evidence-graph-v1 Report.text",
        "text_authority_marker": "RECONSTRUCTED_FROM_FROZEN_CHUNKS",
        "validation": {
            "all_22_found_in_week3_graph": True,
            "all_text_hashes_match": True,
            "all_coverage_validation_pass": True,
            "all_slice_validation_pass": True,
            "pilot_reports_excluded": True,
            "gold25_not_modified": True,
        },
        "pilot_gate3": {
            "entity_receipt_sha256": sha256_bytes(entity_gate_path),
            "relation_receipt_sha256": sha256_bytes(relation_gate_path),
        },
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    receipt_path = out_root / "setup_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"SETUP EXPORT PASS: {out_root}")
    print(f"MANIFEST: {manifest_path}")
    print(f"RECEIPT: {receipt_path}")


if __name__ == "__main__":
    main()
