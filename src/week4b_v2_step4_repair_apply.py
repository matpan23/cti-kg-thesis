from __future__ import annotations
import argparse,json
from pathlib import Path
from week4b_v2_step4_repair_common import *
DEFAULT_CONFIG=Path('configs/week4b_v2_step4_targeted_repair.json')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',type=Path,default=DEFAULT_CONFIG);ap.add_argument('--check-only',action='store_true');a=ap.parse_args();cfg=read_json(a.config);p=cfg['paths']
    register=read_csv(Path(p['canonical_register_validated']));mapping=read_csv(Path(p['raw_to_canonical_validated']));defs=read_csv(Path(p['definitions_validated']));dby={s(r['norm_key']):r for r in defs};regby={s(r['canonical_id']):dict(r) for r in register}
    qp=Path(p['prepare_output_dir'])/'repair_cluster_queue.jsonl';dp=Path(p['decision_output_dir'])/'repair_partition_decisions.jsonl'
    if not(qp.exists() and dp.exists()):raise SystemExit('Run prepare and LLM repair first')
    queue={x['canonical_id']:x for x in (json.loads(l) for l in qp.read_text(encoding='utf-8').splitlines() if l.strip())};dec={x['canonical_id']:x for x in (json.loads(l) for l in dp.read_text(encoding='utf-8').splitlines() if l.strip())}
    if set(queue)!=set(dec):raise SystemExit('Prepared/decision cluster sets differ')
    target=set(queue);nums=[cnum(r['canonical_id']) for r in register if cnum(r['canonical_id']) is not None];nextid=max(nums)+1;used={s(r['name']) for r in register};m2new={};newrows=[];audit=[]
    for cid in sorted(target,key=lambda x:cnum(x) or 999999):
        old=regby[cid];groups=dec[cid]['partition']['groups'];members0=set(parse_members(old['member_norm_keys']));flat=[k for g in groups for k in g['members']]
        if len(flat)!=len(set(flat)) or set(flat)!=members0:raise SystemExit(f'Bad partition coverage {cid}')
        founder=s(old['founder_norm_key']);keep=next((i for i,g in enumerate(groups) if founder in g['members']),None)
        if keep is None:raise SystemExit(f'Founder missing in {cid}')
        counts=[sum(int(dby[k]['n_assertions']) for k in g['members']) for g in groups]
        if sum(counts)!=int(old['n_assertions_covered']):raise SystemExit(f'Assertion mismatch {cid}')
        for i,g in enumerate(groups):
            mem=list(g['members']);rep=min(mem,key=lambda k:(-int(dby[k]['n_assertions']),int(dby[k]['rank']),k))
            if i==keep:
                ncid=cid;nname=s(old['name']);nr=dict(old);nr.update({'n_members':str(len(mem)),'n_assertions_covered':str(counts[i]),'scope':'HEAD_REPAIRED_KEEP_ID','candidate_eligible':'False','member_norm_keys':' || '.join(mem)});regby[cid]=nr
            else:
                ncid=f'C{nextid:04d}';nextid+=1;nname=unique_name(rep,used);d=dby[rep];newrows.append({'canonical_id':ncid,'name':nname,'definition':s(d['definition']),'subject_role':s(d['subject_role']),'object_role':s(d['object_role']),'n_members':str(len(mem)),'n_assertions_covered':str(counts[i]),'scope':'HEAD_REPAIR_CANONICAL','candidate_eligible':'False','founder_norm_key':rep,'member_norm_keys':' || '.join(mem)})
            for k in mem:
                if k in m2new:raise SystemExit(f'Duplicate member {k}')
                m2new[k]=(ncid,nname)
            audit.append({'original_canonical_id':cid,'original_canonical_name':s(old['name']),'new_canonical_id':ncid,'new_canonical_name':nname,'group_index':i+1,'keeps_original_id':str(i==keep),'n_members':len(mem),'n_assertions_covered':counts[i],'representative_norm_key':rep,'member_norm_keys':' || '.join(mem),'reason':g['reason']})
    repaired=[];touched=0
    for r in mapping:
        rr=dict(r);k=s(rr['norm_key'])
        if k in m2new:
            if s(rr['canonical_id']) not in target:raise SystemExit(f'Unexpected source canonical for {k}')
            rr['canonical_id'],rr['canonical_name']=m2new[k];rr['qa_status']=(s(rr.get('qa_status'))+'|' if s(rr.get('qa_status')) else '')+'STEP4_TARGETED_REPAIR';touched+=1
        repaired.append(rr)
    outreg=[regby[s(r['canonical_id'])] if s(r['canonical_id']) in target else dict(r) for r in register]+newrows
    if a.check_only:print(f'PASS CHECK | repaired_clusters={len(target)} | new_canonicals={len(newrows)} | final_canonicals={len(outreg)} | mapping_rows_touched={touched}');return 0
    out=Path(p['repaired_output_dir']);out.mkdir(parents=True,exist_ok=True);rf=list(register[0]);mf=list(mapping[0]);
    if 'qa_status' not in mf:mf.append('qa_status')
    write_csv(out/'canonical_register_v2_repaired.csv',outreg,rf);write_csv(out/'raw_to_canonical_v2_repaired.csv',repaired,mf);write_csv(out/'repair_audit.csv',audit,['original_canonical_id','original_canonical_name','new_canonical_id','new_canonical_name','group_index','keeps_original_id','n_members','n_assertions_covered','representative_norm_key','member_norm_keys','reason'])
    write_json(out/'metrics_step4_repair.json',{'protocol_version':PROTOCOL_VERSION,'patch_version':PATCH_VERSION,'repair_iteration':1,'repair_iteration_limit':1,'original_canonical_rows':len(register),'repaired_canonical_rows':len(outreg),'targeted_original_canonicals':len(target),'new_canonicals_added':len(newrows),'raw_mapping_rows':len(repaired),'raw_mapping_rows_touched':touched,'fresh_blind_postrepair_sample_required':True})
    step5={'protocol_version':'week4b-v2-step5-postrepair','patch_version':'week4b-v2-step5-v1-20261117','paths':{'predicate_normalized':'outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv','canonical_register':str(out/'canonical_register_v2_repaired.csv').replace('\\','/'),'raw_to_canonical':str(out/'raw_to_canonical_v2_repaired.csv').replace('\\','/'),'output_dir':'outputs/week4/week4b/week4b-v2-step5-postrepair'},'coverage_thresholds':[0.8,0.9],'expected':{'total_assertions':32079,'raw_mapping_rows':12690,'raw_predicates':12690,'normalized_keys':5916,'canonical_rows':len(outreg)}};write_json(out/'week4b_v2_step5_postrepair.json',step5)
    print(f'PASS APPLY | repaired_clusters={len(target)} | new_canonicals={len(newrows)} | final_canonicals={len(outreg)} | mapping_rows_touched={touched}');print(f'RESULTS: {out.resolve()}');return 0
if __name__=='__main__':raise SystemExit(main())
