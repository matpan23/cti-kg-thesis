#!/usr/bin/env python3
"""Week4b Steps 10–11: conservative audited mapping and provisional metrics.

Standard library only. Offline. Never writes to Neo4j/Azure.
The semantic decision register is human-owned. A pending decision never authorizes a merge.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "week4b_step10_11_policy_metrics_v1"
STAGING_SHA = "854e2ccc3d1db3151ab2701fa68b66db81f94e333bcc4d10394e83df76f8eda5"
BRIDGE_SHA = "181beead59e00726d121b1f90d3b95bb6651e02734a5a957b9b3aa8414d948dd"
EVIDENCE_SHA = "924b4752ca5b37bf43b2a891b7fcd166b0465b5675ca2af2a90dfe7354ca97ec"
STAGING_REL = "outputs/week4/week4b/week4b-step10-staging-v1/raw_to_candidate_qa_staging.csv"
BRIDGE_REL = "outputs/week4/week4b/week4b-week3-label-bridge-v1/raw_label_bridge_complete.csv"
GATE_REL = "outputs/week3/evidence_graph_v1/gate2_audit.json"
OUT_REL = "outputs/week4/week4b/week4b-step10-11-policy-metrics-v1"
DECISIONS_REL = OUT_REL + "/step10_human_decisions_v1.csv"
EVIDENCE_REL = OUT_REL + "/evidence_contexts_41_FROZEN.csv"
KIND = {"entity_relations": "ENTITY_RELATION", "event_arguments": "EVENT_ARGUMENT"}
ALLOWED = {"PENDING", "REJECT_AS_PROPOSED", "HOLD_TYPED_REVIEW", "ORTHOGRAPHIC_CASE_ONLY", "APPROVE_SEMANTIC_MERGE"}

class ValidationError(ValueError):
    pass


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1_048_576), b""):
            h.update(block)
    return h.hexdigest()


def csv_read(p: Path) -> list[dict[str, str]]:
    with p.open(encoding="utf-8-sig", newline="") as f:
        result = list(csv.DictReader(f))
    if not result:
        raise ValidationError(f"CSV senza righe: {p}")
    return result


def assert_source(p: Path, required_sha: str, name: str) -> None:
    if not p.is_file():
        raise ValidationError(f"{name} mancante: {p}; usa --{name} oppure estrai gli ZIP delle fasi precedenti")
    actual = sha256_file(p)
    if actual != required_sha:
        raise ValidationError(f"{name}: SHA256 NON CORRISPONDE: {actual} != {required_sha}. Non bypassare il controllo.")


def safe_int(s: str, name: str) -> int:
    try:
        value = int(s)
    except (ValueError, TypeError):
        raise ValidationError(f"{name} non intero: {s!r}") from None
    if value < 0:
        raise ValidationError(f"{name} negativo")
    return value


def split_member_ids(text: str) -> list[str]:
    return [x.strip() for x in text.split("|") if x.strip()]


def classify_decisions(decisions: list[dict], raw_by_id: dict[str, dict], bridge_by_id: dict[str, dict], evidence: list[dict]) -> tuple[dict[str, dict], dict, list[dict]]:
    per_member = {}
    statuses = Counter()
    evidence_by_group = defaultdict(list)
    for e in evidence:
        if e.get('provenance_path_present') != 'True' or e.get('offsets_match_assertion') != 'True':
            raise ValidationError("Evidenza campionata con offset/path non verificati")
        key = (e['universe'],e['candidate_group_id'],e['proposed_subgroup_id'])
        evidence_by_group[key].append(e)
        if e['predicate_id'] not in raw_by_id:
            raise ValidationError("Evidenza non presente in staging")
        if (raw_by_id[e['predicate_id']]['predicate_raw'] != e['predicate_raw'] or
            raw_by_id[e['predicate_id']]['universe'] != e['universe']):
            raise ValidationError("Etichetta/tipo evidence disallineato")
    keys_seen = set()
    ledger=[]
    for d in decisions:
        key = (d['universe'], d['candidate_group_id'], d['proposed_subgroup_id'])
        if key in keys_seen:
            raise ValidationError(f"Nucleo duplicato: {key}")
        keys_seen.add(key)
        if d['universe'] not in KIND:
            raise ValidationError("Universo non valido nel decision register")
        members = split_member_ids(d['member_ids'])
        if len(members) < 2 or len(members) != len(set(members)):
            raise ValidationError(f"Nucleo con membership non valida: {key}")
        for pid in members:
            if pid not in raw_by_id or pid not in bridge_by_id:
                raise ValidationError(f"Predicato sconosciuto nel registro: {pid}")
            r = raw_by_id[pid]
            if (r['universe'], r['candidate_group_id'], r['proposed_subgroup_id']) != key:
                raise ValidationError(f"Nucleo e mapping disallineati: {pid}")
            if pid in per_member:
                raise ValidationError(f"Predicato in nuclei multipli: {pid}")
            per_member[pid] = d
        sample = evidence_by_group.get(key, [])
        if len(sample) != safe_int(d['sample_count'], 'sample_count'):
            raise ValidationError(f"Numero evidence campionate non coerente per {key}")
        if set(e['predicate_id'] for e in sample) != set(members):
            raise ValidationError(f"Evidenze insufficienti per membri del nucleo {key}")
        occ = sum(safe_int(bridge_by_id[pid]['occurrences_in_neo4j'], pid) for pid in members)
        if occ != safe_int(d['source_occurrences_summed'], 'source_occurrences_summed'):
            raise ValidationError(f"Occorrenze non corrispondenti per {key}")
        decision = d['human_decision'].strip()
        if decision not in ALLOWED:
            raise ValidationError(f"Decisione non valida: {decision}")
        recommendation = d['assistant_recommendation_NOT_APPROVAL']
        if decision != 'PENDING':
            if not (d['reviewer'].strip() and d['decision_rationale'].strip() and d['human_signoff'] == 'YES'):
                raise ValidationError(f"Decisione {decision} senza revisore/motivazione/firma: {key}")
            try:
                dt.date.fromisoformat(d['review_date'])
            except (TypeError, ValueError):
                raise ValidationError(f"Data ISO YYYY-MM-DD non valida: {key}") from None
        if decision == 'APPROVE_SEMANTIC_MERGE':
            if recommendation != 'HOLD_TYPED_REVIEW':
                raise ValidationError(f"Vietata promozione di REJECT o CASE in merge semantico: {key}")
            if not d['approved_canonical_name'].strip():
                raise ValidationError("Manca il nome canonico")
            for flag in ('evidence_checked','endpoint_roles_checked','counterexamples_checked'):
                if d[flag] != 'YES':
                    raise ValidationError(f"APPROVE richiede controllo {flag}=YES: {key}")
            if not d['review_scope_description'].strip():
                raise ValidationError("APPROVE richiede descrizione dell'ambito della validazione")
        elif d['approved_canonical_name'].strip():
            raise ValidationError("Nome canonico senza APPROVE_SEMANTIC_MERGE")
        if decision == 'ORTHOGRAPHIC_CASE_ONLY':
            if recommendation != 'ORTHOGRAPHIC_CASE_ONLY':
                raise ValidationError("CASE_ONLY non ammesso fuori dalla coppia pre-registrata")
            normalized = {unicodedata.normalize('NFKC', raw_by_id[p]['predicate_raw']).casefold() for p in members}
            if len(normalized) != 1:
                raise ValidationError("CASE_ONLY richiede equivalenza esatta per casefold")
        statuses[decision] += 1
        ledger.append({
            'universe': d['universe'], 'candidate_group_id': key[1], 'proposed_subgroup_id': key[2],
            'proposed_name': d['proposed_name'], 'members': len(members),
            'sampled_evidence': len(sample), 'occurrences_in_neo4j': occ,
            'assistant_recommendation_NOT_APPROVAL': recommendation, 'human_decision': decision,
            'reviewer': d['reviewer'], 'review_date': d['review_date'],
            'approved_canonical_name': d['approved_canonical_name'],
            'human_signoff': d['human_signoff']
        })
    if len(decisions) != 7 or len(per_member) != 20 or len(evidence) != 41:
        raise ValidationError("Il registro v1 richiede esattamente 7 nuclei, 20 membri e 41 evidence")
    return per_member, dict(statuses), ledger


def evaluate(staging: list[dict], bridge: list[dict], decisions: list[dict], evidence: list[dict], gate2: dict) -> tuple[dict, list[dict], list[dict], list[dict]]:
    if gate2.get('status') != 'PASS' or gate2.get('checks', {}).get('assertions_with_complete_provenance_path') != 87850:
        raise ValidationError('Il Gate 2 importato non conferma provenance 87850/87850')
    if len(staging) != 33046 or len(bridge) != 33046:
        raise ValidationError("Inventari incompleti: attesi 33046 raw")
    raw_by_id = {}
    by_typed_label = {}
    for r in staging:
        pid = r['predicate_id']; key=(r['universe'],r['predicate_raw'])
        if pid in raw_by_id or key in by_typed_label or r['universe'] not in KIND:
            raise ValidationError(f"Duplicazione o universo ignoto in staging: {pid}")
        if r['canonical_predicate_id'] or r['canonical_predicate_name'] or r['merge_authorized'] != 'NO':
            raise ValidationError("Staging alterato: contiene merge/non-identity")
        raw_by_id[pid]=r; by_typed_label[key]=pid
    bridge_by_id = {}
    total_occ = 0
    for b in bridge:
        pid=b['predicate_id']
        if pid in bridge_by_id or pid not in raw_by_id:
            raise ValidationError(f"Bridge con ID duplicato o sconosciuto: {pid}")
        r = raw_by_id[pid]
        if (r['universe'], r['predicate_raw'],r['embedding_request_id']) != (b['universe'],b['predicate_raw'],b['embedding_request_id']):
            raise ValidationError(f"Join esatto fallito: {pid}")
        if KIND[r['universe']] != b['assertion_kind'] or b['match_status'] != 'EXACT_LABEL_MATCH':
            raise ValidationError(f"Bridge non verificato: {pid}")
        occ=safe_int(b['occurrences_in_neo4j'],'occurrences_in_neo4j')
        if occ < 1: raise ValidationError('Predicato raw senza asserzione')
        total_occ+=occ;bridge_by_id[pid]=b
    if total_occ != 87850 or set(raw_by_id) != set(bridge_by_id):
        raise ValidationError('Coverage bridge non completo (attese 87850 occorrenze)')
    member_decisions, decision_counts, ledger = classify_decisions(decisions,raw_by_id,bridge_by_id,evidence)
    nfc_groups=defaultdict(list)
    embedding_ids=set()
    raw_status=Counter()
    cluster_groups=set()
    for pid,r in raw_by_id.items():
        normalized=unicodedata.normalize('NFKC',r['predicate_raw'])
        nfc_groups[(r['universe'], normalized)].append(pid)
        embedding_ids.add((r['universe'],r['embedding_request_id']))
        raw_status[r['mapping_status']]+=1
        if r['candidate_group_id']:
            cluster_groups.add((r['universe'],r['candidate_group_id']))
    if len(nfc_groups)!=33044 or len(embedding_ids)!=33044 or len(cluster_groups)!=1843:
        raise ValidationError('Metriche frozen (NFKC, embedding, HDBSCAN) non corrispondenti')
    duplicates={k:v for k,v in nfc_groups.items() if len(v)>1}
    if len(duplicates)!=2 or any(len(v)!=2 for v in duplicates.values()):
        raise ValidationError('Le due classi NFKC attese non corrispondono')
    # Human approvals may authorize semantic groups ONLY after rigorous signoff.
    semantic_groups={}
    casefold_groups={}
    for d in decisions:
        ids=split_member_ids(d['member_ids'])
        dkey=(d['universe'],d['candidate_group_id'],d['proposed_subgroup_id'])
        if d['human_decision']=='APPROVE_SEMANTIC_MERGE':
            stable='CAN-'+('ER' if d['universe']=='entity_relations' else 'EA')+'-'+hashlib.sha256(('|'.join(sorted(ids))).encode()).hexdigest()[:14]
            for pid in ids:
                semantic_groups[pid]=(stable, d['approved_canonical_name'])
        if d['human_decision']=='ORTHOGRAPHIC_CASE_ONLY':
            for pid in ids:
                casefold_groups[pid]=dkey
    # Lexical case candidate has no impact by default: requires signed authorization.
    final_lex_keys=set()
    output_rows=[]
    assigned_raw=0;cluster_raw=0;case_changed=0
    for r in staging:
        pid=r['predicate_id']; b=bridge_by_id[pid]
        d=member_decisions.get(pid)
        nfc=unicodedata.normalize('NFKC',r['predicate_raw'])
        if pid in casefold_groups:
            lexical_key=(r['universe'],'CASE:'+nfc.casefold());case_changed+=1
        else:
            lexical_key=(r['universe'],'NFKC:'+nfc)
        final_lex_keys.add(lexical_key)
        if r['candidate_group_id']:
            cluster_raw+=1
        canonical_id,canonical_name=semantic_groups.get(pid,('',''))
        output_rows.append({
            'universe':r['universe'], 'predicate_id':pid, 'predicate_raw':r['predicate_raw'],
            'embedding_request_id':r['embedding_request_id'],
            'orthographic_NFKC_surface':nfc,'orthographic_NFKC_class_size':len(nfc_groups[(r['universe'],nfc)]),
            'lexical_case_policy': 'SIGNED_CASE_ONLY' if pid in casefold_groups else 'NFKC_ONLY',
            'lexical_normalized_surface':nfc.casefold() if pid in casefold_groups else nfc,
            'candidate_group_id':r['candidate_group_id'],
            'proposed_subgroup_id':r['proposed_subgroup_id'],
            'mapping_status':r['mapping_status'],
            'review_recommendation_NOT_APPROVAL':d['assistant_recommendation_NOT_APPROVAL'] if d else '',
            'human_decision':d['human_decision'] if d else 'NOT_REVIEWED',
            'canonical_predicate_id':canonical_id,
            'canonical_predicate_name':canonical_name,
            'semantic_merge_authorized':'YES' if canonical_id else 'NO',
            'lexical_join_week3':'EXACT_ASSERTION_KIND_AND_PREDICATE',
            'assertion_occurrences_in_week3':b['occurrences_in_neo4j'],
            'distinct_reports_for_label':b['distinct_reports_for_label'],
            'example_assertion_id':b['example_assertion_id']
        })
    if len(output_rows)!=33046 or len(final_lex_keys)>len(nfc_groups):
        raise ValidationError('Il mapping finale non conserva tutti i raw / case policy errata')
    # Category separation: lexical compression is not semantic compression.
    approved=[d for d in decisions if d['human_decision']=='APPROVE_SEMANTIC_MERGE']
    approved_semantic_raw=len(semantic_groups)
    potential_class_count=len(staging)-sum(len(split_member_ids(d['member_ids']))-1 for d in approved)
    by_uni = Counter(r['universe'] for r in staging)
    by_occ=Counter()
    for b in bridge: by_occ[b['universe']]+=int(b['occurrences_in_neo4j'])
    review_occ=sum(int(d['source_occurrences_summed']) for d in decisions)
    metrics={
        'version':VERSION,
        'status':'SAFE_BASELINE_COMPLETE_SEMANTIC_VALIDATION_OPEN' if not approved else 'PARTIAL_SIGNED_SEMANTIC_MERGES_NOT_FINAL',
        'week3_gate2_status':'PASS',
        'week3_gate2_assertion_provenance_coverage':1.0,
        'week3_week4b_exact_typed_label_coverage':1.0,
        'raw_predicates':len(staging), 'raw_predicates_by_universe':dict(by_uni),
        'embedding_requests':len(embedding_ids), 'neo4j_assertions':total_occ,
        'assertions_by_universe':dict(by_occ),
        'identity_ratio':1.0,
        'NFKC_distinct_typed_surfaces':len(nfc_groups),
        'NFKC_only_duplicate_classes':len(duplicates),
        'NFKC_only_raw_reduction':len(staging)-len(nfc_groups),
        'NFKC_only_ratio':len(staging)/len(nfc_groups),
        'NFKC_only_reduction_percent':100*(len(staging)-len(nfc_groups))/len(staging),
        'lexical_distinct_with_signed_case_policy':len(final_lex_keys),
        'signed_casefold_member_rows':case_changed,
        'lexical_ratio_with_signed_case_policy':len(staging)/len(final_lex_keys),
        'hdbscan_candidate_groups':len(cluster_groups),
        'hdbscan_assigned_raw_rows':cluster_raw,
        'hdbscan_assigned_embedding_requests':cluster_raw-2,
        'hdbscan_noise_embedding_requests':23422,
        'hdbscan_candidate_coverage_raw':cluster_raw/len(staging),
        'hdbscan_candidate_coverage_embeddings':(cluster_raw-2)/len(embedding_ids),
        'evidence_review_nuclei':len(decisions),
        'evidence_review_unique_raw_predicates':len(member_decisions),
        'evidence_review_sampled_assertions':len(evidence),
        'evidence_review_occurrences_of_covered_labels':review_occ,
        'evidence_review_occurrence_fraction':review_occ/total_occ,
        'evidence_review_sample_fraction_of_covered_occurrences':len(evidence)/review_occ,
        'human_decision_counts':decision_counts,
        'assistant_recommendation_counts_NOT_APPROVAL':dict(Counter(d['assistant_recommendation_NOT_APPROVAL'] for d in decisions)),
        'semantic_merges_approved_groups':len(approved),
        'semantic_merges_approved_member_rows':approved_semantic_raw,
        'semantic_raw_rows_reduced_from_signed_merges':len(staging)-potential_class_count,
        'provisional_identity_plus_approved_semantic_class_count':potential_class_count,
        'provisional_semantic_reduction_ratio_NOT_FINAL':len(staging)/potential_class_count,
        'canonical_semantic_compression_ratio_FINAL':None,
        'semantic_coverage_complete':False,
        'gold_evaluation_status':'NOT_VERIFIED_TWO_INDEPENDENT_ANNOTATORS_REQUIRED',
        'week4b_freeze_status':'NOT_FROZEN',
        'join_limitation':'EXACT_TYPE_AND_LABEL_NOT_ID_TO_SINGLE_ASSERTION',
        'evidence_scope':'41_SAMPLED_ASSERTIONS_NOT_ALL_OCCURRENCES',
    }
    nfc_rows=[]
    for (u, surface),ids in sorted(duplicates.items()):
        nfc_rows.append({'universe':u,'NFKC_surface':surface,'original_surfaces':' | '.join(raw_by_id[i]['predicate_raw'] for i in ids),
                         'predicate_ids':' | '.join(ids),'class_size':len(ids),'semantic_merge_authorized':'NO',
                         'decision_type':'ORTHOGRAPHIC_NFKC_ONLY'})
    return metrics, output_rows, ledger, nfc_rows


def write_csv(path:Path,rows:list[dict]) ->None:
    if not rows: raise ValidationError('Output CSV vuoto')
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def report_md(m:dict)->str:
    return f"""# Week 4b — STEP 10/11: policy conservativa e metriche (v1)\n\n**Stato**: `{m['status']}`. Esportazione offline, nessun nuovo embedding, chiamata Azure, scrittura Neo4j o Gold automatico.\n\n## Input verificati\n\n- Inventario Week 4b: **{m['raw_predicates']:,}** predicati raw, **{m['embedding_requests']:,}** embedding request, due duplicazioni Unicode.\n- Bridge Week 3: **{m['raw_predicates']:,}/{m['raw_predicates']:,}** etichette con join esatto per tipo+testo e **{m['neo4j_assertions']:,}** asserzioni rappresentate.\n- Gate 2 della Week 3: **PASS** per **{m['neo4j_assertions']:,}** asserzioni; ogni asserzione possiede un percorso di provenance completo nell'audit congelato.\n\n## Metriche STEP 11 (baseline, non risultato semantico finale)\n\n| Metrica | Valore |\n|---|---:|\n| Raw predicati | {m['raw_predicates']:,} |\n| Forme NFKC distinte per universo | {m['NFKC_distinct_typed_surfaces']:,} |\n| Duplicazioni NFKC | {m['NFKC_only_duplicate_classes']} classi / {m['NFKC_only_raw_reduction']} righe ridotte |\n| Compressione ortografica NFKC | {m['NFKC_only_ratio']:.8f}× |\n| Riduzione ortografica NFKC | {m['NFKC_only_reduction_percent']:.8f}% |\n| Forme lessicali incluse eventuali decisioni case firmate | {m['lexical_distinct_with_signed_case_policy']:,} |\n| Gruppi candidati HDBSCAN | {m['hdbscan_candidate_groups']:,} |\n| Copertura candidati su embedding request | {m['hdbscan_assigned_embedding_requests']:,}/{m['embedding_requests']:,} ({100*m['hdbscan_candidate_coverage_embeddings']:.2f}%) |\n| Noise HDBSCAN (embedding request) | {m['hdbscan_noise_embedding_requests']:,} |\n| Nuclei esaminati / predicati | {m['evidence_review_nuclei']} / {m['evidence_review_unique_raw_predicates']} |\n| Evidence campionate | {m['evidence_review_sampled_assertions']} |\n| Occorrenze dei predicati revisionati nel grafo | {m['evidence_review_occurrences_of_covered_labels']:,} ({100*m['evidence_review_occurrence_fraction']:.2f}% del grafo) |\n| Merge semantici firmati | {m['semantic_merges_approved_groups']} |\n| Ratio semantico **finale** | **non disponibile** |\n\n## Regole di interpretazione\n\n1. `canonical_predicate_id` e `canonical_predicate_name` restano vuoti per tutti i raw senza approvazione umana esplicita. Il fallback per l'uso applicativo è sempre l'ID raw; non è un ID canonico validato.\n2. `NFKC` e (eventualmente, dopo firma) `CASE_ONLY` modificano soltanto la **vista lessicale**; non dichiarano equivalenza semantica.\n3. `HDBSCAN` produce **candidati**. La copertura {100*m['hdbscan_candidate_coverage_embeddings']:.2f}% non è una precision/recall e non indica predicati canonici.\n4. Le 41 evidence sono un campione mirato, non una valutazione rappresentativa delle {m['evidence_review_occurrences_of_covered_labels']:,} occorrenze. Il Gate 2 certifica il grounding, non la correttezza dei predicati estratti.\n5. Il bridge consente il recupero delle asserzioni per `(assertion_kind, predicate)`, **non** un join 1:1 `predicate_id → assertion_id`.\n6. Le raccomandazioni dell'analisi non sono approvazioni. `REJECT_AS_PROPOSED` riguarda i 3 nuclei completi problematici; per gli altri restano necessari criteri di tipo, direzione, modalità, controesempi e firma.\n7. Il ratio semantico finale resta `null` fino alla validazione di un registro canonico sufficiente a coprire l'inventario. Lo STEP 12 richiede Gold separato con due annotatori indipendenti. Lo STEP 13 non è autorizzato.\n\n## Decisioni umane\n\nModificare **solo** `outputs/week4/week4b/week4b-step10-11-policy-metrics-v1/step10_human_decisions_v1.csv`; nessuno script inserisce `APPROVE_SEMANTIC_MERGE` di propria iniziativa. Per firmare una decisione compilare `reviewer`, `review_date` (YYYY-MM-DD), `decision_rationale` e `human_signoff=YES`. Per una fusione semantica in più occorrono `approved_canonical_name`, controlli `evidence_checked`, `endpoint_roles_checked`, `counterexamples_checked` a `YES`, e `review_scope_description` non vuoto. Il controllo rifiuta promozioni di nuclei già `REJECT_AS_PROPOSED` e del nucleo `ORTHOGRAPHIC_CASE_ONLY` a merge semantico.\n"""


