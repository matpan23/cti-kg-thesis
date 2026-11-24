from __future__ import annotations
import csv, json, sys
from pathlib import Path
from typing import Any

BASE = Path("outputs/week4/week4b")
PRIVATE_KEYS = [
    BASE / "week4b-v2-step7-deterministic-v2/calibration/private/system_key_PRIVATE.csv",
    BASE / "week4b-v2-step7-deterministic-v2/evaluation/private/system_key_PRIVATE.csv",
]

ID_NAMES = {
    "assertion_id","id","edge_id","relation_id","triple_id","assertionid"
}
SUBJECT_NAMES = {
    "subject","subject_text","subject_raw","subject_surface","subject_name",
    "subject_entity","source","source_text","source_entity"
}
OBJECT_NAMES = {
    "object","object_text","object_raw","object_surface","object_name",
    "object_entity","target","target_text","target_entity"
}
PRED_NAMES = {"predicate","predicate_raw","relation","relation_raw","relation_text"}
EVID_NAMES = {"evidence","evidence_text","sentence","source_sentence","context","text"}

def norm(s: Any) -> str:
    return str(s or "").strip()

def lower_keys(d: dict) -> dict:
    return {str(k).strip().lower(): v for k,v in d.items()}

def key_hits(keys, names):
    return sorted(set(keys) & names)

def load_target_assertion_ids():
    ids=set()
    missing=[]
    for p in PRIVATE_KEYS:
        if not p.exists():
            missing.append(str(p))
            continue
        with p.open("r",encoding="utf-8-sig",newline="") as f:
            rows=list(csv.DictReader(f))
        for r in rows:
            for col in ("assertion_id_a","assertion_id_b"):
                if norm(r.get(col)):
                    ids.add(norm(r[col]))
    return ids,missing

def inspect_csv(path: Path, targets:set[str]):
    try:
        with path.open("r",encoding="utf-8-sig",newline="",errors="replace") as f:
            reader=csv.DictReader(f)
            fields=[str(x).strip() for x in (reader.fieldnames or [])]
            low=[x.lower() for x in fields]
            idcols=[fields[i] for i,x in enumerate(low) if x in ID_NAMES]
            sub=key_hits(low,SUBJECT_NAMES)
            obj=key_hits(low,OBJECT_NAMES)
            pred=key_hits(low,PRED_NAMES)
            evid=key_hits(low,EVID_NAMES)
            matches=0
            sample_match=None
            rows_checked=0
            if idcols:
                for r in reader:
                    rows_checked += 1
                    vals={norm(r.get(c)) for c in idcols}
                    if targets & vals:
                        matches += 1
                        if sample_match is None:
                            sample_match={k:r.get(k) for k in fields if k.lower() in (ID_NAMES|SUBJECT_NAMES|OBJECT_NAMES|PRED_NAMES|EVID_NAMES)}
            score = matches*1000 + (1 if sub else 0)*50 + (1 if obj else 0)*50 + (1 if pred else 0)*10 + (1 if idcols else 0)*20
            if score:
                return {
                    "path":str(path),"format":"csv","fields":fields,
                    "idcols":idcols,"subject_cols":sub,"object_cols":obj,"predicate_cols":pred,"evidence_cols":evid,
                    "target_id_matches":matches,"rows_checked":rows_checked,"score":score,"sample_match":sample_match
                }
    except Exception:
        return None

def iter_json_records(obj):
    if isinstance(obj,list):
        for x in obj:
            if isinstance(x,dict):
                yield x
    elif isinstance(obj,dict):
        yield obj
        for v in obj.values():
            if isinstance(v,list):
                for x in v:
                    if isinstance(x,dict):
                        yield x

