"""Week 5 pilot3: reproducible, read-only input audit + lexical scoring + semantic review queue.

This program deliberately DOES NOT infer partial or strict F1 from mere evidence overlap.
Python stdlib only. No Azure, Neo4j, external requests, or project-root changes.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'outputs' / 'week5' / 'pilot3-evaluation-v1'
INPUTS = BASE / 'inputs'
RESULTS = BASE / 'results'
REPORT_FILES = {
    'CM:ca7fb7c0312305d20e41bff716082169ff5f5a01': ('G09', 'G09.txt'),
    'AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c': ('G11', 'G11.txt'),
    'AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6': ('G24', 'G24.txt'),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(s: str) -> str:
    """Minimal orthographic normalization; not semantic equivalence."""
    s = unicodedata.normalize('NFKC', str(s)).casefold()
    return ' '.join(s.split()).strip(' \t\n\r.,;:()[]')


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def int_field(row: dict, field: str) -> int:
    return int(row[field])


def span_overlap(a: dict, b: dict) -> tuple[int, float, float]:
    a0, a1 = int_field(a, 'evidence_start_char'), int_field(a, 'evidence_end_char_exclusive')
    b0, b1 = int_field(b, 'evidence_start_char'), int_field(b, 'evidence_end_char_exclusive')
    overlap = max(0, min(a1, b1) - max(a0, b0))
    min_len = max(1, min(a1-a0, b1-b0))
    union = max(1, max(a1,b1) - min(a0,b0))
    return overlap, round(overlap/min_len, 6), round(overlap/union, 6)


def surface_similarity(a: str, b: str) -> float:
    x, y = norm(a), norm(b)
    if not x or not y:
        return 0.
    if x == y:
        return 1.
    # Token intersection alone is not semantic equality; only ranking heuristic.
    xs, ys = set(x.split()), set(y.split())
    jacc = len(xs & ys) / len(xs | ys) if (xs | ys) else 0.
    return round(max(jacc * .75, SequenceMatcher(None, x, y).ratio()*.60), 6)


def exact_key(report_id: str, subj: str, pred: str, obj: str) -> tuple[str, str, str, str]:
    # Direction is preserved; entity types and modality are NOT available on both sides.
    return report_id, norm(subj), norm(pred), norm(obj)


def exact_counts(gold: list[dict], model: list[dict]) -> dict:
    g = Counter(exact_key(r['report_id'],r['subject_surface'],r['predicate'],r['object_surface']) for r in gold)
    m = Counter(exact_key(r['report_id'],r['subject_surface'],r['predicate'],r['object_surface']) for r in model)
    tp = sum(min(g[k],m[k]) for k in g.keys() & m.keys())
    fp = len(model)-tp
    fn = len(gold)-tp
    precision = tp/len(model) if model else None
    recall = tp/len(gold) if gold else None
    f1 = 2*tp/(len(model)+len(gold)) if model or gold else None
    return {'gold':len(gold),'predictions':len(model),'tp':tp,'fp':fp,'fn':fn,
            'precision':precision,'recall':recall,'f1':f1}


def validate_inputs() -> tuple[list[dict], list[dict], dict]:
    manifest = json.loads((INPUTS/'input_manifest.json').read_text(encoding='utf-8'))
    for name, expected in manifest['input_sha256'].items():
        path = INPUTS/name
        if not path.is_file() or sha256(path) != expected:
            raise ValueError(f'Input mancante o SHA256 non corretto: {name}')
    entities = read_csv(INPUTS/'gold_entity_inventory_v1_2.csv')
    gold_rows = read_csv(INPUTS/'gold_relation_assertions_v1_2.csv')
    model = read_csv(INPUTS/'model_neo4j_pilot3.csv')
    pres = read_csv(INPUTS/'gold_relation_presence_v1_2.csv')
    if len(entities) != 448 or len(gold_rows) != 169 or len(model)!=74 or len(pres)!=491:
        raise ValueError('Cardinalita non corrisponde al Gold pilot3 congelato')
    if Counter(r['gold_presence'] for r in pres) != {'PRESENT':166,'ABSENT':325}:
        raise ValueError('Gold relation-presence non conforme al freeze')
    if len({r['assertion_id'] for r in model})!=len(model):
        raise ValueError('Assertion ID duplicati nell export Neo4j')
    if set(r['report_id'] for r in gold_rows) != set(REPORT_FILES) or set(r['report_id'] for r in model)!=set(REPORT_FILES):
        raise ValueError('Report pilota incongruenti')
    mention_index = {(r['report_id'],r['candidate_id']):r for r in entities}
    if len(mention_index)!=len(entities):
        raise ValueError('ID mention Gold duplicati')
    texts = {rid:(INPUTS/fname).read_text(encoding='utf-8-sig') for rid,(_,fname) in REPORT_FILES.items()}
    seen_gold=set()
    gold=[]
    for r in gold_rows:
        rid=r['report_id']
        gkey = (rid,r['relation_candidate_id'],r['assertion_index'])
        if gkey in seen_gold: raise ValueError('Gold assertion ID duplicato')
        seen_gold.add(gkey)
        s = mention_index[(rid,r['subject_candidate_id'])]
        o = mention_index[(rid,r['object_candidate_id'])]
        if s['gold_decision']!='PRESENT' or o['gold_decision']!='PRESENT':
            raise ValueError('Asserzione Gold con mention non approvata')
        g=dict(r)
        g['gold_assertion_id'] = f"{r['relation_candidate_id']}::{r['assertion_index']}"
        g['subject_surface']=s['surface']
        g['object_surface']=o['surface']
        g['subject_start_char']=s['start_char']
        g['subject_end_char_exclusive']=s['end_char_exclusive']
        g['object_start_char']=o['start_char']
        g['object_end_char_exclusive']=o['end_char_exclusive']
        gold.append(g)
    for group_name, rows in [('GOLD',gold),('MODEL',model)]:
        for r in rows:
            rid = r['report_id']
            a = int_field(r, 'evidence_start_char')
            b = int_field(r, 'evidence_end_char_exclusive')
            if a<0 or b<=a or b>len(texts[rid]) or texts[rid][a:b]!=r['evidence_text']:
                raise ValueError(f'Span {group_name} non coerente col testo: {rid} {a}:{b}')
    return gold, model, manifest


def rank_pair(g: dict, m: dict) -> dict:
    if g['report_id'] != m['report_id']:
        raise ValueError('Non confrontare report differenti')
    overlap, shorter, iou = span_overlap(g,m)
    ss = surface_similarity(g['subject_surface'],m['subject_surface'])
    oo = surface_similarity(g['object_surface'],m['object_surface'])
    rs = surface_similarity(g['subject_surface'],m['object_surface'])
    ro = surface_similarity(g['object_surface'],m['subject_surface'])
    pred = surface_similarity(g['predicate'],m['predicate'])
    # Ranking only: never classify a TP from this numeric score.
    rank = round(35*ss + 35*oo + 18*shorter + 8*iou + 9*pred - 12*(rs+ro>ss+oo), 4)
    return {'overlap_chars':overlap,'overlap_frac_shorter':shorter,'span_iou':iou,
            'subject_similarity':ss,'object_similarity':oo,'reverse_endpoint_similarity':round((rs+ro)/2,6),
            'predicate_similarity':pred,'rank_score':rank}


def all_pairs(gold: list[dict], model: list[dict]) -> list[dict]:
    by_rid=defaultdict(list)
    for g in gold:by_rid[g['report_id']].append(g)
    out=[]
    for m in model:
        for g in by_rid[m['report_id']]:
            d=rank_pair(g,m)
            out.append({
                'report':REPORT_FILES[m['report_id']][0],
                'report_id':m['report_id'],
                'gold_assertion_id':g['gold_assertion_id'],
                'model_assertion_id':m['assertion_id'],
                'model_kind':m['assertion_kind'],
                'gold_subject':g['subject_surface'],'gold_predicate':g['predicate'],'gold_object':g['object_surface'],
                'gold_status':g['assertion_status'],
                'model_subject':m['subject_surface'],'model_predicate':m['predicate'],'model_object':m['object_surface'],
                'gold_span':f"{g['evidence_start_char']}:{g['evidence_end_char_exclusive']}",
                'model_span':f"{m['evidence_start_char']}:{m['evidence_end_char_exclusive']}",
                **d,
                'gold_evidence':g['evidence_text'],
                'model_evidence':m['evidence_text']
            })
    return out


def shortlist(pairs: list[dict], top_model: int = 5, top_gold: int = 2) -> list[dict]:
    mindex, gindex=defaultdict(list),defaultdict(list)
    for row in pairs:
        mindex[row['model_assertion_id']].append(row)
        gindex[row['gold_assertion_id']].append(row)
    picks=set()
    def sk(r):return (-r['rank_score'],-r['overlap_chars'],r['gold_assertion_id'],r['model_assertion_id'])
    for group in mindex.values():
        picks.update((r['gold_assertion_id'],r['model_assertion_id']) for r in sorted(group,key=sk)[:top_model])
    for group in gindex.values():
        picks.update((r['gold_assertion_id'],r['model_assertion_id']) for r in sorted(group,key=sk)[:top_gold])
    chosen=[r for r in pairs if (r['gold_assertion_id'],r['model_assertion_id']) in picks]
    return sorted(chosen,key=lambda r:(r['report'],-r['rank_score'],r['gold_assertion_id'],r['model_assertion_id']))


def write_csv(path: Path, rows: list[dict], columns: list[str]|None=None):
    if columns is None:
        if not rows: raise ValueError('Nessuna riga da esportare')
        columns=list(rows[0])
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore')
        w.writeheader(); w.writerows(rows)


def evaluate(gold: list[dict],model: list[dict]) -> dict:
    all_scores=exact_counts(gold,model)
    er=[x for x in model if x['assertion_kind']=='ENTITY_RELATION']
    only_scores=exact_counts(gold,er)
    per=[]
    for rid,(gid,_) in REPORT_FILES.items():
        gs=[x for x in gold if x['report_id']==rid]
        ms=[x for x in model if x['report_id']==rid]
        mr=[x for x in ms if x['assertion_kind']=='ENTITY_RELATION']
        per.append({'report':gid,'report_id':rid,'gold_assertions':len(gs),
                    'model_all':len(ms),'model_entity_relations':len(mr),
                    'model_event_arguments':len(ms)-len(mr),
                    'exact_lexical_tp_all':exact_counts(gs,ms)['tp'],
                    'exact_lexical_tp_entity_relations_only':exact_counts(gs,mr)['tp']})
    return {'version':'week5-pilot3-evaluation-v1','status':'PILOT_DIAGNOSTIC_NOT_GATE4',
            'gold_reports':len(REPORT_FILES),'gold_relation_assertions':len(gold),
            'model_assertions':len(model),'model_entity_relations':len(er),
            'model_event_arguments':len(model)-len(er),
            'lexical_exact_operational_all_model':all_scores,
            'lexical_exact_operational_entity_relations_only':only_scores,
            'partial_semantic':{'precision':None,'recall':None,'f1':None,'status':'REQUIRES_SEMANTIC_ADJUDICATION'},
            'strict_typed':{'precision':None,'recall':None,'f1':None,'status':'TYPES_NOT_AVAILABLE_FOR_BOTH_GOLD_AND_EXPORT'},
            'gate4':{'status':'NOT_ASSESSED','required_partial_f1':0.75},
            'per_report':per,
            'limitations':['Exact e solo coincidenza delle triple normalizzate (direzione preservata), non sinonimia semantica.',
                           'I 57 EVENT_ARGUMENT del modello non sono direttamente comparabili al Gold entity-pair.',
                           'Ranking dei candidati non assegna mai automaticamente TP.',
                           'Il Gold congelato e limitato ai tre report G09/G11/G24, non a 25 report.',
                           'Partial e strict richiedono un protocollo di giudizio e campi compatibili; Gate 4 non valutato.']}


def report_md(metrics: dict,allpairs_count:int,queue_count:int) -> str:
    m=metrics
    lines=['# Week 5 — Valutazione pilot3 (baseline diagnostica)', '',
       '## Integrita degli input',
       f"- Gold Week 4a: **{m['gold_relation_assertions']}** relazioni semantiche sui 3 report congelati.",
       f"- Neo4j Week 3: **{m['model_assertions']}** asserzioni ({m['model_entity_relations']} ENTITY_RELATION; {m['model_event_arguments']} EVENT_ARGUMENT).",
       '- SHA-256 dei file sorgenti e slice di evidence rispetto ai report: verificati.', '',
       '## Valutazione attualmente possibile',
       '- Criterio **exact lessicale operativo**: triple (soggetto, predicato, oggetto) identiche dopo NFKC, casefold e spazi, con direzione preservata; tipi ignorati.',
       f"- Exact su tutte le asserzioni: TP={m['lexical_exact_operational_all_model']['tp']}, F1={m['lexical_exact_operational_all_model']['f1']}.",
       f"- Exact solo ENTITY_RELATION: TP={m['lexical_exact_operational_entity_relations_only']['tp']}, F1={m['lexical_exact_operational_entity_relations_only']['f1']}.",
       '- **Partial semantico: NON CALCOLATO.** Le evidenze sovrapposte, l uguaglianza degli endpoint o la similarita testuale non sono di per se un TP.',
       '- **Strict con tipi: NON CALCOLATO.** I tipi delle due entita non sono forniti in maniera omogenea dal Gold e dall export disponibile.',
       '- **Gate 4: NON VALUTATO.** Nessuna conclusione sulla soglia F1 partial ≥ 0,75.', '',
       '## Allineamento da revisionare',
       f'- Universo completo di coppie Gold × modello nello stesso report: **{allpairs_count}** (nessun filtro semantico).',
       f'- Shortlist di revisione prioritaria: **{queue_count}** coppie; il punteggio e una priorita euristica, non un giudizio di correttezza.',
       '- Ciascuna riga del template e PENDING; compilare i campi umani solo dopo verifica delle frasi e dei ruoli.',
       '- Se un abbinamento corretto non appare nella shortlist, cercarlo nell universo completo delle coppie.', '',
       '## Interpretazione',
       'Una F1 exact lessicale bassa indica soprattutto divergenze di rappresentazione e predicati schema-free: non dimostra da sola che le asserzioni siano semanticamente errate.',
       'Il Gold della Week 4a valuta relazioni su coppie di entita, mentre il Layer 1 contiene anche argomenti di evento. Definire in anticipo la proiezione comparabile e la policy per EVENT_ARGUMENT prima di attribuire una F1 partial.', '',
       '## Prossime attivita',
       '1. Revisionare le migliori associazioni e costruire un protocollo di adjudication semanticamente indipendente.',
       '2. Stabilire come trattare gli EVENT_ARGUMENT (trasformazione giustificata oppure valutazione separata).',
       '3. Estendere il Gold oppure dichiarare esplicitamente che il risultato e relativo solo al pilot3.',
       '4. Eseguire Neo4j GraphRAG FREE e LlamaIndex sui medesimi report e identico protocollo di scoring.', '']
    return '\n'.join(lines)


def run(write: bool) -> dict:
    gold, model, manifest = validate_inputs()
    metrics=evaluate(gold,model)
    pairs=all_pairs(gold,model)
    queue=shortlist(pairs)
    metrics['complete_within_report_pairs']=len(pairs)
    metrics['shortlist_pairs']=len(queue)
    metrics['gold_spans_verified']=len(gold)
    metrics['model_spans_verified']=len(model)
    metrics['source_input_sha256']=manifest['input_sha256']
    if write:
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS/'evaluation_metrics.json').write_text(json.dumps(metrics,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        write_csv(RESULTS/'report_counts.csv',metrics['per_report'])
        reduced_keys=['report','report_id','gold_assertion_id','model_assertion_id','model_kind',
                      'rank_score','overlap_chars','overlap_frac_shorter','span_iou',
                      'subject_similarity','object_similarity','reverse_endpoint_similarity','predicate_similarity']
        write_csv(RESULTS/'all_within_report_candidate_pairs.csv',pairs,reduced_keys)
        write_csv(RESULTS/'ranked_review_shortlist.csv',queue)
        # Lightweight first review pass: one best-ranked Gold candidate for each
        # ENTITY_RELATION (17), with NO automatic semantic acceptance.
        er_by_model = defaultdict(list)
        for r in queue:
            if r['model_kind'] == 'ENTITY_RELATION':
                er_by_model[r['model_assertion_id']].append(r)
        er_first = []
        for mid, candidates in sorted(er_by_model.items()):
            er_first.append(sorted(candidates, key=lambda r:(-r['rank_score'],r['gold_assertion_id']))[0])
        write_csv(RESULTS/'entity_relation_first_pass_17.csv',er_first)
        decisions_file=RESULTS/'human_pair_review_template.csv'
        if not decisions_file.exists():
            decision_columns=['report','gold_assertion_id','model_assertion_id','model_kind',
                              'human_decision','review_scope','reviewer','review_date','rationale']
            decisions=[]
            for r in queue:
                decisions.append({'report':r['report'],'gold_assertion_id':r['gold_assertion_id'],
                                  'model_assertion_id':r['model_assertion_id'],'model_kind':r['model_kind'],
                                  'human_decision':'PENDING','review_scope':'PILOT3_SINGLE_PAIR',
                                  'reviewer':'','review_date':'','rationale':''})
            write_csv(decisions_file,decisions,decision_columns)
        (RESULTS/'evaluation_report.md').write_text(report_md(metrics,len(pairs),len(queue)),encoding='utf-8')
        sha={p.name:sha256(p) for p in sorted(RESULTS.iterdir()) if p.is_file() and p.name!='results_manifest_sha256.json'}
        (RESULTS/'results_manifest_sha256.json').write_text(json.dumps({'version':metrics['version'],'input_manifest_sha256':sha256(INPUTS/'input_manifest.json'),'output_sha256':sha},indent=2)+'\n',encoding='utf-8')
    return metrics


def main():
    parser=argparse.ArgumentParser(description='Week 5: pilot3 evaluation offline')
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only',action='store_true')
    group.add_argument('--run',action='store_true')
    args=parser.parse_args()
    try:
        m=run(write=args.run)
    except (ValueError,FileNotFoundError,KeyError,UnicodeDecodeError) as e:
        print('FAIL:',e); raise SystemExit(2) from e
    print(f"INPUT PASS: Gold={m['gold_relation_assertions']} | model={m['model_assertions']} | reports={m['gold_reports']} | SHA + span PASS")
    print(f"EXACT LEXICAL: TP={m['lexical_exact_operational_all_model']['tp']} | F1={m['lexical_exact_operational_all_model']['f1']} (non semantico)")
    print(f"PARTIAL/STRICT: non valutati | Gate4={m['gate4']['status']}")
    print(('EXPORT PASS: '+str(RESULTS)) if args.run else 'CHECK-ONLY PASS: zero scritture, zero Azure/Neo4j')

if __name__=='__main__':
    main()
