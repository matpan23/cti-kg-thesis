"""Week 4b — STEP 11D: audit contestuale + diagnostica di coppie, OFFLINE.

Non canonicalizza, non modifica i layer originali, non chiama Azure.

Dalla root del progetto:
    python src/week4b_step11d_context_audit.py --check-only
    python src/week4b_step11d_context_audit.py --discover-provenance
    python src/week4b_step11d_context_audit.py --export
    python src/week4b_step11d_context_audit.py --export --provenance-csv PERCORSO.csv --reports-root PERCORSO_REPORT
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

VERSION = 'week4b_step11d_context_audit_v1'
BASE = Path('outputs/week4/week4b')
INPUTS = BASE / 'week4b-embedding-input-v1'
FULL = BASE / 'week4b-embedding-full-v1'
REVIEW = BASE / 'week4b-semantic-review-v1/review_members.csv'
AUDIT_MEMBERS = BASE / 'week4b-semantic-audit-v1/members_review_template_538.csv'
COUNTER = BASE / 'week4b-semantic-audit-v1/counterexample_pairs_24.csv'
OUTPUT = BASE / 'week4b-context-audit-v1'
EXPECTED = {'entity_relations': 12689, 'event_arguments': 20355}
REQUIRED_REVIEW = {'universe','candidate_group_id','embedding_request_id',
                   'source_embedding_index','assertion_kind','embedding_text'}
REQ_KEYS = {'embedding_request_id', 'predicate_ids'}
PROVENANCE_ID = ('embedding_request_id', 'predicate_id')
EVIDENCE_ALIASES = ('evidence_text','source_sentence','evidence_span','context','sentence','quote')
REPORT_ALIASES = ('report_path','source_path','source_file','report_file','file_path')
REPORT_ID_ALIASES = ('report_id','document_id','doc_id','source_id')
SUBJECT_ALIASES = ('subject','head','subject_text','source_entity')
OBJECT_ALIASES = ('object','tail','object_text','target_entity')
ROLE_ALIASES = ('argument_role','role','semantic_role')


def hash_file(path: Path) -> str:
    hh = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(1024 * 1024), b''):
            hh.update(data)
    return hh.hexdigest()


def root_dir() -> Path:
    for path in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (path / FULL).is_dir() and (path / INPUTS).is_dir():
            return path.resolve()
    raise ValueError('STEP 10 e input non trovati. Avvia dalla root cti-kg-thesis-starter.')


def load_csv(path: Path) -> tuple[list[str], list[dict[str,str]]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        rows = []
        for rownum, row in enumerate(reader, 2):
            if None in row:
                raise ValueError(f'CSV malformato {path} riga {rownum}')
            rows.append({key: (val or '') for key, val in row.items()})
    return cols, rows


def save_csv(path: Path, fields: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.writing')
    with tmp.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            # Keep spreadsheet viewers from interpreting suspicious free text as formulas.
            safe = {key: excel_safe(row.get(key,'')) for key in fields}
            writer.writerow(safe)
    tmp.replace(path)


def excel_safe(value):
    if value is None:
        return ''
    if isinstance(value,(float,int)):
        return value
    text = str(value)
    return "'"+text if text.lstrip().startswith(('=', '+', '-', '@')) else text


def pick_col(cols: list[str], candidates: tuple[str,...]):
    mapping = {x.casefold():x for x in cols}
    return next((mapping[n.casefold()] for n in candidates if n.casefold() in mapping), None)


def parse_predicate_ids(raw: str) -> list[str]:
    text = (raw or '').strip()
    if not text:
        return []
    if text.startswith('['):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return sorted({str(x).strip() for x in data if str(x).strip()})
        except json.JSONDecodeError:
            pass
    items = re.split(r'\s*[;,|]\s*', text)
    return sorted({s.strip().strip("'\"[] ") for s in items if s.strip().strip("'\"[] ")})


def locate_members(root: Path, custom: str | None) -> Path:
    if custom:
        path = Path(custom)
        return path if path.is_absolute() else root / path
    for relative in (REVIEW, AUDIT_MEMBERS, Path('review_members.csv')):
        if (root / relative).is_file():
            return root / relative
    raise ValueError('Manca review_members.csv. Specifica --members PERCORSO.csv')


def validate_review(root: Path, member_path: Path):
    cols, rows = load_csv(member_path)
    if not REQUIRED_REVIEW.issubset(cols):
        raise ValueError('review_members: colonne mancanti ' + str(sorted(REQUIRED_REVIEW-set(cols))))
    if not rows:
        raise ValueError('File review_members vuoto')
    seen = set(); groups = set(); by_universe = defaultdict(list)
    for row in rows:
        u = row['universe']; rid = row['embedding_request_id']; gid = row['candidate_group_id']
        if u not in EXPECTED or not rid or not gid:
            raise ValueError('Review row senza universo/id/gruppo valido: '+str(row))
        if (u,rid) in seen:
            raise ValueError(f'ID review duplicato: {u}/{rid}')
        seen.add((u,rid)); groups.add((u,gid)); by_universe[u].append(row)
    return rows, by_universe, groups


def verify_full_inputs(root: Path, u: str, selected: list[dict]):
    matrix_file = root / FULL / f'embeddings_{u}_v1.npz'
    meta_file = root / FULL / f'embedding_metadata_{u}_v1.csv'
    manifest_file = root / FULL / f'manifest_{u}_v1.json'
    request_file = root / INPUTS / f'embedding_requests_{u}_v1.csv'
    for p in (matrix_file, meta_file, manifest_file, request_file):
        if not p.is_file():
            raise ValueError('Input STEP10 mancante: '+str(p))
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    if manifest.get('stage') != 'week4b_embedding_full_v1' or manifest.get('shape') != [EXPECTED[u],3072]:
        raise ValueError(f'Manifest STEP10 incompatibile {u}')
    for p, name in ((matrix_file,'matrix_sha256'),(meta_file,'metadata_sha256'),(request_file,'input_frozen_csv_sha256')):
        known = manifest.get(name)
        if not known or hash_file(p) != known:
            raise ValueError(f'SHA256 STEP10 non coincide: {p.name}')
    mfields, meta = load_csv(meta_file)
    rfields, req = load_csv(request_file)
    if len(meta) != EXPECTED[u] or len(req) != EXPECTED[u] or not REQ_KEYS.issubset(rfields):
        raise ValueError(f'{u} metadati / richieste non corrispondono alle righe attese')
    for item in selected:
        idx = int(item['source_embedding_index'])
        if not 0 <= idx < EXPECTED[u]:
            raise ValueError(f'{u}: indice vettore fuori range: {idx}')
        m = meta[idx]; r = req[idx]
        if m.get('embedding_index') != str(idx) or m.get('embedding_request_id') != item['embedding_request_id']:
            raise ValueError(f'{u}: identificativo o posizione non coincide (index={idx})')
        if r.get('embedding_request_id') != item['embedding_request_id']:
            raise ValueError(f'{u}: input CSV e review non coincidono (index={idx})')
        if m.get('embedding_text','').casefold().strip() != item['embedding_text'].casefold().strip():
            raise ValueError(f'{u}: embedding_text incoerente {item["embedding_request_id"]}')
    return (matrix_file, meta_file, request_file), req


def discover_sources(root: Path, cap: int=10000):
    hits = []
    directories = [root/'outputs',root/'data',root/'datasets']
    count = 0
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in directory.rglob('*.csv'):
            if OUTPUT in path.relative_to(root).parents:
                continue
            count += 1
            if count > cap:
                break
            try:
                with path.open(encoding='utf-8-sig',newline='') as f:
                    columns = next(csv.reader(f),[])
                norm = {x.casefold() for x in columns}
                idcols = [s for s in PROVENANCE_ID if s in norm]
                sentence = [s for s in EVIDENCE_ALIASES if s in norm]
                if idcols or sentence:
                    hits.append({'path':str(path.relative_to(root)),'join_keys':';'.join(idcols),
                                 'evidence_columns':';'.join(sentence), 'possible_direct_join':'YES' if idcols else 'NO',
                                 'available_columns':';'.join(columns[:35])})
            except (OSError, UnicodeError, csv.Error):
                continue
    hits.sort(key=lambda x: (0 if x['join_keys'] and x['evidence_columns'] else 1 if x['join_keys'] else 2, x['path']))
    return hits


def normalize_text(text: str) -> str:
    return ' '.join(str(text or '').casefold().split())


def resolve_source_path(value: str, root: Path, reports_root: Path | None):
    if not value:
        return None
    raw = Path(value)
    candidates = [raw] if raw.is_absolute() else []
    candidates.append(root/raw)
    if reports_root:
        candidates.extend([reports_root/raw, reports_root.parent/raw])
    for path in candidates:
        if path.is_file() and path.suffix.lower() in ('.txt','.md'):
            return path
    return None


def source_contains(path: Path, excerpt: str, cache: dict[Path,str]) -> bool:
    if not excerpt.strip():
        return False
    if path not in cache:
        # Hard cap to avoid loading huge non-report files.
        if path.stat().st_size > 15_000_000:
            return False
        cache[path] = normalize_text(path.read_text(encoding='utf-8-sig',errors='replace'))
    return normalize_text(excerpt) in cache[path]


def index_provenance(paths: list[Path]):
    by_id = defaultdict(list)
    for path in paths:
        cols, rows = load_csv(path)
        req_col = pick_col(cols,('embedding_request_id',))
        pred_col = pick_col(cols,('predicate_id',))
        if not (req_col or pred_col):
            raise ValueError(f'{path}: serve embedding_request_id oppure predicate_id; nessun fuzzy join.')
        evidence_col = pick_col(cols,EVIDENCE_ALIASES)
        rpath_col = pick_col(cols,REPORT_ALIASES)
        report_id_col = pick_col(cols,REPORT_ID_ALIASES)
        sub_col = pick_col(cols,SUBJECT_ALIASES)
        obj_col = pick_col(cols,OBJECT_ALIASES)
        role_col = pick_col(cols,ROLE_ALIASES)
        universe_col = pick_col(cols,('universe',))
        kind_col = pick_col(cols,('assertion_kind',))
        for row in rows:
            kind = (row.get(kind_col,'') if kind_col else '').strip()
            u = (row.get(universe_col,'') if universe_col else '').strip()
            rec = {
                'evidence_text': row.get(evidence_col,'') if evidence_col else '',
                'report_path': row.get(rpath_col,'') if rpath_col else '',
                'report_id':row.get(report_id_col,'') if report_id_col else '',
                'subject':row.get(sub_col,'') if sub_col else '',
                'object':row.get(obj_col,'') if obj_col else '',
                'argument_role':row.get(role_col,'') if role_col else '',
                'universe':u,'assertion_kind':kind,'source_provenance_file':str(path),
            }
            if req_col and row.get(req_col,'').strip():
                by_id[('request',row[req_col].strip())].append({**rec,'join_method':'EMBEDDING_REQUEST_ID_EXACT'})
            elif pred_col and row.get(pred_col,'').strip():
                by_id[('predicate',row[pred_col].strip())].append({**rec,'join_method':'PREDICATE_ID_EXACT'})
    return by_id


def collect_context(root: Path, members: list[dict], requests: dict[str,list[dict]],
                    provenance: dict, reports_root: Path | None):
    context = []
    matched_evidence = []
    templates = []
    cache = {}
    for r in members:
        u=r['universe']; rid=r['embedding_request_id']; idx=int(r['source_embedding_index'])
        raw_ids = requests[u][idx].get('predicate_ids','')
        ids = parse_predicate_ids(raw_ids)
        templates.append({'universe':u, 'candidate_group_id':r['candidate_group_id'],
          'embedding_request_id':rid,'embedding_text':r['embedding_text'],
          'predicate_ids':raw_ids,'predicate_ids_count':len(ids),'report_id':'',
          'report_path':'','evidence_text':'','subject':'','object':'','argument_role':'',
          'human_verified':'','reviewer':'','notes':''})
        candidates=provenance.get(('request',rid),[])
        for pred_id in ids:
            candidates += provenance.get(('predicate',pred_id),[])
        # Request ID takes precedence only if available; do not conflate unrelated sources.
        candidates = [e for e in candidates if (not e['universe'] or e['universe'] == u) and
                      (not e['assertion_kind'] or e['assertion_kind'] == r['assertion_kind'])]
        unique=set()
        for e in candidates:
            key=(e['report_path'],e['report_id'],e['evidence_text'],e['subject'],e['object'],e['join_method'])
            if key in unique:
                continue
            unique.add(key)
            doc = resolve_source_path(e['report_path'],root,reports_root)
            found = bool(doc and source_contains(doc,e['evidence_text'],cache))
            status=('SPAN_FOUND_NOT_SEMANTICALLY_VALIDATED' if found else
                    'ID_JOIN_EVIDENCE_NOT_LOCATED' if e['evidence_text'] and e['report_path'] else
                    'ID_JOIN_ONLY_REVIEW_REQUIRED')
            matched_evidence.append({**e,
                'universe':u,'candidate_group_id':r['candidate_group_id'],
                'embedding_request_id':rid,'embedding_text':r['embedding_text'],
                'join_status':status,
                'resolved_local_file':str(doc) if doc else '',
                'human_verified':'','reviewer':'','review_notes':''})
        statuses=[e['join_status'] for e in matched_evidence if e['universe']==u and e['embedding_request_id']==rid]
        if 'SPAN_FOUND_NOT_SEMANTICALLY_VALIDATED' in statuses:
            st='SPAN_FOUND_NOT_SEMANTICALLY_VALIDATED'
        elif statuses:
            st='ID_JOIN_REVIEW_REQUIRED'
        else:
            st='MISSING_PROVENANCE'
        context.append({**{k:r.get(k,'') for k in ('universe','candidate_group_id','embedding_request_id','source_embedding_index','assertion_kind','embedding_text','group_representative')},
            'predicate_ids':raw_ids,'predicate_ids_count':len(ids),
            'context_status':st,'evidence_matches':len(statuses),'human_semantic_decision':'',
            'context_checked_by':'','review_notes':''})
    return context, matched_evidence, templates


def polarity(text: str) -> bool:
    return bool(re.search(r"\b(?:not|never|cannot|without|unrelated|doesn't|didn't|no|lacks|non)\b",text.casefold()))


def risk_flags(a: str,b: str):
    warnings=[]
    if polarity(a)!=polarity(b):
        warnings.append('POLARITY_OR_NEGATION_DIFFERS')
    if (('renamed to' in a.casefold() and 'renamed from' in b.casefold()) or
        ('renamed from' in a.casefold() and 'renamed to' in b.casefold())):
        warnings.append('INVERSE_DIRECTION_RENAME')
    if (('used by' in a.casefold() and 'uses' in b.casefold()) or
        ('used by' in b.casefold() and 'uses' in a.casefold())):
        warnings.append('POSSIBLE_INVERSE_ROLE')
    if normalize_text(a)==normalize_text(b):
        warnings.append('SAME_TEXT_NOT_PROOF')
    return ';'.join(warnings)


def pair_queue(members:list[dict],matrix_by_u:dict[str,np.ndarray], context:list[dict],
               counterexamples:list[dict],top_k:int):
    context_by_id={(r['universe'],r['embedding_request_id']):r for r in context}
    grouped=defaultdict(list)
    for row in members:
        grouped[(row['universe'],row['candidate_group_id'])].append(row)
    output=[]
    pairids=set()
    for (u,gid), rows in sorted(grouped.items()):
        if len(rows)<2:
            continue
        source_vectors=matrix_by_u[u]
        idx=np.array([int(row['source_embedding_index']) for row in rows],dtype=np.int64)
        vectors=source_vectors[idx].astype(np.float32)
        norms=np.linalg.norm(vectors,axis=1)
        if not np.isfinite(vectors).all() or np.any(norms<1e-9):
            raise ValueError('Vettore nullo/non finito in '+str((u,gid)))
        vectors/=norms[:,None]
        sim=vectors@vectors.T
        anchor=next((i for i,r in enumerate(rows) if normalize_text(r['embedding_text'])==normalize_text(r.get('group_representative',''))),0)
        for i,r in enumerate(rows):
            neighbors=[int(j) for j in np.argsort(-sim[i], kind='stable') if int(j)!=i]
            chosen=neighbors[:top_k]
            if anchor!=i and anchor not in chosen:
                chosen.append(anchor)
            for j in chosen:
                purpose='ANCHOR' if j==anchor else 'NEAREST_IN_GROUP'
                aa,bb=rows[i],rows[j]
                canonical=tuple(sorted((aa['embedding_request_id'],bb['embedding_request_id'])))
                key=(u,gid,canonical)
                if key in pairids:
                    continue
                pairids.add(key)
                ca=context_by_id[(u,aa['embedding_request_id'])]
                cb=context_by_id[(u,bb['embedding_request_id'])]
                output.append({
                  'universe':u,'candidate_group_id':gid,'pair_origin':purpose,
                  'id_a':aa['embedding_request_id'],'text_a':aa['embedding_text'],
                  'id_b':bb['embedding_request_id'],'text_b':bb['embedding_text'],
                  'cosine_3072':f'{sim[i,j]:.6f}',
                  'lexical_risk_flags':risk_flags(aa['embedding_text'],bb['embedding_text']),
                  'context_status_a':ca['context_status'],'context_status_b':cb['context_status'],
                  'predicate_ids_a':ca['predicate_ids'],'predicate_ids_b':cb['predicate_ids'],
                  'human_pair_decision':'','human_context_verified':'',
                  'reviewer':'','notes':'',
                })
    # Known counterexamples are *mandatory* as review items, even if not among k-nearest.
    by_member={(r['universe'],r['embedding_request_id']):r for r in members}
    for ce in counterexamples:
        u=ce.get('universe',''); gid=ce.get('group',ce.get('candidate_group_id',''))
        id_a=ce.get('id_a',''); id_b=ce.get('id_b','')
        if (u,id_a) not in by_member or (u,id_b) not in by_member:
            raise ValueError(f'Controesempio non presente nei members: {u}/{id_a}/{id_b}')
        a=by_member[(u,id_a)]; b=by_member[(u,id_b)]
        if a['candidate_group_id']!=gid or b['candidate_group_id']!=gid:
            raise ValueError(f'Controesempio in gruppo incompatibile: {u}/{gid}')
        key=(u,gid,tuple(sorted((id_a,id_b))))
        if key in pairids:
            for row in output:
                if (row['universe'],row['candidate_group_id'],tuple(sorted((row['id_a'],row['id_b']))))==key:
                    row['pair_origin']='AUDIT_COUNTEREXAMPLE+NEIGHBOR'
                    row['audit_issue']=ce.get('issue','')
                    break
            continue
        vec=matrix_by_u[u]
        ia,ib=int(a['source_embedding_index']),int(b['source_embedding_index'])
        va,vb=vec[ia].astype(np.float32),vec[ib].astype(np.float32)
        cos=float(va@vb/(np.linalg.norm(va)*np.linalg.norm(vb)))
        ca,cb=context_by_id[(u,id_a)],context_by_id[(u,id_b)]
        output.append({'universe':u,'candidate_group_id':gid,'pair_origin':'AUDIT_COUNTEREXAMPLE',
             'id_a':id_a,'text_a':a['embedding_text'],'id_b':id_b,'text_b':b['embedding_text'],
             'cosine_3072':f'{cos:.6f}','lexical_risk_flags':risk_flags(a['embedding_text'],b['embedding_text']),
             'context_status_a':ca['context_status'],'context_status_b':cb['context_status'],
             'predicate_ids_a':ca['predicate_ids'],'predicate_ids_b':cb['predicate_ids'],
             'human_pair_decision':'','human_context_verified':'',
             'reviewer':'','notes':'','audit_issue':ce.get('issue','')})
        pairids.add(key)
    output.sort(key=lambda x:(0 if 'AUDIT_COUNTEREXAMPLE' in x['pair_origin'] else 1,
                               x['universe'],x['candidate_group_id'],-float(x['cosine_3072']),x['id_a'],x['id_b']))
    return output


def create_report(member_path:Path, members:list[dict], context:list[dict],pairs:list[dict],evidences:list[dict],
                  counterexamples:list[dict], sources: list[Path]):
    stats=Counter(row['context_status'] for row in context)
    probs=Counter(x['universe'] for x in members)
    groups=set((x['universe'],x['candidate_group_id']) for x in members)
    top_flag=[x for x in pairs if x['lexical_risk_flags']]
    contrast=[x for x in pairs if 'AUDIT_COUNTEREXAMPLE' in x['pair_origin']]
    lines=['# Week 4b — STEP 11D: audit delle evidenze e strategia di clustering','',
       '**Stato:** diagnostica esplorativa; nessuna equivalenza convalidata, nessun merge nel KG.','',
       '## Dataset verificato','',
       f'- File di revisione: `{member_path.name}` ({len(members)} righe).',
       f'- Universi separati: entity_relations={probs["entity_relations"]}, event_arguments={probs["event_arguments"]}.',
       f'- Gruppi candidati nel pilot: **{len(groups)}**.',
       f'- Coppie nella coda: **{len(pairs)}** (incluse {len(contrast)} coppie note come controesempi).',
       f'- Coppie con alert lessicali: **{len(top_flag)}** (solo segnali, non verdetti).',
       '', '## Provenance / contesto', '',
       '| Stato | Predicati |', '|---|---:|']
    for status,num in sorted(stats.items()):
        lines.append(f'| {status} | {num} |')
    lines+=['', f'- CSV di provenienza forniti: **{len(sources)}**. Evidenze collegate per ID: **{len(evidences)}**.',
       '- Un match testuale indica che lo span esiste nel report, **non** che l\'asserzione sia semanticamente corretta.',
       '- `MISSING_PROVENANCE` significa soltanto che manca il collegamento agli originali, non che il predicato sia falso.',
       '', '## Metodo corretto per STEP 11E', '',
       '1. Collegare ogni predicato a ID della sua asserzione e frase sorgente (subject / relation / object oppure ruolo evento).',
       '2. Separare relazioni direzionali da ruoli nominali di evento; non confrontare i due universi come stessa ontologia.',
       '3. Revisionare prima le coppie contraddittorie note e le coppie vicine nei vettori **originali** a 3072 dimensioni.',
       '4. Annotare `EQUIVALENT`, `DIFFERENT`, `INVERSE`, `UNCERTAIN` e verificare negazione, direzione, tipo degli argomenti.',
       '5. Solo su un sottoinsieme di sviluppo separato dal gold set scegliere soglie / regole; eseguire poi nuovo pilot.',
       '6. **NON** eseguire il vecchio `--full` e non calcolare ancora un compression ratio finale.',
       '', '## File prodotti','',
       '- `predicate_context_register.csv`: 538 record e stato della provenance.',
       '- `semantic_pair_review_queue.csv`: coppie prioritarie, coseno 3072D, alert e campi vuoti per annotazioni umane.',
       '- `provenance_join_template.csv`: richieste e predicate IDs per collegare le frasi originali.',
       '- `context_evidence.csv`: evidenze esatte da CSV di provenienza, quando disponibili.',
       '- `manifest.json`: SHA-256 dei file e configurazione.',
       '', '## Nota per la tesi','',
       'Il clustering iniziale basato su densità ha mostrato raggruppamenti tematici troppo ampi. Per garantire precisione',
       'si aggiunge uno stadio di audit contestuale delle coppie e un protocollo di revisione umana prima della canonicalizzazione.',
       'Le similarità dei vettori **non** sono confidenze, e non è stata misurata precision/recall.','']
    return '\n'.join(lines)


def export(root:Path, member_path:Path, members:list[dict], by_universe:dict,
           provenances:list[Path], reports_root:Path|None, top_k:int, output:Path):
    provenance=index_provenance(provenances) if provenances else {}
    req={}; mats={}; sources={}
    for u, subset in sorted(by_universe.items()):
        paths, requests=verify_full_inputs(root,u,subset)
        req[u]=requests; sources[u]=paths
        with np.load(paths[0],allow_pickle=False) as archive:
            embeddings=archive['embeddings']
            if embeddings.shape!=(EXPECTED[u],3072) or embeddings.dtype!=np.float32 or not np.isfinite(embeddings).all():
                raise ValueError(f'Matrice finale inattesa per {u}')
            mats[u]=embeddings
    context,evidences,templates=collect_context(root,members,req,provenance,reports_root)
    ces=[]
    if (root/COUNTER).is_file():
        _,ces=load_csv(root/COUNTER)
    pairs=pair_queue(members,mats,context,ces,top_k)
    if output.is_dir() and any(output.iterdir()):
        manifest_path=output/'manifest.json'
        if not manifest_path.is_file():
            raise ValueError('Output STEP11D parziale già presente: usa --output-dir diverso, non sovrascrivere.')
        old=json.loads(manifest_path.read_text(encoding='utf-8'))
        if old.get('stage')!=VERSION or old.get('parameters')!={'top_k':top_k,'reports_root':str(reports_root) if reports_root else None}:
            raise ValueError('Configurazione cambiata: specifica un altro --output-dir per una nuova versione.')
        prior_inputs=old.get('input_sha256',{})
        inputfiles=[member_path] + provenances + ([root/COUNTER] if (root/COUNTER).is_file() else [])
        for files_u in sources.values():
            inputfiles.extend(files_u)
        if prior_inputs!={str(p):hash_file(p) for p in inputfiles}:
            raise ValueError('Input differenti dalla versione già esportata: usa --output-dir diverso.')
        for name,digest in old.get('output_sha256',{}).items():
            target=output/name
            if not target.is_file() or hash_file(target)!=digest:
                raise ValueError(f'Output già esistente e modificato: {name}; non sovrascrivere annotazioni.')
        print('ALREADY PASS: STEP11D già esportato e hash verificati; nessun file sovrascritto.')
        return
    output.mkdir(parents=True,exist_ok=True)
    files={
      'predicate_context_register.csv':(list(context[0]),context),
      'context_evidence.csv':(['universe','candidate_group_id','embedding_request_id','embedding_text','join_method','join_status',
                              'report_id','report_path','resolved_local_file','subject','object','argument_role','evidence_text',
                              'source_provenance_file','human_verified','reviewer','review_notes'],evidences),
      'provenance_join_template.csv':(list(templates[0]),templates),
      'semantic_pair_review_queue.csv':(['universe','candidate_group_id','pair_origin','audit_issue','id_a','text_a','id_b','text_b',
             'cosine_3072','lexical_risk_flags','context_status_a','context_status_b','predicate_ids_a','predicate_ids_b',
             'human_pair_decision','human_context_verified','reviewer','notes'],pairs),
    }
    for name,(fields,rows) in files.items():
        save_csv(output/name,fields,rows)
    report=create_report(member_path,members,context,pairs,evidences,ces,provenances)
    (output/'step11d_results.md').write_text(report,encoding='utf-8')
    inputfiles=[member_path] + provenances + ([root/COUNTER] if (root/COUNTER).is_file() else [])
    for files_u in sources.values():
        inputfiles.extend(files_u)
    manifest={'stage':VERSION, 'utc':datetime.now(timezone.utc).isoformat(),'parameters':{'top_k':top_k,
       'reports_root':str(reports_root) if reports_root else None},
       'input_sha256':{str(p):hash_file(p) for p in inputfiles},
       'output_sha256':{p.name:hash_file(p) for p in output.iterdir() if p.is_file() and p.name!='manifest.json'},
       'counts':{'members':len(members),'groups':len(set((r['universe'],r['candidate_group_id']) for r in members)),
         'pairs':len(pairs),'evidence_rows':len(evidences),'source_span_matches':sum(x['context_status']=='SPAN_FOUND_NOT_SEMANTICALLY_VALIDATED' for x in context)},
       'policy':'No auto-merge; labels awaiting human verification; no API usage.'}
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'EXPORT PASS: {len(members)} predicati / {len(pairs)} coppie / {len(evidences)} evidenze da ID')
    print(f'SPAN VERIFICATI TESTUALMENTE (NON semanticamente): {manifest["counts"]["source_span_matches"]}')
    print(f'OUTPUT: {output}')
    print('STOP: non eseguire il vecchio --full; prima valutare la coda e la provenance.')


def main(argv=None):
    ap=argparse.ArgumentParser(description='Week4b STEP11D: coppie diagnostiche e evidence audit offline')
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true',help='Solo controllo: non carica vettori / non scrive output')
    mode.add_argument('--discover-provenance',action='store_true',help='Trova CSV potenziali nel progetto, non assume join')
    mode.add_argument('--export',action='store_true',help='Genera queue e registri di contesto senza merge')
    ap.add_argument('--members',help='Percorso alternativo a review_members.csv')
    ap.add_argument('--provenance-csv',action='append',default=[],help='CSV di asserzioni con embedding_request_id/predicate_id')
    ap.add_argument('--reports-root',help='Cartella locale originale dei report (.txt/.md), solo per verifica testuale')
    ap.add_argument('--top-k',type=int,default=3,help='Vicinanze più forti per ogni elemento, default=3')
    ap.add_argument('--output-dir',help='Output alternativo per nuove versioni (mai sovrascrive output annotati)')
    args=ap.parse_args(argv)
    if not 1<=args.top_k<=10:
        ap.error('top-k deve essere 1..10')
    root=root_dir(); member_path=locate_members(root,args.members)
    members,by_universe,groups=validate_review(root,member_path)
    if args.discover_provenance:
        hits=discover_sources(root)
        print(f'DISCOVERY: {len(hits)} CSV potenziali; NESSUN join eseguito.')
        for row in hits[:35]:
            print(f"  {row['path']} | id={row['join_keys'] or '-'} | evidence={row['evidence_columns'] or '-'}")
        if len(hits)>35:
            print(f'  ... altri {len(hits)-35} file possibili')
        print('Scegli il file con predicate_id + frase originale, poi passa --provenance-csv.')
        return
    for u,rows in sorted(by_universe.items()):
        verify_full_inputs(root,u,rows)
        print(f'CHECK {u}: {len(rows)} review members / {EXPECTED[u]:,} vettori originali, ID e SHA256 OK')
    print(f'CHECK: {len(members)} predicati / {len(groups)} gruppi candidati / nessun merge eseguito')
    if not (root/COUNTER).is_file():
        print('AVVISO: file counterexample_pairs_24.csv assente; conservare lo ZIP STEP 11C per includerlo nella coda.')
    if args.check_only:
        print('CHECK-ONLY PASS: nessun output scritto; zero chiamate Azure.')
        return
    provpaths=[(Path(x) if Path(x).is_absolute() else root/Path(x)).resolve() for x in args.provenance_csv]
    for p in provpaths:
        if not p.is_file():
            raise ValueError('CSV di provenance non trovato: '+str(p))
    reports_root=(Path(args.reports_root).resolve() if args.reports_root else None)
    if reports_root and not reports_root.is_dir():
        raise ValueError('Cartella report non esistente: '+str(reports_root))
    output_dir=(Path(args.output_dir) if args.output_dir else root/OUTPUT)
    if not output_dir.is_absolute():
        output_dir=root/output_dir
    export(root,member_path,members,by_universe,provpaths,reports_root,args.top_k,output_dir.resolve())


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,IndexError) as exc:
        print('ERRORE STEP 11D:',exc,file=sys.stderr)
        sys.exit(2)
