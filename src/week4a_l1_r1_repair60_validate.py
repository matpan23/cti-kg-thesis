from __future__ import annotations
import argparse,json
from pathlib import Path
VALID={"PRESENT","ABSENT"}
STATUSES={"ASSERTED","HEDGED","NEGATED"}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("file",type=Path); a=ap.parse_args()
    obj=json.loads(a.file.read_text(encoding="utf-8-sig"))
    rows=obj.get("candidates",[])
    if len(rows)!=60: raise SystemExit(f"FAIL expected 60 candidates, got {len(rows)}")
    ids=set()
    for r in rows:
        rid=r.get("repair_candidate_id")
        if not rid or rid in ids: raise SystemExit(f"FAIL duplicate/missing {rid}")
        ids.add(rid)
        d=str(r.get("decision","")).strip().upper()
        if d not in VALID: raise SystemExit(f"FAIL {rid}: invalid decision {d!r}")
        aa=r.get("assertions",[])
        if d=="ABSENT" and aa: raise SystemExit(f"FAIL {rid}: ABSENT with assertions")
        if d=="PRESENT" and not aa: raise SystemExit(f"FAIL {rid}: PRESENT without assertions")
        eps={r["endpoint_1_candidate_id"],r["endpoint_2_candidate_id"]}
        for x in aa:
            if x.get("subject_candidate_id") not in eps or x.get("object_candidate_id") not in eps:
                raise SystemExit(f"FAIL {rid}: assertion endpoint outside pair")
            if x.get("subject_candidate_id")==x.get("object_candidate_id"):
                raise SystemExit(f"FAIL {rid}: identical assertion endpoints")
            if str(x.get("assertion_status","")).upper() not in STATUSES:
                raise SystemExit(f"FAIL {rid}: invalid assertion_status")
            if not str(x.get("predicate","")).strip():
                raise SystemExit(f"FAIL {rid}: empty predicate")
            ev=str(x.get("evidence_text","")).strip()
            if not ev or ev not in r["evidence_unit_text"]:
                raise SystemExit(f"FAIL {rid}: evidence_text must be exact substring")
    if obj.get("review_complete") is not True: raise SystemExit("FAIL review_complete must be true")
    print("PASS R1 REPAIR60 VALIDATION | candidates=60 | complete=true")
if __name__=="__main__": main()
