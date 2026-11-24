from __future__ import annotations
import argparse, csv, json
from collections import Counter
from pathlib import Path

ALLOWED={"SAME","DIFFERENT"}
BASE=["pair_id","predicate_a","evidence_a","predicate_b","evidence_b"]

def s(x): return str(x or "").strip()

def read_csv(p):
    with Path(p).open("r",encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write_csv(p,rows,fields):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)

def validate(rows,name,n):
    if len(rows)!=n: raise SystemExit(f"Annotator {name}: expected {n} rows, found {len(rows)}")
    req=set(BASE+["label","notes"])
    if not rows or req-set(rows[0]): raise SystemExit(f"Annotator {name}: invalid columns")
    by={}
    for r in rows:
        pid=s(r["pair_id"]);lab=s(r["label"]).upper()
        if pid in by or lab not in ALLOWED: raise SystemExit(f"Annotator {name}: invalid row {pid}")
        rr=dict(r);rr["label"]=lab;by[pid]=rr
    exp={f"P{i:04d}" for i in range(1,n+1)}
    if set(by)!=exp: raise SystemExit(f"Annotator {name}: pair_id universe mismatch")
    return by

def kappa(a,b):
    n=len(a);po=sum(x==y for x,y in zip(a,b))/n
    ca,cb=Counter(a),Counter(b)
    pe=sum((ca[x]/n)*(cb[x]/n) for x in ALLOWED)
    k=1.0 if abs(1-pe)<1e-15 and po==1 else (0.0 if abs(1-pe)<1e-15 else (po-pe)/(1-pe))
    return po,pe,k

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--annotator-a",type=Path,required=True)
    ap.add_argument("--annotator-b",type=Path,required=True)
    ap.add_argument("--sample-metrics",type=Path,required=True)
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-postrepair-eval/agreement"))
    a=ap.parse_args()
    sm=json.loads(a.sample_metrics.read_text(encoding="utf-8"))
    n=int(sm["sample"]["total_pairs"])
    A=validate(read_csv(a.annotator_a),"A",n);B=validate(read_csv(a.annotator_b),"B",n)
    if set(A)!=set(B): raise SystemExit("A/B pair universes differ")
    rows=[];dis=[];la=[];lb=[]
    for pid in sorted(A):
        for f in BASE[1:]:
            if s(A[pid][f])!=s(B[pid][f]): raise SystemExit(f"Blind content mismatch {pid}/{f}")
        xa,xb=A[pid]["label"],B[pid]["label"];la.append(xa);lb.append(xb);ok=xa==xb
        row={"pair_id":pid,"predicate_a":A[pid]["predicate_a"],"evidence_a":A[pid]["evidence_a"],
             "predicate_b":A[pid]["predicate_b"],"evidence_b":A[pid]["evidence_b"],
             "label_A":xa,"label_B":xb,"notes_A":s(A[pid].get("notes")),"notes_B":s(B[pid].get("notes")),
             "agreement":"AGREE" if ok else "DISAGREE","agreed_label":xa if ok else ""}
        rows.append(row)
        if not ok:
            dis.append({**row,"arbitration_label":"","arbitration_notes":""})
    po,pe,k=kappa(la,lb);gate=k>=0.70
    ca,cb=Counter(la),Counter(lb)
    metrics={"protocol_version":"week4b-v2-postrepair-independent-eval",
             "n_pairs":n,
             "sample_composition":sm["sample"],
             "agreement":{"n_agree":n-len(dis),"n_disagree":len(dis),
                          "observed_agreement":po,"expected_agreement":pe,
                          "cohens_kappa":k,"threshold":0.70,"passes_threshold":gate},
             "annotator_A":dict(ca),"annotator_B":dict(cb)}
    fields=list(rows[0])
    write_csv(a.output_dir/"pairwise_agreement.csv",rows,fields)
    arb_fields=fields+["arbitration_label","arbitration_notes"]
    write_csv(a.output_dir/"disagreements_for_arbitration.csv",dis,arb_fields)
    a.output_dir.mkdir(parents=True,exist_ok=True)
    (a.output_dir/"metrics_postrepair_agreement.json").write_text(json.dumps(metrics,indent=2)+"\n",encoding="utf-8")
    print(f"PASS POSTREPAIR AGREEMENT | pairs={n} | agree={n-len(dis)} | disagree={len(dis)} | kappa={k:.6f} | gate={'PASS' if gate else 'FAIL'}")
    return 0

if __name__=="__main__": raise SystemExit(main())
