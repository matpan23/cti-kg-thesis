"""Shared helpers for the entity-type canonicalisation (eval spec v2.1 §10)."""
from __future__ import annotations
import csv, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/week11/types"
MENTIONS = ROOT / "outputs/week5/extraction_v6/full/grounding_r2/entity_mentions.csv"
COVERAGE, CAP = 0.85, 400
csv.field_size_limit(1 << 30)

def rcsv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader((l.replace("\0", "") for l in f)))

def wcsv(p, rows, fields=None):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, quoting=csv.QUOTE_ALL); w.writeheader(); w.writerows(rows)

def pre_clean(t: str) -> str:
    t = str(t or "").casefold()
    t = re.sub(r"[_\-/]", " ", t)
    t = re.sub(r"[^\w\s+#.]", " ", t)          # keep word chars, +, #, dots (e.g. "ipv4", "c++", ".net")
    t = re.sub(r"(?<!\w)\.|\.(?!\w)", " ", t)   # drop dots that are not inside a token
    return " ".join(t.split())

def head_of(counts: dict[str, int]):
    """Keys sorted by count (ties by key); head = 85% coverage, cap 400."""
    order = sorted(counts, key=lambda k: (-counts[k], k)); tot = sum(counts.values()); cum = 0; head = []
    for k in order:
        if cum / tot >= COVERAGE or len(head) >= CAP: break
        head.append(k); cum += counts[k]
    return order, head, {"total_mentions": tot, "head_keys": len(head), "head_coverage": round(cum / tot, 4),
                         "cap_binding": len(head) >= CAP and cum / tot < COVERAGE, "distinct_keys": len(order)}

def azure_chat():
    from dotenv import load_dotenv; from openai import OpenAI
    load_dotenv(ROOT / ".env"); ep = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
    return OpenAI(base_url=f"{ep}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=8), os.environ["AZURE_OPENAI_DEPLOYMENT"]

def azure_embed():
    from dotenv import load_dotenv; from openai import OpenAI
    load_dotenv(ROOT / ".env")
    ep = (os.getenv("AZURE_OPENAI_EMBEDDING_ENDPOINT") or os.environ["AZURE_OPENAI_ENDPOINT"]).rstrip("/")
    base = ep + "/" if ep.endswith("/openai/v1") else ep + "/openai/v1/"
    key = os.getenv("AZURE_OPENAI_EMBEDDING_API_KEY") or os.environ["AZURE_OPENAI_API_KEY"]
    return OpenAI(base_url=base, api_key=key, max_retries=8, timeout=120), (os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") or "text-embedding-3-large")

def jl_read(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []

def jl_append(p, obj):
    with open(p, "a", encoding="utf-8") as f: f.write(json.dumps(obj, ensure_ascii=False) + "\n")
