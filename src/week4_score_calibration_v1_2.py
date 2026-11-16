from __future__ import annotations
import argparse, json
from collections import Counter, defaultdict
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--annotator-a", required=True)
    ap.add_argument("--annotator-b", required=True)
    ap.add_argument("--out", default="outputs/week4/annotations/calibration_v1_2/calibration_receipt.json")
    args = ap.parse_args()

    schema = json.loads((ROOT/"configs"/"week4_calibration_schema_v1_2.json").read_text(encoding="utf-8"))
    key = json.loads((ROOT/"coordinator"/"week4_calibration_answer_key_v1_2.json").read_text(encoding="utf-8"))

    result = {
        "status":"WEEK4_CALIBRATION_V1_2_SCORED",
        "calibration_id":"week4-calibration-v1.2",
        "annotators":{},
        "both_pass":False
    }

    for label, rel in [("A",args.annotator_a),("B",args.annotator_b)]:
        p = ROOT/rel
        data = json.loads(p.read_text(encoding="utf-8"))
        errors = list(Draft202012Validator(schema).iter_errors(data))
        if errors:
            raise SystemExit(f"{label}: schema validation failed: {errors[0].message}")
        if not data.get("complete"):
            raise SystemExit(f"{label}: calibration complete=false")
        if data.get("annotator_id") != label:
            raise SystemExit(f"{label}: annotator_id mismatch")

        seen=set()
        correct=0
        fam=defaultdict(lambda: {"correct":0,"total":0})
        wrong=[]
        for item in data["items"]:
            cid=item["calibration_id"]
            if cid in seen:
                raise SystemExit(f"{label}: duplicate {cid}")
            seen.add(cid)
            if item["decision"] not in {"PRESENT","ABSENT"}:
                raise SystemExit(f"{label}: {cid} still UNREVIEWED")
            gold=key["answers"][cid]
            ok=item["decision"]==gold["expected"]
            correct += int(ok)
            fam[gold["rule_family"]]["total"] += 1
            fam[gold["rule_family"]]["correct"] += int(ok)
            if not ok:
                wrong.append({
                    "calibration_id":cid,
                    "rule_family":gold["rule_family"],
                    "decision":item["decision"],
                    "expected":gold["expected"],
                    "rationale":gold["rationale"]
                })

        overall_ok = correct >= key["pass_rule"]["overall_min_correct"]
        families_ok = all(v["correct"] >= key["pass_rule"]["per_family_min_correct"] for v in fam.values())
        passed = overall_ok and families_ok
        result["annotators"][label] = {
            "correct":correct,
            "total":24,
            "score":correct/24,
            "families":dict(fam),
            "wrong":wrong,
            "status":"PASS" if passed else "FAIL"
        }

    result["both_pass"] = all(result["annotators"][x]["status"]=="PASS" for x in ["A","B"])
    result["pilot_v1_2_authorized"] = result["both_pass"]

    out=ROOT/args.out
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")

    print("WEEK4_CALIBRATION_V1_2_BOTH_PASS" if result["both_pass"] else "WEEK4_CALIBRATION_V1_2_NOT_READY")
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__ == "__main__":
    main()
