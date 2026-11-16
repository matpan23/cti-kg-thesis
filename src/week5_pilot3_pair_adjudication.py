"""Week5 pilot3: preserve frozen extraction; human one-to-one pairing ledger.

Commands:
    python src/week5_pilot3_pair_adjudication.py --check-only
    python src/week5_pilot3_pair_adjudication.py --run
    python src/week5_pilot3_pair_adjudication.py --score

No external API, DB or third-party dependencies. Inputs remain read-only.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from difflib import SequenceMatcher
from pathlib import Path
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'outputs/week5/pilot3-evaluation-v1/inputs'
RECOVERY = ROOT / 'outputs/week5/g24-recovery-v1'
AUDIT = ROOT / 'outputs/week5/g24-semantic-review-v1'
BASE = ROOT / 'outputs/week5/pilot3-pair-adjudication-v1'
RESULTS = BASE / 'results'
REVIEWS = BASE / 'reviews'
REVIEW_FILE = REVIEWS / 'pair_decisions_29.csv'
G24 = 'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6'
REPORTS = {'CM:ca7fb7c0312305d20e41bff716082169ff5f5a01':'G09',
           'AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c':'G11', G24:'G24'}

# Expert reading of source and Gold: suggestions only. Never auto-approval.
# Key = (report, chunk_suffix, local_relation_id); value = (Gold candidate, index, note, class).
ORIGINAL_PAIR_SUGGESTIONS = {
 ('G09','00003','R1'): ('','','Gold G09 does not directly annotate macro dropping Crimson RAT in this form.','SUGGEST_NO_MATCH'),
 ('G09','00003','R2'): ('','','Gold G09 does not directly annotate macro creating both named directories as this triple.','SUGGEST_NO_MATCH'),
 ('G11','00003','R6'): ('G11-RC0048','1','Possible co-reference: DNS-based backdoor means RoyalDNS; verify it is same antecedent.','CHECK_COREFERENCE'),
 ('G11','00003','R7'): ('','','C2 TXT DNS record: no directly equivalent Gold pair identified.','SUGGEST_NO_MATCH'),
 ('G11','00003','R8'): ('','','Model subject is TXT record; Gold G11-RC0230 has RoyalDNS as subject. Do not equate.','SUGGEST_NO_MATCH'),
 ('G11','00004','R1'): ('','','Gold has no corresponding APT15-to-Windows-commands relation in its 58 annotations.','SUGGEST_NO_MATCH'),
 ('G11','00004','R2'): ('G11-RC0071','1','APT15 uses RemoteExec; used tool is paraphrase.','SUGGEST_MATCH'),
 ('G11','00004','R3'): ('','','Gold has no equivalent APT15-to-net-command assertion.','SUGGEST_NO_MATCH'),
 ('G11','00005','R1'): ('G11-RC0112','1','APT15 uses Royal DNS backdoor, same explicit relation.','SUGGEST_MATCH'),
 ('G11','00005','R2'): ('G11-RC0114','1','APT15 uses BS2005, one of multiple Gold mentions.','SUGGEST_MATCH'),
 ('G11','00005','R8'): ('','','Model ties Suricata rules to RoyalCli, but evidence says they detect APT15; unsafe equivalence.','SUGGEST_NO_MATCH'),
 ('G11','00005','R9'): ('G11-RC0195','1','RoyalCli backdoor attempts to communicate with News.memozilla domain.','SUGGEST_MATCH'),
 ('G11','00005','R10'): ('G11-RC0196','1','RoyalCli backdoor attempts to communicate with video.memozilla domain.','SUGGEST_MATCH'),
 ('G11','00005','R11'): ('G11-RC0216','1','BS2005 uses Run.linodepower domain for C2.','SUGGEST_MATCH'),
 ('G11','00005','R12'): ('G11-RC0217','1','BS2005 uses Singa.linodepower domain for C2.','SUGGEST_MATCH'),
 ('G11','00005','R13'): ('G11-RC0218','1','BS2005 uses log.autocount domain for C2.','SUGGEST_MATCH'),
 ('G11','00005','R14'): ('G11-RC0230','1','RoyalDNS communicates to andspurs domain.','SUGGEST_MATCH'),
}


def read_csv(path: Path) -> list[dict]:
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path) -> list[dict]:
    with path.open('r',encoding='utf-8-sig') as f:
        return [json.loads(line) for line in f if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path: Path,rows: list[dict],fields: list[str]|None=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]),extrasaction='ignore')
        w.writeheader(); w.writerows(rows)


def write_json(path:Path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def norm(text):
    return ' '.join(unicodedata.normalize('NFKC',str(text)).casefold().split()).strip(' \t\r\n.,;:()[]')


def exact_counts(gold,preds):
    g=Counter((r['report_id'],norm(r['subject_surface']),norm(r['predicate']),norm(r['object_surface'])) for r in gold)
    p=Counter((r['report_id'],norm(r['subject_surface']),norm(r['predicate']),norm(r['object_surface'])) for r in preds)
    tp=sum(min(n,p[k]) for k,n in g.items())
    return metric_counts(len(gold),len(preds),tp)


def metric_counts(gold,pred,tp):
    assert 0<=tp<=min(gold,pred)
    return {'gold':gold,'predictions':pred,'tp':tp,'fp':pred-tp,'fn':gold-tp,
            'precision':tp/pred if pred else None,
            'recall':tp/gold if gold else None,
            'f1':2*tp/(gold+pred) if (gold+pred) else None}


def score_hint(m,g):
    """Ordering aid ONLY: character/tokens and evidence overlap; never a semantic adjudication."""
    def sim(x,y):
        a,b=norm(x),norm(y)
        if a==b and a: return 1.0
        if not a or not b: return 0.0
        sa,sb=set(a.split()),set(b.split())
        return max(.75*len(sa&sb)/len(sa|sb), .6*SequenceMatcher(None,a,b).ratio())
    a,b=int(m['evidence_start_char']),int(m['evidence_end_char_exclusive'])
    c,d=int(g['evidence_start_char']),int(g['evidence_end_char_exclusive'])
    overlap=max(0,min(b,d)-max(a,c))/max(1,min(b-a,d-c))
    return round(35*sim(m['subject_surface'],g['subject_surface']) +
                 35*sim(m['object_surface'],g['object_surface']) +
                 20*overlap+10*sim(m['predicate'],g['predicate']),4)


def load():
    # Verify untouched frozen Gold/model data from the previous self-contained package.
    man=json.loads((PILOT/'input_manifest.json').read_text(encoding='utf-8'))
    for name,expected in man['input_sha256'].items():
        p=PILOT/name
        if sha(p)!=expected: raise ValueError(f'Frozen input SHA mismatch: {p}')
    goldraw=read_csv(PILOT/'gold_relation_assertions_v1_2.csv')
    ent=read_csv(PILOT/'gold_entity_inventory_v1_2.csv')
    model=read_csv(PILOT/'model_neo4j_pilot3.csv')
    if (len(goldraw),len(model),len(ent))!=(169,74,448):
        raise ValueError('Gold/model cardinality drift')
    inv={(x['report_id'],x['candidate_id']):x for x in ent}
    texts={rid:(PILOT/f'{name}.txt').read_text(encoding='utf-8-sig') for rid,name in REPORTS.items()}
    gold=[]; gold_by={}
    for r in goldraw:
        rid=r['report_id']; s=int(r['evidence_start_char']);e=int(r['evidence_end_char_exclusive'])
        if texts[rid][s:e]!=r['evidence_text']:raise ValueError('Gold evidence offset mismatch')
        key=(rid,r['relation_candidate_id'],r['assertion_index'])
        if key in gold_by:raise ValueError('Duplicate gold id')
        d=dict(r,subject_surface=inv[(rid,r['subject_candidate_id'])]['surface'],
               object_surface=inv[(rid,r['object_candidate_id'])]['surface'],
               gold_key='::'.join(key[1:]),report=REPORTS[rid])
        gold_by[key]=d;gold.append(d)
    for r in model:
        s=int(r['evidence_start_char']);e=int(r['evidence_end_char_exclusive'])
        if texts[r['report_id']][s:e]!=r['evidence_text']:raise ValueError('Model evidence offset mismatch')
    base_preds=[dict(p,source='FROZEN_NEO4J_WEEK3',report=REPORTS[p['report_id']]) for p in model if p['assertion_kind']=='ENTITY_RELATION']
    event_args=[dict(p,source='FROZEN_NEO4J_WEEK3',report=REPORTS[p['report_id']]) for p in model if p['assertion_kind']=='EVENT_ARGUMENT']
    if (len(base_preds),len(event_args))!=(17,57):raise ValueError('Different model assertion kinds')
    candidates=read_csv(RECOVERY/'results/structural_candidates_for_human_review.csv')
    review=read_csv(AUDIT/'inputs/reviewer_submitted_14.csv')
    audit=read_csv(AUDIT/'results/review_vs_gold_provisional_audit_14.csv')
    if (len(candidates),len(review),len(audit))!=(14,14,14):raise ValueError('G24 candidate/review/audit count mismatch')
    def key(r):return (r['chunk_id'].split('chunk-')[-1],r['local_id']) if 'chunk_id' in r else (r['chunk_suffix'],r['local_id'])
    c_by={key(r):r for r in candidates}
    a_by={key(r):r for r in audit}
    if len(c_by)!=14 or len(a_by)!=14:raise ValueError('Duplicate candidate/audit key')
    review_by={key(r):r for r in review}
    if len(review_by)!=14 or set(review_by)!=set(c_by) or set(c_by)!=set(a_by):
        raise ValueError('Review/candidate/audit keys differ')
    if Counter(r['reviewer_decision'] for r in review)!=Counter({'YES':12,'NO':2}):
        raise ValueError('Reviewer decisions must be synchronized: 12 YES, 2 NO. Run src/week5_g24_sync_review.py first.')
    if {k for k,r in review_by.items() if r['reviewer_decision']=='NO'}!={('00005','R3'),('00005','R4')}:
        raise ValueError('Unexpected NO review keys')
    if Counter(a['audit_category'] for a in audit)!=Counter({'PLAUSIBLE_GOLD_MATCH':10,'SOURCE_SUPPORTED_NO_DIRECT_GOLD_PAIR':2,'SOURCE_MEANING_CONCERN':2}):
        raise ValueError('Provisional Gold audit drift')
    chunks=read_jsonl(RECOVERY/'inputs/g24_chunks_verified.jsonl')
    chunk_by_id={c['chunk_id']:c for c in chunks}
    if len(chunks)!=7:raise ValueError('Incorrect G24 chunk count')
    g24pred=[]; used=set()
    for k,r in review_by.items():
        c=c_by[k]; a=a_by[k]
        for f in ('subject_surface','predicate','object_surface','evidence_text'):
            if r[f]!=c[f]:raise ValueError(f'Frozen candidate changed in review: {k}/{f}')
        if (r['subject_surface'],r['predicate'],r['object_surface'])!=(a['subject_surface'],a['predicate'],a['object_surface']):
            raise ValueError(f'Frozen candidate changed in provisional audit: {k}')
        if a['original_reviewer_decision']!=r['reviewer_decision']:
            raise ValueError('Stale provisional audit! Re-run src/week5_g24_review_audit.py --run')
        ch=chunk_by_id[c['chunk_id']]
        es=int(c['evidence_start']);ee=int(c['evidence_end'])
        if not (int(ch['start_char'])<=es<ee<=int(ch['end_char_exclusive'])):
            raise ValueError(f'Candidate evidence outside its chunk: {k}')
        if texts[G24][es:ee]!=c['evidence_text']:
            raise ValueError(f'G24 evidence offset mismatch: {k}')
        if r['reviewer_decision']=='YES':
            pred_id=f'G24_RECOVERED::{k[0]}::{k[1]}'
            if pred_id in used:raise ValueError('Duplicate recovered id')
            used.add(pred_id)
            g24pred.append({'assertion_id':pred_id,'report_id':G24,'report':'G24',
                'chunk_id':c['chunk_id'],'assertion_kind':'ENTITY_RELATION',
                'subject_surface':c['subject_surface'],'predicate':c['predicate'],
                'object_surface':c['object_surface'],'evidence_start_char':str(es),
                'evidence_end_char_exclusive':str(ee),'evidence_text':c['evidence_text'],
                'source':'OFFLINE_G24_RECOVERY_REVIEW_YES',
                'source_reviewer_decision':r['reviewer_decision'],
                'source_reviewer_identifier':r['reviewer_identifier'],
                'audit_category':a['audit_category'],
                'suggested_gold_relation_candidate_id':a['provisional_gold_relation_candidate_id'],
                'suggested_gold_assertion_index':a['provisional_gold_assertion_index'],
                'assistant_mapping_rationale':a['assistant_audit_reason_not_final']})
    if len(g24pred)!=12:raise ValueError('Incorrect review YES count')
    if len([p for p in g24pred if p['suggested_gold_relation_candidate_id']])!=10:
        raise ValueError('Provisional 10 pair suggestions drift')
    for p in g24pred:
        if p['suggested_gold_relation_candidate_id']:
            key=(G24,p['suggested_gold_relation_candidate_id'],p['suggested_gold_assertion_index'])
            if key not in gold_by:raise ValueError('Unknown suggested Gold id')
    suggested=[(p['suggested_gold_relation_candidate_id'],p['suggested_gold_assertion_index']) for p in g24pred if p['suggested_gold_relation_candidate_id']]
    if len(set(suggested))!=10:raise ValueError('A Gold assertion has multiple suggestions')
    pred=sorted(base_preds+g24pred,key=lambda p:(REPORTS[p['report_id']],p['source'],p['assertion_id']))
    if len(pred)!=29 or len({p['assertion_id'] for p in pred})!=29:raise ValueError('Duplicate prediction id')
    actual_original={(p['report'],p['chunk_id'].split('chunk-')[-1],p['assertion_id'].split('::')[-1]) for p in base_preds}
    if actual_original!=set(ORIGINAL_PAIR_SUGGESTIONS):raise ValueError('Original expert proposal key drift')
    for p in base_preds:
        item=ORIGINAL_PAIR_SUGGESTIONS[(p['report'],p['chunk_id'].split('chunk-')[-1],p['assertion_id'].split('::')[-1])]
        if item[0] and (p['report_id'],item[0],item[1]) not in gold_by:raise ValueError('Expert Gold proposal missing')
    evidence_inputs={'pilot_manifest':sha(PILOT/'input_manifest.json'),
       'original_model_export':sha(PILOT/'model_neo4j_pilot3.csv'),
       'gold_assertions':sha(PILOT/'gold_relation_assertions_v1_2.csv'),
       'candidate_14':sha(RECOVERY/'results/structural_candidates_for_human_review.csv'),
       'reviewer_14_synced':sha(AUDIT/'inputs/reviewer_submitted_14.csv'),
       'provisional_audit':sha(AUDIT/'results/review_vs_gold_provisional_audit_14.csv')}
    return {'gold':gold,'gold_by':gold_by,'baseline':base_preds,'event_arguments':event_args,
            'recovered':g24pred,'improved':pred,'inputs_sha256':evidence_inputs}


def queue_rows(data):
    gold_by_report=defaultdict(list)
    for g in data['gold']:gold_by_report[g['report_id']].append(g)
    suggestions=[]; review_rows=[]
    for p in data['improved']:
        candidates=sorted(gold_by_report[p['report_id']],key=lambda g:(-score_hint(p,g),g['gold_key']))[:3]
        if p['source']=='FROZEN_NEO4J_WEEK3':
            for rank,g in enumerate(candidates,1):
                suggestions.append({'model_assertion_id':p['assertion_id'],'report':p['report'],
                    'rank_not_semantic':rank,'rank_score_only':score_hint(p,g),
                    'model_subject':p['subject_surface'],'model_predicate':p['predicate'],
                    'model_object':p['object_surface'],'gold_relation_candidate_id':g['relation_candidate_id'],
                    'gold_assertion_index':g['assertion_index'],
                    'gold_subject':g['subject_surface'],'gold_predicate':g['predicate'],
                    'gold_object':g['object_surface'],'gold_status':g['assertion_status'],
                    'model_evidence':p['evidence_text'],'gold_evidence':g['evidence_text']})
        if p['source']=='FROZEN_NEO4J_WEEK3':
            sg,sai,manual_rationale,proposal_type=ORIGINAL_PAIR_SUGGESTIONS[(p['report'],p['chunk_id'].split('chunk-')[-1],p['assertion_id'].split('::')[-1])]
        else:
            sg=p.get('suggested_gold_relation_candidate_id','')
            sai=p.get('suggested_gold_assertion_index','')
            manual_rationale=p.get('assistant_mapping_rationale','')
            proposal_type='SUGGEST_MATCH' if sg else 'SUGGEST_NO_MATCH'
        review_rows.append({'model_assertion_id':p['assertion_id'],'report':p['report'],
            'model_source':p['source'],'subject_surface':p['subject_surface'],
            'predicate':p['predicate'],'object_surface':p['object_surface'],
            'model_evidence':p['evidence_text'],
            'source_support_review':p.get('source_reviewer_decision','NOT_APPLICABLE'),
            'provisional_audit_category':p.get('audit_category','UNREVIEWED_ORIGINAL'),
            'suggested_gold_relation_candidate_id':sg,
            'suggested_gold_assertion_index':sai,
            'suggestion_reason_not_adjudication':manual_rationale,
            'assistant_proposal_type_not_signed':proposal_type,
            'pair_decision':'PENDING',
            'gold_relation_candidate_id':'','gold_assertion_index':'',
            'modality_review':'',
            'reviewer_identifier':'','reviewer_reason':''})
    return review_rows,suggestions


def score_one_to_one(data,rows):
    expected={p['assertion_id']:p for p in data['improved']}
    if len(rows)!=29 or len({r['model_assertion_id'] for r in rows})!=29 or set(r['model_assertion_id'] for r in rows)!=set(expected):
        raise ValueError('Review ledger must have exactly the 29 original prediction IDs')
    accepted=[]; claimed=set(); unresolved=[]
    for r in rows:
        p=expected[r['model_assertion_id']]
        if (any(r[f]!=p[f] for f in ('report','subject_surface','predicate','object_surface'))
            or r['model_evidence']!=p['evidence_text']
            or r['model_source']!=p['source']):
            raise ValueError(f'Prediction changed in pair review: {p["assertion_id"]}')
        decision=r['pair_decision'].strip().upper()
        if decision not in {'MATCH','NO_MATCH','UNCERTAIN','PENDING'}:
            raise ValueError(f'Invalid decision {decision} for {p["assertion_id"]}')
        if decision in {'PENDING','UNCERTAIN'}:
            unresolved.append(p['assertion_id']);continue
        if not r['reviewer_identifier'].strip() or not r['reviewer_reason'].strip():
            raise ValueError(f'Missing reviewer identifier/rationale for {p["assertion_id"]}')
        gid=r['gold_relation_candidate_id'].strip(); index=r['gold_assertion_index'].strip()
        if decision=='NO_MATCH':
            if gid or index:raise ValueError('NO_MATCH must not claim a Gold ID')
            continue
        if not (gid and index):raise ValueError('MATCH needs Gold relation candidate ID and assertion index')
        k=(p['report_id'],gid,index)
        if k not in data['gold_by']:raise ValueError(f'MATCH has unknown/out-of-report gold id: {k}')
        if k in claimed:raise ValueError(f'Duplicate Gold claim prohibited: {k}')
        claimed.add(k)
        if data['gold_by'][k]['assertion_status']=='HEDGED':
            if r['modality_review'].strip().upper() not in {'SOURCE_HEDGE_PRESERVED','MODALITY_NOT_REPRESENTED'}:
                raise ValueError(f'Explicit modality review required for HEDGED gold {k}')
        accepted.append({'model_assertion_id':p['assertion_id'],'report':p['report'],
                         'gold_relation_candidate_id':gid,'gold_assertion_index':index,
                         'gold_assertion_status':data['gold_by'][k]['assertion_status'],
                         'modality_review':r['modality_review'],
                         'reviewer_identifier':r['reviewer_identifier'],'reviewer_reason':r['reviewer_reason']})
    if unresolved:
        return {'complete':False,'unresolved_predictions':unresolved,
                'matched_pairs_so_far':len(accepted),'metrics':None,'pairs':accepted}
    tpfrozen=sum(p['model_assertion_id'] in {x['assertion_id'] for x in data['baseline']} for p in accepted)
    metrics={
      'baseline_original_17':metric_counts(169,17,tpfrozen),
      'improved_29':metric_counts(169,29,len(accepted)),
      'per_report_improved':{report:metric_counts(sum(g['report']==report for g in data['gold']),
         sum(p['report']==report for p in data['improved']),
         sum(x['report']==report for x in accepted)) for report in ('G09','G11','G24')}
    }
    return {'complete':True,'unresolved_predictions':[], 'matched_pairs':len(accepted),
            'metrics':metrics,'pairs':accepted}


def preview(data):
    exb=exact_counts(data['gold'],data['baseline'])
    exi=exact_counts(data['gold'],data['improved'])
    # This is a counterfactual only, NOT measured partial semantic performance.
    conditional=metric_counts(169,29,10)
    suggested_original=Counter(v[3] for v in ORIGINAL_PAIR_SUGGESTIONS.values())
    hypoth_19=10+suggested_original['SUGGEST_MATCH']
    hypoth_20=hypoth_19+suggested_original['CHECK_COREFERENCE']
    return {'version':'week5-pilot3-pair-adjudication-v1',
      'status':'PENDING_PAIR_ADJUDICATION_NOT_GATE4',
      'reports':3,'gold_relation_assertions':169,'gold_report_counts':dict(Counter(x['report'] for x in data['gold'])),
      'original_entity_relations':17,'recovered_g24_source_review_yes':12,
      'recovered_g24_source_review_no_excluded':2,
      'improved_entity_relations':29,'event_arguments_excluded_separate':57,
      'provisional_gold_pair_suggestions_G24':10,
      'expert_proposals_original17':dict(Counter(v[3] for v in ORIGINAL_PAIR_SUGGESTIONS.values())),
      'lexical_exact_baseline_entity_only':exb,'lexical_exact_improved_entity_only':exi,
      'partial_semantic':{'status':'NOT_ASSESSED_PENDING_29_PAIR_DECISIONS','precision':None,'recall':None,'f1':None},
      'strict_typed':{'status':'NOT_ASSESSED_TYPES_AND_MODALITY_NOT_COMPARABLE','precision':None,'recall':None,'f1':None},
      'counterfactual_if_10_suggestions_accepted_and_all_other_19_no_match':{
          'is_experimental_result':False,
          'assumption':'10 suggested pairs accepted, 2 G24 without Gold match and 17 old predictions assigned no match; hypothetical only',
          **conditional},
      'assistant_proposal_sensitivity_not_a_result':{
          'is_experimental_result':False,
          'if_all_SUGGEST_MATCH_accepted_other_predictions_unmatched':{
              'matched_pairs':hypoth_19,
              'baseline_original_17':metric_counts(169,17,suggested_original['SUGGEST_MATCH']),
              'improved_29':metric_counts(169,29,hypoth_19)},
          'if_also_co_reference_candidate_accepted':{
              'matched_pairs':hypoth_20,
              'baseline_original_17':metric_counts(169,17,suggested_original['SUGGEST_MATCH']+1),
              'improved_29':metric_counts(169,29,hypoth_20)},
          'warning':'Model-assisted exploratory scenarios, not human adjudication, independent benchmark or EDC partial F1.'},
      'gate4':'NOT_ASSESSED',
      'source_sha256':data['inputs_sha256'],
      'note':'Gold 3/25 annotated; distinct ENTITY_RELATION and EVENT_ARGUMENT units. Source YES does not imply Gold MATCH.'}


def outputs(data):
    q,s=queue_rows(data)
    metrics=preview(data)
    ledger=[]
    for p in data['improved']:
        ledger.append({k:p.get(k,'') for k in ('assertion_id','report','report_id','chunk_id','source','assertion_kind',
            'subject_surface','predicate','object_surface','evidence_start_char','evidence_end_char_exclusive','evidence_text')})
    # Check an existing human review BEFORE writing any result, never overwrite it.
    if REVIEW_FILE.exists():
        old=read_csv(REVIEW_FILE)
        ids=[x['model_assertion_id'] for x in old]
        if len(old)!=29 or set(ids)!={x['model_assertion_id'] for x in q} or len(set(ids))!=29:
            raise ValueError('Existing human review cannot be overwritten: prediction universe drift')
    write_csv(RESULTS/'prediction_ledger_entity_relations_29.csv',ledger)
    write_csv(RESULTS/'gold_suggestions_original_17_top3.csv',s,fields=['model_assertion_id','report','rank_not_semantic','rank_score_only',
        'model_subject','model_predicate','model_object','gold_relation_candidate_id','gold_assertion_index',
        'gold_subject','gold_predicate','gold_object','gold_status','model_evidence','gold_evidence'])
    write_csv(RESULTS/'event_arguments_excluded_57.csv',data['event_arguments'])
    write_json(RESULTS/'metrics_diagnostic.json',metrics)
    report=(
      '# Week 5 — Registro di pairing semantico, 3 report pilota\n\n'
      f"Gold=169 | baseline ENTITY_RELATION=17 | recuperate G24 YES=12 | sperimentale ENTITY_RELATION=29 | EVENT_ARGUMENT separati=57.\n\n"
      f"Exact *lessicale* baseline: TP={metrics['lexical_exact_baseline_entity_only']['tp']}, F1={metrics['lexical_exact_baseline_entity_only']['f1']:.4f}. "
      f"Exact *lessicale* sperimentale: TP={metrics['lexical_exact_improved_entity_only']['tp']}, F1={metrics['lexical_exact_improved_entity_only']['f1']:.4f}. "
      'Exact lessicale non equivale a semantic F1.\n\n'
      'Le 10 associazioni G24 e le proposte su G09/G11 sono suggerimenti non firmati; nulla viene auto-approvato. '
      'La revisione source-support 12 YES / 2 NO non è un giudizio di matching Gold.\n\n'
      '**Stato partial: NOT_ASSESSED; strict: NOT_ASSESSED; Gate4: NOT_ASSESSED.**\n\n'
      'Compilare `reviews/pair_decisions_29.csv` senza toccare le colonne delle predizioni; '
      'per MATCH inserire gold_relation_candidate_id + gold_assertion_index, ragione e revisore; '
      'per NO_MATCH lasciare vuoti i riferimenti Gold. Per Gold HEDGED compilare modality_review.\n\n'
      'I suggerimenti per le 17 relazioni originali sono classificati da una euristica di testo e overlap, '
      'non sono classificazioni semantiche. Lanciare `--score` solo dopo 29 decisioni definitive.\n\n'
      'La metrica da `--score` è un confronto chiuso rispetto al Gold limitato dei tre report: '
      'non dimostra l\'accuratezza generale né il superamento del Gate4 sui 25 report.\n'
    )
    (RESULTS/'README_results.md').write_text(report,encoding='utf-8')
    if not REVIEW_FILE.exists():
        write_csv(REVIEW_FILE,q)
    return metrics


def main():
    ap=argparse.ArgumentParser()
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true')
    group.add_argument('--run',action='store_true')
    group.add_argument('--score',action='store_true')
    args=ap.parse_args()
    try:
        data=load()
        if args.check_only:
            x=preview(data)
            print('INPUT PASS: Gold=169, baseline ENTITY_RELATION=17, G24 revised YES=12 NO=2, improved=29')
            print('CHECK-ONLY PASS: zero writes, zero Azure/Neo4j; partial NOT_ASSESSED')
        elif args.run:
            m=outputs(data)
            print(f"EXPORT PASS: {RESULTS}")
            print(f"EXACT LEXICAL TP before={m['lexical_exact_baseline_entity_only']['tp']} after={m['lexical_exact_improved_entity_only']['tp']} (not semantic)")
            print(f'PAIR REVIEW: {REVIEW_FILE}; 29 independent decisions required')
            print('PARTIAL/STRICT/GATE4 NOT_ASSESSED; zero Azure/Neo4j')
        else:
            if not REVIEW_FILE.is_file():raise ValueError('First run --run to generate review CSV')
            result=score_one_to_one(data,read_csv(REVIEW_FILE))
            if not result['complete']:
                print(f"SCORE BLOCKED: unresolved={len(result['unresolved_predictions'])}/29; zero writes")
                print('Partial F1 NOT ASSESSED; complete human pair decisions first')
                return 2
            write_json(RESULTS/'scores_after_human_pair_review.json',{
               'version':'week5-pilot3-pair-adjudication-v1',
               'label':'HUMAN_PAIR_ADJUDICATED_PILOT3_CLOSED_WORLD_NOT_GATE4',
               'metric_scope':'ENTITY_RELATION vs annotated Gold relation assertions; EVENT_ARGUMENT excluded',
               'scores':result['metrics'],'gold3_not_25':True,
               'strict_typed':None,'gate4':'NOT_ASSESSED',
               'review_file_sha256':sha(REVIEW_FILE),'input_sha256':data['inputs_sha256']})
            write_csv(RESULTS/'approved_one_to_one_pairs.csv',result['pairs'])
            used={(p['report'],p['gold_relation_candidate_id'],p['gold_assertion_index']) for p in result['pairs']}
            write_csv(RESULTS/'unmatched_gold.csv',[g for g in data['gold'] if (g['report'],g['relation_candidate_id'],g['assertion_index']) not in used])
            print(f"SCORE PASS: pairs={result['matched_pairs']} - saved pilot3 closed-world scores; Gate4 NOT_ASSESSED")
    except (ValueError,KeyError,FileNotFoundError,UnicodeError,AssertionError) as exc:
        print('FAIL:',exc)
        return 2
    return 0


if __name__=='__main__':raise SystemExit(main())
