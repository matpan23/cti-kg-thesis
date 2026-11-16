from __future__ import annotations
import argparse, csv, hashlib, json, re
from pathlib import Path
from collections import defaultdict
import pandas as pd

MARKERS = [
    'embedding_input_entity_relations_v1.csv',
    'embedding_input_event_arguments_v1.csv',
    'embedding_requests_entity_relations_v1.csv',
    'embedding_requests_event_arguments_v1.csv',
    'predicate_id', 'predicate_raw', 'source_rank', 'predicate_ids',
]
PRED_COL_HINTS = [
    'predicate','predicate_raw','predicate_normalized','relation_label','relation','role',
    'argument_role','event_argument_role','relation_type','edge_type','label'
]
EVIDENCE_COL_HINTS = ['evidence_text','context','sentence','source_text','span_text','text']
KEY_HINTS = ['report_id','chunk_id','local_id','relation_id','gold_id','candidate_id','relation_candidate_id','assertion_index','embedding_request_id','predicate_id']


def sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def root_from_here() -> Path:
    p=Path.cwd().resolve()
    if (p/'src').exists() and (p/'outputs').exists():
        return p
    raise SystemExit('Eseguire dalla root cti-kg-thesis-starter (devono esistere src/ e outputs/).')


def required_inputs(root: Path):
    base=root/'outputs/week4/week4b/week4b-embedding-input-v1'
    return {
        'entity_relations': base/'embedding_input_entity_relations_v1.csv',
        'event_arguments': base/'embedding_input_event_arguments_v1.csv',
    }


def check_inputs(root: Path):
    info={}
    for scope,p in required_inputs(root).items():
        if not p.exists(): raise SystemExit(f'MANCA: {p}')
        df=pd.read_csv(p, nrows=5)
        need={'predicate_id','assertion_kind','predicate_raw'}
        miss=need-set(df.columns)
        if miss: raise SystemExit(f'{p.name}: colonne mancanti {sorted(miss)}')
        # count safely
        n=sum(1 for _ in p.open('r', encoding='utf-8-sig', errors='replace'))-1
        info[scope]={'path':str(p.relative_to(root)),'rows':n,'sha256':sha256(p)}
    return info


def scan_code(root: Path):
    rows=[]
    for p in sorted((root/'src').rglob('*.py')):
        try: lines=p.read_text(encoding='utf-8', errors='replace').splitlines()
        except Exception: continue
        for i,line in enumerate(lines,1):
            found=[m for m in MARKERS if m in line]
            if found:
                rows.append({'script':str(p.relative_to(root)),'line':i,'markers':' ; '.join(found),'code':line.strip()[:500]})
    return rows


def sniff_header(path: Path):
    try:
        with path.open('r', encoding='utf-8-sig', errors='replace', newline='') as f:
            return next(csv.reader(f))
    except Exception:
        return []


def candidate_columns(header):
    low={c.lower():c for c in header}
    pred=[]; ev=[]; keys=[]
    for c in header:
        lc=c.lower()
        if lc in PRED_COL_HINTS or any(h in lc for h in ['predicate','relation_label','argument_role','role_label']): pred.append(c)
        if lc in EVIDENCE_COL_HINTS or any(h in lc for h in ['evidence','context','sentence']): ev.append(c)
        if lc in KEY_HINTS or lc.endswith('_id') or lc.endswith('_index'): keys.append(c)
    return pred,ev,keys


def scan_csv_schemas(root: Path):
    rows=[]
    for p in sorted((root/'outputs').rglob('*.csv')):
        hdr=sniff_header(p)
        if not hdr: continue
        pred,ev,keys=candidate_columns(hdr)
        if pred or ev:
            rows.append({
                'file':str(p.relative_to(root)),
                'predicate_like_columns':';'.join(pred),
                'evidence_columns':';'.join(ev),
                'key_columns':';'.join(keys),
                'available_columns':';'.join(hdr),
            })
    return rows


def norm_casefold(x):
    if pd.isna(x): return ''
    return ' '.join(str(x).strip().split()).casefold()


def exact_bridge(root: Path, schema_rows):
    # inventory only; exact textual equality is a candidate bridge, never certified provenance.
    inputs={k:pd.read_csv(p, dtype=str).fillna('') for k,p in required_inputs(root).items()}
    summary=[]; candidates=[]
    for s in schema_rows:
        if not s['predicate_like_columns'] or not s['evidence_columns']: continue
        p=root/s['file']
        try: other=pd.read_csv(p, dtype=str, low_memory=False).fillna('')
        except Exception: continue
        pred_cols=[x for x in s['predicate_like_columns'].split(';') if x in other.columns]
        ev_cols=[x for x in s['evidence_columns'].split(';') if x in other.columns]
        key_cols=[x for x in s['key_columns'].split(';') if x in other.columns]
        if not pred_cols: continue
        for scope,inp in inputs.items():
            src=inp[['predicate_id','predicate_raw']].copy()
            src['raw_exact']=src['predicate_raw'].astype(str).str.strip()
            src['raw_casefold']=src['predicate_raw'].map(norm_casefold)
            for pc in pred_cols:
                work=other.copy()
                work['_exact']=work[pc].astype(str).str.strip()
                work['_casefold']=work[pc].map(norm_casefold)
                exact_set=set(work.loc[work['_exact']!='','_exact'])
                cf_set=set(work.loc[work['_casefold']!='','_casefold'])
                ex=src[src['raw_exact'].isin(exact_set)]
                cf=src[src['raw_casefold'].isin(cf_set)]
                summary.append({
                    'scope':scope,'source_file':s['file'],'predicate_column':pc,
                    'input_predicates':len(src),'exact_predicate_ids':ex['predicate_id'].nunique(),
                    'casefold_predicate_ids':cf['predicate_id'].nunique(),
                    'has_evidence':bool(ev_cols),
                    'interpretation':'CANDIDATE_TEXT_BRIDGE_ONLY'
                })
                # Detailed exact matches only; preserve all one-to-many evidence candidates.
                if len(ex):
                    rhs_cols=[pc]+ev_cols+key_cols
                    rhs=work[rhs_cols+['_exact']]
                    m=ex.merge(rhs,left_on='raw_exact',right_on='_exact',how='inner')
                    for _,r in m.iterrows():
                        rec={'scope':scope,'predicate_id':r['predicate_id'],'predicate_raw':r['predicate_raw'],
                             'source_file':s['file'],'matched_column':pc,'match_type':'EXACT_TEXT_ONLY'}
                        for c in ev_cols+key_cols:
                            rec[c]=r.get(c,'')
                        candidates.append(rec)
    return summary,candidates


