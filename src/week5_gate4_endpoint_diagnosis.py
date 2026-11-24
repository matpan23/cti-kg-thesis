"""Week 5 diagnosis: classify each predicted relation by whether its endpoints are Gold entities
and whether the endpoint pair is in the frozen R1 candidate universe (PRESENT/ABSENT)."""
import csv,glob,collections,sys
from pathlib import Path
G='outputs/week5/gold25-v2_1/inputs/'
ents=list(csv.DictReader(open(G+'gold_entities.csv',encoding='utf-8-sig')))
r2g={e['report_id']:e['gold_id'] for e in ents}
pres=collections.defaultdict(list)
for e in ents:
    if e['gold_decision']=='PRESENT': pres[e['report_id']].append((int(e['start_char']),int(e['end_char_exclusive']),e['candidate_id']))
def hit(rid,s,t):
    best=None
    for a,b,c in pres[rid]:
        ov=min(b,t)-max(a,s)
        if ov>0 and (best is None or ov>best[0]): best=(ov,c)
    return best[1] if best else None
# universe pairs
uni={}
for f in glob.glob('outputs/week4/week4a/annotations/gold25_remaining22_v1_2/R1/L*/final_presence_gold/gold/*.csv'):
    for r in csv.DictReader(open(f,encoding='utf-8-sig')):
        g=r.get('gold_id') or r['report_id']
        uni[(g,frozenset([r['endpoint_1_candidate_id'],r['endpoint_2_candidate_id']]))]=r['final_decision']
for r in csv.DictReader(open('outputs/week5/pilot3-evaluation-v1/inputs/gold_relation_presence_v1_2.csv',encoding='utf-8-sig')):
    g=r.get('gold_id'); 
    e1=r.get('endpoint_1_candidate_id') or r.get('subject_candidate_id'); e2=r.get('endpoint_2_candidate_id') or r.get('object_candidate_id')
    d=r.get('gold_presence')
    uni[(g,frozenset([e1,e2]))]=d
C=collections.Counter()
for p in csv.DictReader(open(sys.argv[1] if len(sys.argv)>1 else 'outputs/week5/gold25-v2_1/predictions/thesis_pipeline_v5_2/pred_relations.csv',encoding='utf-8-sig')):
    rid=p['report_id']; g=r2g[rid]
    s=hit(rid,int(p['subject_start_char']),int(p['subject_end_char_exclusive']))
    o=hit(rid,int(p['object_start_char']),int(p['object_end_char_exclusive']))
    if not s or not o: C['endpoint_not_gold_entity']+=1; continue
    if s==o: C['same_gold_entity_both_ends']+=1; continue
    d=uni.get((g,frozenset([s,o])))
    C['pair_in_universe_'+str(d)]+=1
print(C, sum(C.values()))

