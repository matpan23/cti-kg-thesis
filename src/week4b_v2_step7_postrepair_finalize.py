from __future__ import annotations
import argparse,csv,json,math
from pathlib import Path

ALLOWED={"SAME","DIFFERENT"}

def s(x): return str(x or "").strip()
def read_csv(p):
    with Path(p).open("r",encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write_csv(p,rows,fields):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
def wilson(k,n,z=1.959963984540054):
    p=k/n;d=1+z*z/n;c=p+z*z/(2*n);a=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))
    return max(0,(c-a)/d),min(1,(c+a)/d)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--agreement-csv",type=Path,required=True)
    ap.add_argument("--agreement-metrics",type=Path,required=True)
    ap.add_argument("--arbitration-csv",type=Path,required=True)
    ap.add_argument("--private-key",type=Path,required=True)
    ap.add_argument("--sample-metrics",type=Path,required=True)
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-postrepair-eval/final"))
    a=ap.parse_args()
    sm=json.loads(a.sample_metrics.read_text(encoding="utf-8"))
    am=json.loads(a.agreement_metrics.read_text(encoding="utf-8"))
    n=int(sm["sample"]["total_pairs"]); nf=int(sm["sample"]["fused_pairs"]); nn=int(sm["sample"]["near_nonfused_pairs"])
    agr=read_csv(a.agreement_csv); key=read_csv(a.private_key); arb=read_csv(a.arbitration_csv)
    if len(agr)!=n or len(key)!=n: raise SystemExit("Agreement/private-key size mismatch with sample metrics")
    byk={s(r["pair_id"]):r for r in key}
    bya={s(r["pair_id"]):r for r in arb if s(r.get("arbitration_label"))}
    rows=[];fs=ns=0
    for r in agr:
        pid=s(r["pair_id"]);la=s(r["label_A"]).upper();lb=s(r["label_B"]).upper()
        final=la if la==lb else s(bya.get(pid,{}).get("arbitration_label")).upper()
        if final not in ALLOWED: raise SystemExit(f"Missing/invalid arbitration for {pid}")
        k=byk[pid];typ=s(k["system_pair_type"]).upper()
        if typ=="FUSED": fs += final=="SAME"
        elif typ=="NEAR_NONFUSED": ns += final=="SAME"
        else: raise SystemExit(f"Bad pair type {typ} at {pid}")
        rows.append({**r,"final_label":final,"system_pair_type":typ,
                     "norm_key_a":k["norm_key_a"],"norm_key_b":k["norm_key_b"],
                     "canonical_id_a":k["canonical_id_a"],"canonical_id_b":k["canonical_id_b"]})
    if sum(r["system_pair_type"]=="FUSED" for r in rows)!=nf: raise SystemExit("Fused count mismatch")
    if sum(r["system_pair_type"]=="NEAR_NONFUSED" for r in rows)!=nn: raise SystemExit("Near-nonfused count mismatch")
    lo,hi=wilson(fs,nf);fp=fs/nf;mf=ns/nn
    metrics={
      "protocol_version":"week4b-v2-postrepair-independent-eval",
      "evaluation_design":{
        "fused_subset":"census of all fresh independently evaluable fused pairs in frozen 400-key head",
        "n_fused":nf,"n_near_nonfused":nn,
        "original_step6_pairs_reused":0,
        "formal_original_200_fused_gate_applicable":False,
        "original_precision_target_reference":0.85,
        "reason":"Only 38 fresh fused pairs remain after the one permitted repair; expanding the frozen head or reusing training pairs would bias the evaluation."
      },
      "agreement":am["agreement"],
      "official_postrepair":{
        "fusion_precision":{"same":fs,"n_fused":nf,"estimate":fp,"ci95_method":"Wilson score interval","ci95_low":lo,"ci95_high":hi},
        "missed_fusion_rate":{"same":ns,"n_near_nonfused":nn,"estimate":mf}
      },
      "repair_status":{"second_repair_allowed":False,"status":"CLOSED"}
    }
    a.output_dir.mkdir(parents=True,exist_ok=True)
    write_csv(a.output_dir/"final_labels_with_system_key.csv",rows,list(rows[0]))
    (a.output_dir/"metrics_postrepair_final.json").write_text(json.dumps(metrics,indent=2)+"\n",encoding="utf-8")
    print(f"PASS POSTREPAIR FINAL | kappa={float(am['agreement']['cohens_kappa']):.6f} | fusion_precision={fp:.6f} ({fs}/{nf}) CI95=[{lo:.6f},{hi:.6f}] | missed_fusion_rate={mf:.6f} ({ns}/{nn})")
    print("INTERPRETATION: 0.85 is reported only as the original target reference; the original 200-fused formal gate is not applicable to this 38-pair independent census.")
    print("REPAIR STATUS: CLOSED — second repair not allowed.")
    return 0

if __name__=="__main__": raise SystemExit(main())
