from __future__ import annotations
import argparse, csv, json, random, zipfile
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

PROTOCOL="week4b-v2-deterministic-precision-v2-20261121"
BLIND_FIELDS=["pair_id","predicate_a","evidence_a","predicate_b","evidence_b","label","notes"]
PRIVATE_FIELDS=["pair_id","norm_key","direction","predicate_a","assertion_id_a","predicate_b","assertion_id_b","selection_method"]
RUN1_N=200
RUN1_SEED=42
CAL_N=24
CAL_SEED=20261121
EVAL_N=200
EVAL_SEED=20261122

def s(x:Any)->str: return str(x or "").strip()

def read_csv(p:Path):
    with p.open("r",encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write_csv(p:Path,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def evidence_for(row):
    for i in (1,2,3):
        ev=s(row.get(f"example_{i}_evidence_text"))
        aid=s(row.get(f"example_{i}_assertion_id"))
        if ev: return aid,ev
    return "",""

def pair_key(ra,rb):
    return tuple(sorted((s(ra),s(rb))))

def build_groups(norm_rows):
    groups=defaultdict(list)
    seen=set()
    for r in norm_rows:
        raw=s(r.get("predicate_raw")); nk=s(r.get("norm_key"))
        direction=s(r.get("direction")) or "direct"
        if not raw or not nk: continue
        sig=(raw,nk,direction)
        if sig in seen: continue
        seen.add(sig)
        groups[(nk,direction)].append(raw)
    return groups

def eligible_pairs(groups,counts_by,excluded):
    for key in sorted(groups):
        raws=sorted(set(groups[key]))
        valid=[r for r in raws if r in counts_by and evidence_for(counts_by[r])[1]]
        if len(valid)<2: continue
        for ra,rb in combinations(valid,2):
            if pair_key(ra,rb) in excluded: continue
            yield key,ra,rb

def reservoir(groups,counts_by,n,seed,excluded):
    rng=random.Random(seed)
    sample=[]; seen=0
    for item in eligible_pairs(groups,counts_by,excluded):
        seen += 1
        if len(sample)<n:
            sample.append(item)
        else:
            j=rng.randrange(seen)
            if j<n: sample[j]=item
    if seen<n:
        raise SystemExit(f"Only {seen} eligible pairs after exclusions; need {n}")
    return sample,seen

def run1_pairs_from_file(path):
    rows=read_csv(path)
    if len(rows)!=RUN1_N:
        raise SystemExit(f"Run1 blind file expected {RUN1_N} rows, got {len(rows)}")
    return {pair_key(r["predicate_a"],r["predicate_b"]) for r in rows}

def regenerate_run1(groups,counts_by):
    chosen,_=reservoir(groups,counts_by,RUN1_N,RUN1_SEED,set())
    return {pair_key(ra,rb) for _,ra,rb in chosen}

def make_rows(chosen,counts_by,prefix,shuffle_seed):
    rng=random.Random(shuffle_seed)
    rows=[]; private=[]
    for i,((nk,direction),ra,rb) in enumerate(chosen,1):
        aa,eva=evidence_for(counts_by[ra]); ab,evb=evidence_for(counts_by[rb])
        if rng.random()<0.5:
            ra,rb=rb,ra; aa,ab=ab,aa; eva,evb=evb,eva
        pid=f"{prefix}{i:04d}"
        rows.append({
            "pair_id":pid,"predicate_a":ra,"evidence_a":eva,
            "predicate_b":rb,"evidence_b":evb,"label":"","notes":""
        })
        private.append({
            "pair_id":pid,"norm_key":nk,"direction":direction,
            "predicate_a":ra,"assertion_id_a":aa,
            "predicate_b":rb,"assertion_id_b":ab,
            "selection_method":"uniform_reservoir_same_norm_key_same_direction"
        })
    order=list(range(len(rows))); rng.shuffle(order)
    pmap={r["pair_id"]:r for r in private}
    rows=[rows[i] for i in order]
    private=[pmap[r["pair_id"]] for r in rows]
    return rows,private

def write_packages(out,kind,rows,private,instructions):
    blind=out/kind/"blind"; priv=out/kind/"private"
    blind.mkdir(parents=True,exist_ok=True); priv.mkdir(parents=True,exist_ok=True)
    write_csv(blind/"annotation_pairs.csv",rows,BLIND_FIELDS)
    write_csv(blind/"annotator_A.csv",rows,BLIND_FIELDS)
    write_csv(blind/"annotator_B.csv",rows,BLIND_FIELDS)
    write_csv(priv/"system_key_PRIVATE.csv",private,PRIVATE_FIELDS)
    (blind/"ANNOTATION_INSTRUCTIONS.txt").write_text(instructions,encoding="utf-8")
    for who in ("A","B"):
        zp=out/kind/f"ANNOTATORE_{who}_{kind.upper()}_DETERMINISTIC_V2.zip"
        with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
            z.write(blind/f"annotator_{who}.csv","annotation_pairs.csv")
            z.write(blind/"ANNOTATION_INSTRUCTIONS.txt","ANNOTATION_INSTRUCTIONS.txt")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--predicate-normalized",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv"))
    ap.add_argument("--predicate-counts",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv"))
    ap.add_argument("--run1-blind",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-sample/blind/deterministic_200.csv"))
    ap.add_argument("--guidelines",type=Path,default=Path("docs/DETERMINISTIC_V2_ANNOTATION_GUIDELINES.txt"))
    ap.add_argument("--output-dir",type=Path,default=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2"))
    ap.add_argument("--check-only",action="store_true")
    a=ap.parse_args()

    norm=read_csv(a.predicate_normalized)
    counts=read_csv(a.predicate_counts)
    counts_by={s(r.get("predicate_raw")):r for r in counts if s(r.get("predicate_raw"))}
    groups=build_groups(norm)

    if a.run1_blind.exists():
        old=run1_pairs_from_file(a.run1_blind)
        run1_source="existing_run1_blind_file"
    else:
        old=regenerate_run1(groups,counts_by)
        run1_source="regenerated_from_frozen_seed42"

    cal,pool_after_run1=reservoir(groups,counts_by,CAL_N,CAL_SEED,old)
    cal_keys={pair_key(ra,rb) for _,ra,rb in cal}
    eval_excluded=old|cal_keys
    ev,pool_after_run1_cal=reservoir(groups,counts_by,EVAL_N,EVAL_SEED,eval_excluded)
    eval_keys={pair_key(ra,rb) for _,ra,rb in ev}

    if old & cal_keys or old & eval_keys or cal_keys & eval_keys:
        raise SystemExit("Internal error: overlap between run1/calibration/evaluation")

    print(f"CHECK DETERMINISTIC V2 | run1_excluded={len(old)} | calibration={len(cal_keys)} | evaluation={len(eval_keys)}")
    print(f"eligible_after_run1={pool_after_run1} | eligible_after_run1_and_calibration={pool_after_run1_cal}")
    print(f"run1_source={run1_source} | overlap_run1_cal=0 | overlap_run1_eval=0 | overlap_cal_eval=0")
    if a.check_only:
        return

    instructions=a.guidelines.read_text(encoding="utf-8")
    cal_rows,cal_private=make_rows(cal,counts_by,"CAL",CAL_SEED+100)
    ev_rows,ev_private=make_rows(ev,counts_by,"DV2",EVAL_SEED+100)

    out=a.output_dir
    write_packages(out,"calibration",cal_rows,cal_private,instructions)
    write_packages(out,"evaluation",ev_rows,ev_private,instructions)

    audit={
        "protocol":PROTOCOL,
        "run1_source":run1_source,
        "run1_pairs_excluded":len(old),
        "calibration_pairs":len(cal_keys),
        "evaluation_pairs":len(eval_keys),
        "calibration_seed":CAL_SEED,
        "evaluation_seed":EVAL_SEED,
        "overlap_run1_calibration":0,
        "overlap_run1_evaluation":0,
        "overlap_calibration_evaluation":0,
        "sampling":"uniform reservoir over distinct raw predicate pairs sharing norm_key and direction",
        "blind":True
    }
    out.mkdir(parents=True,exist_ok=True)
    (out/"sampling_audit.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
    print("PASS DETERMINISTIC V2 PREPARE")
    print(f"CAL_A: {out/'calibration'/'ANNOTATORE_A_CALIBRATION_DETERMINISTIC_V2.zip'}")
    print(f"CAL_B: {out/'calibration'/'ANNOTATORE_B_CALIBRATION_DETERMINISTIC_V2.zip'}")
    print(f"EVAL_A_HOLD_UNTIL_CALIBRATION: {out/'evaluation'/'ANNOTATORE_A_EVALUATION_DETERMINISTIC_V2.zip'}")
    print(f"EVAL_B_HOLD_UNTIL_CALIBRATION: {out/'evaluation'/'ANNOTATORE_B_EVALUATION_DETERMINISTIC_V2.zip'}")

if __name__=="__main__":
    main()
