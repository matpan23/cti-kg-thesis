from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--annotation", required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--candidate-universe", required=True)
    ap.add_argument(
        "--schema",
        default="configs/week4_annotation_schema_v1_1.json",
    )
    ap.add_argument("--require-entity-complete", action="store_true")
    args = ap.parse_args()

    ann_path = ROOT / args.annotation
    text_path = ROOT / args.text
    uni_path = ROOT / args.candidate_universe
    schema_path = ROOT / args.schema

    ann = json.loads(ann_path.read_text(encoding="utf-8"))
    text = text_path.read_text(encoding="utf-8")
    uni = json.loads(uni_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    problems = []
    for e in Draft202012Validator(schema).iter_errors(ann):
        problems.append(f"SCHEMA {'/'.join(map(str,e.path))}: {e.message}")

    if sha256_text(text) != ann["document_sha256"]:
        problems.append("document_sha256 mismatch")
    if ann["document_sha256"] != uni["document_sha256"]:
        problems.append("annotation/universe document SHA mismatch")
    if ann["entity_candidate_universe_sha256"] != uni["candidate_universe_sha256"]:
        problems.append("entity candidate universe SHA mismatch")

    ann_by_id = {m["candidate_id"]: m for m in ann["mentions"]}
    uni_by_id = {c["candidate_id"]: c for c in uni["candidates"]}

    if len(ann_by_id) != len(ann["mentions"]):
        problems.append("duplicate candidate_id in annotation mentions")
    if set(ann_by_id) != set(uni_by_id):
        problems.append("annotation mention candidate IDs do not exactly equal universe IDs")

    for cid, c in uni_by_id.items():
        m = ann_by_id.get(cid)
        if not m:
            continue
        for key in ["start_char","end_char_exclusive","surface","proposal_source"]:
            if m[key] != c[key]:
                problems.append(f"{cid}: immutable field changed: {key}")
        if text[m["start_char"]:m["end_char_exclusive"]] != m["surface"]:
            problems.append(f"{cid}: mention slice mismatch")

    for p in ann["new_mention_proposals"]:
        s,e = p["start_char"],p["end_char_exclusive"]
        if text[s:e] != p["surface"]:
            problems.append(f"{p['proposal_local_id']}: new mention slice mismatch")

    if args.require_entity_complete or ann.get("entity_review_complete"):
        if not ann.get("entity_review_complete"):
            problems.append("entity_review_complete is false")
        unreviewed = [m["candidate_id"] for m in ann["mentions"] if m["decision"]=="UNREVIEWED"]
        if unreviewed:
            problems.append(f"{len(unreviewed)} entity candidates still UNREVIEWED")

    if problems:
        print("WEEK4_ENTITY_E1_VALIDATION_FAIL")
        for p in problems:
            print("PROBLEM:", p)
        raise SystemExit(1)

    counts = {}
    for m in ann["mentions"]:
        counts[m["decision"]] = counts.get(m["decision"],0)+1
    print("WEEK4_ENTITY_E1_VALIDATION_PASS")
    print(json.dumps({
        "annotation": args.annotation,
        "annotator_id": ann["annotator_id"],
        "report_id": ann["report_id"],
        "decision_counts": counts,
        "new_mention_proposals": len(ann["new_mention_proposals"]),
        "entity_review_complete": ann["entity_review_complete"],
    }, indent=2))

if __name__ == "__main__":
    main()
