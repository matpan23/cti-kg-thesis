from __future__ import annotations
import argparse,csv,json,math
from collections import Counter,defaultdict
from pathlib import Path
from typing import Any
PATCH_VERSION='week4b-v2-step7-v1-20261117';PROTOCOL_VERSION='week4b-v2-step7';ALLOWED_LABELS={'SAME','DIFFERENT'};PAIR_TYPES={'FUSED','NEAR_NONFUSED'}
def s(v:Any)->str:return str(v or '').strip()
def read_csv(path:Path):
    if not path.exists(): raise SystemExit(f'Input not found: {path}')
    with path.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write_csv(path,rows,fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def wilson_interval(successes,n,z=1.959963984540054):
    if n<=0: raise ValueError('n must be >0')
    p=successes/n;den=1+z*z/n;centre=p+z*z/(2*n);adj=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n));return max(0,(centre-adj)/den),min(1,(centre+adj)/den)
def validate_agreement(rows):
    req={'pair_id','predicate_a','evidence_a','predicate_b','evidence_b','label_A','label_B','agreement','agreed_label'}
    if not rows or req-set(rows[0]): raise SystemExit('Invalid pairwise_agreement.csv')
    if len(rows)!=300: raise SystemExit(f'Expected 300 agreement rows; found {len(rows)}')
    by={}
    for r in rows:
        pid=s(r['pair_id']);la=s(r['label_A']).upper();lb=s(r['label_B']).upper()
        if pid in by or la not in ALLOWED_LABELS or lb not in ALLOWED_LABELS: raise SystemExit(f'Invalid agreement row {pid}')
        exp='AGREE' if la==lb else 'DISAGREE'
        if s(r['agreement']).upper()!=exp: raise SystemExit(f'Agreement flag inconsistent at {pid}')
        if la==lb and s(r['agreed_label']).upper()!=la: raise SystemExit(f'agreed_label inconsistent at {pid}')
        if la!=lb and s(r['agreed_label']): raise SystemExit(f'Disagreement {pid} must have blank agreed_label')
        by[pid]=r
    return by
def validate_arbitration(rows,ids):
    if not ids:return {}
    if not rows: raise SystemExit('Arbitration file empty.')
    req={'pair_id','arbitration_label','arbitration_notes'}
    if req-set(rows[0]): raise SystemExit('Arbitration file missing fields.')
    by={}
    for r in rows:
        pid=s(r['pair_id']);lab=s(r['arbitration_label']).upper()
        if pid in by or lab not in ALLOWED_LABELS: raise SystemExit(f'Invalid/missing arbitration label at {pid}')
        by[pid]=r
    if set(by)!=ids: raise SystemExit('Arbitration pair universe mismatch.')
    return by
def validate_key(rows):
    req={'pair_id','system_pair_type','predicate_a','predicate_b','norm_key_a','norm_key_b','canonical_id_a','canonical_id_b','canonical_name_a','canonical_name_b'}
    if not rows or req-set(rows[0]): raise SystemExit('Invalid private key.')
    if len(rows)!=300: raise SystemExit(f'Private key must have 300 rows; found {len(rows)}')
    by={};c=Counter()
    for r in rows:
        pid=s(r['pair_id']);typ=s(r['system_pair_type']).upper()
        if pid in by or typ not in PAIR_TYPES: raise SystemExit(f'Invalid private key row {pid}')
        rr=dict(r);rr['system_pair_type']=typ;by[pid]=rr;c[typ]+=1
    if c['FUSED']!=200 or c['NEAR_NONFUSED']!=100: raise SystemExit(f"Private key composition mismatch: {c}")
    return by
