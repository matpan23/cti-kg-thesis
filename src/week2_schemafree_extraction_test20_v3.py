from __future__ import annotations

import argparse, csv, hashlib, json, os, random, statistics, threading, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from dotenv import load_dotenv
from openai import OpenAI

from week2_extraction_prompt_v3 import SYSTEM_PROMPT_V3
from week2_extraction_schema_v3 import ChunkExtractionOutput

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


def _normalize_ws_with_map(text: str) -> tuple[str, list[int], list[int]]:
    """
    Collapse each non-empty whitespace run to one ASCII space while preserving
    a mapping from normalized characters back to original offsets.

    No letters, digits, punctuation, or Unicode symbols are changed.
    """
    normalized = []
    start_map = []
    end_map = []
    i = 0

    while i < len(text):
        if text[i].isspace():
            run_start = i
            while i < len(text) and text[i].isspace():
                i += 1
            # Avoid leading/trailing synthetic spaces.
            if normalized and i < len(text):
                normalized.append(" ")
                start_map.append(run_start)
                end_map.append(i)
        else:
            normalized.append(text[i])
            start_map.append(i)
            end_map.append(i + 1)
            i += 1

    return "".join(normalized), start_map, end_map


def _all_exact_starts(text: str, needle: str) -> list[int]:
    if not needle:
        return []
    out = []
    pos = text.find(needle)
    while pos != -1:
        out.append(pos)
        pos = text.find(needle, pos + 1)
    return out


def locate_exact_or_ws_normalized(
    original_text: str,
    model_text: str,
    label: str,
) -> tuple[int, int, str, str | None]:
    """
    First require a unique exact substring. If that fails, allow ONLY
    whitespace-run normalization (spaces/newlines/tabs -> one space).

    This is deterministic, not fuzzy matching. It never changes lexical content
    or punctuation. Returned offsets always refer to original_text.
    """
    exact = _all_exact_starts(original_text, model_text)
    if len(exact) == 1:
        s = exact[0]
        return s, s + len(model_text), "EXACT", None
    if len(exact) > 1:
        return -1, -1, "", f"{label} is ambiguous: exact substring occurs {len(exact)} times"

    norm_original, start_map, end_map = _normalize_ws_with_map(original_text)
    norm_model, _, _ = _normalize_ws_with_map(model_text)

    if not norm_model:
        return -1, -1, "", f"{label} is empty after whitespace normalization"

    starts = _all_exact_starts(norm_original, norm_model)
    if len(starts) == 0:
        return -1, -1, "", (
            f"{label} is not found by exact or whitespace-normalized matching"
        )
    if len(starts) > 1:
        return -1, -1, "", (
            f"{label} is ambiguous after whitespace normalization: "
            f"occurs {len(starts)} times"
        )

    ns = starts[0]
    ne = ns + len(norm_model)
    s = start_map[ns]
    e = end_map[ne - 1]
    return s, e, "WHITESPACE_NORMALIZED", None


def locate_surface(
    chunk_text: str,
    surface: str,
    evidence_start: int,
    evidence_end: int,
) -> tuple[int, int, str, str | None]:
    """
    Prefer exact location inside the localized evidence span.
    If the surface occurs several times in evidence, reject it rather than guess.
    """
    evidence_original = chunk_text[evidence_start:evidence_end]
    s_rel, e_rel, mode, err = locate_exact_or_ws_normalized(
        evidence_original, surface, "surface/trigger"
    )
    if err:
        return -1, -1, "", err
    return evidence_start + s_rel, evidence_start + e_rel, mode, None


