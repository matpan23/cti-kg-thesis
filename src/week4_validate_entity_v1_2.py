from __future__ import annotations
import argparse, json, hashlib
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[1]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--annotation",required=True)
    ap.add_argument("--text",required=True)
    ap.add_argument("--candidate-universe",required=True)
    ap.add_argument("--require-complete",action="store_true")
    args=ap.parse_args()

    ann=json.loads((ROOT/args.annotation).read_text(encoding="utf-8"))
    text=(ROOT/args.text).read_text(encoding="utf-8")
    uni=json.loads((ROOT/args.candidate_universe).read_text(encoding="utf-8"))
    schema=json.loads((ROOT/"configs"/"week4_annotation_schema_v1_2.json").read_text(encoding="utf-8"))
    problems=[]

    for e in Draft202012Validator(schema).iter_errors(ann):
        problems.append("SCHEMA "+"/".join(map(str,e.path))+": "+e.message)

    if hashlib.sha256(text.encode("utf-8")).hexdigest()!=ann["document_sha256"]:
        problems.append("document_sha256 mismatch")
    if ann["entity_candidate_universe_sha256"]!=uni["candidate_universe_sha256"]:
        problems.append("candidate universe hash mismatch")

    um={c["candidate_id"]:c for c in uni["candidates"]}
    am={m["candidate_id"]:m for m in ann["mentions"]}
    if set(um)!=set(am): problems.append("candidate ID set mismatch")

    for cid,c in um.items():
        m=am.get(cid)
        if not m: continue
        for k in ["start_char","end_char_exclusive","surface","proposal_source"]:
            if m[k]!=c[k]: problems.append(f"{cid}: immutable {k} changed")
        if text[m["start_char"]:m["end_char_exclusive"]]!=m["surface"]:
            problems.append(f"{cid}: text slice mismatch")

    for p in ann["new_mention_proposals"]:
        s,e=p["start_char"],p["end_char_exclusive"]
        if text[s:e]!=p["surface"]:
            problems.append(f"{p['proposal_local_id']}: human proposal slice mismatch")

    if args.require_complete or ann["entity_review_complete"]:
        if not ann["entity_review_complete"]: problems.append("entity_review_complete=false")
        n=sum(m["decision"]=="UNREVIEWED" for m in ann["mentions"])
        if n: problems.append(f"{n} candidates still UNREVIEWED")

    if problems:
        print("WEEK4_ENTITY_V1_2_VALIDATION_FAIL")
        for p in problems: print("PROBLEM:",p)
        raise SystemExit(1)

    print("WEEK4_ENTITY_V1_2_VALIDATION_PASS")

if __name__=="__main__":
    main()
