from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path

PATCH_VERSION="week4b-v2-step7-separate-precision-v1-20261117"
ALLOWED={'SAME','DIFFERENT'}
FIELDS=['pair_id','predicate_a','evidence_a','predicate_b','evidence_b']
def s(x):return str(x or '').strip()
def read(p):
    with p.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def validate(rows,name,n=200):
    if len(rows)!=n:raise SystemExit(f'{name}: expected {n}, got {len(rows)}')
    by={}
    for r in rows:
        pid=s(r['pair_id']); lab=s(r['label']).upper()
        if not pid.startswith('D'):raise SystemExit(f'{name}: invalid pair_id {pid}')
        if pid in by:raise SystemExit(f'{name}: duplicate {pid}')
        if lab not in ALLOWED:raise SystemExit(f'{name}: invalid label {pid}={lab!r}')
        r=dict(r);r['label']=lab;by[pid]=r
    return by
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--annotator-a',type=Path,required=True);ap.add_argument('--annotator-b',type=Path,required=True);ap.add_argument('--output-dir',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step7-deterministic-agreement'));a=ap.parse_args()
    A=validate(read(a.annotator_a),'A');B=validate(read(a.annotator_b),'B')
    if set(A)!=set(B):raise SystemExit('A/B pair universes differ')
    for pid in A:
        for f in FIELDS[1:]:
            if s(A[pid][f])!=s(B[pid][f]):raise SystemExit(f'Blind content mismatch {pid} {f}')
    ids=sorted(A); la=[A[p]['label'] for p in ids];lb=[B[p]['label'] for p in ids];n=len(ids)
    ca,cb=Counter(la),Counter(lb);agree=sum(x==y for x,y in zip(la,lb));po=agree/n;pe=sum((ca[x]/n)*(cb[x]/n) for x in ALLOWED);k=(po-pe)/(1-pe) if pe<1 else 1.0
    pairs=[];dis=[]
    for pid in ids:
        row={**{f:A[pid][f] for f in FIELDS},'label_A':A[pid]['label'],'label_B':B[pid]['label'],'notes_A':s(A[pid].get('notes')),'notes_B':s(B[pid].get('notes')),'agreement':'AGREE' if A[pid]['label']==B[pid]['label'] else 'DISAGREE','agreed_label':A[pid]['label'] if A[pid]['label']==B[pid]['label'] else ''}
        pairs.append(row)
        if row['agreement']=='DISAGREE':dis.append({**row,'arbitration_label':'','arbitration_notes':''})
    out=a.output_dir
    fields=FIELDS+['label_A','label_B','notes_A','notes_B','agreement','agreed_label']
    write(out/'pairwise_agreement.csv',pairs,fields);write(out/'disagreements_for_arbitration.csv',dis,fields+['arbitration_label','arbitration_notes'])
    m={'patch_version':PATCH_VERSION,'n_pairs':n,'A':dict(ca),'B':dict(cb),'agreement':{'n_agree':agree,'n_disagree':n-agree,'observed_agreement':po,'expected_agreement':pe,'cohens_kappa':k,'threshold':0.70,'passes_threshold':k>=0.70},'private_key_used':False}
    out.mkdir(parents=True,exist_ok=True);(out/'metrics_deterministic_agreement.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
    print(f'PASS | pairs={n} | agree={agree} | disagree={n-agree} | kappa={k:.6f} | gate={"PASS" if k>=0.70 else "FAIL"}')
if __name__=='__main__':main()
