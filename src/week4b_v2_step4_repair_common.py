from __future__ import annotations
import csv, json, re, hashlib
from pathlib import Path
from typing import Any
PATCH_VERSION='week4b-v2-step4-targeted-repair-v1-20261117'
PROTOCOL_VERSION='week4b-v2-step4-targeted-repair'
def s(v:Any)->str:return str(v or '').strip()
def read_csv(path:Path):
    if not path.exists():raise SystemExit(f'Input not found: {path}')
    with path.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write_csv(path,rows,fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def read_json(path:Path):
    if not path.exists():raise SystemExit(f'Input not found: {path}')
    return json.loads(path.read_text(encoding='utf-8'))
def write_json(path,obj):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def parse_members(v):return [s(x) for x in str(v or '').split('||') if s(x)]
def snake(v):
    x=re.sub(r'[^a-z0-9]+','_',s(v).lower());x=re.sub(r'_+','_',x).strip('_') or 'relation'
    return 'relation_'+x if x[0].isdigit() else x
def unique_name(base,used):
    b=snake(base)
    if b not in used:used.add(b);return b
    i=2
    while f'{b}_{i}' in used:i+=1
    v=f'{b}_{i}';used.add(v);return v
def sha256_file(path:Path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for ch in iter(lambda:f.read(1024*1024),b''):h.update(ch)
    return h.hexdigest()
def cnum(cid):
    m=re.fullmatch(r'C(\d+)',s(cid));return int(m.group(1)) if m else None
