from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
VALID={"PRESENT","ABSENT"}
def load(path):
    obj=json.loads(path.read_text(encoding="utf-8-sig"))
    rows=obj.get("candidates",[])
    if len(rows)!=60 or obj.get("review_complete") is not True:
        raise SystemExit(f"{path}: incomplete repair file")
    d={}
    for r in rows:
        rid=r["repair_candidate_id"]; dec=str(r["decision"]).strip().upper()
        if rid in d or dec not in VALID: raise SystemExit(f"{path}: bad row {rid}")
        d[rid]=r
    return d
def kappa(a,b):
    n=len(a); po=sum(x==y for x,y in zip(a,b))/n
    ca,cb=Counter(a),Counter(b)
    pe=sum((ca[x]/n)*(cb[x]/n) for x in VALID)
    return (po-pe)/(1-pe) if pe<1 else (1.0 if po==1 else float("nan"))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--annotator-a",type=Path,required=True)
    ap.add_argument("--annotator-b",type=Path,required=True)
    ap.add_argument("--private-key",type=Path,default=Path("private/repair60_system_key_PRIVATE.csv"))
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4a/annotations/gold25_remaining22_v1_2/R1/L1/repair60_agreement"))
    a=ap.parse_args()
    A=load(a.annotator_a); B=load(a.annotator_b)
    if set(A)!=set(B): raise SystemExit("A/B universes differ")
    key={}
    with a.private_key.open("r",encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f): key[r["repair_candidate_id"]]=r
    if set(key)!=set(A): raise SystemExit("private-key universe differs")
    rows=[]
    for rid in sorted(A):
        da=str(A[rid]["decision"]).upper(); db=str(B[rid]["decision"]).upper()
        rows.append({
            "repair_candidate_id":rid,
            "report_id":key[rid]["report_id"],
            "is_list_unit":key[rid]["is_list_unit"],
            "decision_A":da,"decision_B":db,
            "agree":"YES" if da==db else "NO"
        })
    def metrics(name,rr):
        aa=[r["decision_A"] for r in rr]; bb=[r["decision_B"] for r in rr]
        ag=sum(x==y for x,y in zip(aa,bb))
        return {"scope":name,"n":len(rr),"agreements":ag,"disagreements":len(rr)-ag,
                "raw_agreement":ag/len(rr),"cohen_kappa":kappa(aa,bb),
                "A_PRESENT":aa.count("PRESENT"),"B_PRESENT":bb.count("PRESENT")}
    allm=metrics("ALL",rows)
    listm=metrics("LIST_UNITS",[r for r in rows if r["is_list_unit"]=="True"])
    nonm=metrics("NON_LIST_UNITS",[r for r in rows if r["is_list_unit"]=="False"])
    out=a.output_dir; out.mkdir(parents=True,exist_ok=True)
    with (out/"pairwise_agreement.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    dis=[r for r in rows if r["agree"]=="NO"]
    if dis:
        with (out/"disagreements_DIAGNOSTIC_ONLY.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=dis[0].keys()); w.writeheader(); w.writerows(dis)
    payload={
        "protocol_id":"week4a-l1-r1-repair60-v1_1",
        "gate_reference":0.70,
        "status":"PASS_REPAIR_ALIGNMENT" if allm["cohen_kappa"]>=0.70 else "FAIL_REPAIR_ALIGNMENT_STOP_NO_ARBITRATION",
        "metrics":[allm,listm,nonm],
        "note":"Repair60 is a reliability check and does not overwrite original R1 decisions."
    }
    (out/"metrics_repair60.json").write_text(json.dumps(payload,indent=2)+"\n",encoding="utf-8")
    print(f"REPAIR60 | n=60 | agreement={allm['agreements']}/60 ({allm['raw_agreement']:.3%}) | kappa={allm['cohen_kappa']:.6f}")
    print("STATUS:",payload["status"])
    print(f"LIST_UNITS | n={listm['n']} | kappa={listm['cohen_kappa']:.6f}")
    print(f"NON_LIST_UNITS | n={nonm['n']} | kappa={nonm['cohen_kappa']:.6f}")
if __name__=="__main__": main()
