#!/usr/bin/env python3
"""Conservative, reproducible STEP12 *diagnostic*, NOT a canonical F1 score.
Reads frozen Week4a.zip and a three-report Neo4j RelationAssertion export.
Read-only inputs, no DB/Azure connections. Python stdlib only.
"""
import argparse, collections, csv, hashlib, io, json, unicodedata, zipfile
from pathlib import Path

DEFAULT_OUTPUT = Path('outputs/week4/week4b/week4b-step12-assertion-alignment-v1')
GOLD_ASSERTIONS = 'week4_final_gold_relation_assertions_v1_2.csv'
GOLD_PRESENCE = 'week4_final_gold_relation_presence_v1_2.csv'
GOLD_FREEZE = 'freeze_receipt_final_gold_relation_v1_2.json'


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def norm(s):
    return ' '.join(unicodedata.normalize('NFKC', str(s)).casefold().split())


def overlap(a,b,c,d):
    return max(0, min(b,d)-max(a,c))


def parse_csv(raw):
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline='')))


def inzip(z, suffix):
    hits = [n for n in z.namelist() if n.endswith(suffix)]
    if len(hits)!=1:
        raise ValueError('Atteso un solo file '+suffix+'; trovati '+str(len(hits)))
    return hits[0],z.read(hits[0])


