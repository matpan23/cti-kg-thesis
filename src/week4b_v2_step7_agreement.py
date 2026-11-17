from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
from typing import Any
PATCH_VERSION='week4b-v2-step7-v1-20261117'
PROTOCOL_VERSION='week4b-v2-step7'
ALLOWED_LABELS={'SAME','DIFFERENT'}
BASE_FIELDS=['pair_id','predicate_a','evidence_a','predicate_b','evidence_b']
ARBITRATION_FIELDS=BASE_FIELDS+['label_A','label_B','notes_A','notes_B','arbitration_label','arbitration_notes']
def s(v:Any)->str:return str(v or '').strip()
def read_csv(path:Path):
    if not path.exists(): raise SystemExit(f'Input not found: {path}')
    with path.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write_csv(path,rows,fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def validate_annotation(rows,name,expected_pairs=300):
    if not rows: raise SystemExit(f'Annotator {name}: empty CSV.')
    req=set(BASE_FIELDS+['label','notes']);missing=req-set(rows[0])
    if missing: raise SystemExit(f'Annotator {name}: missing columns {sorted(missing)}')
    if len(rows)!=expected_pairs: raise SystemExit(f'Annotator {name}: expected {expected_pairs} rows, found {len(rows)}')
    by={};bad=[]
    for r in rows:
        pid=s(r['pair_id'])
        if not pid: raise SystemExit(f'Annotator {name}: empty pair_id')
        if pid in by: raise SystemExit(f'Annotator {name}: duplicate pair_id {pid}')
        lab=s(r['label']).upper()
        if lab not in ALLOWED_LABELS: bad.append((pid,lab))
        rr=dict(r);rr['label']=lab;by[pid]=rr
    if bad: raise SystemExit(f'Annotator {name}: invalid labels {bad[:10]}')
    expected={f'P{i:04d}' for i in range(1,expected_pairs+1)}
    if set(by)!=expected: raise SystemExit(f'Annotator {name}: pair_id universe mismatch')
    return by
def validate_pair_content(a,b):
    if set(a)!=set(b): raise SystemExit('Annotator A/B pair_id universes differ.')
    mm=[]
    for pid in sorted(a):
        for field in BASE_FIELDS[1:]:
            if s(a[pid].get(field))!=s(b[pid].get(field)): mm.append((pid,field))
    if mm: raise SystemExit(f'Annotator files differ in blind content: {mm[:10]}')
def cohens_kappa(la,lb):
    if len(la)!=len(lb) or not la: raise ValueError('Bad label vectors')
    n=len(la);agree=sum(x==y for x,y in zip(la,lb));po=agree/n;ca=Counter(la);cb=Counter(lb)
    pe=sum((ca[x]/n)*(cb[x]/n) for x in sorted(ALLOWED_LABELS))
    k=1.0 if abs(1-pe)<1e-15 and po==1 else (0.0 if abs(1-pe)<1e-15 else (po-pe)/(1-pe))
    return {'n':n,'observed_agreement':po,'expected_agreement':pe,'kappa':k}
def single_preflight(path,name):
    by=validate_annotation(read_csv(path),name);c=Counter(r['label'] for r in by.values());notes=sum(bool(s(r.get('notes'))) for r in by.values())
    print(f"PASS {name} | rows={len(by)} | SAME={c['SAME']} | DIFFERENT={c['DIFFERENT']} | notes={notes}");return 0
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--annotator-a',type=Path);ap.add_argument('--annotator-b',type=Path);ap.add_argument('--output-dir',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step7/agreement'));ap.add_argument('--single-file',type=Path);ap.add_argument('--single-name',default='B');args=ap.parse_args()
    if args.single_file:return single_preflight(args.single_file,args.single_name)
    if not args.annotator_a or not args.annotator_b: raise SystemExit('Provide --annotator-a and --annotator-b, or --single-file.')
    a=validate_annotation(read_csv(args.annotator_a),'A');b=validate_annotation(read_csv(args.annotator_b),'B');validate_pair_content(a,b)
    ids=sorted(a);la=[a[i]['label'] for i in ids];lb=[b[i]['label'] for i in ids];st=cohens_kappa(la,lb)
    cont={'A_SAME_B_SAME':0,'A_SAME_B_DIFFERENT':0,'A_DIFFERENT_B_SAME':0,'A_DIFFERENT_B_DIFFERENT':0};pairs=[];dis=[]
    for pid in ids:
        xa,xb=a[pid]['label'],b[pid]['label'];cont[f'A_{xa}_B_{xb}']+=1;ok=xa==xb
        row={'pair_id':pid,'predicate_a':a[pid]['predicate_a'],'evidence_a':a[pid]['evidence_a'],'predicate_b':a[pid]['predicate_b'],'evidence_b':a[pid]['evidence_b'],'label_A':xa,'label_B':xb,'notes_A':s(a[pid].get('notes')),'notes_B':s(b[pid].get('notes')),'agreement':'AGREE' if ok else 'DISAGREE','agreed_label':xa if ok else ''};pairs.append(row)
        if not ok: dis.append({**{k:row.get(k,'') for k in ARBITRATION_FIELDS},'arbitration_label':'','arbitration_notes':''})
    ca,cb=Counter(la),Counter(lb);gate=st['kappa']>=0.70
    metrics={'protocol_version':PROTOCOL_VERSION,'patch_version':PATCH_VERSION,'complete_agreement_stage':True,'n_pairs':len(ids),'annotator_A':dict(ca),'annotator_B':dict(cb),'agreement':{'n_agree':len(ids)-len(dis),'n_disagree':len(dis),'observed_agreement':round(st['observed_agreement'],9),'expected_agreement':round(st['expected_agreement'],9),'cohens_kappa':round(st['kappa'],9),'threshold':0.70,'passes_threshold':gate,'contingency':cont},'arbitration':{'required':bool(dis),'n_pairs_to_arbitrate':len(dis),'rule':'Arbitrate only disagreements, and only after Cohen kappa has been computed.','allowed_labels':['SAME','DIFFERENT']},'blindness':{'private_system_key_used':False,'fused_nonfused_status_visible':False}}
    args.output_dir.mkdir(parents=True,exist_ok=True);write_csv(args.output_dir/'pairwise_agreement.csv',pairs,BASE_FIELDS+['label_A','label_B','notes_A','notes_B','agreement','agreed_label']);write_csv(args.output_dir/'disagreements_for_arbitration.csv',dis,ARBITRATION_FIELDS);(args.output_dir/'metrics_step7_agreement.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"PASS | pairs={len(ids)} | agree={metrics['agreement']['n_agree']} | disagree={len(dis)} | kappa={st['kappa']:.6f} | threshold=0.70 | gate={'PASS' if gate else 'FAIL'}");print(f"LABELS | A SAME={ca['SAME']} DIFFERENT={ca['DIFFERENT']} | B SAME={cb['SAME']} DIFFERENT={cb['DIFFERENT']}");print(f"ARBITRATE: {args.output_dir/'disagreements_for_arbitration.csv'}");print('PRIVATE KEY NOT USED.');return 0
if __name__=='__main__':raise SystemExit(main())
