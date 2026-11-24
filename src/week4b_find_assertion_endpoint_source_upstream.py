from __future__ import annotations
import csv, json, os
from pathlib import Path
from typing import Any

ROOTS = [Path("outputs")]
PRIVATE_KEYS = [
    Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/calibration/private/system_key_PRIVATE.csv"),
    Path("outputs/week4/week4b/week4b-v2-step7-deterministic-v2/evaluation/private/system_key_PRIVATE.csv"),
]

ID_NAMES = {
    "assertion_id","id","edge_id","relation_id","triple_id","assertionid",
    "relation_assertion_id","source_assertion_id"
}
SUBJECT_NAMES = {
    "subject","subject_text","subject_raw","subject_surface","subject_name",
    "subject_entity","source","source_text","source_entity","source_surface"
}
OBJECT_NAMES = {
    "object","object_text","object_raw","object_surface","object_name",
    "object_entity","target","target_text","target_entity","target_surface"
}
PRED_NAMES = {
    "predicate","predicate_raw","relation","relation_raw","relation_text","relation_phrase"
}
EVID_NAMES = {
    "evidence","evidence_text","sentence","source_sentence","context","text",
    "evidence_unit_text"
}
VALID_EXT = {".csv",".tsv",".json",".jsonl",".ndjson"}

def norm(x:Any)->str:
    return str(x or "").strip()

def read_target_ids():
    ids=set()
    for p in PRIVATE_KEYS:
        if not p.exists():
            raise SystemExit(f"Missing required private key: {p}")
        with p.open("r",encoding="utf-8-sig",newline="") as f:
            for r in csv.DictReader(f):
                for c in ("assertion_id_a","assertion_id_b"):
                    v=norm(r.get(c))
                    if v: ids.add(v)
    return ids

def score_schema(fields):
    low={str(x).strip().lower() for x in fields}
    return {
        "id": sorted(low & ID_NAMES),
        "subject": sorted(low & SUBJECT_NAMES),
        "object": sorted(low & OBJECT_NAMES),
        "predicate": sorted(low & PRED_NAMES),
        "evidence": sorted(low & EVID_NAMES),
    }

def inspect_csv(path, targets, delim=","):
    try:
        with path.open("r",encoding="utf-8-sig",errors="replace",newline="") as f:
            rd=csv.DictReader(f,delimiter=delim)
            fields=rd.fieldnames or []
            sch=score_schema(fields)
            idcols=[c for c in fields if c.strip().lower() in ID_NAMES]
            if not idcols:
                return None
            matches=set()
            sample=None
            n=0
            for r in rd:
                n+=1
                vals={norm(r.get(c)) for c in idcols}
                hit=targets & vals
                if hit:
                    matches |= hit
                    if sample is None:
                        sample={k:r.get(k) for k in fields if k.strip().lower() in (ID_NAMES|SUBJECT_NAMES|OBJECT_NAMES|PRED_NAMES|EVID_NAMES)}
            if not matches:
                return None
            return {
                "path":str(path),"format":"tsv" if delim=="\t" else "csv",
                "matches":matches,"rows":n,"fields":fields,"schema":sch,"sample":sample
            }
    except Exception:
        return None

def collect_records_json(obj, limit=200000):
    out=[]
    stack=[obj]
    while stack and len(out)<limit:
        cur=stack.pop()
        if isinstance(cur,dict):
            out.append(cur)
            for v in cur.values():
                if isinstance(v,(dict,list)):
                    stack.append(v)
        elif isinstance(cur,list):
            stack.extend(reversed(cur))
    return out