def metric(label_map,key):
    fused=[p for p,r in key.items() if r['system_pair_type']=='FUSED'];near=[p for p,r in key.items() if r['system_pair_type']=='NEAR_NONFUSED'];fs=sum(label_map[p]=='SAME' for p in fused);ns=sum(label_map[p]=='SAME' for p in near);lo,hi=wilson_interval(fs,len(fused));est=fs/len(fused)
    return {'fusion_precision':{'same':fs,'n_fused':len(fused),'estimate':est,'ci95_method':'Wilson score interval','ci95_low':lo,'ci95_high':hi,'threshold':0.85,'passes_threshold':est>=0.85},'missed_fusion_rate':{'same':ns,'n_near_nonfused':len(near),'estimate':ns/len(near),'threshold':None}}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--agreement-csv',type=Path,required=True);ap.add_argument('--agreement-metrics',type=Path,required=True);ap.add_argument('--arbitration-csv',type=Path,required=True);ap.add_argument('--private-key',type=Path,required=True);ap.add_argument('--output-dir',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step7/final'));args=ap.parse_args()
    agr=validate_agreement(read_csv(args.agreement_csv));am=json.loads(args.agreement_metrics.read_text(encoding='utf-8'));k=float(am['agreement']['cohens_kappa']);kg=bool(am['agreement']['passes_threshold']);dids={p for p,r in agr.items() if s(r['agreement']).upper()=='DISAGREE'};arb=validate_arbitration(read_csv(args.arbitration_csv),dids);key=validate_key(read_csv(args.private_key))
    if set(agr)!=set(key): raise SystemExit('Agreement/private key pair_id universes differ.')
    for pid,r in agr.items():
        if s(r['predicate_a'])!=s(key[pid]['predicate_a']) or s(r['predicate_b'])!=s(key[pid]['predicate_b']): raise SystemExit(f'Predicate mismatch at {pid}')
    lf={};la={};lb={};rows=[]
    for pid in sorted(agr):
        r=agr[pid];a=s(r['label_A']).upper();b=s(r['label_B']).upper();la[pid]=a;lb[pid]=b
        if a==b: final=a;src='AGREEMENT';an=''
        else: final=s(arb[pid]['arbitration_label']).upper();src='ARBITRATION';an=s(arb[pid].get('arbitration_notes'))
        lf[pid]=final;kr=key[pid];rows.append({'pair_id':pid,'predicate_a':r['predicate_a'],'evidence_a':r['evidence_a'],'predicate_b':r['predicate_b'],'evidence_b':r['evidence_b'],'label_A':a,'label_B':b,'final_label':final,'final_label_source':src,'arbitration_notes':an,'system_pair_type':kr['system_pair_type'],'norm_key_a':kr['norm_key_a'],'norm_key_b':kr['norm_key_b'],'canonical_id_a':kr['canonical_id_a'],'canonical_id_b':kr['canonical_id_b'],'canonical_name_a':kr['canonical_name_a'],'canonical_name_b':kr['canonical_name_b'],'definition_cosine_similarity':kr.get('definition_cosine_similarity','')})
    official=metric(lf,key);da=metric(la,key);db=metric(lb,key);fe=[r for r in rows if r['system_pair_type']=='FUSED' and r['final_label']=='DIFFERENT'];miss=[r for r in rows if r['system_pair_type']=='NEAR_NONFUSED' and r['final_label']=='SAME'];errors=defaultdict(int)
    for r in fe:
        if r['canonical_id_a']!=r['canonical_id_b']: raise SystemExit(f"FUSED pair has different canonicals: {r['pair_id']}")
        errors[r['canonical_id_a']]+=1
    repairs=[{'canonical_id':cid,'n_erroneous_fused_pairs':n} for cid,n in sorted(errors.items(),key=lambda x:(-x[1],x[0]))];rerun=official['fusion_precision']['estimate']<0.85
    metrics={'protocol_version':PROTOCOL_VERSION,'patch_version':PATCH_VERSION,'complete':True,'agreement':{'cohens_kappa':k,'threshold':0.70,'passes_threshold':kg,'n_disagreements_arbitrated':len(dids)},'official_arbitrated':official,'diagnostic_pre_arbitration':{'annotator_A_only':da,'annotator_B_only':db},'error_sets':{'erroneous_fused_pairs':len(fe),'missed_fusion_pairs':len(miss),'canonical_clusters_with_fusion_errors':len(errors)},'decision_rule':{'if_fusion_precision_below_0_85':'Rerun Step 4 once, only on canonical clusters containing validated fusion errors; then close and report both numbers.','rerun_step4_required':rerun,'repair_scope_canonical_ids':[r['canonical_id'] for r in repairs]},'ci_method_fixed_before_results':'Wilson score interval, 95%'}
    args.output_dir.mkdir(parents=True,exist_ok=True);fields=list(rows[0]);write_csv(args.output_dir/'final_labels_with_system_key.csv',rows,fields);write_csv(args.output_dir/'fusion_errors_for_repair.csv',fe,fields);write_csv(args.output_dir/'missed_fusions_for_review.csv',miss,fields);write_csv(args.output_dir/'repair_scope_by_canonical.csv',repairs,['canonical_id','n_erroneous_fused_pairs']);(args.output_dir/'metrics_step7_final.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    fp=official['fusion_precision'];mf=official['missed_fusion_rate'];print(f"PASS FINAL | kappa={k:.6f} ({'PASS' if kg else 'FAIL'}) | fusion_precision={fp['estimate']:.6f} CI95=[{fp['ci95_low']:.6f},{fp['ci95_high']:.6f}] ({'PASS' if fp['passes_threshold'] else 'FAIL'}) | missed_fusion_rate={mf['estimate']:.6f}");print(f"ERROR SETS | fused_errors={len(fe)} | missed={len(miss)} | repair_clusters={len(errors)}");print('STEP4 RERUN: '+('REQUIRED ONCE, ERROR CLUSTERS ONLY' if rerun else 'NOT REQUIRED'));print(f'RESULTS: {args.output_dir.resolve()}');return 0
if __name__=='__main__':raise SystemExit(main())
