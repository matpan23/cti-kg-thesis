from __future__ import annotations
import csv, json
from collections import Counter
from pathlib import Path
ALLOWED={"SAME","DIFFERENT"}
CONTENT=["predicate_a","evidence_a","predicate_b","evidence_b"]

def s(x): return str(x or "").strip()
def read(p):
    with p.open("r",encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))
def write(p,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader(); w.writerows(rows)
def validate(rows,name,n,prefix):
    if len(rows)!=n: raise SystemExit(f"{name}: expected {n}, got {len(rows)}")
    by={}
    for r in rows:
        pid=s(r.get("pair_id")); lab=s(r.get("label")).upper()
        if not pid.startswith(prefix): raise SystemExit(f"{name}: invalid pair_id {pid}")
        if pid in by: raise SystemExit(f"{name}: duplicate {pid}")
        if lab not in ALLOWED: raise SystemExit(f"{name}: invalid label {pid}={lab!r}")
        rr=dict(r); rr["label"]=lab; by[pid]=rr
    return by
def calc(A,B):
    if set(A)!=set(B): raise SystemExit("A/B pair universes differ")
    for pid in A:
        for f in CONTENT:
            if s(A[pid].get(f))!=s(B[pid].get(f)):
                raise SystemExit(f"Blind content mismatch {pid} {f}")
    ids=sorted(A)
    la=[A[p]["label"] for p in ids]; lb=[B[p]["label"] for p in ids]; n=len(ids)
    ca,cb=Counter(la),Counter(lb)
    agree=sum(x==y for x,y in zip(la,lb)); po=agree/n
    pe=sum((ca[x]/n)*(cb[x]/n) for x in ALLOWED)
    k=(po-pe)/(1-pe) if pe<1 else (1.0 if po==1 else 0.0)
    pairs=[]; dis=[]
    fields=["pair_id"]+CONTENT+["label_A","label_B","notes_A","notes_B","agreement","agreed_label"]
    for pid in ids:
        row={
            "pair_id":pid,
            **{f:A[pid][f] for f in CONTENT},
            "label_A":A[pid]["label"],"label_B":B[pid]["label"],
            "notes_A":s(A[pid].get("notes")),"notes_B":s(B[pid].get("notes")),
            "agreement":"AGREE" if A[pid]["label"]==B[pid]["label"] else "DISAGREE",
            "agreed_label":A[pid]["label"] if A[pid]["label"]==B[pid]["label"] else ""
        }
        pairs.append(row)
        if row["agreement"]=="DISAGREE":
            dis.append({**row,"arbitration_label":"","arbitration_notes":""})
    return ca,cb,agree,po,pe,k,pairs,dis,fields
