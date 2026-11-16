from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def blank_annotation(protocol_id, gold_set_id, guideline_version, annotator_id, report):
    return {
        "protocol_id": protocol_id,
        "gold_set_id": gold_set_id,
        "guideline_version": guideline_version,
        "annotator_id": annotator_id,
        "report_id": report["report_id"],
        "document_sha256": report["document_sha256"],
        "mentions": [],
        "relations": [],
        "report_complete": False,
        "annotator_notes": ""
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))

    frozen_path = ROOT / cfg["inputs"]["gold25_frozen"]
    schema_path = ROOT / cfg["inputs"]["annotation_schema"]
    out_root = ROOT / cfg["outputs"]["root"]

    if not frozen_path.exists():
        raise FileNotFoundError(frozen_path)
    if not schema_path.exists():
        raise FileNotFoundError(schema_path)

    rows = read_csv(frozen_path)
    by_gold = {r["gold_id"]: r for r in rows}

    selected = []
    problems = []

    for item in cfg["pilot_reports"]:
        gid = item["gold_id"]
        if gid not in by_gold:
            problems.append(f"{gid} missing from frozen gold set")
            continue

        r = dict(by_gold[gid])

        if r["stratum"] != item["expected_stratum"]:
            problems.append(
                f"{gid} stratum={r['stratum']} expected={item['expected_stratum']}"
            )

        r["pilot_rationale"] = item["rationale"]
        selected.append(r)

    if problems:
        print("WEEK4_PILOT3_SETUP_FAIL")
        for p in problems:
            print("PROBLEM:", p)
        raise SystemExit(1)

    if len(selected) != 3:
        raise RuntimeError(f"Expected 3 pilot reports, got {len(selected)}")

    # ------------------------------------------------------------------
    # AUTHORITATIVE TEXT SOURCE
    #
    # Do NOT use outputs/week2/chunking_v1/document_text/*.txt as the
    # authority here. Week 3 already established that those derived
    # snapshots may differ from the frozen chunk authority.
    #
    # The Week-3 Report.text property was reconstructed from the frozen
    # chunks and is explicitly marked:
    #   text_authority = RECONSTRUCTED_FROM_FROZEN_CHUNKS
    #
    # That reconstructed Report.text is the authority for this pilot.
    # ------------------------------------------------------------------
    load_dotenv(ROOT / ".env")

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD")

    if not password:
        raise RuntimeError("NEO4J_PASSWORD missing from .env")

    report_ids = [r["report_id"] for r in selected]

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

    if len(authority) != 3:
        missing = sorted(set(report_ids) - set(authority))
        problems.append(f"Week-3 Report authority missing for: {missing}")

    for r in selected:
        auth = authority.get(r["report_id"])
        if not auth:
            continue

        text = auth.get("text")
        if not isinstance(text, str) or not text:
            problems.append(f"{r['gold_id']} authoritative Report.text is empty")
            continue

        actual_sha = sha256_text(text)
        text_sha = str(auth.get("text_sha256") or "").strip()
        document_sha = str(auth.get("document_sha256") or "").strip()

        if actual_sha != text_sha:
            problems.append(
                f"{r['gold_id']} Report.text hash mismatch "
                f"actual={actual_sha} text_sha256={text_sha}"
            )

        if text_sha != document_sha:
            problems.append(
                f"{r['gold_id']} graph text_sha256 != document_sha256 "
                f"text_sha256={text_sha} document_sha256={document_sha}"
            )

        if str(auth.get("text_authority") or "").strip() != "RECONSTRUCTED_FROM_FROZEN_CHUNKS":
            problems.append(
                f"{r['gold_id']} unexpected text_authority="
                f"{auth.get('text_authority')}"
            )

        if str(auth.get("coverage_validation") or "").strip() != "PASS":
            problems.append(
                f"{r['gold_id']} coverage_validation={auth.get('coverage_validation')}"
            )

        if str(auth.get("slice_validation") or "").strip() != "PASS":
            problems.append(
                f"{r['gold_id']} slice_validation={auth.get('slice_validation')}"
            )

        if int(auth.get("document_chars") or 0) != len(text):
            problems.append(
                f"{r['gold_id']} document_chars mismatch "
                f"graph={auth.get('document_chars')} len(text)={len(text)}"
            )

        r["authoritative_text"] = text
        r["document_sha256"] = document_sha
        r["text_sha256"] = text_sha
        r["text_authority"] = str(auth.get("text_authority") or "").strip()
        r["coverage_validation"] = str(auth.get("coverage_validation") or "").strip()
        r["slice_validation"] = str(auth.get("slice_validation") or "").strip()

    if problems:
        print("WEEK4_PILOT3_SETUP_FAIL")
        for p in problems:
            print("PROBLEM:", p)
        raise SystemExit(1)

    pilot_input = out_root / "input"
    ann_a = out_root / "annotator_A"
    ann_b = out_root / "annotator_B"
    arbiter = out_root / "arbiter"
    iaa = out_root / "iaa"

    for d in [pilot_input, ann_a, ann_b, arbiter, iaa]:
        d.mkdir(parents=True, exist_ok=True)

    manifest_rows = []

    for r in selected:
        dst_name = f"{r['gold_id']}__{r['report_id'].replace(':','_')}.txt"
        dst_text = pilot_input / dst_name

        # Binary write is intentional: preserve the exact UTF-8 byte
        # representation used for the authoritative text hash.
        dst_text.write_bytes(r["authoritative_text"].encode("utf-8"))

        written_sha = hashlib.sha256(dst_text.read_bytes()).hexdigest()
        if written_sha != r["document_sha256"]:
            problems.append(
                f"{r['gold_id']} written pilot text hash mismatch "
                f"written={written_sha} expected={r['document_sha256']}"
            )
            continue

        for annotator_id, ann_dir in [("A", ann_a), ("B", ann_b)]:
            payload = blank_annotation(
                "week4-schemafree-annotation-v1",
                cfg["gold_set_id"],
                cfg["guideline_version"],
                annotator_id,
                r,
            )

            ann_path = ann_dir / f"{r['gold_id']}.json"
            ann_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        manifest_rows.append({
            "gold_id": r["gold_id"],
            "report_id": r["report_id"],
            "stratum": r["stratum"],
            "control_subtype": r.get("control_subtype", ""),
            "vendor": r["vendor"],
            "collection": r["collection"],
            "title": r["title"],
            "chunk_count": r["chunk_count"],
            "document_chars": r["document_chars"],
            "document_sha256": r["document_sha256"],
            "text_sha256": r["text_sha256"],
            "text_authority": r["text_authority"],
            "coverage_validation": r["coverage_validation"],
            "slice_validation": r["slice_validation"],
            "pilot_text_file": str(dst_text.relative_to(ROOT)).replace("\\", "/"),
            "pilot_rationale": r["pilot_rationale"],
        })

    if problems:
        print("WEEK4_PILOT3_SETUP_FAIL")
        for p in problems:
            print("PROBLEM:", p)
        raise SystemExit(1)

    manifest_path = out_root / "pilot_manifest.csv"
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as f:
        fields = list(manifest_rows[0].keys())
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(manifest_rows)

    receipt = {
        "status": "WEEK4_PILOT3_V1_READY",
        "pilot_id": cfg["pilot_id"],
        "gold_set_id": cfg["gold_set_id"],
        "guideline_version": cfg["guideline_version"],
        "text_authority": "week3-evidence-graph-v1 Report.text",
        "text_authority_marker": "RECONSTRUCTED_FROM_FROZEN_CHUNKS",
        "derived_document_text_snapshots_used": False,
        "reports": [
            {
                "gold_id": r["gold_id"],
                "report_id": r["report_id"],
                "stratum": r["stratum"],
                "vendor": r["vendor"],
                "title": r["title"],
                "document_sha256": r["document_sha256"],
                "text_authority": r["text_authority"],
            }
            for r in manifest_rows
        ],
        "independent_annotation_workspaces": {
            "annotator_A": str(ann_a.relative_to(ROOT)).replace("\\", "/"),
            "annotator_B": str(ann_b.relative_to(ROOT)).replace("\\", "/"),
        },
        "gliner_preannotation_status": "NOT_RUN",
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    receipt_path = out_root / "setup_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK4_PILOT3_V1_READY")
    print(json.dumps(receipt, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
