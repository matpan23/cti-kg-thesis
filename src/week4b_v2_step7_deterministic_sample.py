from __future__ import annotations
import argparse,csv,json,random,zipfile
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

PATCH_VERSION="week4b-v2-step7-separate-precision-v1-20261117"
PROTOCOL_VERSION="week4b-v2-step7-deterministic-sample"
BLIND_FIELDS=["pair_id","predicate_a","evidence_a","predicate_b","evidence_b","label","notes"]
PRIVATE_FIELDS=["pair_id","system_pair_type","selection_method","norm_key","direction","predicate_a","assertion_id_a","predicate_b","assertion_id_b"]

def s(x:Any)->str:return str(x or '').strip()
def read_csv(p:Path):
    with p.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write_csv(p:Path,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def evidence_for(row):
    for i in (1,2,3):
        ev=s(row.get(f'example_{i}_evidence_text')); aid=s(row.get(f'example_{i}_assertion_id'))
        if ev:return aid,ev
    return '', ''

def reservoir_sample_pairs(groups, counts_by_raw, n, seed):
    rng=random.Random(seed); sample=[]; seen=0; eligible_groups=0
    for key in sorted(groups):
        raws=sorted(groups[key])
        valid=[r for r in raws if r in counts_by_raw and evidence_for(counts_by_raw[r])[1]]
        if len(valid)<2:continue
        eligible_groups+=1
        for ra,rb in combinations(valid,2):
            seen+=1
            item=(key,ra,rb)
            if len(sample)<n: sample.append(item)
            else:
                j=rng.randrange(seen)
                if j<n: sample[j]=item
    if seen<n: raise SystemExit(f'Only {seen} eligible deterministic fusion pairs; need {n}.')
    return sample,seen,eligible_groups

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--predicate-normalized',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv'))
    ap.add_argument('--predicate-counts',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv'))
    ap.add_argument('--output-dir',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step7-deterministic-sample'))
    ap.add_argument('--n',type=int,default=200)
    ap.add_argument('--seed',type=int,default=42)
    a=ap.parse_args()
    norm=read_csv(a.predicate_normalized); counts=read_csv(a.predicate_counts)
    if len(norm)!=len(counts):
        # Different ordering is fine; universe must still match.
        pass
    counts_by={s(r['predicate_raw']):r for r in counts}
    groups=defaultdict(list)
    for r in norm:
        raw=s(r['predicate_raw']); nk=s(r['norm_key']); direction=s(r.get('direction')) or 'direct'
        if raw and nk: groups[(nk,direction)].append(raw)
    chosen,pool,eligible_groups=reservoir_sample_pairs(groups,counts_by,a.n,a.seed)
    rng=random.Random(a.seed+1)
    rows=[]; private=[]
    for i,((nk,direction),ra,rb) in enumerate(chosen,1):
        aa,eva=evidence_for(counts_by[ra]); ab,evb=evidence_for(counts_by[rb])
        if rng.random()<0.5:
            ra,rb=rb,ra; aa,ab=ab,aa; eva,evb=evb,eva
        pid=f'D{i:04d}'
        rows.append({'pair_id':pid,'predicate_a':ra,'evidence_a':eva,'predicate_b':rb,'evidence_b':evb,'label':'','notes':''})
        private.append({'pair_id':pid,'system_pair_type':'DETERMINISTIC_FUSED','selection_method':'uniform_reservoir_over_distinct_raw_pairs_same_norm_key_same_direction','norm_key':nk,'direction':direction,'predicate_a':ra,'assertion_id_a':aa,'predicate_b':rb,'assertion_id_b':ab})
    order=list(range(len(rows))); rng.shuffle(order)
    rows=[rows[i] for i in order]; private_by={r['pair_id']:r for r in private}; private=[private_by[r['pair_id']] for r in rows]
    out=a.output_dir; (out/'blind').mkdir(parents=True,exist_ok=True); (out/'private').mkdir(parents=True,exist_ok=True)
    write_csv(out/'blind'/'deterministic_200.csv',rows,BLIND_FIELDS)
    write_csv(out/'blind'/'annotator_A_deterministic.csv',rows,BLIND_FIELDS)
    write_csv(out/'blind'/'annotator_B_deterministic.csv',rows,BLIND_FIELDS)
    write_csv(out/'private'/'deterministic_system_key_PRIVATE.csv',private,PRIVATE_FIELDS)
    instructions=(
        "DETERMINISTIC NORMALIZATION PRECISION - BLIND ANNOTATION\n\n"
        "For each pair answer the same frozen question used in the semantic sample:\n"
        "Do the two predicates express the same relation, with the same subject/object roles and the same direction, regardless of tense, modality, and uncertainty?\n\n"
        "Allowed label values: SAME or DIFFERENT.\n"
        "Use the evidence sentences as context. Notes are optional.\n"
        "Do not modify pair_id or the predicate/evidence columns.\n"
        "The package intentionally does not reveal the normalized key or any system decision metadata.\n"
    )
    (out/'blind'/'ANNOTATION_INSTRUCTIONS.txt').write_text(instructions,encoding='utf-8')
    for who in ['A','B']:
        zp=out/f'annotator_{who}_deterministic_package.zip'
        with zipfile.ZipFile(zp,'w',zipfile.ZIP_DEFLATED) as z:
            z.write(out/'blind'/f'annotator_{who}_deterministic.csv','annotation_pairs.csv')
            z.write(out/'blind'/'ANNOTATION_INSTRUCTIONS.txt','ANNOTATION_INSTRUCTIONS.txt')
    metrics={'protocol_version':PROTOCOL_VERSION,'patch_version':PATCH_VERSION,'complete':True,'seed':a.seed,'sample_pairs':a.n,'candidate_pair_pool':pool,'eligible_norm_key_direction_groups':eligible_groups,'selection':'uniform reservoir sample over pairwise deterministic fusion decisions: distinct raw predicates sharing the same norm_key and the same frozen direction attribute','same_direction_constraint':True,'reason':'Direction is preserved separately by Step1; restricting to equal direction keeps the SAME/DIFFERENT criterion aligned with the frozen question.','blind':True}
    (out/'metrics_deterministic_sample.json').write_text(json.dumps(metrics,indent=2)+'\n',encoding='utf-8')
    print(f"PASS | deterministic pairs={a.n} | candidate_pool={pool} | eligible_groups={eligible_groups}")
    print(f"A_PACKAGE: {out/'annotator_A_deterministic_package.zip'}")
    print(f"B_PACKAGE: {out/'annotator_B_deterministic_package.zip'}")
if __name__=='__main__':main()
