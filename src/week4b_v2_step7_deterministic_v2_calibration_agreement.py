from __future__ import annotations
import argparse, json
from pathlib import Path
from _deterministic_v2_agreement_common import read,write,validate,calc

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--annotator-a",type=Path,required=True)
    ap.add_argument("--annotator-b",type=Path,required=True)
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration/agreement"))
    a=ap.parse_args()
    A=validate(read(a.annotator_a),"A",24,"CAL")
    B=validate(read(a.annotator_b),"B",24,"CAL")
    ca,cb,agree,po,pe,k,pairs,dis,fields=calc(A,B)
    out=a.output_dir
    write(out/"pairwise_agreement.csv",pairs,fields)
    write(out/"disagreements_for_review.csv",dis,fields+["arbitration_label","arbitration_notes"])
    m={
        "phase":"deterministic_v2_calibration",
        "n_pairs":24,"A":dict(ca),"B":dict(cb),
        "n_agree":agree,"n_disagree":24-agree,
        "observed_agreement":po,"expected_agreement":pe,"cohens_kappa":k,
        "kappa_reference":0.70,
        "reference_pass":k>=0.70,
        "note":"Calibration is diagnostic only; it is not part of the final deterministic precision estimate."
    }
    out.mkdir(parents=True,exist_ok=True)
    (out/"metrics_calibration_agreement.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
    print(f'CALIBRATION | pairs=24 | agree={agree} | disagree={24-agree} | kappa={k:.6f} | reference={"PASS" if k>=0.70 else "FAIL"}')
    print("If reference=FAIL or disagreements show a systematic criterion split, revise the guidelines BEFORE sending the 200-pair evaluation packages.")

if __name__=="__main__": main()
