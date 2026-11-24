from __future__ import annotations
import argparse,csv,json,math
from pathlib import Path
PATCH_VERSION="week4b-v2-step7-separate-precision-v1-20261117"
ALLOWED={'SAME','DIFFERENT'}
def s(x):return str(x or '').strip()
def read(p):
    with p.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,fields):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def wilson(k,n,z=1.959963984540054):
    p=k/n;d=1+z*z/n;c=p+z*z/(2*n);a=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n));return ((c-a)/d,(c+a)/d)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--agreement-csv',type=Path,required=True);ap.add_argument('--arbitration-csv',type=Path,required=True);ap.add_argument('--private-key',type=Path,required=True);ap.add_argument('--output-dir',type=Path,default=Path('outputs/week4/week4b/week4b-v2-step7-deterministic-final'));a=ap.parse_args()
    agr=read(a.agreement_csv);arb=read(a.arbitration_csv);key=read(a.private_key)
    if len(agr)!=200 or len(key)!=200:raise SystemExit('Expected 200 deterministic pairs')
    A={s(r['pair_id']):r for r in agr};K={s(r['pair_id']):r for r in key};R={s(r['pair_id']):r for r in arb}
    if set(A)!=set(K):raise SystemExit('agreement/private-key universes differ')
    dis={p for p,r in A.items() if s(r['agreement']).upper()=='DISAGREE'}
    if set(R)!=dis:raise SystemExit(f'Arbitration universe mismatch: expected {len(dis)}, got {len(R)}')
    final=[]
    for pid in sorted(A):
        r=A[pid];la=s(r['label_A']).upper();lb=s(r['label_B']).upper()
        if la==lb:lab=la;source='AGREEMENT';notes=''
        else:
            lab=s(R[pid]['arbitration_label']).upper();notes=s(R[pid].get('arbitration_notes'));source='ARBITRATION'
            if lab not in ALLOWED:raise SystemExit(f'Missing/invalid arbitration at {pid}')
        kr=K[pid]
        final.append({'pair_id':pid,'predicate_a':r['predicate_a'],'evidence_a':r['evidence_a'],'predicate_b':r['predicate_b'],'evidence_b':r['evidence_b'],'label_A':la,'label_B':lb,'final_label':lab,'final_label_source':source,'arbitration_notes':notes,'norm_key':kr['norm_key'],'direction':kr['direction']})
    same=sum(r['final_label']=='SAME' for r in final);lo,hi=wilson(same,len(final));errors=[r for r in final if r['final_label']=='DIFFERENT']
    out=a.output_dir;out.mkdir(parents=True,exist_ok=True);fields=list(final[0]);write(out/'deterministic_final_labels.csv',final,fields);write(out/'deterministic_normalization_errors.csv',errors,fields)
    m={'patch_version':PATCH_VERSION,'complete':True,'precision_type':'deterministic_normalization','n_pairs':len(final),'same':same,'different':len(final)-same,'precision':same/len(final),'ci95_method':'Wilson score interval','ci95_low':lo,'ci95_high':hi,'threshold':None,'note':'No new pass/fail threshold is introduced post hoc; this metric is reported separately as requested.'}
    (out/'metrics_deterministic_precision.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
    print(f'PASS | deterministic_precision={m["precision"]:.6f} | CI95=[{lo:.6f},{hi:.6f}] | errors={len(errors)}')
if __name__=='__main__':main()
