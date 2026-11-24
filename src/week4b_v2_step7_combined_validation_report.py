from __future__ import annotations
import argparse,json
from pathlib import Path
PATCH_VERSION="week4b-v2-step7-separate-precision-v1-20261117"
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--step5-metrics',type=Path,required=True);ap.add_argument('--semantic-final',type=Path,required=True);ap.add_argument('--deterministic-final',type=Path,required=True);ap.add_argument('--output-dir',type=Path,default=Path('outputs/week4/week4b/week4b-v2-validation-summary'));a=ap.parse_args()
    s5=load(a.step5_metrics);sem=load(a.semantic_final);det=load(a.deterministic_final)
    levels=s5['levels']; sf=sem['official_arbitrated']['fusion_precision']; mf=sem['official_arbitrated']['missed_fusion_rate']
    out=a.output_dir;out.mkdir(parents=True,exist_ok=True)
    result={'patch_version':PATCH_VERSION,'weighted_metrics':{k:{'compression_ratio':v['compression_ratio'],'assertion_share_on_shared_units_pct':v['assertion_share_on_shared_units_pct'],'cover_80_n_units':v['cover_80_pct']['n_units'],'cover_90_n_units':v['cover_90_pct']['n_units']} for k,v in levels.items()},'separate_fusion_precision':{'deterministic_normalization':det,'semantic_canonicalization':{'n_pairs':sf['n_fused'],'same':sf['same'],'precision':sf['estimate'],'ci95_method':sf['ci95_method'],'ci95_low':sf['ci95_low'],'ci95_high':sf['ci95_high'],'threshold':sf['threshold'],'passes_threshold':sf['passes_threshold']},'semantic_missed_fusion_rate':mf},'method_note':'The existing semantic sample contains pairs of distinct norm_keys assigned to the same validated canonical_id, so it measures Step4 semantic canonicalization rather than Step1 deterministic normalization.'}
    (out/'metrics_week4b_v2_validation_summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    rows=[]
    names=[('normalization_only','Normalization only'),('canonicalization_increment','Canonicalization increment'),('total_raw_to_canonical','Total raw → canonical')]
    md=['# Week4b v2 — validation summary','','## Weighted compression/coverage','','| Level | Compression | Assertions on shared units | 80% coverage | 90% coverage |','|---|---:|---:|---:|---:|']
    for k,label in names:
        v=levels[k];md.append(f"| {label} | {v['compression_ratio']:.3f}x | {v['assertion_share_on_shared_units_pct']:.2f}% | {v['cover_80_pct']['n_units']:,} | {v['cover_90_pct']['n_units']:,} |")
    md += ['','## Fusion precision, separated by mechanism','','| Mechanism | SAME / N | Precision | 95% CI |','|---|---:|---:|---:|',f"| Deterministic normalization | {det['same']} / {det['n_pairs']} | {det['precision']:.3f} | [{det['ci95_low']:.3f}, {det['ci95_high']:.3f}] |",f"| Semantic canonicalization | {sf['same']} / {sf['n_fused']} | {sf['estimate']:.3f} | [{sf['ci95_low']:.3f}, {sf['ci95_high']:.3f}] |",'',f"Semantic missed-fusion rate: **{mf['estimate']:.3f}** ({mf['same']}/{mf['n_near_nonfused']}).",'',"The semantic precision uses only pairs with different normalized keys that Step4 merged into the same canonical. Therefore it is not inflated by the easier deterministic normalization merges."]
    (out/'week4b_v2_validation_summary.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
    print('PASS | combined validation summary written')
if __name__=='__main__':main()
