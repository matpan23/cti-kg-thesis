from __future__ import annotations
import argparse,csv,json,re
from pathlib import Path
from typing import Any
PATCH_VERSION="week4b-v2-step3-qa-v1-20261117"
DEFAULT_CONFIG=Path("configs/week4b_v2_step3_qa.json")
def normalize_spaces(value:str)->str:return re.sub(r"\s+"," ",str(value or "").strip())
def read_csv(path:Path):
    if not path.exists(): raise SystemExit(f"Input not found: {path}")
    with path.open("r",encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write_csv(path:Path,rows,fieldnames):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fieldnames,extrasaction="ignore");w.writeheader();w.writerows(rows)
def is_vague(definition,subject_role,object_role):
    text=" ".join([normalize_spaces(definition).lower(),normalize_spaces(subject_role).lower(),normalize_spaces(object_role).lower()])
    pats=[r"\brelationship between (?:two )?entities\b",r"\brelates? (?:one )?entity to (?:another|an? other) entity\b",r"\bsource entity\b",r"\btarget entity\b"]
    return any(re.search(p,text) for p in pats)
def load_config(path):
    if not path.exists(): raise SystemExit(f"Config not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))
def validate_inputs(definitions,metrics,config):
    expected=int(config["expected_input_keys"])
    if len(definitions)!=expected: raise SystemExit(f"Expected {expected} definitions, found {len(definitions)}.")
    keys=[normalize_spaces(r.get("norm_key","")) for r in definitions]
    if any(not k for k in keys): raise SystemExit("definitions.csv contains an empty norm_key.")
    if len(set(keys))!=len(keys): raise SystemExit("definitions.csv contains duplicate norm_key values.")
    if not metrics.get("complete"): raise SystemExit("Step 3 metrics do not mark the run as complete.")
    if int(metrics.get("defined_keys",-1))!=expected: raise SystemExit("Step 3 metrics defined_keys mismatch.")
    es=normalize_spaces(config.get("expected_prompt_sha256","")); ac=normalize_spaces(metrics.get("prompt_sha256",""))
    if es and ac!=es: raise SystemExit(f"Prompt SHA mismatch: expected {es}, found {ac}.")
    missing=sorted(set(config.get("decisions",{}))-set(keys))
    if missing: raise SystemExit("QA config references missing keys: "+", ".join(missing))
def apply_qa(definitions,decisions):
    validated=[];audit=[]
    for row in definitions:
        key=normalize_spaces(row["norm_key"]); d=decisions.get(key)
        od=normalize_spaces(row.get("definition","")); os=normalize_spaces(row.get("subject_role","")); oo=normalize_spaces(row.get("object_role",""))
        nr=dict(row);nr["original_definition"]=od;nr["original_subject_role"]=os;nr["original_object_role"]=oo
        if d is None:
            status="PASS_UNREVIEWED";source="NOT_SELECTED_FOR_MANUAL_QA";reason="Not selected by the Step 3 manual QA protocol; original structured definition retained.";eligible=True;de,ss,ob=od,os,oo
        else:
            status=d["decision"];source=d["review_source"];reason=d["reason"]
            if status=="REPAIR": eligible=True;de=normalize_spaces(d["definition"]);ss=normalize_spaces(d["subject_role"]);ob=normalize_spaces(d["object_role"])
            elif status=="BLOCK_SELF_CANONICAL": eligible=False;de,ss,ob=od,os,oo
            elif status=="PASS_REVIEWED": eligible=True;de,ss,ob=od,os,oo
            else: raise ValueError(f"Unsupported QA decision {status!r} for {key}")
        nr["definition"]=de;nr["subject_role"]=ss;nr["object_role"]=ob;nr["validated_vague_flag"]=is_vague(de,ss,ob);nr["qa_status"]=status;nr["review_source"]=source;nr["eligible_for_step4_merge"]=eligible;nr["qa_reason"]=reason;validated.append(nr)
        if d is not None:audit.append({"rank":row.get("rank",""),"norm_key":key,"review_source":source,"qa_status":status,"eligible_for_step4_merge":eligible,"qa_reason":reason,"original_definition":od,"validated_definition":de,"original_subject_role":os,"validated_subject_role":ss,"original_object_role":oo,"validated_object_role":ob,"original_auto_vague_flag":row.get("auto_vague_flag",""),"validated_vague_flag":nr["validated_vague_flag"]})
    validated.sort(key=lambda r:int(r["rank"]));audit.sort(key=lambda r:int(r["rank"]));return validated,audit
def build_metrics(validated,audit,input_metrics):
    statuses={}
    for r in validated:statuses[r["qa_status"]]=statuses.get(r["qa_status"],0)+1
    blocked=[r["norm_key"] for r in validated if not bool(r["eligible_for_step4_merge"])];repaired=[r["norm_key"] for r in validated if r["qa_status"]=="REPAIR"];passed=[r["norm_key"] for r in validated if r["qa_status"]=="PASS_REVIEWED"]
    return {"protocol_version":"week4b-v2-step3-qa-v1","patch_version":PATCH_VERSION,"input_step3_patch_version":input_metrics.get("patch_version"),"input_prompt_version":input_metrics.get("prompt_version"),"input_prompt_sha256":input_metrics.get("prompt_sha256"),"input_keys":len(validated),"qa_reviewed_keys":len(audit),"status_counts":statuses,"repaired_keys":repaired,"blocked_self_canonical_keys":blocked,"reviewed_pass_keys":passed,"eligible_for_step4_merge":sum(bool(r["eligible_for_step4_merge"]) for r in validated),"self_canonical_only":len(blocked),"validated_vague_flag_count":sum(bool(r["validated_vague_flag"]) for r in validated),"policy":{"original_definitions_preserved":True,"blocked_keys_are_not_removed":True,"blocked_keys_must_be_self_canonical_in_step4":True,"under_merge_preferred_over_over_merge":True}}
def main():
    p=argparse.ArgumentParser();p.add_argument("--config",type=Path,default=DEFAULT_CONFIG);p.add_argument("--check-only",action="store_true");args=p.parse_args()
    c=load_config(args.config);dp=Path(c["input_definitions"]);mp=Path(c["input_metrics"]);od=Path(c["output_dir"]);defs=read_csv(dp)
    if not mp.exists(): raise SystemExit(f"Input metrics not found: {mp}")
    im=json.loads(mp.read_text(encoding="utf-8"));validate_inputs(defs,im,c);val,audit=apply_qa(defs,c["decisions"]);m=build_metrics(val,audit,im)
    print(f"PASS | input={m['input_keys']} | reviewed={m['qa_reviewed_keys']} | repaired={len(m['repaired_keys'])} | blocked={len(m['blocked_self_canonical_keys'])} | step4_eligible={m['eligible_for_step4_merge']}")
    print(f"PATCH_VERSION: {PATCH_VERSION}");print("REPAIRED:",", ".join(m["repaired_keys"]));print("BLOCKED SELF-CANONICAL:",", ".join(m["blocked_self_canonical_keys"]))
    if args.check_only: print("CHECK_ONLY: validation and QA policy application passed; no output files written.");return 0
    od.mkdir(parents=True,exist_ok=True);orig=list(defs[0].keys());qf=["original_definition","original_subject_role","original_object_role","validated_vague_flag","qa_status","review_source","eligible_for_step4_merge","qa_reason"]
    write_csv(od/"definitions_validated.csv",val,orig+[f for f in qf if f not in orig])
    af=["rank","norm_key","review_source","qa_status","eligible_for_step4_merge","qa_reason","original_definition","validated_definition","original_subject_role","validated_subject_role","original_object_role","validated_object_role","original_auto_vague_flag","validated_vague_flag"]
    write_csv(od/"step3_qa_decisions.csv",audit,af);(od/"metrics_step3_qa.json").write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    rc={"protocol_version":"week4b-v2-step3-qa-v1","patch_version":PATCH_VERSION,"input_definitions":str(dp),"input_metrics":str(mp),"config":str(args.config),"output_dir":str(od),"step4_input":str(od/"definitions_validated.csv")};(od/"run_config.json").write_text(json.dumps(rc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"RESULTS: {od.resolve()}");print(f"STEP4 INPUT: {(od/'definitions_validated.csv').resolve()}");return 0
if __name__=="__main__": raise SystemExit(main())
