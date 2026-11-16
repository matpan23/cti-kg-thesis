"""Week 4b STEP 9: audit semantico conservativo delle proposte di sottogruppi.

Non usa LLM/Azure, embeddings, Neo4j o Gold. NON approva fusioni o canonical.
Prende i due CSV prodotti dall'esistente script semantic-subgroups e la QA
qualitativa in docs/, controlla la corrispondenza esatta degli ID e pubblica
una vista QA versionata, distinta dai checkpoint originali.

Esegui dalla root con .venv attivo:
    python src/week4b_step09_semantic_qa_gate.py --check-only
    python src/week4b_step09_semantic_qa_gate.py --audit
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT_PROPOSALS = Path('outputs/week4/week4b/week4b-step09-semantic-subgroups-v1')
QA_CSV = Path('docs/week4b_step09_pilot_subgroup_qa.csv')
OUT = Path('outputs/week4/week4b/week4b-step09-semantic-qa-v1')
PROTOCOL = 'week4b-step09-semantic-qa-gate-v1'
PROPOSALS = 'semantic_subgroup_proposals.csv'
MEMBERS = 'member_subgroup_proposals.csv'
SOURCE_MANIFEST = 'subgroups_manifest.json'
GOOD_QA = {'PLAUSIBLE_NOT_VALIDATED', 'REJECT_AS_PROPOSED'}
GROUP_FIELDS = ['universe','candidate_group_id','proposed_subgroup_id','proposed_name',
                'member_count','qa_status','guard_flags','qa_explanation',
                'source_qa','canonical_approved','automatic_merge_authorized']
MEMBER_FIELDS = ['universe','candidate_group_id','embedding_request_id','embedding_text',
                 'proposed_subgroup_id','proposed_name','qa_disposition',
                 'qa_explanation','guard_flags','canonical_approved',
                 'automatic_merge_authorized','provenance_certified']


def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def read_csv(path: Path) -> list[dict[str,str]]:
    if not path.is_file():
        raise ValueError(f'File richiesto mancante: {path}')
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f'CSV vuoto: {path}')
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f'Colonne duplicate: {path}')
        rows=list(reader)
    if any(None in row or any(v is None for v in row.values()) for row in rows):
        raise ValueError(f'CSV malformato: {path}')
    return rows


def required(rows: list[dict], fields: set[str], name: str):
    if not rows:
        raise ValueError(f'CSV senza righe: {name}')
    if not fields.issubset(rows[0]):
        raise ValueError(f'Colonne obbligatorie mancanti in {name}: {sorted(fields-set(rows[0]))}')


def key(row: dict) -> tuple[str,str,str]:
    return (row['universe'],row['candidate_group_id'],row['proposed_subgroup_id'])


def text_tokens(s: str) -> list[str]:
    return re.findall(r"[\w']+", s.casefold().replace('_', ' '))


def heuristic_flags(labels: list[str]) -> list[str]:
    """Solo allarmi lessicali. Non misura semantica, non approva merge."""
    if len(labels)<2: return []
    toks=[set(text_tokens(s)) for s in labels]
    flags=[]
    possibility=[('can' in t or 'may' in t or 'might' in t or 'could' in t) for t in toks]
    if any(possibility) and not all(possibility): flags.append('MODALITY_MISMATCH_POSSIBLE')
    neg=[bool(t & {'not','never','without','non'}) for t in toks]
    if any(neg) and not all(neg): flags.append('NEGATION_MISMATCH_POSSIBLE')
    # Indicatore stretto: locative preposition differs with 'in' and 'on'.
    if any('on' in t for t in toks) and any('in' in t or 'within' in t for t in toks):
        flags.append('IN_ON_DIRECTION_MISMATCH_POSSIBLE')
    eventverbs={'launched','launch','increased','increase','decreased','decrease','started','start','blocked','block'}
    if any(t & eventverbs for t in toks) and any(not t & eventverbs for t in toks):
        flags.append('EVENT_STATE_OR_ACTION_MISMATCH_POSSIBLE')
    return flags


def validate_source_manifest(root: Path) -> None:
    path=root/ROOT_PROPOSALS/SOURCE_MANIFEST
    if not path.is_file():
        raise ValueError(f'Manifest originale mancante: {path}')
    manifest=json.loads(path.read_text(encoding='utf-8'))
    if manifest.get('automatic_merge_authorized') is not False or manifest.get('provenance_certified') is not False:
        raise ValueError('Il manifest originale non dichiara esplicitamente NO merge/provenance')
    recorded=manifest.get('outputs_sha256',{})
    for name in (PROPOSALS,MEMBERS):
        expected=recorded.get(name)
        if not expected or expected!=sha(root/ROOT_PROPOSALS/name):
            raise ValueError(f'SHA256 non coincide col manifest originale: {name}')


def validate_and_build(root: Path):
    orig=root/ROOT_PROPOSALS
    groups=read_csv(orig/PROPOSALS)
    members=read_csv(orig/MEMBERS)
    qa=read_csv(root/QA_CSV)
    required(groups,{'universe','candidate_group_id','proposed_subgroup_id','proposed_name',
                     'member_ids','member_count','automatic_merge_authorized','provenance_certified'},PROPOSALS)
    required(members,{'universe','candidate_group_id','embedding_request_id','embedding_text',
                      'proposed_subgroup_id','proposed_name','decision_status',
                      'automatic_merge_authorized','provenance_certified'},MEMBERS)
    required(qa,{'universe','candidate_group_id','proposed_subgroup_id','proposed_name',
                 'member_count','member_labels','qa_status','qa_explanation',
                 'canonical_approved','merge_authorized'},QA_CSV.as_posix())
    validate_source_manifest(root)
    groups_by={}
    for g in groups:
        k=key(g)
        if k in groups_by: raise ValueError(f'Gruppo duplicato: {k}')
        if g['automatic_merge_authorized']!='NO' or g['provenance_certified']!='NO':
            raise ValueError(f'Gruppo ha flag non conservativi: {k}')
        ids=[x.strip() for x in g['member_ids'].split('|')]
        if not ids or len(set(ids))!=len(ids) or any(not i for i in ids):
            raise ValueError(f'Lista member_ids duplicata o vuota: {k}')
        if len(ids)!=int(g['member_count']): raise ValueError(f'Conteggio membri non coerente: {k}')
        groups_by[k]=g
    by_member={}
    actual_by_group=defaultdict(list)
    for m in members:
        mk=(m['universe'],m['candidate_group_id'],m['embedding_request_id'])
        if mk in by_member: raise ValueError(f'Membro duplicato: {mk}')
        by_member[mk]=m
        if m['automatic_merge_authorized']!='NO' or m['provenance_certified']!='NO':
            raise ValueError(f'Flag di merge/provenance non conservativo per {mk}')
        sid=m['proposed_subgroup_id']
        if sid:
            k=(m['universe'],m['candidate_group_id'],sid)
            if k not in groups_by: raise ValueError(f'Membro in nucleo inesistente: {mk}')
            if m['proposed_name'] != groups_by[k]['proposed_name']:
                raise ValueError(f'Nome diverso gruppo/membro: {mk}')
            actual_by_group[k].append(m)
        else:
            if m['proposed_name'] or m['decision_status']!='UNRESOLVED_NO_MERGE':
                raise ValueError(f'Riga senza subgroup ma con nome o decisione non valida: {mk}')
    for k,g in groups_by.items():
        got={x['embedding_request_id'] for x in actual_by_group[k]}
        expected=set(x.strip() for x in g['member_ids'].split('|'))
        if got != expected: raise ValueError(f'Incoerenza tra membro e nucleo: {k}')
    qa_by={}
    for q in qa:
        k=key(q)
        if k not in groups_by: raise ValueError(f'QA si riferisce a nucleo non presente: {k}')
        if k in qa_by: raise ValueError(f'QA duplicata per {k}')
        if q['qa_status'] not in GOOD_QA: raise ValueError(f'qa_status sconosciuto: {k}')
        if q['canonical_approved']!='NO' or q['merge_authorized']!='NO':
            raise ValueError(f'QA non conservativa: {k}')
        g=groups_by[k]
        if q['proposed_name']!=g['proposed_name'] or int(q['member_count'])!=int(g['member_count']):
            raise ValueError(f'QA nome/conteggio non corrisponde alla proposta: {k}')
        expected=Counter(x['embedding_text'] for x in actual_by_group[k])
        found=Counter(x.strip() for x in q['member_labels'].split('|'))
        if found!=expected: raise ValueError(f'QA etichette non corrispondono ai membri: {k}')
        if not q['qa_explanation'].strip(): raise ValueError(f'QA senza motivazione: {k}')
        qa_by[k]=q
    group_output=[]
    flags_by_group={}
    for k,g in sorted(groups_by.items()):
        labels=[m['embedding_text'] for m in actual_by_group[k]]
        flags=heuristic_flags(labels)
        flags_by_group[k]=flags
        q=qa_by.get(k)
        status=q['qa_status'] if q else 'SEMANTIC_REVIEW_REQUIRED'
        group_output.append({
            'universe':k[0],'candidate_group_id':k[1],'proposed_subgroup_id':k[2],
            'proposed_name':g['proposed_name'],'member_count':g['member_count'],
            'qa_status':status,'guard_flags':' | '.join(flags),
            'qa_explanation':q['qa_explanation'] if q else 'Nucleo non coperto dalla QA del pilot; serve verifica separata',
            'source_qa':'DOCS_LABEL_ONLY_REVIEW' if q else 'NO_CURATED_QA',
            'canonical_approved':'NO','automatic_merge_authorized':'NO'})
    member_output=[]
    for mk,m in sorted(by_member.items()):
        sid=m['proposed_subgroup_id']
        k=(m['universe'],m['candidate_group_id'],sid) if sid else None
        if not sid:
            disposition='UNRESOLVED_NO_MERGE'
            explanation='Non proposto in alcun nucleo LLM'
        elif k in qa_by and qa_by[k]['qa_status']=='REJECT_AS_PROPOSED':
            disposition='REJECTED_AS_PROPOSED_NO_MERGE'
            explanation=qa_by[k]['qa_explanation']
        elif k in qa_by:
            disposition='PLAUSIBLE_NOT_VALIDATED_NO_MERGE'
            explanation=qa_by[k]['qa_explanation']
        else:
            disposition='SEMANTIC_REVIEW_REQUIRED_NO_MERGE'
            explanation='Non presente nel documento QA del pilot'
        member_output.append({
            'universe':m['universe'],'candidate_group_id':m['candidate_group_id'],
            'embedding_request_id':m['embedding_request_id'],'embedding_text':m['embedding_text'],
            'proposed_subgroup_id':sid,'proposed_name':m['proposed_name'],
            'qa_disposition':disposition,'qa_explanation':explanation,
            'guard_flags':' | '.join(flags_by_group.get(k,[])) if k else '',
            'canonical_approved':'NO','automatic_merge_authorized':'NO','provenance_certified':'NO'})
    count=Counter(m['qa_disposition'] for m in member_output)
    return group_output,member_output,count,{'group_proposals':len(groups),'qa_rows':len(qa),
                                            'total_member_rows':len(members),'groups_reviewed_by_docs':len(qa_by),
                                            'qa_status_counts':dict(Counter(g['qa_status'] for g in group_output)),
                                            'qa_member_dispositions':dict(count),
                                            'guard_affected_groups':sum(bool(flags_by_group[k]) for k in groups_by)}


def csv_bytes(cols,rows):
    import io
    output=io.StringIO(newline='')
    writer=csv.DictWriter(output,fieldnames=cols,lineterminator='\n')
    writer.writeheader();writer.writerows(rows)
    return output.getvalue().encode('utf-8-sig')


def audit(root:Path, groups, members, counts, summary):
    out=root/OUT
    source_sha={p:sha(root/ROOT_PROPOSALS/p) for p in (PROPOSALS,MEMBERS,SOURCE_MANIFEST)}
    source_sha[QA_CSV.as_posix()]=sha(root/QA_CSV)
    payloads={
        'qa_subgroup_status.csv':csv_bytes(GROUP_FIELDS,groups),
        'qa_member_dispositions.csv':csv_bytes(MEMBER_FIELDS,members),
    }
    report='\n'.join([
        '# Week 4b STEP 9 — QA gate semantico, non canonicalizzazione','',
        '**Solo revisione su etichette, non un Gold Standard; nessuna provenienza certificata.**','',
        f'- Nuclei LLM controllati: {summary["group_proposals"]}',
        f'- Nuclei con QA nei docs: {summary["groups_reviewed_by_docs"]}',
        f'- Nuclei plausibili non validati: {summary["qa_status_counts"].get("PLAUSIBLE_NOT_VALIDATED",0)}',
        f'- Nuclei respinti nella forma proposta: {summary["qa_status_counts"].get("REJECT_AS_PROPOSED",0)}',
        f'- Nuovi nuclei senza QA: {summary["qa_status_counts"].get("SEMANTIC_REVIEW_REQUIRED",0)}',
        f'- Membri classificati: {summary["total_member_rows"]}',
        f'- Membri plausibili, non validati: {counts["PLAUSIBLE_NOT_VALIDATED_NO_MERGE"]}',
        f'- Membri in nuclei respinti: {counts["REJECTED_AS_PROPOSED_NO_MERGE"]}',
        f'- Membri unresolved dall\'LLM: {counts["UNRESOLVED_NO_MERGE"]}',
        f'- Nuclei con possibili incompatibilita lessicali (solo alert): {summary["guard_affected_groups"]}',
        '',
        'Nessuna di queste classificazioni autorizza la fusione, il mapping raw→canonical,',
        'il compression ratio canonico o la modifica di Layer1/Neo4j/Gold.','',
        'Il gate conserva integre le proposte originali e genera una *vista QA* separata.','',
        'Per lo STEP 10 servono decisioni versionate e giustificabili sui nuclei,',
        'e una policy esplicita per i 23.422 elementi non assegnati.',''
    ])
    payloads['step09_semantic_qa_results.md']=report.encode('utf-8')
    expected={k:hashlib.sha256(v).hexdigest() for k,v in payloads.items()}
    manifest={'protocol':PROTOCOL,'source_sha256':source_sha,'output_sha256':expected,
              'summary':summary,'automatic_merge_authorized':False,
              'canonical_mapping_created':False,'gold_modified':False,
              'llm_calls':0,'provenance_certified':False}
    if (out/'qa_manifest.json').exists():
        prior=json.loads((out/'qa_manifest.json').read_text(encoding='utf-8'))
        if prior.get('source_sha256')!=source_sha or prior.get('output_sha256')!=expected:
            raise ValueError('Esiste gia una QA con input o output diversi: backup/versiona prima di rieseguire')
        for name,check in expected.items():
            p=out/name
            if not p.exists() or sha(p)!=check:
                raise ValueError(f'Output QA precedente mancante/modificato: {p}')
        print(f'QA REUSE PASS: {out} | nessuna modifica, zero Azure');return
    out.mkdir(parents=True,exist_ok=True)
    if any((out/name).exists() for name in payloads):
        raise ValueError('La cartella di output contiene file senza manifest: STOP per non sovrascrivere')
    for name,content in payloads.items():
        (out/name).write_bytes(content)
    (out/'qa_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(f'QA EXPORT PASS: {out} | zero Azure, zero merge')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    m=p.add_mutually_exclusive_group(required=True)
    m.add_argument('--check-only',action='store_true')
    m.add_argument('--audit',action='store_true')
    args=p.parse_args(argv)
    root=Path.cwd().resolve()
    groups,members,count,summary=validate_and_build(root)
    print(f'INPUT PASS: {summary["group_proposals"]} nuclei / {summary["total_member_rows"]} membri'
          f' | QA documentale={summary["groups_reviewed_by_docs"]}')
    print('QA: '+', '.join(f'{k}={v}' for k,v in sorted(summary['qa_status_counts'].items())))
    print('MEMBRI: '+', '.join(f'{k}={v}' for k,v in sorted(count.items())))
    if args.check_only:
        print('CHECK-ONLY PASS: nessun output scritto, zero Azure, nessun merge')
    else:
        audit(root,groups,members,count,summary)


if __name__=='__main__':
    try: main()
    except (ValueError,KeyError,TypeError, OSError, json.JSONDecodeError) as exc:
        print(f'ERRORE: {exc}', file=sys.stderr)
        sys.exit(2)