def evaluate(gold_zip:Path, model_csv:Path):
    with zipfile.ZipFile(gold_zip) as z:
        _, ga_data=inzip(z,GOLD_ASSERTIONS)
        _, gp_data=inzip(z,GOLD_PRESENCE)
        _, fr_data=inzip(z,GOLD_FREEZE)
        gold=parse_csv(ga_data)
        presence=parse_csv(gp_data)
        freeze=json.loads(fr_data)
        expected=freeze['hashes']['final_gold_relation_assertions_csv_sha256']
        if expected!=sha256(ga_data):
            raise ValueError('SHA-256 Gold assertions diverso dal freeze della Week4a')
        if freeze['status']!='WEEK4_FINAL_GOLD_RELATION_V1_2_FROZEN':
            raise ValueError('Gold Week4a non congelato')
        input_files=[x for x in z.namelist() if '/pilot_v1/input/' in x and x.endswith('.txt')]
        tdict={}
        for name in input_files:
            for g in ('G09','G11','G24'):
                if Path(name).name.startswith(g+'__'):
                    tdict[g]=z.read(name).decode('utf-8-sig')
        if set(tdict)!={'G09','G11','G24'}:raise ValueError('Testi di origine Gold incompleti')
        texts={}
        for r in gold:
            rid=r['report_id'];gid=r['gold_id'];t=tdict[gid]
            if rid in texts and texts[rid]!=t:raise ValueError('Testo report incoerente')
            texts[rid]=t
    mb=model_csv.read_bytes()
    model=parse_csv(mb)
    if len(gold)!=169 or len(presence)!=491:raise ValueError('Gold cardinalità non attesa')
    if len(model)!=len({r['assertion_id'] for r in model}):raise ValueError('assertion_id duplicati')
    if set(r['report_id'] for r in model)!=set(texts):raise ValueError('Report dell’export non coincidono con il Gold')
    gold_keys={r['relation_candidate_id']:r for r in presence}
    if len(gold_keys)!=len(presence):raise ValueError('relation_candidate_id duplicato')
    presence_present={r['relation_candidate_id'] for r in presence if r['gold_presence']=='PRESENT'}
    if len(presence_present)!=166:raise ValueError('Gold PRESENT non atteso')
    if {r['relation_candidate_id'] for r in gold}!=presence_present:raise ValueError('Gold semantico diverso dal Gold presenza')
    for r in gold:
        s,e=int(r['evidence_start_char']),int(r['evidence_end_char_exclusive'])
        if not (0<=s<=e<=len(texts[r['report_id']]) and texts[r['report_id']][s:e]==r['evidence_text']):
            raise ValueError('Gold evidence/offset invalido: '+r['relation_candidate_id'])
    for r in model:
        if r['assertion_kind'] not in ('ENTITY_RELATION','EVENT_ARGUMENT'):
            raise ValueError('assertion_kind non riconosciuto')
        s,e=int(r['evidence_start_char']),int(r['evidence_end_char_exclusive'])
        if not (0<=s<=e<=len(texts[r['report_id']]) and texts[r['report_id']][s:e]==r['evidence_text']):
            raise ValueError('Neo4j evidence/offset invalido: '+r['assertion_id'])
    matching_rows=[];per_model=[];gold_overlaps_all=set();gold_overlaps_ER=set()
    gold_by_report=collections.defaultdict(list)
    for r in gold:gold_by_report[r['report_id']].append(r)
    for r in model:
        rs,re=int(r['evidence_start_char']),int(r['evidence_end_char_exclusive'])
        overlap_count=0;any_endpoint=False;both_endpoint=False;both_and_overlap=False
        for g in gold_by_report[r['report_id']]:
            gs,ge=int(g['evidence_start_char']),int(g['evidence_end_char_exclusive'])
            ol=overlap(rs,re,gs,ge)
            cand=gold_keys[g['relation_candidate_id']]
            surface={cand['endpoint_1_candidate_id']:cand['endpoint_1_surface'],
                     cand['endpoint_2_candidate_id']:cand['endpoint_2_surface']}
            if g['subject_candidate_id'] not in surface or g['object_candidate_id'] not in surface:
                raise ValueError('Endpoint Gold non presente nel candidate universe: '+g['relation_candidate_id'])
            sub=norm(surface[g['subject_candidate_id']]);obj=norm(surface[g['object_candidate_id']])
            sm=norm(r['subject_surface']);om=norm(r['object_surface'])
            one=(sm in (sub,obj) or om in (sub,obj))
            two_direct=(sm==sub and om==obj)
            any_endpoint|=one
            both_endpoint|=two_direct
            if ol>0:
                overlap_count+=1
                gold_overlaps_all.add((g['relation_candidate_id'],g['assertion_index']))
                if r['assertion_kind']=='ENTITY_RELATION':
                    gold_overlaps_ER.add((g['relation_candidate_id'],g['assertion_index']))
            if ol>0 and two_direct and r['assertion_kind']=='ENTITY_RELATION':
                both_and_overlap=True
                matching_rows.append({
                    'report_id':r['report_id'],
                    'model_assertion_id':r['assertion_id'],
                    'model_predicate':r['predicate'],
                    'gold_relation_candidate_id':g['relation_candidate_id'],
                    'gold_assertion_index':g['assertion_index'],
                    'gold_predicate':g['predicate'],
                    'gold_subject':surface[g['subject_candidate_id']],
                    'gold_object':surface[g['object_candidate_id']],
                    'model_subject':r['subject_surface'],'model_object':r['object_surface'],
                    'overlap_chars':ol,
                    'exact_predicate_label':r['predicate']==g['predicate'],
                    'manual_semantic_validation':'NOT_PERFORMED',
                    'interpretation':'STRUCTURAL_CANDIDATE_NOT_TRUE_POSITIVE',
                })
        per_model.append({
            'report_id':r['report_id'],'assertion_id':r['assertion_id'],
            'assertion_kind':r['assertion_kind'],'predicate':r['predicate'],
            'overlaps_any_gold_evidence':overlap_count>0,
            'number_gold_assertion_span_overlaps':overlap_count,
            'has_any_gold_endpoint_surface_match':any_endpoint,
            'has_both_gold_endpoint_surfaces_directed_any_span':both_endpoint,
            'has_directed_endpoints_and_evidence_overlap_with_gold':both_and_overlap,
        })
    gold_labels_by_report=collections.defaultdict(set)
    for r in gold:gold_labels_by_report[r['report_id']].add(norm(r['predicate']))
    exact_labels=sum(norm(r['predicate']) in gold_labels_by_report[r['report_id']] for r in model)
    groups=[]
    for rid in sorted(texts):
        groups.append({'report_id':rid,'gold_assertions':sum(g['report_id']==rid for g in gold),
                       'model_assertions':sum(m['report_id']==rid for m in model),
                       'model_entity_relations':sum(m['report_id']==rid and m['assertion_kind']=='ENTITY_RELATION' for m in model),
                       'model_event_arguments':sum(m['report_id']==rid and m['assertion_kind']=='EVENT_ARGUMENT' for m in model)})
    summary={
        'status':'PASS_DIAGNOSTIC_NOT_PRF1','protocol':'step12_gold_model_assertion_diagnostic_v1',
        'gold_gate3':'PASS','gold_reports':len(texts),'gold_presence_candidates':len(presence),
        'gold_presence_present':len(presence_present),'gold_semantic_assertions':len(gold),
        'model_assertions':len(model),'model_entity_relations':sum(r['assertion_kind']=='ENTITY_RELATION' for r in model),
        'model_event_arguments':sum(r['assertion_kind']=='EVENT_ARGUMENT' for r in model),
        'gold_exact_span_verified':len(gold),'model_exact_span_verified':len(model),
        'model_labels_found_in_same_report_gold_normalized':exact_labels,
        'models_with_any_gold_evidence_overlap':sum(x['overlaps_any_gold_evidence'] for x in per_model),
        'entity_relations_with_any_gold_evidence_overlap':sum(x['overlaps_any_gold_evidence'] and x['assertion_kind']=='ENTITY_RELATION' for x in per_model),
        'event_arguments_with_any_gold_evidence_overlap':sum(x['overlaps_any_gold_evidence'] and x['assertion_kind']=='EVENT_ARGUMENT' for x in per_model),
        'gold_assertions_with_any_model_span_overlap':len(gold_overlaps_all),
        'gold_assertions_with_any_entity_relation_span_overlap':len(gold_overlaps_ER),
        'entity_relations_with_structural_candidates':sum(x['has_directed_endpoints_and_evidence_overlap_with_gold'] for x in per_model),
        'structural_candidate_pairs_gold_model':len(matching_rows),
        'by_report':groups,
        'limitations':[
          'Gold relazioni entity-pair, model 57 EVENT_ARGUMENT: task non direttamente comparabili',
          'Label match non misura equivalenza semantica: nessuna F1 canonicalizzazione calcolabile',
          'Evidence span overlap non equivale a vero positivo',
          'Matching endpoints casefold/NFKC/whitespace identifica soltanto candidati strutturali',
          'Il Gold non contiene giudizi indipendenti pairwise di equivalenza tra predicati',
          'Nessuna merge decision modificata e nessuna scrittura Neo4j/Azure',
        ],
        'input_sha256':{'week4a_zip':sha256(gold_zip.read_bytes()),
                        'neo4j_export_csv':sha256(mb),
                        'gold_assertions_csv':sha256(ga_data),
                        'gold_presence_csv':sha256(gp_data)},
        'precision':None,'recall':None,'f1':None,
    }
    if summary['entity_relations_with_structural_candidates']!=3:
        raise ValueError('Numero ancore strutturali inatteso: controllare input')
    return summary,matching_rows,per_model