def write_md(path: Path, input_info, code_rows, schema_rows, bridge_summary):
    top=sorted(bridge_summary,key=lambda r:(r['exact_predicate_ids'],r['casefold_predicate_ids']), reverse=True)[:15]
    lines=['# Week 4b — STEP 11D.2: lineage discovery','',
           '**Stato:** discovery deterministica. Nessuna provenance certificata e nessun merge.','',
           '## Input embedding','']
    for k,v in input_info.items(): lines.append(f"- `{k}`: **{v['rows']}** righe, SHA256 `{v['sha256'][:16]}...`")
    lines += ['', '## Codice che cita i campi/file della Week 4b','', f'- Riferimenti trovati in `src/`: **{len(code_rows)}**.',
              '', '## CSV con predicati/evidenze','', f'- Schemi candidati trovati: **{len(schema_rows)}**.',
              '', '## Ponti testuali esatti (solo candidati)','']
    if top:
        lines += ['| Scope | File | Colonna | Exact predicate IDs | Casefold IDs |','|---|---|---|---:|---:|']
        for r in top:
            lines.append(f"| {r['scope']} | `{r['source_file']}` | `{r['predicate_column']}` | {r['exact_predicate_ids']} | {r['casefold_predicate_ids']} |")
    else: lines.append('Nessun ponte testuale candidato rilevato.')
    lines += ['', '## Interpretazione','',
              '- Un match testuale esatto **non certifica provenance** se manca una chiave di asserzione/report.',
              '- I match one-to-many vengono mantenuti tali: non viene scelta arbitrariamente una frase.',
              '- Nessun fuzzy matching, embedding similarity o sinonimia viene usato per collegare le evidenze.',
              '- La finalità è individuare il **producer script** o una tabella intermedia che conservi `report_id`/assertion ID.',
              '', '## Prossima decisione','',
              '1. Aprire `lineage_code_references.csv` e identificare lo script che ha creato `embedding_input_*`.',
              '2. Controllare se quello script legge una tabella sorgente con `report_id`, `relation_candidate_id`, `local_id` o equivalente.',
              '3. Usare `exact_text_bridge_candidates.csv` solo come diagnostica, mai come gold/provenance definitiva.',
              '4. Se il producer ha scartato gli ID, rigenerare **solo la tabella di lineage** dagli input congelati, senza rifare embedding o clustering.']
    path.write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--check-only',action='store_true')
    ap.add_argument('--discover',action='store_true')
    ap.add_argument('--export',action='store_true')
    args=ap.parse_args()
    root=root_from_here(); info=check_inputs(root)
    print('INPUT PASS:', ' / '.join(f"{k}={v['rows']}" for k,v in info.items()))
    if args.check_only:
        print('CHECK-ONLY PASS: nessun output scritto, zero Azure.'); return
    code=scan_code(root); schemas=scan_csv_schemas(root)
    print(f'DISCOVERY: {len(code)} riferimenti codice; {len(schemas)} CSV con predicati/evidenze.')
    if args.discover and not args.export:
        for r in code[:30]: print(f"  {r['script']}:{r['line']} | {r['markers']}")
        print('DISCOVER PASS: nessun file scritto.'); return
    if args.export:
        out=root/'outputs/week4/week4b/week4b-lineage-discovery-v1'; out.mkdir(parents=True,exist_ok=True)
        pd.DataFrame(code,columns=['script','line','markers','code']).to_csv(out/'lineage_code_references.csv',index=False)
        pd.DataFrame(schemas).to_csv(out/'csv_schema_candidates.csv',index=False)
        bs,bc=exact_bridge(root,schemas)
        pd.DataFrame(bs).to_csv(out/'exact_text_bridge_summary.csv',index=False)
        pd.DataFrame(bc).to_csv(out/'exact_text_bridge_candidates.csv',index=False)
        write_md(out/'step11d2_results.md',info,code,schemas,bs)
        manifest={'step':'11D.2','inputs':info,'code_references':len(code),'schema_candidates':len(schemas),
                  'bridge_summary_rows':len(bs),'bridge_candidate_rows':len(bc),
                  'guarantees':['no Azure','no merge','no fuzzy matching','exact text bridges are diagnostic only']}
        (out/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
        print(f'EXPORT PASS: {out}')
        print(f'  code refs={len(code)} | schema candidates={len(schemas)} | bridge rows={len(bs)} | exact candidate rows={len(bc)}')
        print('Inviare step11d2_results.md e lineage_code_references.csv. NON eseguire --full.')
        return
    print('Usare --discover oppure --export.')

if __name__=='__main__': main()