def localize(chunk: dict, parsed: ChunkExtractionOutput) -> tuple[dict, list[dict]]:
    """
    Validate each item independently.

    V3 discarded the whole chunk when one item failed. V3 keeps every item that
    can be grounded deterministically and records rejected items separately.
    Relations are accepted only when both referenced local mentions were accepted.
    """
    text = chunk["text"]
    abs0 = int(chunk["start_char"])
    accepted_mentions = {}
    entities = []
    events = []
    relations = []
    rejections = []

    def reject(kind: str, local_id: str, reason: str) -> None:
        rejections.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "item_kind": kind,
            "local_id": local_id,
            "reason": reason,
        })

    for e in parsed.entities:
        if e.local_id in accepted_mentions:
            reject("entity", e.local_id, "duplicate local_id")
            continue

        es, ee, evidence_mode, err = locate_exact_or_ws_normalized(
            text, e.evidence_text, "evidence_text"
        )
        if err:
            reject("entity", e.local_id, err)
            continue

        s, t, surface_mode, err = locate_surface(
            text, e.surface_form, es, ee
        )
        if err:
            reject("entity", e.local_id, err)
            continue

        accepted_mentions[e.local_id] = ("entity", s, t)
        entities.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": e.local_id,
            "surface_form": e.surface_form,
            "semantic_type": e.semantic_type,
            "evidence_text_model": e.evidence_text,
            "evidence_text_original": text[es:ee],
            "evidence_match_mode": evidence_mode,
            "surface_match_mode": surface_mode,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "description": e.description,
            "confidence": e.confidence,
        })

    for ev in parsed.events:
        if ev.local_id in accepted_mentions:
            reject("event", ev.local_id, "duplicate local_id")
            continue

        es, ee, evidence_mode, err = locate_exact_or_ws_normalized(
            text, ev.evidence_text, "evidence_text"
        )
        if err:
            reject("event", ev.local_id, err)
            continue

        s, t, surface_mode, err = locate_surface(
            text, ev.trigger_surface, es, ee
        )
        if err:
            reject("event", ev.local_id, err)
            continue

        accepted_mentions[ev.local_id] = ("event", s, t)
        events.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": ev.local_id,
            "trigger_surface": ev.trigger_surface,
            "event_type": ev.event_type,
            "evidence_text_model": ev.evidence_text,
            "evidence_text_original": text[es:ee],
            "evidence_match_mode": evidence_mode,
            "surface_match_mode": surface_mode,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "description": ev.description,
            "confidence": ev.confidence,
        })

    relation_ids = set()
    for r in parsed.relations:
        if r.local_id in relation_ids:
            reject("relation", r.local_id, "duplicate relation local_id")
            continue
        relation_ids.add(r.local_id)

        if r.subject_local_id not in accepted_mentions:
            reject(
                "relation", r.local_id,
                f"subject_local_id {r.subject_local_id!r} was not accepted"
            )
            continue
        if r.object_local_id not in accepted_mentions:
            reject(
                "relation", r.local_id,
                f"object_local_id {r.object_local_id!r} was not accepted"
            )
            continue

        es, ee, evidence_mode, err = locate_exact_or_ws_normalized(
            text, r.evidence_text, "relation evidence_text"
        )
        if err:
            reject("relation", r.local_id, err)
            continue

        relations.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": r.local_id,
            "subject_local_id": r.subject_local_id,
            "relation_label": r.relation_label,
            "object_local_id": r.object_local_id,
            "evidence_text_model": r.evidence_text,
            "evidence_text_original": text[es:ee],
            "evidence_match_mode": evidence_mode,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "evidence_absolute_start_char": abs0 + es,
            "evidence_absolute_end_char_exclusive": abs0 + ee,
            "confidence": r.confidence,
        })

    return {
        "entities": entities,
        "events": events,
        "relations": relations,
    }, rejections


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
        comp=client.beta.chat.completions.parse(model=deployment,messages=[{'role':'system','content':SYSTEM_PROMPT_V3},{'role':'user','content':user}],response_format=ChunkExtractionOutput,temperature=float(cfg['generation']['temperature']),seed=int(cfg['experiment']['seed']))
        latency=time.perf_counter()-t0; msg=comp.choices[0].message; parsed=msg.parsed
        if parsed is None: raise RuntimeError(f"No parsed structured output; refusal={getattr(msg,'refusal',None)!r}")
        localized,rejections=localize(chunk,parsed)
        accepted_count = len(localized['entities']) + len(localized['events']) + len(localized['relations'])
        if not rejections:
            status='VALID'
        elif accepted_count > 0:
            status='VALID_WITH_REJECTIONS'
        else:
            status='INVALID'
        usage=getattr(comp,'usage',None); pt=int(getattr(usage,'prompt_tokens',0) or 0); ct=int(getattr(usage,'completion_tokens',0) or 0)
        raw={'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'chunk_index':chunk['chunk_index'],'chunk_start_absolute':chunk['start_char'],'chunk_end_absolute':chunk['end_char_exclusive'],'chunk_sha256':chunk['chunk_sha256'],'prompt_version':cfg['prompt']['version'],'prompt_sha256':prompt_hash,'deployment_requested':deployment,'model_returned':getattr(comp,'model',''),'seed':int(cfg['experiment']['seed']),'temperature':float(cfg['generation']['temperature']),'latency_seconds':latency,'prompt_tokens':pt,'completion_tokens':ct,'validation_status':status,'validation_errors':[x['reason'] for x in rejections],'parsed':parsed.model_dump(mode='json')}
        failure=None if not rejections else {'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'failure_type':'ITEM_REJECTIONS','details':f"{len(rejections)} item(s) rejected; see item_rejections.csv"}
        return {'status':status,'raw':raw,'localized':localized,'failure':failure,'rejections':rejections,'pt':pt,'ct':ct,'api':1}
    except Exception as exc:
        return {'status':'FAILED','raw':None,'localized':{'entities':[],'events':[],'relations':[]},'failure':{'report_id':chunk['report_id'],'chunk_id':chunk['chunk_id'],'failure_type':type(exc).__name__,'details':str(exc)},'rejections':[],'pt':0,'ct':0,'api':0}


def prepare(cfg: dict) -> None:
    out=Path(cfg['paths']['output_dir']); out.mkdir(parents=True,exist_ok=True)
    docs=read_csv(Path(cfg['paths']['document_manifest'])); chunks=read_jsonl(Path(cfg['paths']['chunks_jsonl']))
    if len(docs)!=int(cfg['validation']['expected_corpus_reports']): raise RuntimeError(f"Expected {cfg['validation']['expected_corpus_reports']} reports, found {len(docs)}")
    selected=choose_test20_reports(docs,cfg); ids={r['report_id'] for r in selected}; sc=[c for c in chunks if c['report_id'] in ids]; sc.sort(key=lambda c:(c['report_id'],int(c['chunk_index'])))
    counts=Counter(c['report_id'] for c in sc)
    outrows=[{'report_id':r['report_id'],'collection':r.get('collection',''),'publisher_raw':r.get('publisher_raw',''),'date':r.get('date',''),'title':r.get('title',''),'document_chars':r.get('document_chars',''),'chunk_count':counts[r['report_id']],'selection_role':'engineering_test20_standard'} for r in selected]
    write_csv(out/'test20_reports.csv',outrows,['report_id','collection','publisher_raw','date','title','document_chars','chunk_count','selection_role']); write_jsonl(out/'test20_chunks.jsonl',sc)
    summary={'experiment_id':cfg['experiment']['id'],'seed':int(cfg['experiment']['seed']),'mode':'PREPARE_ONLY','selected_reports':len(selected),'selected_chunks':len(sc),'collection_counts':dict(Counter(r['collection'] for r in selected)),'chunks_per_selected_report':{'min':min(counts.values()),'median':statistics.median(counts.values()),'mean':statistics.mean(counts.values()),'max':max(counts.values())},'selection_note':'Same deterministic bounded engineering sample as V1/V3; V3 uses whitespace-normalized deterministic grounding and per-item acceptance.'}
    (out/'prepare_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print('WEEK2_EXTRACTION_TEST20_V3_PREPARE_OK'); print(json.dumps(summary,ensure_ascii=False,indent=2))


def run(cfg: dict, max_chunks: int|None) -> None:
    out=Path(cfg['paths']['output_dir']); path=out/'test20_chunks.jsonl'
    if not path.exists(): raise RuntimeError('Run --prepare-only first.')
    load_dotenv(ROOT/'.env'); endpoint=os.getenv(cfg['azure']['endpoint_env'],'').rstrip('/'); key=os.getenv(cfg['azure']['api_key_env'],''); dep=os.getenv(cfg['azure']['deployment_env'],'')
    if not endpoint or not key or not dep: raise RuntimeError('Azure OpenAI environment variables are incomplete in .env')
    chunks=read_jsonl(path); chunks=chunks[:max_chunks] if max_chunks is not None else chunks; ph=sha256_text(SYSTEM_PROMPT_V3); workers=1 if len(chunks)==1 else int(cfg['run']['max_workers'])
    results=[]; valid=failed=done=0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(call_one,c,cfg,endpoint,key,dep,ph) for c in chunks]
        for fut in as_completed(futures):
            r=fut.result(); results.append(r); done+=1; valid += (r['status'] in {'VALID','VALID_WITH_REJECTIONS'}); failed += (r['status']=='FAILED' or r['status']=='INVALID')
            if done%10==0 or done==len(chunks): print(f'[{done:04d}/{len(chunks):04d}] chunks completed; valid={valid}; failures={failed}')
    def keyfn(r):
        if r['raw'] is not None: return (r['raw']['report_id'],int(r['raw']['chunk_index']))
        return (r['failure']['report_id'],r['failure']['chunk_id'])
    results.sort(key=keyfn)
    raws=[r['raw'] for r in results if r['raw'] is not None]; ents=[]; evs=[]; rels=[]; fails=[]; rejection_rows=[]
    for r in results:
        ents+=r['localized']['entities']; evs+=r['localized']['events']; rels+=r['localized']['relations'];
        if r['failure']: fails.append(r['failure'])
        rejection_rows += r.get('rejections',[])
    write_jsonl(out/'raw_chunk_extractions.jsonl',raws)
    write_csv(out/'entity_mentions.csv',ents,['report_id','chunk_id','local_id','surface_form','semantic_type','evidence_text_model','evidence_text_original','evidence_match_mode','surface_match_mode','evidence_chunk_start_char','evidence_chunk_end_char_exclusive','chunk_start_char','chunk_end_char_exclusive','absolute_start_char','absolute_end_char_exclusive','description','confidence'])
    write_csv(out/'event_mentions.csv',evs,['report_id','chunk_id','local_id','trigger_surface','event_type','evidence_text_model','evidence_text_original','evidence_match_mode','surface_match_mode','evidence_chunk_start_char','evidence_chunk_end_char_exclusive','chunk_start_char','chunk_end_char_exclusive','absolute_start_char','absolute_end_char_exclusive','description','confidence'])
    write_csv(out/'relation_assertions.csv',rels,['report_id','chunk_id','local_id','subject_local_id','relation_label','object_local_id','evidence_text_model','evidence_text_original','evidence_match_mode','evidence_chunk_start_char','evidence_chunk_end_char_exclusive','evidence_absolute_start_char','evidence_absolute_end_char_exclusive','confidence'])
    write_csv(out/'failures.csv',fails,['report_id','chunk_id','failure_type','details'])
    write_csv(out/'item_rejections.csv',rejection_rows,['report_id','chunk_id','item_kind','local_id','reason'])
    pt=sum(r['pt'] for r in results); ct=sum(r['ct'] for r in results); vc=sum(r['status'] in {'VALID','VALID_WITH_REJECTIONS'} for r in results)
    summary={'experiment_id':cfg['experiment']['id'],'seed':int(cfg['experiment']['seed']),'prompt_version':cfg['prompt']['version'],'prompt_sha256':ph,'deployment':dep,'run_scope':'SMOKE' if max_chunks is not None else 'FULL_TEST20','max_chunks_argument':max_chunks,'max_workers':workers,'chunks_attempted':len(chunks),'api_calls_completed':sum(r['api'] for r in results),'valid_chunks':vc,'invalid_or_failed_chunks':len(chunks)-vc,'valid_chunk_rate':vc/len(chunks) if chunks else 0.0,'entity_mentions':len(ents),'event_mentions':len(evs),'relation_assertions':len(rels),'usage':{'prompt_tokens':pt,'completion_tokens':ct,'total_tokens':pt+ct},'span_grounding':{'model_outputs_character_offsets':False,'python_derives_offsets_deterministically':True,'exact_match_preferred':True,'whitespace_only_normalization_allowed':True,'fuzzy_matching_used':False,'lexical_or_punctuation_repair_used':False},'item_rejections':len(rejection_rows),'fully_valid_chunks':sum(r['status']=='VALID' for r in results),'partially_valid_chunks':sum(r['status']=='VALID_WITH_REJECTIONS' for r in results),'invalid_chunks':sum(r['status']=='INVALID' for r in results),'failed_api_chunks':sum(r['status']=='FAILED' for r in results)}
    (out/'run_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print('\nWEEK2_EXTRACTION_TEST20_V3_RUN_OK'); print(json.dumps(summary,ensure_ascii=False,indent=2)); print(f'Outputs written to: {out}')


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--config',required=True); ap.add_argument('--prepare-only',action='store_true'); ap.add_argument('--run',action='store_true'); ap.add_argument('--max-chunks',type=int,default=None); args=ap.parse_args()
    if args.prepare_only==args.run: raise SystemExit('Choose exactly one mode: --prepare-only OR --run')
    if args.max_chunks is not None and not args.run: raise SystemExit('--max-chunks requires --run')
    if args.max_chunks is not None and args.max_chunks<1: raise SystemExit('--max-chunks must be >= 1')
    cfg=yaml.safe_load(Path(args.config).read_text(encoding='utf-8'))
    prepare(cfg) if args.prepare_only else run(cfg,args.max_chunks)

if __name__=='__main__': main()