def csv_bytes(rows):
    buf=io.StringIO(newline='');cols=list(rows[0]) if rows else []
    writer=csv.DictWriter(buf,fieldnames=cols,lineterminator='\n');writer.writeheader();writer.writerows(rows)
    return buf.getvalue().encode('utf-8')


def render_report(s):
    b=s['by_report'];rows='\n'.join(f"| {i['report_id']} | {i['gold_assertions']} | {i['model_assertions']} | {i['model_entity_relations']} | {i['model_event_arguments']} |" for i in b)
    return f"""# STEP 12 — Audit di allineamento asserzioni Gold / Neo4j

**Stato: {s['status']}**. Questo audit è diagnostico e non assegna precision, recall o F1 canonica.

## Input congelati
- Week4a: 3 report, Gold v1.2 congelato e Gate 3 PASS.
- Gold presenza relazioni: {s['gold_presence_candidates']} coppie candidate, {s['gold_presence_present']} PRESENT.
- Gold semantico: **{s['gold_semantic_assertions']} asserzioni**.
- Export Neo4j: **{s['model_assertions']} asserzioni**, {s['model_entity_relations']} ENTITY_RELATION e {s['model_event_arguments']} EVENT_ARGUMENT.

| Report ID | Gold | Model | ENTITY_RELATION | EVENT_ARGUMENT |
|---|---:|---:|---:|---:|
{rows}

## Integrità evidence
- Gold: **{s['gold_exact_span_verified']}/{s['gold_semantic_assertions']}** offset e slice testuali esatti.
- Neo4j: **{s['model_exact_span_verified']}/{s['model_assertions']}** offset e slice testuali esatti.

## Diagnostiche (NON metriche di accuratezza)
- Etichette predicato Neo4j che compaiono nel Gold dello **stesso report** dopo normalizzazione Unicode/casefold/spazi: **{s['model_labels_found_in_same_report_gold_normalized']}/{s['model_assertions']}**.
- Asserzioni Neo4j con span sovrapposto a una qualsiasi evidence Gold: **{s['models_with_any_gold_evidence_overlap']}/{s['model_assertions']}** ({s['entity_relations_with_any_gold_evidence_overlap']} ENTITY_RELATION; {s['event_arguments_with_any_gold_evidence_overlap']} EVENT_ARGUMENT).
- Asserzioni Gold con almeno un evidence span sovrapposto a un'asserzione Neo4j: **{s['gold_assertions_with_any_model_span_overlap']}/{s['gold_semantic_assertions']}**, di cui **{s['gold_assertions_with_any_entity_relation_span_overlap']}** con ENTITY_RELATION.
- `ENTITY_RELATION` con almeno un candidato Gold avente **stessi soggetto/oggetto direzionali**, dopo normalizzazione minimale, ed **evidence sovrapposta**: **{s['entity_relations_with_structural_candidates']}/{s['model_entity_relations']}**; risultano **{s['structural_candidate_pairs_gold_model']}** associazioni candidate (una predizione può collegarsi a più annotazioni Gold).

## Esempi di candidate strutturali
- `APT15 — used tool → RemoteExec` (Neo4j) contro `APT15 — uses → RemoteExec` (Gold).
- `APT15 — uses backdoor → Royal DNS` (Neo4j) contro `APT15 — uses / operates through → Royal DNS` (Gold, due annotazioni).
- `APT15 — uses backdoor → BS2005` (Neo4j) contro alcune annotazioni Gold `uses / operates through` con gli stessi endpoint.

I candidati sono nel CSV `strict_endpoint_evidence_candidates.csv`. **Non vengono promossi a veri positivi**, né autorizzano merge semantici.

## Valutabilità
Non sono calcolate **precision, recall e F1**: il Gold è annotato su coppie di entità, mentre l'export comprende 57 EVENT_ARGUMENT e predicati schema-free; il Gold non contiene giudizi indipendenti di equivalenza `predicate A == predicate B`. La mancata corrispondenza esatta delle etichette non significa errore semantico.

Per uno score dell'estrazione occorre una regola di allineamento tipizzato tra asserzioni del modello e candidate relation pair, con adjudication semantica dei match e gestione degli argomenti evento. Per valutare la **canonicalizzazione dei predicati** servirebbe un sottoinsieme Gold con giudizi indipendenti di equivalenza / non-equivalenza tra coppie, che non è contenuto nel Gold corrente.

## Reproducibilità
Il manifest `input_sha256` in JSON vincola gli input; lo script non modifica file originali, non interroga Neo4j e non usa Azure.
"""


