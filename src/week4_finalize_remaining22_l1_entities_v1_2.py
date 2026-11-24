#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, hashlib, json
from collections import Counter
from pathlib import Path

VALID={"PRESENT","ABSENT"}
REPORTS=["G02","G05","G08","G18","G22","G23"]

def die(msg):
    raise SystemExit("ERROR: "+msg)

def load_json(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def kappa(a,b):
    n=len(a)
    po=sum(x==y for x,y in zip(a,b))/n
    ca,cb=Counter(a),Counter(b)
    pe=sum((ca[k]/n)*(cb[k]/n) for k in set(ca)|set(cb))
    return (po-pe)/(1-pe) if abs(1-pe)>1e-15 else 1.0

def canonical_sha(rows):
    raw=json.dumps(rows,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--a-dir",default="outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews/annotator_A/E2")
    ap.add_argument("--b-dir",default="outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews/annotator_B/E2")
    ap.add_argument("--arbitration",default="outputs/week4/week4a/annotations/gold25_remaining22_v1_2/reviews/arbitration/L1/entity_disagreements_for_arbitration.csv")
    ap.add_argument("--out-dir",default="outputs/week4/week4a/annotations/gold25_remaining22_v1_2/final/L1")
    args=ap.parse_args()

    a_dir,b_dir=Path(args.a_dir),Path(args.b_dir)
    arb_path,out_dir=Path(args.arbitration),Path(args.out_dir)
    out_dir.mkdir(parents=True,exist_ok=True)
    (out_dir/"accepted_mentions").mkdir(parents=True,exist_ok=True)

    with arb_path.open(encoding="utf-8-sig",newline="") as f:
        arb=list(csv.DictReader(f))
    if len(arb)!=182: die(f"expected 182 arbitration rows, got {len(arb)}")
    arb_by_id={}
    for r in arb:
        cid=r["candidate_id"]
        if cid in arb_by_id: die(f"duplicate arbitration id {cid}")
        if r["final_decision"] not in VALID: die(f"{cid}: invalid final_decision")
        arb_by_id[cid]=r

    rows=[]; all_a=[]; all_b=[]; used_arb=set(); per_report=[]
    for gid in REPORTS:
        A=load_json(a_dir/f"{gid}_annotation.json")
        B=load_json(b_dir/f"{gid}_annotation.json")
        if A.get("annotator_id")!="A" or B.get("annotator_id")!="B":
            die(f"{gid}: annotator_id mismatch")
        for fld in ["protocol_id","gold_set_id","guideline_version","candidate_universe_version",
                    "report_id","document_sha256","entity_candidate_universe_sha256"]:
            if A.get(fld)!=B.get(fld): die(f"{gid}: mismatch in {fld}")
        ma={m["candidate_id"]:m for m in A["mentions"]}
        mb={m["candidate_id"]:m for m in B["mentions"]}
        if set(ma)!=set(mb): die(f"{gid}: candidate universe differs")
        la=[];lb=[]
        for cid in sorted(ma):
            x,y=ma[cid],mb[cid]
            for fld in ["start_char","end_char_exclusive","surface","proposal_source"]:
                if x.get(fld)!=y.get(fld): die(f"{cid}: frozen field mismatch {fld}")
            da,db=x.get("decision"),y.get("decision")
            if da not in VALID or db not in VALID: die(f"{cid}: invalid A/B decision")
            la.append(da);lb.append(db);all_a.append(da);all_b.append(db)
            if da==db:
                if cid in arb_by_id: die(f"{cid}: agreement unexpectedly present in arbitration")
                gold,source,rationale=da,"AGREEMENT",""
            else:
                if cid not in arb_by_id: die(f"{cid}: disagreement missing from arbitration")
                ar=arb_by_id[cid]; used_arb.add(cid)
                gold=ar["final_decision"]
                if gold not in {da,db}: die(f"{cid}: arbitration is neither A nor B")
                source="ARBITRATION"; rationale=ar.get("arbitration_notes","")
            rows.append({
                "gold_id":gid,
                "report_id":A["report_id"],
                "document_sha256":A["document_sha256"],
                "entity_candidate_universe_sha256":A["entity_candidate_universe_sha256"],
                "candidate_id":cid,
                "proposal_source":x["proposal_source"],
                "start_char":x["start_char"],
                "end_char_exclusive":x["end_char_exclusive"],
                "surface":x["surface"],
                "decision_A":da,
                "decision_B":db,
                "gold_decision":gold,
                "gold_source":source,
                "arbitrator_rationale":rationale,
            })
        per_report.append({
            "gold_id":gid,"n_candidates":len(la),
            "agreements":sum(x==y for x,y in zip(la,lb)),
            "disagreements":sum(x!=y for x,y in zip(la,lb)),
            "agreement_rate":sum(x==y for x,y in zip(la,lb))/len(la),
            "cohen_kappa":kappa(la,lb)
        })

    if set(arb_by_id)!=used_arb:
        die("arbitration contains rows not used by A/B disagreements")
    if len(rows)!=1689: die(f"expected 1689 candidates, got {len(rows)}")

    sha=canonical_sha(rows)
    out_csv=out_dir/"entity_inventory_final.csv"
    fields=list(rows[0])
    with out_csv.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    file_sha=hashlib.sha256(out_csv.read_bytes()).hexdigest()
    kp=kappa(all_a,all_b)
    metrics={
        "status":"WEEK4A_REMAINING22_L1_ENTITY_FINALIZED",
        "protocol_id":"week4-schemafree-annotation-v1.2",
        "lot":"L1","reports":REPORTS,"n_reports":6,
        "n_candidates":len(rows),
        "n_agreements":sum(r["gold_source"]=="AGREEMENT" for r in rows),
        "n_arbitrated_disagreements":sum(r["gold_source"]=="ARBITRATION" for r in rows),
        "gold_present":sum(r["gold_decision"]=="PRESENT" for r in rows),
        "gold_absent":sum(r["gold_decision"]=="ABSENT" for r in rows),
        "pre_arbitration_pooled_cohen_kappa":kp,
        "gate_threshold":0.70,"gate_pass":kp>=0.70,
        "per_report":per_report,
        "final_entity_inventory_canonical_sha256":sha,
        "final_entity_inventory_file_sha256":file_sha,
    }
    (out_dir/"entity_iaa_metrics.json").write_text(json.dumps(metrics,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

    for gid in REPORTS:
        rr=[r for r in rows if r["gold_id"]==gid and r["gold_decision"]=="PRESENT"]
        meta=next(r for r in rows if r["gold_id"]==gid)
        rr=sorted(rr,key=lambda r:(int(r["start_char"]),int(r["end_char_exclusive"]),r["candidate_id"]))
        mentions=[{
            "candidate_id":r["candidate_id"],
            "start_char":int(r["start_char"]),
            "end_char_exclusive":int(r["end_char_exclusive"]),
            "surface":r["surface"],
            "proposal_source":r["proposal_source"],
            "decision":"PRESENT",
        } for r in rr]
        obj={
            "gold_id":gid,
            "report_id":meta["report_id"],
            "document_sha256":meta["document_sha256"],
            "final_gold_entity_inventory_sha256":sha,
            "accepted_mention_count":len(mentions),
            "mentions":mentions,
        }
        (out_dir/"accepted_mentions"/f"{gid}_gold_present_mentions.json").write_text(
            json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf-8"
        )

    receipt={
        "marker":"WEEK4A_REMAINING22_L1_ENTITY_FROZEN",
        "lot":"L1","reports":REPORTS,
        "n_candidates":len(rows),
        "agreements":metrics["n_agreements"],
        "arbitrated_disagreements":metrics["n_arbitrated_disagreements"],
        "gold_present":metrics["gold_present"],
        "gold_absent":metrics["gold_absent"],
        "pre_arbitration_pooled_cohen_kappa":kp,
        "gate_threshold":0.70,"gate_pass":kp>=0.70,
        "final_entity_inventory_canonical_sha256":sha,
        "final_entity_inventory_file_sha256":file_sha,
    }
    (out_dir/"freeze_receipt.json").write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

    print(f"PASS L1 ENTITY FINALIZE | candidates={len(rows)} | present={metrics['gold_present']} | absent={metrics['gold_absent']}")
    print(f"agreement={metrics['n_agreements']} | arbitrated={metrics['n_arbitrated_disagreements']} | kappa={kp:.6f} | gate=PASS")
    for gid in REPORTS:
        n=sum(1 for r in rows if r["gold_id"]==gid and r["gold_decision"]=="PRESENT")
        print(f"{gid} | PRESENT={n}")
    print(f"canonical_sha256={sha}")

if __name__=="__main__":
    main()
