from __future__ import annotations
import argparse, json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def kappa(n11,n10,n01,n00):
    n=n11+n10+n01+n00
    po=(n11+n00)/n
    pa=(n11+n10)/n
    pb=(n11+n01)/n
    pe=pa*pb+(1-pa)*(1-pb)
    return None if abs(1-pe)<1e-12 else (po-pe)/(1-pe),po,pe,pa,pb

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--a",nargs=3,required=True,metavar=("G09","G11","G24"))
    ap.add_argument("--b",nargs=3,required=True,metavar=("G09","G11","G24"))
    ap.add_argument("--out",default="outputs/week4/annotations/pilot_v1_2/entity_iaa_summary.json")
    args=ap.parse_args()

    gids=["G09","G11","G24"]
    total=Counter()
    reports={}
    for gid,pa,pb in zip(gids,args.a,args.b):
        A=json.loads((ROOT/pa).read_text(encoding="utf-8"))
        B=json.loads((ROOT/pb).read_text(encoding="utf-8"))
        if A["entity_candidate_universe_sha256"]!=B["entity_candidate_universe_sha256"]:
            raise SystemExit(f"{gid}: universe hash mismatch")
        da={m["candidate_id"]:m["decision"] for m in A["mentions"]}
        db={m["candidate_id"]:m["decision"] for m in B["mentions"]}
        if set(da)!=set(db): raise SystemExit(f"{gid}: candidate IDs mismatch")
        if any(x not in {"PRESENT","ABSENT"} for x in da.values()): raise SystemExit(f"{gid}: A incomplete")
        if any(x not in {"PRESENT","ABSENT"} for x in db.values()): raise SystemExit(f"{gid}: B incomplete")
        c=Counter((da[k],db[k]) for k in da)
        vals={
            "n11":c[("PRESENT","PRESENT")],
            "n10":c[("PRESENT","ABSENT")],
            "n01":c[("ABSENT","PRESENT")],
            "n00":c[("ABSENT","ABSENT")]
        }
        total.update(vals)
        kap,po,pe,pa1,pb1=kappa(**vals)
        reports[gid]={**vals,"kappa_entity":kap,"observed_agreement":po,"expected_agreement":pe,
                      "A_present_rate":pa1,"B_present_rate":pb1}

    vals=dict(total)
    kap,po,pe,pa1,pb1=kappa(**vals)
    dice=2*vals["n11"]/(2*vals["n11"]+vals["n10"]+vals["n01"]) if (2*vals["n11"]+vals["n10"]+vals["n01"]) else None
    jac=vals["n11"]/(vals["n11"]+vals["n10"]+vals["n01"]) if (vals["n11"]+vals["n10"]+vals["n01"]) else None
    result={
        "status":"WEEK4_PILOT_V1_2_ENTITY_IAA_COMPLETE",
        "reports":reports,
        "pooled":{**vals,"kappa_entity":kap,"observed_agreement":po,"expected_agreement":pe,
                  "A_present_rate":pa1,"B_present_rate":pb1,"positive_dice":dice,"positive_jaccard":jac},
        "entity_gate":"PASS" if kap is not None and kap>=0.70 else "FAIL"
    }
    out=ROOT/args.out
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print("WEEK4_PILOT_V1_2_ENTITY_GATE_"+result["entity_gate"])
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
