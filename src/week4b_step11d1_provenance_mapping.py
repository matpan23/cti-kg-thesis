"""Week 4b STEP 11D.1 — inventory della provenance e fattibilita' dei join.

Script SOLO LOCALE: non modifica i CSV, non esegue merge, non accede ad Azure.
L'uguaglianza tra identificativi e' un INDIZIO STRUTTURALE, non una prova semantica.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict, Counter
from datetime import datetime, timezone
from pathlib import Path

STAGE = 'week4b_step11d1_provenance_mapping_v1'
BASE = Path('outputs/week4/week4b')
MEMBERS = BASE/'week4b-semantic-review-v1'/'review_members.csv'
REQUESTS = BASE/'week4b-embedding-input-v1'
DEFAULT_OUT = BASE/'week4b-provenance-mapping-v1'
UNIVERSES = ('entity_relations', 'event_arguments')
EVIDENCE_FIELDS = ('evidence_text', 'source_sentence', 'evidence_span', 'sentence', 'quote', 'context')
DIRECT_ID_FIELDS = ('embedding_request_id','predicate_id')
INDIRECT_ID_FIELDS = ('assertion_id','relation_assertion_id','relation_id','event_id','source_assertion_id')
KEY_FIELDS = DIRECT_ID_FIELDS + INDIRECT_ID_FIELDS + ('predicate_ids',)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for part in iter(lambda: fh.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def resolve_root() -> Path:
    for candidate in (Path.cwd(),Path(__file__).resolve().parent.parent):
        if (candidate/MEMBERS).is_file() and (candidate/REQUESTS).is_dir():
            return candidate.resolve()
    raise ValueError('Avviare dalla root: mancano review_members.csv o CSV input embedding')


def read_csv(path: Path):
    with path.open('r',encoding='utf-8-sig',newline='') as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f'Intestazione CSV assente: {path}')
        fields = [col.strip() for col in reader.fieldnames]
        if any(not f for f in fields) or len(fields)!=len(set(fields)):
            raise ValueError(f'Intestazione CSV ambigua: {path}')
        for line, raw in enumerate(reader,2):
            if None in raw:
                raise ValueError(f'CSV malformato: {path}, riga {line}')
            yield fields, {k:(v or '') for k,v in raw.items()}


def header(path: Path):
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return [x.strip() for x in next(csv.reader(f),[])]


def parse_ids(value: str):
    v = str(value or '').strip()
    if not v:
        return set()
    if v.startswith('['):
        try:
            obj=json.loads(v)
            if isinstance(obj,list):
                return {str(x).strip() for x in obj if str(x).strip()}
        except (json.JSONDecodeError, ValueError):
            try:
                obj=ast.literal_eval(v)
                if isinstance(obj,(list,tuple,set)):
                    return {str(x).strip() for x in obj if str(x).strip()}
            except (SyntaxError,ValueError,TypeError,MemoryError):
                pass
    return {s.strip().strip(' \"\'[]') for s in re.split(r'\s*[;|,]\s*',v) if s.strip().strip(' \"\'[]')}


def build_index(root: Path):
    member_rows=[]
    for fields,r in read_csv(root/MEMBERS):
        needed={'universe','embedding_request_id','candidate_group_id'}
        if not needed.issubset(fields):
            raise ValueError('review_members.csv: mancano colonne obbligatorie')
        if r['universe'] not in UNIVERSES:
            raise ValueError('Universo sconosciuto nel file review_members')
        member_rows.append(r)
    member_ids=defaultdict(set)
    for r in member_rows:
        member_ids[r['universe']].add(r['embedding_request_id'])
    if len(member_rows)!=538 or sum(len(x) for x in member_ids.values())!=538:
        raise ValueError(f'Attesi 538 membri univoci; trovati {len(member_rows)}')
    refs=defaultdict(set)
    for u in UNIVERSES:
        p=root/REQUESTS/f'embedding_requests_{u}_v1.csv'
        if not p.is_file():
            raise ValueError(f'Input mancante: {p}')
        matching=set()
        for fields,r in read_csv(p):
            if not {'embedding_request_id','predicate_ids'}.issubset(fields):
                raise ValueError(f'CSV richieste non compatibile: {p}')
            reqid=r['embedding_request_id']
            if reqid in member_ids[u]:
                if reqid in matching:
                    raise ValueError(f'Doppia request nel frozen input: {u}/{reqid}')
                matching.add(reqid)
                for predicate in parse_ids(r['predicate_ids']):
                    refs[predicate].add(u)
        if matching != member_ids[u]:
            raise ValueError(f'ID non coperti in {u}: {len(member_ids[u]-matching)}')
    return member_rows,member_ids,refs


def collect_sources(root:Path,out:Path):
    found=[]
    for directory in (root/'outputs',root/'data',root/'datasets'):
        if not directory.exists():
            continue
        for p in sorted(directory.rglob('*.csv')):
            if out==p or out in p.parents:
                continue
            try:
                cols=header(p)
            except (OSError,UnicodeError,csv.Error):
                continue
            if set(cols)&set(EVIDENCE_FIELDS+KEY_FIELDS):
                found.append((p,cols))
    return found


def inspect_source(path:Path,root:Path,cols:list[str],member_ids,refs,max_mb:int):
    evid=[x for x in cols if x in EVIDENCE_FIELDS]
    direct=[x for x in cols if x in DIRECT_ID_FIELDS]
    indirect=[x for x in cols if x in INDIRECT_ID_FIELDS]
    relevant=[x for x in cols if x in KEY_FIELDS]
    rel=path.relative_to(root).as_posix()
    record={'file':rel,'evidence_columns':';'.join(evid), 'direct_keys':';'.join(direct),
            'other_key_columns':';'.join(indirect),'available_columns':';'.join(cols),
            'rows_scanned':0,'matched_rows_exact_id':0,'matched_rows_with_evidence':0,
            'ambiguous_rows_missing_scope':0,'status':'','note':''}
    if path.stat().st_size>max_mb*1024*1024:
        record['status']='SKIPPED_LARGE_CSV'
        record['note']=f'File oltre {max_mb} MB; invia intestazioni per audit mirato'
        return record
    if not direct:
        record['status']='EVIDENCE_NO_DIRECT_ID' if evid else 'INDIRECT_ONLY_NO_JOIN'
        record['note']='Nessuna chiave condivisa; NON fare join su testo/nome/indice'
        return record
    for _,r in read_csv(path):
        record['rows_scanned']+=1
        universe=r.get('universe','').strip()
        match=False
        ambiguous=False
        for key in direct:
            if key=='embedding_request_id':
                hit=[u for u in UNIVERSES if r[key] in member_ids[u]]
            else:
                hit=sorted(refs.get(r[key],set()))
            if universe:
                hit=[u for u in hit if u==universe]
            if len(hit)>1 and not universe:
                ambiguous=True
            if hit:
                match=True
        if match:
            record['matched_rows_exact_id']+=1
            if evid and any(r.get(c,'').strip() for c in evid):
                record['matched_rows_with_evidence']+=1
            if ambiguous:
                record['ambiguous_rows_missing_scope']+=1
    if record['matched_rows_exact_id']==0:
        record['status']='NO_EXACT_ID_OVERLAP'
        record['note']='Nessun ID corrispondente; non prova mancanza di evidence'
    elif not evid or record['matched_rows_with_evidence']==0:
        record['status']='EXACT_ID_WITHOUT_EVIDENCE'
        record['note']='Possibile ponte ID, ma manca una frase evidenziale nel file'
    elif record['ambiguous_rows_missing_scope']:
        record['status']='ID_OVERLAP_AMBIGUOUS_UNIVERSE'
        record['note']='Richiede controllo di tipo/universo e origine prima del join'
    else:
        record['status']='EXACT_ID_EVIDENCE_CANDIDATE'
        record['note']='Solo candidato: verificare cardinalita, scope e fonte originale'
    return record


def report(records:list[dict],members:list[dict],refs:dict,root:Path):
    states=Counter(r['status'] for r in records)
    lines=['# Week 4b — STEP 11D.1: mappatura della provenance','',
           '**Stato:** inventario strutturale offline. NON certifica equivalenze o provenance semantica.','',
           '## Dati base','', f'- Review STEP11C: **{len(members)} predicati**, **49 gruppi candidati**.',
           f'- Identificativi raw presenti nel campo `predicate_ids`: **{len(refs)}** distinti.',
           f'- CSV rilevanti trovati: **{len(records)}**.','',
           '## Esito della discovery', '', '| Stato | CSV |','|---|---:|']
    for st,n in sorted(states.items()):
        lines.append(f'| {st} | {n} |')
    lines.extend(['','## File sorgenti da esaminare',''])
    terms=('extraction_test20_v2/relation_assertions.csv',
           'week4_final_gold_relation_assertions_v1_2.csv')
    for term in terms:
        found=[r for r in records if term in r['file']]
        for r in found:
            lines.append(f'- `{r["file"]}`: **{r["status"]}**, colonne ID=`{r["direct_keys"] or "NESSUNA"}`, evidenze=`{r["evidence_columns"] or "NESSUNA"}`, righe ID sovrapposte={r["matched_rows_exact_id"]}.')
    lines.extend(['','## Possibili collegamenti diretti rilevati',''])
    direct=sorted((r for r in records if r['matched_rows_with_evidence']>0),key=lambda x:-x['matched_rows_with_evidence'])
    if not direct:
        lines.append('Nessun CSV ha mostrato, contemporaneamente, ID uguali e un campo di frase originale. **Non forzare `--provenance-csv` su file privi di chiavi comuni.**')
    else:
        for r in direct[:20]:
            lines.append(f'- `{r["file"]}`: {r["matched_rows_with_evidence"]} righe con ID coincidente ed evidenza testuale; status={r["status"]}. **Da validare**, non è ancora un collegamento approvato.')
    lines.extend(['','## Prossima decisione','',
       '1. Verificare le colonne e le eventuali chiavi intermedie degli output di estrazione della Week 2/3 e del Gold Standard Week 4a.',
       '2. Se gli ID raw `predicate_ids` non esistono negli output con `evidence_text`, individuare la tabella di derivazione **assertion → raw predicate → normalized predicate → embedding request**.',
       '3. Richiedere alla pipeline un **mapping deterministico con ID di asserzione e riferimenti report**, invece di utilizzare fuzzy matching su `embedding_text`.',
       '4. Solo in seguito associare frasi e ruoli, con revisione umana dei cluster.',
       '', '### Garanzie', '',
       '- Nessun merge; nessuna modifica ai dati congelati/Gold; nessuna chiamata Azure.',
       '- Nessuna comparazione per sinonimia o somiglianza di frasi durante il join.',
       '- `EXACT_ID_EVIDENCE_CANDIDATE` indica solo sovrapposizione strutturale.',
       '', '## Come condividere risultati', '',
       'Invia `provenance_mapping_report.md` e `provenance_schema_inventory.csv`; **non sono necessarie chiavi API, né il corpus integrale**.', ''])
    return '\n'.join(lines)


def write_csv(path:Path,rows:list[dict]):
    cols=['file','evidence_columns','direct_keys','other_key_columns','available_columns',
          'rows_scanned','matched_rows_exact_id','matched_rows_with_evidence',
          'ambiguous_rows_missing_scope','status','note']
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=cols)
        writer.writeheader(); writer.writerows(rows)


def run(argv=None):
    p=argparse.ArgumentParser(description='STEP 11D.1 provenance mapping — read-only audit CSV')
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true')
    mode.add_argument('--export',action='store_true')
    p.add_argument('--output-dir',help='Nuova cartella per versioni successive (non sovrascrivere)')
    p.add_argument('--max-csv-mb',type=int,default=150)
    args=p.parse_args(argv)
    if args.max_csv_mb<1:
        raise ValueError('max-csv-mb deve essere positivo')
    root=resolve_root()
    members,member_ids,refs=build_index(root)
    print(f'INDEX PASS: {len(members)} membri / {len(refs)} predicate_ids raw / {len({(r["universe"],r["candidate_group_id"]) for r in members})} gruppi')
    if args.check_only:
        print('CHECK-ONLY PASS: input compatibili; nessuna scansione completa, nessun output scritto.')
        return
    out=Path(args.output_dir) if args.output_dir else root/DEFAULT_OUT
    out=(root/out).resolve() if not out.is_absolute() else out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError(f'Output già presente: {out}. Nessuna sovrascrittura; scegli --output-dir diverso.')
    candidates=collect_sources(root,out)
    rows=[]
    for i,(path,cols) in enumerate(candidates,1):
        rows.append(inspect_source(path,root,cols,member_ids,refs,args.max_csv_mb))
        if i%25==0:
            print(f'ESAMINATI {i}/{len(candidates)} CSV...')
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/'provenance_schema_inventory.csv',rows)
    (out/'provenance_mapping_report.md').write_text(report(rows,members,refs,root),encoding='utf-8')
    inputs=[root/MEMBERS]+[root/REQUESTS/f'embedding_requests_{u}_v1.csv' for u in UNIVERSES]
    manifest={'stage':STAGE,'timestamp_utc':datetime.now(timezone.utc).isoformat(),
              'reference_inputs_sha256':{str(f.relative_to(root)):sha(f) for f in inputs},
              'files_examined':len(rows), 'evidence_with_same_id_csv_count':sum(x['matched_rows_with_evidence']>0 for x in rows),
              'report_sha256':sha(out/'provenance_mapping_report.md'),
              'inventory_sha256':sha(out/'provenance_schema_inventory.csv'),
              'rule':'Condivisione ID = candidatura, NON prova semantica; nessun merge e nessun join eseguito'}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print('EXPORT PASS: '+str(out))
    print('CSV analizzati:',len(rows),'| con ID+evidence in comune:',manifest['evidence_with_same_id_csv_count'])
    print('Inviare provenance_mapping_report.md e provenance_schema_inventory.csv. Non eseguire --full.')

if __name__=='__main__':
    try:
        run()
    except (ValueError,OSError,csv.Error,KeyError,UnicodeError) as ex:
        print('ERRORE STEP 11D.1:',str(ex),file=sys.stderr)
        sys.exit(2)
