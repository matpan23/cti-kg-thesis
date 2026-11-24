from __future__ import annotations
import argparse,csv,hashlib,json,os,random
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")

N=24
SEED=20261124

DEFAULT_NORM=Path("outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv")
DEFAULT_COUNTS=Path("outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv")
RUN1=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-sample/blind/deterministic_200.csv")
CAL1=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration/private/system_key_PRIVATE.csv")
EVAL=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/private/system_key_PRIVATE.csv")
GUIDE=Path("docs/DETERMINISTIC_V2_1_GUIDELINES.txt")
OUT=Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration2-prep")

REVIEW_FIELDS=[
 "pair_id",
 "subject_a","predicate_a","object_a","evidence_a","assertion_id_a",
 "subject_b","predicate_b","object_b","evidence_b","assertion_id_b",
 "expected_label","expected_rationale"
]
PRIVATE_FIELDS=[
 "pair_id","norm_key","direction",
 "predicate_a","assertion_id_a","predicate_b","assertion_id_b",
 "selection_method"
]

Q="""
UNWIND $ids AS wanted
MATCH (a:RelationAssertion {assertion_id:wanted})
RETURN a.assertion_id AS assertion_id,
       a.subject_surface AS subject_surface,
       a.predicate AS predicate,
       a.object_surface AS object_surface,
       a.evidence_text_original AS evidence_text_original,
       a.assertion_kind AS assertion_kind
ORDER BY assertion_id
"""

def s(x:Any)->str: return str(x or "").strip()

