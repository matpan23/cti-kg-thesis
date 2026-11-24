from __future__ import annotations
import argparse, json
from pathlib import Path
from _deterministic_v2_agreement_common import read,write,validate,calc

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--annotator-a",type=Path,required=True)
    ap.add_argument("--annotator-b",type=Path,required=True)
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/agreement"))
    a=ap.parse_args()
    A=validate(read(a.annotator_a),"A",200,"DV2")
    B=validate(read(a.annotator_b),"B",200,"DV2")
    ca,cb,agree,po,pe,k,pairs,dis,fields=calc(A,B)
    out=a.output_dir
    write(out/"pairwise_agreement.csv",pairs,fields)
    write(out/"disagreements_for_arbitration.csv",dis,fields+["arbitration_label","arbitration_notes"])
    passed=k>=0.70
    m={
        "phase":"deterministic_v2_evaluation",
        "n_pairs":200,"A":dict(ca),"B":dict(cb),
        "n_agree":agree,"n_disagree":200-agree,
        "observed_agreement":po,"expected_agreement":pe,"cohens_kappa":k,
        "threshold":0.70,"passes_threshold":passed
    }
    out.mkdir(parents=True,exist_ok=True)
    (out/"metrics_evaluation_agreement.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
    print(f'PASS EVALUATION AGREEMENT SCRIPT | pairs=200 | agree={agree} | disagree={200-agree} | kappa={k:.6f} | gate={"PASS" if passed else "FAIL"}')
    if not passed:
        print("STOP: do not arbitrate and do not finalize deterministic precision. Freeze this run as diagnostic.")

if __name__=="__main__": main()
