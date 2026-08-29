from __future__ import annotations

import argparse, csv, hashlib, json, os, random, statistics, threading, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from dotenv import load_dotenv
from openai import OpenAI

from week2_extraction_prompt_v2 import SYSTEM_PROMPT_V2
from week2_extraction_schema_v2 import ChunkExtractionOutput

ROOT = Path(__file__).resolve().parents[1]
_thread_local = threading.local()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def read_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader(); w.writerows(rows)


def read_jsonl(path: Path) -> list[dict]:
    rows=[]
    with path.open('r', encoding='utf-8-sig') as f:
        for i,line in enumerate(f,1):
            if not line.strip(): continue
            try: rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f'Invalid JSONL at {path}:{i}: {exc}') from exc
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False)+'\n')


def choose_test20_reports(document_rows: list[dict], cfg: dict) -> list[dict]:
    rng=random.Random(int(cfg['experiment']['seed']))
    requested=cfg['test20']['reports_per_collection']; max_chunks=int(cfg['test20']['max_chunks_per_report'])
    by=defaultdict(list)
    for r in document_rows:
        if int(r['chunk_count']) <= max_chunks:
            by[(r.get('collection') or '').casefold()].append(r)
    selected=[]
    for coll in ['aptnotes','cybermonitor','panza']:
        cand=sorted(by[coll], key=lambda r:((r.get('publisher_raw') or '').casefold(), r.get('date') or '', r['report_id']))
        n=int(requested[coll])
        if len(cand)<n: raise RuntimeError(f'Not enough eligible {coll} reports: need {n}, found {len(cand)}')
        for idx in sorted(rng.sample(range(len(cand)), n)): selected.append(cand[idx])
    selected=sorted(selected,key=lambda r:r['report_id'])
    if len(selected)!=20: raise RuntimeError(f'Expected 20 reports, selected {len(selected)}')
    return selected


def find_all(text: str, needle: str) -> list[int]:
    if not needle: return []
    out=[]; p=text.find(needle)
    while p!=-1:
        out.append(p); p=text.find(needle,p+1)
    return out


def locate_unique(text: str, needle: str, label: str) -> tuple[int,int,str|None]:
    starts=find_all(text,needle)
    if not starts: return -1,-1,f'{label} is not an exact substring of the chunk'
    if len(starts)>1: return -1,-1,f'{label} is ambiguous: exact substring occurs {len(starts)} times in the chunk'
    s=starts[0]; return s,s+len(needle),None


def locate_inside(container: str, container_start: int, needle: str, label: str) -> tuple[int,int,str|None]:
    starts=find_all(container,needle)
    if not starts: return -1,-1,f'{label} is not contained exactly in evidence_text'
    if len(starts)>1: return -1,-1,f'{label} is ambiguous: occurs {len(starts)} times in evidence_text'
    s=container_start+starts[0]; return s,s+len(needle),None


