"""Week 6 feasibility count for the alias-derived ER gold (see docs/WEEK6_ER_EVALUATION_SPEC.md)."""
import csv,collections,re,unicodedata
def norm(s):
    s=unicodedata.normalize('NFKC',s).casefold(); s=' '.join(s.split()); return s.strip(' .,;:()[]{}"\'')
amb={r['alias_lower'] for r in csv.DictReader(open('outputs/week1/cross_vendor_expanded_v2/ambiguous_final_aliases.csv',encoding='utf-8-sig'))}
a2c={}
for r in csv.DictReader(open('outputs/week1/cross_vendor_expanded_v2/reference_cluster_aliases.csv',encoding='utf-8-sig')):
    if r['eligible_for_gate_matching']!='YES': continue
    k=norm(r['alias'])
    if k in amb: continue
    a2c[k]=r['reference_cluster_id']
lab=[]
def nul(f):
    for l in f: yield l.replace('\x00','')
for r in csv.DictReader(nul(open('outputs/week2/extraction_full_v5_2_grounding_r1/entity_mentions.csv',encoding='utf-8-sig'))):
    c=a2c.get(norm(r['surface_text_original']))
    if c: lab.append((c,r['report_id'],norm(r['surface_text_original'])))
print('labeled mentions',len(lab))
cl=collections.defaultdict(list)
for c,rid,s in lab: cl[c].append((rid,s))
print('clusters',len(cl))
multi_rep=[c for c,v in cl.items() if len({x[0] for x in v})>=2]
multi_alias=[c for c,v in cl.items() if len({x[1] for x in v})>=2]
cross_alias_cross_report=[c for c,v in cl.items() if len({x[1] for x in v})>=2 and len({x[0] for x in v})>=2]
print('clusters in >=2 reports',len(multi_rep),'multi-alias',len(multi_alias),'multi-alias & multi-report',len(cross_alias_cross_report))
# cross-alias cross-report mention pairs
n=0
for c,v in cl.items():
    for i in range(len(v)):
        for j in range(i+1,len(v)):
            if v[i][0]!=v[j][0] and v[i][1]!=v[j][1]: n+=1
print('cross-report cross-alias positive pairs',n)
