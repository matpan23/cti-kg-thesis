from __future__ import annotations
import argparse,json
from pathlib import Path
from collections import defaultdict
from week4b_v2_step4_repair_common import *
DEFAULT_CONFIG=Path('configs/week4b_v2_step4_targeted_repair.json')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',type=Path,default=DEFAULT_CONFIG);ap.add_argument('--check-only',action='store_true');a=ap.parse_args()
    cfg=read_json(a.config);p=cfg['paths'];exp=cfg['expected']
    register=read_csv(Path(p['canonical_register_validated']));defs=read_csv(Path(p['definitions_validated']));labels=read_csv(Path(p['final_labels_with_system_key']));scope=read_csv(Path(p['repair_scope_by_canonical']))
    reg={s(r['canonical_id']):r for r in register};dby={s(r['norm_key']):r for r in defs};target=[s(r['canonical_id']) for r in scope]
    if len(target)!=exp['repair_clusters'] or len(set(target))!=len(target):raise SystemExit(f"Repair scope mismatch: expected {exp['repair_clusters']} unique IDs, got {len(target)}")
    bad=[r for r in labels if s(r.get('system_pair_type')).upper()=='FUSED' and s(r.get('final_label')).upper()=='DIFFERENT']
    if len(bad)!=exp['erroneous_fused_pairs']:raise SystemExit(f"Expected {exp['erroneous_fused_pairs']} erroneous fused pairs, got {len(bad)}")
    if set(target)!={s(r['canonical_id_a']) for r in bad}:raise SystemExit('Repair scope != error-bearing canonical set')
    cons=defaultdict(list);tset=set(target)
    for r in labels:
        if s(r.get('system_pair_type')).upper()!='FUSED':continue
        ca,cb=s(r.get('canonical_id_a')),s(r.get('canonical_id_b'))
        if ca!=cb or ca not in tset:continue
        lab=s(r.get('final_label')).upper()
        if lab not in {'SAME','DIFFERENT'}:raise SystemExit(f"Bad final label {lab}")
        cons[ca].append({'pair_id':s(r['pair_id']),'a':s(r['norm_key_a']),'b':s(r['norm_key_b']),'label':lab})
    queue=[];members_csv=[]
    for cid in sorted(target,key=lambda x:cnum(x) or 999999):
        rr=reg[cid];members=parse_members(rr['member_norm_keys'])
        if len(members)<2:raise SystemExit(f'{cid} has <2 members')
        details=[]
        for k in members:
            d=dby.get(k)
            if not d:raise SystemExit(f'Missing validated definition for {k}')
            item={'norm_key':k,'rank':int(d['rank']),'n_assertions':int(d['n_assertions']),'definition':s(d['definition']),'subject_role':s(d['subject_role']),'object_role':s(d['object_role']),'example_1':s(d.get('example_1_evidence_text')),'example_2':s(d.get('example_2_evidence_text')),'example_3':s(d.get('example_3_evidence_text'))};details.append(item)
            members_csv.append({'canonical_id':cid,'canonical_name':s(rr['name']),'founder_norm_key':s(rr['founder_norm_key']),**{k:item[k] for k in ['norm_key','rank','n_assertions','definition','subject_role','object_role']}})
        if not any(x['label']=='DIFFERENT' for x in cons[cid]):raise SystemExit(f'{cid} lacks DIFFERENT constraint')
        queue.append({'canonical_id':cid,'canonical_name':s(rr['name']),'canonical_definition':s(rr['definition']),'canonical_subject_role':s(rr['subject_role']),'canonical_object_role':s(rr['object_role']),'founder_norm_key':s(rr['founder_norm_key']),'n_members':len(members),'n_assertions_covered':int(rr['n_assertions_covered']),'members':details,'constraints':cons[cid]})
    ncon=sum(len(q['constraints']) for q in queue);ndiff=sum(c['label']=='DIFFERENT' for q in queue for c in q['constraints']);nsame=ncon-ndiff
    if a.check_only:
        print(f'PASS CHECK | repair_clusters={len(queue)} | erroneous_fused_pairs={len(bad)} | SAME_constraints={nsame} | DIFFERENT_constraints={ndiff}');return 0
    out=Path(p['prepare_output_dir']);out.mkdir(parents=True,exist_ok=True)
    with (out/'repair_cluster_queue.jsonl').open('w',encoding='utf-8') as f:
        for q in queue:f.write(json.dumps(q,ensure_ascii=False)+'\n')
    write_csv(out/'repair_members.csv',members_csv,['canonical_id','canonical_name','founder_norm_key','norm_key','rank','n_assertions','definition','subject_role','object_role'])
    rows=[{'canonical_id':cid,**c} for cid in target for c in cons[cid]];write_csv(out/'repair_constraints.csv',rows,['canonical_id','pair_id','a','b','label'])
    write_json(out/'prepare_summary.json',{'protocol_version':PROTOCOL_VERSION,'patch_version':PATCH_VERSION,'repair_clusters':len(queue),'erroneous_fused_pairs':len(bad),'hard_same_constraints':nsame,'hard_different_constraints':ndiff,'policy':{'only_error_bearing_canonicals':True,'original_outputs_preserved':True,'postrepair_precision_requires_fresh_blind_sample':True}})
    print(f'PASS PREPARE | repair_clusters={len(queue)} | SAME_constraints={nsame} | DIFFERENT_constraints={ndiff}');print(f'RESULTS: {out.resolve()}');return 0
if __name__=='__main__':raise SystemExit(main())
