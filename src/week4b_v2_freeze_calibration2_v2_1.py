from __future__ import annotations
import argparse,csv,hashlib,json,zipfile
from pathlib import Path

VALID={"SAME","DIFFERENT"}
FIELDS=[
 "pair_id",
 "subject_a","predicate_a","object_a","evidence_a","assertion_id_a",
 "subject_b","predicate_b","object_b","evidence_b","assertion_id_b",
 "label","notes"
]

def s(x): return str(x or "").strip()
def read(p):
    with p.open("r",encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))
def write(p,rows):
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction="ignore"); w.writeheader(); w.writerows(rows)
def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--expected-key",type=Path,required=True)
    ap.add_argument("--guidelines",type=Path,default=Path("docs/DETERMINISTIC_V2_1_GUIDELINES.txt"))
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration2"))
    a=ap.parse_args()
    rows=read(a.expected_key)
    if len(rows)!=24: raise SystemExit(f"Expected 24 rows, got {len(rows)}")
    ids=set()
    blind=[]
    for r in rows:
        pid=s(r.get("pair_id"))
        if pid in ids: raise SystemExit(f"Duplicate {pid}")
        ids.add(pid)
        lab=s(r.get("expected_label")).upper()
        rat=s(r.get("expected_rationale"))
        if lab not in VALID: raise SystemExit(f"Missing/invalid expected_label at {pid}")
        if not rat: raise SystemExit(f"Missing expected_rationale at {pid}")
        blind.append({
            **{k:r.get(k,"") for k in FIELDS if k not in {"label","notes"}},
            "label":"","notes":""
        })
    out=a.output_dir; out.mkdir(parents=True,exist_ok=True)
    key_out=out/"CAL2_expected_key_FROZEN.csv"
    # preserve expected key exactly
    with key_out.open("w",encoding="utf-8-sig",newline="") as f:
        fields=list(rows[0].keys())
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    guide=a.guidelines.read_text(encoding="utf-8")
    for who in ("A","B"):
        csvp=out/f"annotator_{who}_CAL2.csv"; write(csvp,blind)
        zp=out/f"ANNOTATORE_{who}_CAL2_DETERMINISTIC_V2_1.zip"
        with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
            z.write(csvp,"annotation_pairs.csv")
            z.writestr("ANNOTATION_INSTRUCTIONS.txt",guide)
    receipt={
        "status":"FROZEN_SENDABLE",
        "n_pairs":24,
        "expected_key_sha256":sha(key_out),
        "guidelines_sha256":hashlib.sha256(guide.encode("utf-8")).hexdigest(),
        "threshold_expected_key_correct":"21/24",
        "threshold_ab_raw_agreement":"21/24",
        "kappa":"diagnostic"
    }
    (out/"CAL2_freeze_receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("PASS CAL2 FREEZE | pairs=24 | status=SENDABLE")
    print("A:",out/"ANNOTATORE_A_CAL2_DETERMINISTIC_V2_1.zip")
    print("B:",out/"ANNOTATORE_B_CAL2_DETERMINISTIC_V2_1.zip")
    print("EXPECTED_KEY_SHA256:",receipt["expected_key_sha256"])

if __name__=="__main__": main()