def inspect_json(path, targets, jsonl=False):
    try:
        records=[]
        if jsonl:
            with path.open("r",encoding="utf-8-sig",errors="replace") as f:
                for i,line in enumerate(f):
                    if i>=300000: break
                    line=line.strip()
                    if not line: continue
                    try: o=json.loads(line)
                    except Exception: continue
                    if isinstance(o,dict): records.append(o)
        else:
            if path.stat().st_size>150_000_000:
                return None
            obj=json.loads(path.read_text(encoding="utf-8-sig",errors="replace"))
            records=collect_records_json(obj)
        if not records: return None
        fields=set()
        for r in records[:1000]:
            fields.update(str(k) for k in r.keys())
        sch=score_schema(fields)
        idcols=[c for c in fields if c.strip().lower() in ID_NAMES]
        if not idcols: return None
        matches=set(); sample=None
        for r in records:
            vals={norm(r.get(c)) for c in idcols}
            hit=targets & vals
            if hit:
                matches |= hit
                if sample is None:
                    sample={k:v for k,v in r.items() if str(k).strip().lower() in (ID_NAMES|SUBJECT_NAMES|OBJECT_NAMES|PRED_NAMES|EVID_NAMES)}
        if not matches: return None
        return {
            "path":str(path),"format":"jsonl" if jsonl else "json",
            "matches":matches,"rows":len(records),"fields":sorted(fields),"schema":sch,"sample":sample
        }
    except Exception:
        return None

def inspect_text_hit(path, targets):
    # Fallback: identify files containing target IDs even when schema isn't obvious.
    try:
        if path.stat().st_size>250_000_000:
            return set()
        data=path.read_text(encoding="utf-8-sig",errors="ignore")
        return {x for x in targets if x in data}
    except Exception:
        return set()

def main():
    targets=read_target_ids()
    print("WEEK4B UPSTREAM ENDPOINT SOURCE DIAGNOSTIC")
    print("="*110)
    print("Target assertion IDs:",len(targets))

    results=[]
    text_hits=[]
    scanned=0
    for root in ROOTS:
        if not root.exists(): continue
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in VALID_EXT:
                continue
            # Avoid re-reading our deterministic package private/output files as endpoint sources.
            s=str(p).replace("\\","/").lower()
            if "week4b-v2-step7-deterministic-v2" in s:
                continue
            scanned+=1
            ext=p.suffix.lower()
            r=None
            if ext==".csv":
                r=inspect_csv(p,targets,",")
            elif ext==".tsv":
                r=inspect_csv(p,targets,"\t")
            elif ext==".json":
                r=inspect_json(p,targets,False)
            elif ext in {".jsonl",".ndjson"}:
                r=inspect_json(p,targets,True)
            if r:
                results.append(r)

    # rank results by coverage then by complete endpoint schema
    def complete(r):
        s=r["schema"]
        return bool(s["subject"] and s["object"] and s["predicate"])
    results.sort(key=lambda r:(len(r["matches"]), complete(r), bool(r["schema"]["evidence"])), reverse=True)

    print("Files scanned:",scanned)
    print("\nTOP MATCHING SOURCES")
    print("="*110)
    for i,r in enumerate(results[:40],1):
        sch=r["schema"]
        cov=len(r["matches"])
        print(f"\n[{i}] {r['path']}")
        print(f"    format={r['format']} | target_matches={cov}/{len(targets)} | rows_or_records={r['rows']}")
        print(f"    subject={sch['subject']}")
        print(f"    object={sch['object']}")
        print(f"    predicate={sch['predicate']}")
        print(f"    evidence={sch['evidence']}")
        if r["sample"]:
            print("    sample:")
            for k,v in r["sample"].items():
                vv=norm(v).replace("\n"," ")
                if len(vv)>220: vv=vv[:220]+"..."
                print(f"      {k} = {vv}")

    # Union coverage of all complete sources
    complete_sources=[r for r in results if complete(r)]
    union=set()
    for r in complete_sources:
        union |= r["matches"]
    print("\nCOVERAGE SUMMARY")
    print("="*110)
    print(f"complete sources (subject+object+predicate): {len(complete_sources)}")
    print(f"union target coverage from complete sources: {len(union)}/{len(targets)}")
    missing=sorted(targets-union)
    print(f"missing after union: {len(missing)}")
    if missing:
        print("first missing IDs:")
        for x in missing[:30]:
            print(" -",x)

    if len(union)==len(targets):
        print("\nPASS: complete 378/378 endpoint coverage found across listed sources.")
    else:
        print("\nINCOMPLETE: endpoint coverage is still partial.")
        print("If coverage is partial, paste this output back. Next step will use the matching source paths and, if needed, inspect the evidence-graph export / extraction store directly.")
    print("\nREAD-ONLY: no files modified.")

if __name__=="__main__":
    main()