def localize(chunk: dict, parsed: ChunkExtractionOutput) -> tuple[dict,list[str]]:
    text=chunk['text']; abs0=int(chunk['start_char']); errors=[]; mentions={}; entities=[]; events=[]; relations=[]
    for e in parsed.entities:
        if e.local_id in mentions:
            errors.append(f'duplicate local_id: {e.local_id}'); continue
        es,ee,err=locate_unique(text,e.evidence_text,'evidence_text')
        if err: errors.append(f'entity {e.local_id}: {err}'); continue
        s,t,err=locate_inside(e.evidence_text,es,e.surface_form,'surface_form')
        if err: errors.append(f'entity {e.local_id}: {err}'); continue
        mentions[e.local_id]=('entity',s,t)
        entities.append({'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'local_id':e.local_id,'surface_form':e.surface_form,'semantic_type':e.semantic_type,'evidence_text':e.evidence_text,'evidence_chunk_start_char':es,'evidence_chunk_end_char_exclusive':ee,'chunk_start_char':s,'chunk_end_char_exclusive':t,'absolute_start_char':abs0+s,'absolute_end_char_exclusive':abs0+t,'description':e.description,'confidence':e.confidence})
    for ev in parsed.events:
        if ev.local_id in mentions:
            errors.append(f'duplicate local_id: {ev.local_id}'); continue
        es,ee,err=locate_unique(text,ev.evidence_text,'evidence_text')
        if err: errors.append(f'event {ev.local_id}: {err}'); continue
        s,t,err=locate_inside(ev.evidence_text,es,ev.trigger_surface,'trigger_surface')
        if err: errors.append(f'event {ev.local_id}: {err}'); continue
        mentions[ev.local_id]=('event',s,t)
        events.append({'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'local_id':ev.local_id,'trigger_surface':ev.trigger_surface,'event_type':ev.event_type,'evidence_text':ev.evidence_text,'evidence_chunk_start_char':es,'evidence_chunk_end_char_exclusive':ee,'chunk_start_char':s,'chunk_end_char_exclusive':t,'absolute_start_char':abs0+s,'absolute_end_char_exclusive':abs0+t,'description':ev.description,'confidence':ev.confidence})
    rel_ids=set()
    for r in parsed.relations:
        if r.local_id in rel_ids: errors.append(f'duplicate relation local_id: {r.local_id}'); continue
        rel_ids.add(r.local_id)
        if r.subject_local_id not in mentions: errors.append(f'relation {r.local_id}: unknown/unvalidated subject_local_id {r.subject_local_id!r}'); continue
        if r.object_local_id not in mentions: errors.append(f'relation {r.local_id}: unknown/unvalidated object_local_id {r.object_local_id!r}'); continue
        es,ee,err=locate_unique(text,r.evidence_text,'evidence_text')
        if err: errors.append(f'relation {r.local_id}: {err}'); continue
        relations.append({'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'local_id':r.local_id,'subject_local_id':r.subject_local_id,'relation_label':r.relation_label,'object_local_id':r.object_local_id,'evidence_text':r.evidence_text,'evidence_chunk_start_char':es,'evidence_chunk_end_char_exclusive':ee,'evidence_absolute_start_char':abs0+es,'evidence_absolute_end_char_exclusive':abs0+ee,'confidence':r.confidence})
    return {'entities':entities,'events':events,'relations':relations}, errors


def get_client(endpoint: str, key: str, retries: int) -> OpenAI:
    client=getattr(_thread_local,'client',None)
    if client is None:
        client=OpenAI(base_url=f"{endpoint}/openai/v1/", api_key=key, max_retries=retries)
        _thread_local.client=client
    return client


def call_one(chunk: dict, cfg: dict, endpoint: str, key: str, deployment: str, prompt_hash: str) -> dict:
    client=get_client(endpoint,key,int(cfg['run']['sdk_max_retries']))
    text=chunk['text']
    user=(f"REPORT_ID: {chunk['report_id']}\nCHUNK_ID: {chunk['chunk_id']}\nCHUNK_TEXT_LENGTH: {len(text)}\n\n"
          "Extract explicit evidence-grounded mentions and relations from the following chunk.\n\n----- CHUNK START -----\n"
          f"{text}\n----- CHUNK END -----")
    t0=time.perf_counter()
    try:
        comp=client.beta.chat.completions.parse(model=deployment,messages=[{'role':'system','content':SYSTEM_PROMPT_V2},{'role':'user','content':user}],response_format=ChunkExtractionOutput,temperature=float(cfg['generation']['temperature']),seed=int(cfg['experiment']['seed']))
        latency=time.perf_counter()-t0; msg=comp.choices[0].message; parsed=msg.parsed
        if parsed is None: raise RuntimeError(f"No parsed structured output; refusal={getattr(msg,'refusal',None)!r}")
        localized,errors=localize(chunk,parsed); status='VALID' if not errors else 'INVALID'
        usage=getattr(comp,'usage',None); pt=int(getattr(usage,'prompt_tokens',0) or 0); ct=int(getattr(usage,'completion_tokens',0) or 0)
        raw={'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'chunk_index':chunk['chunk_index'],'chunk_start_absolute':chunk['start_char'],'chunk_end_absolute':chunk['end_char_exclusive'],'chunk_sha256':chunk['chunk_sha256'],'prompt_version':cfg['prompt']['version'],'prompt_sha256':prompt_hash,'deployment_requested':deployment,'model_returned':getattr(comp,'model',''),'seed':int(cfg['experiment']['seed']),'temperature':float(cfg['generation']['temperature']),'latency_seconds':latency,'prompt_tokens':pt,'completion_tokens':ct,'validation_status':status,'validation_errors':errors,'parsed':parsed.model_dump(mode='json')}
        failure=None if not errors else {'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'failure_type':'OUTPUT_VALIDATION','details':' | '.join(errors)}
        return {'status':status,'raw':raw,'localized':localized if status=='VALID' else {'entities':[],'events':[],'relations':[]},'failure':failure,'pt':pt,'ct':ct,'api':1}
    except Exception as exc:
        return {'status':'FAILED','raw':None,'localized':{'entities':[],'events':[],'relations':[]},'failure':{'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'failure_type':type(exc).__name__,'details':str(exc)},'pt':0,'ct':0,'api':0}


def prepare(cfg: dict) -> None:
    out=Path(cfg['paths']['output_dir']); out.mkdir(parents=True,exist_ok=True)
    docs=read_csv(Path(cfg['paths']['document_manifest'])); chunks=read_jsonl(Path(cfg['paths']['chunks_jsonl']))
    if len(docs)!=int(cfg['validation']['expected_corpus_reports']): raise RuntimeError(f"Expected {cfg['validation']['expected_corpus_reports']} reports, found {len(docs)}")
    selected=choose_test20_reports(docs,cfg); ids={r['report_id'] for r in selected}; sc=[c for c in chunks if c['report_id'] in ids]; sc.sort(key=lambda c:(c['report_id'],int(c['chunk_index'])))
    counts=Counter(c['report_id'] for c in sc)
    outrows=[{'report_id':r['report_id'],'collection':r.get('collection',''),'publisher_raw':r.get('publisher_raw',''),'date':r.get('date',''),'title':r.get('title',''),'document_chars':r.get('document_chars',''),'chunk_count':counts[r['report_id']],'selection_role':'engineering_test20_standard'} for r in selected]
    write_csv(out/'test20_reports.csv',outrows,['report_id','collection','publisher_raw','date','title','document_chars','chunk_count','selection_role']); write_jsonl(out/'test20_chunks.jsonl',sc)
    summary={'experiment_id':cfg['experiment']['id'],'seed':int(cfg['experiment']['seed']),'mode':'PREPARE_ONLY','selected_reports':len(selected),'selected_chunks':len(sc),'collection_counts':dict(Counter(r['collection'] for r in selected)),'chunks_per_selected_report':{'min':min(counts.values()),'median':statistics.median(counts.values()),'mean':statistics.mean(counts.values()),'max':max(counts.values())},'selection_note':'Same deterministic bounded engineering sample as V1; V2 changes only span grounding/localization.'}
    (out/'prepare_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print('WEEK2_EXTRACTION_TEST20_V2_PREPARE_OK'); print(json.dumps(summary,ensure_ascii=False,indent=2))


def run(cfg: dict, max_chunks: int|None) -> None:
    out=Path(cfg['paths']['output_dir']); path=out/'test20_chunks.jsonl'
    if not path.exists(): raise RuntimeError('Run --prepare-only first.')
    load_dotenv(ROOT/'.env'); endpoint=os.getenv(cfg['azure']['endpoint_env'],'').rstrip('/'); key=os.getenv(cfg['azure']['api_key_env'],''); dep=os.getenv(cfg['azure']['deployment_env'],'')
    if not endpoint or not key or not dep: raise RuntimeError('Azure OpenAI environment variables are incomplete in .env')
    chunks=read_jsonl(path); chunks=chunks[:max_chunks] if max_chunks is not None else chunks; ph=sha256_text(SYSTEM_PROMPT_V2); workers=1 if len(chunks)==1 else int(cfg['run']['max_workers'])
    results=[]; valid=failed=done=0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(call_one,c,cfg,endpoint,key,dep,ph) for c in chunks]
        for fut in as_completed(futures):
            r=fut.result(); results.append(r); done+=1; valid += (r['status']=='VALID'); failed += (r['status']!='VALID')
            if done%10==0 or done==len(chunks): print(f'[{done:04d}/{len(chunks):04d}] chunks completed; valid={valid}; failures={failed}')
    def keyfn(r):
        if r['raw'] is not None: return (r['raw']['report_id'],int(r['raw']['chunk_index']))
        return (r['failure']['report_id'],r['failure']['chunk_id'])
    results.sort(key=keyfn)
    raws=[r['raw'] for r in results if r['raw'] is not None]; ents=[]; evs=[]; rels=[]; fails=[]
    for r in results:
        ents+=r['localized']['entities']; evs+=r['localized']['events']; rels+=r['localized']['relations'];
        if r['failure']: fails.append(r['failure'])
    write_jsonl(out/'raw_chunk_extractions.jsonl',raws)
    write_csv(out/'entity_mentions.csv',ents,['report_id','chunk_id','local_id','surface_form','semantic_type','evidence_text','evidence_chunk_start_char','evidence_chunk_end_char_exclusive','chunk_start_char','chunk_end_char_exclusive','absolute_start_char','absolute_end_char_exclusive','description','confidence'])
    write_csv(out/'event_mentions.csv',evs,['report_id','chunk_id','local_id','trigger_surface','event_type','evidence_text','evidence_chunk_start_char','evidence_chunk_end_char_exclusive','chunk_start_char','chunk_end_char_exclusive','absolute_start_char','absolute_end_char_exclusive','description','confidence'])
    write_csv(out/'relation_assertions.csv',rels,['report_id','chunk_id','local_id','subject_local_id','relation_label','object_local_id','evidence_text','evidence_chunk_start_char','evidence_chunk_end_char_exclusive','evidence_absolute_start_char','evidence_absolute_end_char_exclusive','confidence'])
    write_csv(out/'failures.csv',fails,['report_id','chunk_id','failure_type','details'])
    pt=sum(r['pt'] for r in results); ct=sum(r['ct'] for r in results); vc=sum(r['status']=='VALID' for r in results)
    summary={'experiment_id':cfg['experiment']['id'],'seed':int(cfg['experiment']['seed']),'prompt_version':cfg['prompt']['version'],'prompt_sha256':ph,'deployment':dep,'run_scope':'SMOKE' if max_chunks is not None else 'FULL_TEST20','max_chunks_argument':max_chunks,'max_workers':workers,'chunks_attempted':len(chunks),'api_calls_completed':sum(r['api'] for r in results),'valid_chunks':vc,'invalid_or_failed_chunks':len(chunks)-vc,'valid_chunk_rate':vc/len(chunks) if chunks else 0.0,'entity_mentions':len(ents),'event_mentions':len(evs),'relation_assertions':len(rels),'usage':{'prompt_tokens':pt,'completion_tokens':ct,'total_tokens':pt+ct},'span_grounding':{'model_outputs_character_offsets':False,'model_outputs_exact_surface_and_evidence_text':True,'python_derives_offsets_deterministically':True,'ambiguous_or_non_exact_evidence_is_rejected':True}}
    (out/'run_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print('\nWEEK2_EXTRACTION_TEST20_V2_RUN_OK'); print(json.dumps(summary,ensure_ascii=False,indent=2)); print(f'Outputs written to: {out}')


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--config',required=True); ap.add_argument('--prepare-only',action='store_true'); ap.add_argument('--run',action='store_true'); ap.add_argument('--max-chunks',type=int,default=None); args=ap.parse_args()
    if args.prepare_only==args.run: raise SystemExit('Choose exactly one mode: --prepare-only OR --run')
    if args.max_chunks is not None and not args.run: raise SystemExit('--max-chunks requires --run')
    if args.max_chunks is not None and args.max_chunks<1: raise SystemExit('--max-chunks must be >= 1')
    cfg=yaml.safe_load(Path(args.config).read_text(encoding='utf-8'))
    prepare(cfg) if args.prepare_only else run(cfg,args.max_chunks)

if __name__=='__main__': main()