def args_parse():
    ap=argparse.ArgumentParser(description='STEP10/11 policy mapping and preliminary metrics, offline/read-only')
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true')
    mode.add_argument('--export',action='store_true')
    ap.add_argument('--project-root',type=Path,default=Path('.'))
    ap.add_argument('--staging',type=Path)
    ap.add_argument('--bridge',type=Path)
    ap.add_argument('--decisions',type=Path)
    ap.add_argument('--evidence',type=Path)
    ap.add_argument('--gate2',type=Path)
    ap.add_argument('--out',type=Path)
    return ap.parse_args()


def main():
    args=args_parse(); root=args.project_root.resolve()
    script_root=Path(__file__).resolve().parent.parent
    staging=args.staging or root/STAGING_REL
    bridge=args.bridge or root/BRIDGE_REL
    decisions=args.decisions or root/DECISIONS_REL
    evidence=args.evidence or root/EVIDENCE_REL
    gate2=args.gate2 or root/GATE_REL
    out=args.out or root/OUT_REL
    try:
        assert_source(staging, STAGING_SHA, 'staging')
        assert_source(bridge, BRIDGE_SHA, 'bridge')
        assert_source(evidence, EVIDENCE_SHA, 'evidence')
        if not decisions.exists(): raise ValidationError(f'Decision register mancante: {decisions}')
        if not gate2.exists(): raise ValidationError(f'Gate2 non trovato: {gate2}')
        with gate2.open(encoding='utf-8') as f: gate=json.load(f)
        metrics, mapping, ledger, nfkc=evaluate(csv_read(staging),csv_read(bridge),csv_read(decisions),csv_read(evidence),gate)
        print(f"INPUT PASS: raw={metrics['raw_predicates']} | bridge assertions={metrics['neo4j_assertions']} | Gate2 PASS")
        print(f"STEP10/11: NFKC={metrics['NFKC_distinct_typed_surfaces']} | HDBSCAN candidati={metrics['hdbscan_candidate_groups']} | 7 nuclei / 41 evidence | semantic merges={metrics['semantic_merges_approved_groups']}")
        if args.check_only:
            print('CHECK-ONLY PASS: zero scritture, zero Azure/Neo4j'); return
        out.mkdir(parents=True,exist_ok=True)
        files={
            'raw_to_canonical_SAFE_v1.csv': lambda p:write_csv(p,mapping),
            'review_decision_register_v1.csv': lambda p:write_csv(p,ledger),
            'NFKC_duplicate_equivalence_v1.csv': lambda p:write_csv(p,nfkc),
            'step11_baseline_metrics_v1.json': lambda p:p.write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'),
            'step11_metrics_report_v1.md': lambda p:p.write_text(report_md(metrics),encoding='utf-8'),
        }
        for name,op in files.items():op(out/name)
        inputs={name:dict(path=str(path.relative_to(root)) if path.is_relative_to(root) else str(path),sha256=sha256_file(path)) for name,path in (
            ('staging',staging),('bridge',bridge),('decisions',decisions),('evidence',evidence),('gate2',gate2))}
        manifest={'version':VERSION,'inputs':inputs,'outputs':{n:sha256_file(out/n) for n in files},
                  'notes':'Output strictly offline, no graph/Azure writes. Semantic approvals require human signoff.'}
        (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(f'EXPORT PASS: {out} | ratio NFKC={metrics["NFKC_only_ratio"]:.8f}x | final semantic ratio=null')
    except (ValidationError,OSError,UnicodeError,json.JSONDecodeError) as e:
        print('FAIL:',e)
        raise SystemExit(2) from None


if __name__=='__main__': main()