def read_csv(p:Path):
    with p.open("r",encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write_csv(p:Path,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def sha(p:Path):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def pair_key(a,b): return tuple(sorted((s(a),s(b))))

def evidence_for(r):
    for i in (1,2,3):
        aid=s(r.get(f"example_{i}_assertion_id"))
        ev=s(r.get(f"example_{i}_evidence_text"))
        if aid and ev: return aid,ev
    return "",""

def groups(norm):
    g=defaultdict(list); seen=set()
    for r in norm:
        raw=s(r.get("predicate_raw")); nk=s(r.get("norm_key"))
        direction=s(r.get("direction")) or "direct"
        sig=(raw,nk,direction)
        if raw and nk and sig not in seen:
            seen.add(sig); g[(nk,direction)].append(raw)
    return g

def exclusions():
    ex=set()
    if not RUN1.exists(): raise SystemExit(f"Missing {RUN1}")
    for r in read_csv(RUN1):
        ex.add(pair_key(r["predicate_a"],r["predicate_b"]))
    for p in (CAL1,EVAL):
        if not p.exists(): raise SystemExit(f"Missing {p}")
        for r in read_csv(p):
            ex.add(pair_key(r["predicate_a"],r["predicate_b"]))
    return ex

def reservoir(g,counts,n,seed,excluded):
    rng=random.Random(seed); sample=[]; seen=0
    for key in sorted(g):
        raws=sorted(set(g[key]))
        valid=[r for r in raws if r in counts and evidence_for(counts[r])[0]]
        for a,b in combinations(valid,2):
            if pair_key(a,b) in excluded: continue
            seen+=1
            item=(key,a,b)
            if len(sample)<n: sample.append(item)
            else:
                j=rng.randrange(seen)
                if j<n: sample[j]=item
    if seen<n: raise SystemExit(f"Only {seen} eligible pairs")
    return sample,seen

def neo4j_lookup(ids,database):
    uri=os.getenv("NEO4J_URI","bolt://localhost:7687")
    user=os.getenv("NEO4J_USER","neo4j")
    password=os.getenv("NEO4J_PASSWORD")
    if not password: raise SystemExit("NEO4J_PASSWORD missing")
    driver=GraphDatabase.driver(uri,auth=(user,password))
    found={}
    try:
        driver.verify_connectivity()
        with driver.session(database=database) as ses:
            for rec in ses.run(Q,ids=sorted(ids)):
                d=dict(rec); aid=s(d["assertion_id"])
                if aid in found: raise SystemExit(f"Duplicate assertion_id in Neo4j: {aid}")
                found[aid]=d
    finally:
        driver.close()
    miss=sorted(set(ids)-set(found))
    if miss:
        raise SystemExit(f"Missing {len(miss)} CAL2 assertion IDs in Neo4j; first={miss[:5]}")
    for aid,d in found.items():
        for c in ("subject_surface","predicate","object_surface","evidence_text_original"):
            if not s(d.get(c)): raise SystemExit(f"Empty {c} for {aid}")
        if s(d.get("assertion_kind"))!="ENTITY_RELATION":
            raise SystemExit(f"Wrong assertion_kind for {aid}: {d.get('assertion_kind')}")
    return found

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--predicate-normalized",type=Path,default=DEFAULT_NORM)
    ap.add_argument("--predicate-counts",type=Path,default=DEFAULT_COUNTS)
    ap.add_argument("--output-dir",type=Path,default=OUT)
    ap.add_argument("--database",default=os.getenv("NEO4J_DATABASE","neo4j"))
    a=ap.parse_args()

    norm=read_csv(a.predicate_normalized); cnt=read_csv(a.predicate_counts)
    counts={s(r.get("predicate_raw")):r for r in cnt if s(r.get("predicate_raw"))}
    g=groups(norm); ex=exclusions()
    chosen,pool=reservoir(g,counts,N,SEED,ex)

    # enforce disjointness explicitly
    keys={pair_key(x,y) for _,x,y in chosen}
    if keys & ex: raise SystemExit("Internal overlap error")

    private=[]; ids=set()
    for i,((nk,direction),pa,pb) in enumerate(chosen,1):
        aa,_=evidence_for(counts[pa]); ab,_=evidence_for(counts[pb])
        ids.update((aa,ab))
        private.append({
            "pair_id":f"CAL2{i:04d}",
            "norm_key":nk,"direction":direction,
            "predicate_a":pa,"assertion_id_a":aa,
            "predicate_b":pb,"assertion_id_b":ab,
            "selection_method":"uniform_reservoir_same_norm_key_same_direction_excluding_run1_cal1_eval"
        })

    endpoints=neo4j_lookup(ids,a.database)

    rng=random.Random(SEED+1)
    review=[]
    for r in private:
        ea=endpoints[r["assertion_id_a"]]; eb=endpoints[r["assertion_id_b"]]
        left={
            "subject":s(ea["subject_surface"]),
            "predicate":r["predicate_a"],
            "object":s(ea["object_surface"]),
            "evidence":s(ea["evidence_text_original"]),
            "assertion_id":r["assertion_id_a"]
        }
        right={
            "subject":s(eb["subject_surface"]),
            "predicate":r["predicate_b"],
            "object":s(eb["object_surface"]),
            "evidence":s(eb["evidence_text_original"]),
            "assertion_id":r["assertion_id_b"]
        }
        if rng.random()<0.5:
            left,right=right,left
        review.append({
            "pair_id":r["pair_id"],
            "subject_a":left["subject"],"predicate_a":left["predicate"],"object_a":left["object"],
            "evidence_a":left["evidence"],"assertion_id_a":left["assertion_id"],
            "subject_b":right["subject"],"predicate_b":right["predicate"],"object_b":right["object"],
            "evidence_b":right["evidence"],"assertion_id_b":right["assertion_id"],
            "expected_label":"","expected_rationale":""
        })
    rng.shuffle(review)

    out=a.output_dir; out.mkdir(parents=True,exist_ok=True)
    review_path=out/"CAL2_expected_key_TO_FREEZE.csv"
    private_path=out/"CAL2_system_key_PRIVATE.csv"
    write_csv(review_path,review,REVIEW_FIELDS)
    write_csv(private_path,private,PRIVATE_FIELDS)
    guide_dst=out/"DETERMINISTIC_V2_1_GUIDELINES.txt"
    guide_dst.write_text(GUIDE.read_text(encoding="utf-8"),encoding="utf-8")

    audit={
        "protocol":"week4b-v2-deterministic-calibration2-v2.1-20261122",
        "seed":SEED,"n_pairs":N,
        "eligible_pool_after_all_exclusions":pool,
        "excluded_distinct_pair_keys":len(ex),
        "overlap_with_excluded":0,
        "neo4j_endpoint_assertions":len(ids),
        "neo4j_endpoint_found":len(endpoints),
        "review_csv_sha256":sha(review_path),
        "private_key_sha256":sha(private_path),
        "status":"PREPARED_NOT_SENDABLE_EXPECTED_KEY_NOT_FROZEN"
    }
    (out/"CAL2_prep_audit.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")

    print("PASS CAL2 PREP")
    print(f"pairs={N} | endpoint_assertions={len(ids)}/{len(ids)} | excluded_pair_keys={len(ex)} | overlap=0")
    print(f"eligible_pool_after_exclusions={pool}")
    print(f"REVIEW_FOR_EXPECTED_KEY: {review_path}")
    print(f"PRIVATE_KEY: {private_path}")
    print(f"REVIEW_SHA256: {audit['review_csv_sha256']}")
    print("STATUS: NOT SENDABLE YET — freeze expected_label/expected_rationale first.")

if __name__=="__main__":
    main()