def inspect_json(path:Path,targets:set[str],jsonl=False):
    try:
        records=[]
        if jsonl:
            with path.open("r",encoding="utf-8-sig",errors="replace") as f:
                for i,line in enumerate(f):
                    if i>50000: break
                    line=line.strip()
                    if not line: continue
                    try:
                        o=json.loads(line)
                    except Exception:
                        continue
                    if isinstance(o,dict):
                        records.append(o)
        else:
            if path.stat().st_size > 100_000_000:
                return None
            obj=json.loads(path.read_text(encoding="utf-8-sig",errors="replace"))
            records=list(iter_json_records(obj))
        if not records:
            return None
        fields=set()
        for r in records[:200]:
            fields.update(str(k).strip() for k in r)
        low={x.lower() for x in fields}
        idcols=sorted(x for x in fields if x.lower() in ID_NAMES)
        sub=key_hits(low,SUBJECT_NAMES); objcols=key_hits(low,OBJECT_NAMES)
        pred=key_hits(low,PRED_NAMES); evid=key_hits(low,EVID_NAMES)
        matches=0; sample_match=None
        if idcols:
            for r in records:
                vals={norm(r.get(c)) for c in idcols}
                if targets & vals:
                    matches += 1
                    if sample_match is None:
                        sample_match={k:v for k,v in r.items() if str(k).lower() in (ID_NAMES|SUBJECT_NAMES|OBJECT_NAMES|PRED_NAMES|EVID_NAMES)}
        score=matches*1000 + (1 if sub else 0)*50 + (1 if objcols else 0)*50 + (1 if pred else 0)*10 + (1 if idcols else 0)*20
        if score:
            return {
                "path":str(path),"format":"jsonl" if jsonl else "json","fields":sorted(fields),
                "idcols":idcols,"subject_cols":sub,"object_cols":objcols,"predicate_cols":pred,"evidence_cols":evid,
                "target_id_matches":matches,"rows_checked":len(records),"score":score,"sample_match":sample_match
            }
    except Exception:
        return None

def main():
    targets,missing=load_target_assertion_ids()
    print("WEEK4B ENDPOINT SOURCE DIAGNOSTIC")
    print("="*100)
    print(f"target assertion IDs from current calibration/evaluation private keys: {len(targets)}")
    if missing:
        print("WARNING missing private keys:")
        for x in missing: print(" -",x)
    if not BASE.exists():
        raise SystemExit(f"ERROR missing {BASE}")

    found=[]
    files=list(BASE.rglob("*"))
    for p in files:
        if not p.is_file():
            continue
        suffix=p.suffix.lower()
        r=None
        if suffix==".csv":
            r=inspect_csv(p,targets)
        elif suffix==".json":
            r=inspect_json(p,targets,False)
        elif suffix in {".jsonl",".ndjson"}:
            r=inspect_json(p,targets,True)
        if r:
            found.append(r)

    found.sort(key=lambda x:(x["target_id_matches"], bool(x["subject_cols"]) and bool(x["object_cols"]), x["score"]),reverse=True)

    print("\nTOP CANDIDATE SOURCES")
    print("="*100)
    for i,r in enumerate(found[:20],1):
        print(f"\n[{i}] {r['path']}")
        print(f"    format={r['format']} | target_id_matches={r['target_id_matches']} | rows_checked={r['rows_checked']}")
        print(f"    id={r['idcols']}")
        print(f"    subject={r['subject_cols']}")
        print(f"    object={r['object_cols']}")
        print(f"    predicate={r['predicate_cols']}")
        print(f"    evidence={r['evidence_cols']}")
        if r["sample_match"]:
            print("    sample matching row:")
            for k,v in r["sample_match"].items():
                vv=norm(v).replace("\n"," ")
                if len(vv)>240: vv=vv[:240]+"..."
                print(f"      {k} = {vv}")

    endpoint_sources=[r for r in found if r["target_id_matches"]>0 and r["subject_cols"] and r["object_cols"]]
    print("\nSUMMARY")
    print("="*100)
    if endpoint_sources:
        best=endpoint_sources[0]
        print("PASS: found at least one source containing matching assertion IDs plus subject/object.")
        print("BEST_SOURCE:",best["path"])
        print("MATCHES:",best["target_id_matches"])
        print("ID_COLS:",",".join(best["idcols"]))
        print("SUBJECT_COLS:",",".join(best["subject_cols"]))
        print("OBJECT_COLS:",",".join(best["object_cols"]))
    else:
        print("NO_COMPLETE_ENDPOINT_SOURCE_FOUND in outputs/week4/week4b.")
        print("Paste this output back; next step will inspect the upstream Week3/evidence-graph outputs.")
    print("\nREAD-ONLY: no files modified.")

if __name__=="__main__":
    main()