def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gold-zip',type=Path,required=True)
    p.add_argument('--neo4j-csv',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,default=DEFAULT_OUTPUT)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument('--check-only',action='store_true')
    action.add_argument('--export',action='store_true')
    a=p.parse_args()
    s,align,per_model=evaluate(a.gold_zip,a.neo4j_csv)
    print('INPUT PASS: Gold=%d | Neo4j=%d | offset Gold+Neo4j PASS' % (s['gold_semantic_assertions'],s['model_assertions']))
    print('DIAGNOSTIC: ENTITY_RELATION=%d | EVENT_ARGUMENT=%d | strict candidate model=%d | F1=NON CALCOLABILE' % (s['model_entity_relations'],s['model_event_arguments'],s['entity_relations_with_structural_candidates']))
    if a.check_only:
        print('CHECK-ONLY PASS: zero scritture, zero Azure/Neo4j');return
    a.output_dir.mkdir(parents=True,exist_ok=True)
    files={
        'step12_assertion_alignment_summary.json':(json.dumps(s,ensure_ascii=False,indent=2)+'\n').encode('utf-8'),
        'step12_assertion_alignment_report.md':render_report(s).encode('utf-8'),
        'strict_endpoint_evidence_candidates.csv':csv_bytes(align),
        'model_assertion_overlap_diagnostics.csv':csv_bytes(per_model),
    }
    for name,b in files.items():(a.output_dir/name).write_bytes(b)
    manifests={'status':'AUDIT_FROZEN_REPORT_NOT_FINAL_SEMANTIC_GOLD','files_sha256':{k:sha256(v) for k,v in files.items()},'inputs':s['input_sha256']}
    (a.output_dir/'audit_manifest_sha256.json').write_text(json.dumps(manifests,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('EXPORT PASS: '+str(a.output_dir))

if __name__=='__main__':run()
