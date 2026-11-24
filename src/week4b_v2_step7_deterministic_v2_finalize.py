from __future__ import annotations
import argparse,csv,json,math
from pathlib import Path
ALLOWED={"SAME","DIFFERENT"}

def s(x): return str(x or "").strip()
def read(p):
    with p.open("r",encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))
def write(p,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader(); w.writerows(rows)
def wilson(k,n,z=1.959963984540054):
    p=k/n; d=1+z*z/n; c=p+z*z/(2*n)
    a=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))
    return (c-a)/d,(c+a)/d

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--agreement-csv",type=Path,required=True)
    ap.add_argument("--agreement-metrics",type=Path,required=True)
    ap.add_argument("--arbitration-csv",type=Path,required=True)
    ap.add_argument("--private-key",type=Path,required=True)
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/final"))
    a=ap.parse_args()

    metrics=json.loads(a.agreement_metrics.read_text(encoding="utf-8-sig"))
    if not metrics.get("passes_threshold"):
        raise SystemExit("Agreement gate FAIL (<0.70): arbitration/final precision is not allowed for this run.")

    agr=read(a.agreement_csv); arb=read(a.arbitration_csv); key=read(a.private_key)
    if len(agr)!=200 or len(key)!=200: raise SystemExit("Expected 200 evaluation pairs")
    A={s(r["pair_id"]):r for r in agr}; K={s(r["pair_id"]):r for r in key}; R={s(r["pair_id"]):r for r in arb}
    if set(A)!=set(K): raise SystemExit("agreement/private-key universes differ")
    dis={p for p,r in A.items() if s(r["agreement"]).upper()=="DISAGREE"}
    if set(R)!=dis: raise SystemExit(f"Arbitration universe mismatch: expected {len(dis)}, got {len(R)}")

    final=[]
    for pid in sorted(A):
        r=A[pid]; la=s(r["label_A"]).upper(); lb=s(r["label_B"]).upper()
        if la==lb:
            lab=la; source="AGREEMENT"; notes=""
        else:
            lab=s(R[pid].get("arbitration_label")).upper()
            notes=s(R[pid].get("arbitration_notes")); source="ARBITRATION"
            if lab not in ALLOWED: raise SystemExit(f"Missing/invalid arbitration at {pid}")
        kr=K[pid]
        final.append({
            "pair_id":pid,
            "predicate_a":r["predicate_a"],"evidence_a":r["evidence_a"],
            "predicate_b":r["predicate_b"],"evidence_b":r["evidence_b"],
            "label_A":la,"label_B":lb,
            "final_label":lab,"final_label_source":source,
            "arbitration_notes":notes,
            "norm_key":kr["norm_key"],"direction":kr["direction"]
        })

    same=sum(r["final_label"]=="SAME" for r in final)
    lo,hi=wilson(same,200)
    errors=[r for r in final if r["final_label"]=="DIFFERENT"]
    out=a.output_dir; out.mkdir(parents=True,exist_ok=True)
    fields=list(final[0])
    write(out/"deterministic_v2_final_labels.csv",final,fields)
    write(out/"deterministic_v2_normalization_errors.csv",errors,fields)
    m={
        "protocol":"week4b-v2-deterministic-precision-v2-20261121",
        "complete":True,
        "n_pairs":200,
        "same":same,"different":200-same,
        "deterministic_normalization_precision":same/200,
        "ci95_method":"Wilson score interval","ci95_low":lo,"ci95_high":hi,
        "cohens_kappa_pre_arbitration":metrics["cohens_kappa"],
        "kappa_gate_threshold":0.70,
        "kappa_gate_pass":True,
        "precision_threshold":None,
        "note":"Reported separately from semantic canonicalization precision; no post-hoc precision threshold."
    }
    (out/"metrics_deterministic_v2_precision.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
    print(f'PASS DETERMINISTIC V2 FINAL | kappa={metrics["cohens_kappa"]:.6f} | precision={same/200:.6f} ({same}/200) | CI95=[{lo:.6f},{hi:.6f}] | errors={200-same}')

if __name__=="__main__": main()
