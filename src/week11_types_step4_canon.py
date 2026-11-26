"""Entity types, step 4 CANONICALISE (eval spec v2.1 §10), EDC-style, in frequency order. Resumable.
Usage:
  full run:   python src/week11_types_step4_canon.py
  bootstrap:  python src/week11_types_step4_canon.py --order-file outputs/week11/types/boot_s1/order.csv --out-dir outputs/week11/types/boot_s1
Inputs: order file (norm_key in frequency order; default head_norm_keys.csv), definitions.jsonl, embeddings cache.
Outputs (out dir): decisions.jsonl, key_to_canonical.csv, canonical_register.csv
"""
from __future__ import annotations
import argparse, json, time
from typing import Literal
import numpy as np
from pydantic import BaseModel, Field
from week11_types_common import ROOT, OUT, rcsv, wcsv, azure_chat, azure_embed, jl_read, jl_append

PROMPT_VERSION = "week11-types-canonicalize-v1"
DIM = 1024
SYSTEM = """You canonicalize ENTITY TYPES for a schema-free Cyber Threat Intelligence knowledge graph.

You receive one TARGET type (normalized label + definition) and up to five EXISTING CANONICAL types. The candidates
were retrieved only by embedding similarity of their definitions.

Choose exactly one action:
MERGE: only when the TARGET denotes the same class of referents as one existing canonical type (synonyms, spelling
or wording variants, e.g. "threat group" / "threat actor group" when both denote named threat groups).
CREATE: when no candidate denotes the same class. When uncertain, CREATE: over-merging is worse than under-merging.

Strict rules:
- Similarity is only for retrieval; it is NOT evidence of equivalence.
- Do not merge broader/narrower types (ransomware vs malware, sha256 hash vs hash, ipv4 address vs ip address,
  target sector vs organization), nor related or co-occurring types (malware vs malware family is a merge only if
  both denote named malware families in the definitions; file vs file path vs file name are different classes).
- Do not merge an identifier type with the type of the thing it identifies (domain name vs website, hash vs file).
- If action=MERGE, selected_canonical_id MUST be one of the supplied IDs and new_canonical_name MUST be null.
- If action=CREATE, selected_canonical_id MUST be null and new_canonical_name a short English snake_case name.
- Never create a broad catch-all type to absorb different meanings.
Return only the structured decision.
"""

class Decision(BaseModel):
    decision: Literal["MERGE", "CREATE"]
    selected_canonical_id: str | None = Field(description="Candidate canonical ID when MERGE; null when CREATE.")
    new_canonical_name: str | None = Field(description="Short snake_case name when CREATE; null when MERGE.")
    reason: str = Field(min_length=8, description="Concise justification about the class of referents.")

def embeddings(keys, defs):
    cache = OUT / "definition_embeddings.npz"
    have = {}
    if cache.is_file():
        z = np.load(cache, allow_pickle=True); have = dict(zip(list(z["keys"]), list(z["vecs"])))
    miss = [k for k in keys if k not in have]
    if miss:
        cl, dep = azure_embed()
        for i in range(0, len(miss), 64):
            b = miss[i:i + 64]; r = cl.embeddings.create(model=dep, input=[defs[k] for k in b], dimensions=DIM)
            for k, d in zip(b, sorted(r.data, key=lambda x: x.index)): have[k] = np.asarray(d.embedding, dtype=np.float32)
            print("EMBED", min(i + 64, len(miss)), "/", len(miss), flush=True)
        ks = sorted(have); np.savez(cache, keys=np.array(ks, dtype=object), vecs=np.stack([have[k] for k in ks]))
    V = np.stack([have[k] for k in keys]); return V / np.linalg.norm(V, axis=1, keepdims=True)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--order-file", default=str(OUT / "head_norm_keys.csv"))
    ap.add_argument("--out-dir", default=str(OUT / "full")); ap.add_argument("--limit", type=int, default=0); a = ap.parse_args()
    out = ROOT / a.out_dir if not str(a.out_dir).startswith(str(ROOT)) else a.out_dir
    from pathlib import Path; out = Path(out); out.mkdir(parents=True, exist_ok=True)
    order = rcsv(a.order_file); keys = [r["norm_key"] for r in order]
    if a.limit: keys = keys[:a.limit]
    defs = {d["norm_key"]: d["definition"] for d in jl_read(OUT / "definitions.jsonl")}
    missing = [k for k in keys if k not in defs]
    if missing: raise SystemExit(f"{len(missing)} keys without definition (run step 3 first), e.g. {missing[:5]}")
    V = embeddings(keys, defs); idx = {k: i for i, k in enumerate(keys)}
    dec_path = out / "decisions.jsonl"; prev = {d["norm_key"]: d for d in jl_read(dec_path)}
    canon, members = {}, {}          # canonical_id -> (name, founding key); canonical_id -> [keys]
    k2c = {}
    cl, dep = azure_chat()
    for rank, k in enumerate(keys, 1):
        if k in prev:
            d = prev[k]
        else:
            cids = list(canon)
            cand = []
            if cids:
                F = np.stack([V[idx[canon[c][1]]] for c in cids]); s = F @ V[idx[k]]
                cand = [(cids[j], float(s[j])) for j in np.argsort(-s)[:5]]
            msg = (f"TARGET: {k}\nDEFINITION: {defs[k]}\n\nEXISTING CANONICAL TYPES:\n" +
                   ("\n".join(f"- id={c} | name={canon[c][0]} | definition: {defs[canon[c][1]]} | members: {', '.join(members[c][:6])} | cosine={sc:.3f}"
                              for c, sc in cand) if cand else "(none yet)"))
            for att in range(5):
                try:
                    r = cl.beta.chat.completions.parse(model=dep, temperature=0, seed=42, response_format=Decision,
                            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}])
                    p = r.choices[0].message.parsed
                    ids = {c for c, _ in cand}
                    if p.decision == "MERGE" and p.selected_canonical_id not in ids: raise ValueError("bad id")
                    if p.decision == "CREATE" and not p.new_canonical_name: raise ValueError("no name")
                    break
                except Exception as exc:
                    print("retry", k, type(exc).__name__, str(exc)[:80], flush=True); time.sleep(2 ** att)
            else:
                raise SystemExit(f"failed: {k}")
            d = {"rank": rank, "norm_key": k, "decision": p.decision, "selected_canonical_id": p.selected_canonical_id,
                 "new_canonical_name": p.new_canonical_name, "reason": p.reason,
                 "candidates": [{"canonical_id": c, "cosine": round(sc, 4)} for c, sc in cand], "prompt_version": PROMPT_VERSION}
            jl_append(dec_path, d)
        if d["decision"] == "MERGE" and d["selected_canonical_id"] in canon:
            c = d["selected_canonical_id"]
        else:
            c = f"T{len(canon) + 1:04d}"; canon[c] = (d["new_canonical_name"] or k.replace(" ", "_"), k); members[c] = []
        members[c].append(k); k2c[k] = c
        if rank % 50 == 0: print("canonicalised", rank, "/", len(keys), "canonicals", len(canon), flush=True)
    n = {r["norm_key"]: int(r["n_mentions"]) for r in order}
    wcsv(out / "key_to_canonical.csv", [{"rank": i + 1, "norm_key": k, "canonical_id": k2c[k], "canonical_name": canon[k2c[k]][0],
                                          "n_mentions": n.get(k, "")} for i, k in enumerate(keys)])
    wcsv(out / "canonical_register.csv", [{"canonical_id": c, "canonical_name": canon[c][0], "founding_key": canon[c][1],
                                            "n_member_keys": len(members[c]), "n_mentions": sum(n.get(x, 0) for x in members[c]),
                                            "member_keys": " | ".join(members[c]), "definition": defs[canon[c][1]]} for c in canon])
    print(json.dumps({"keys": len(keys), "canonical_types": len(canon), "merges": sum(1 for c in members.values() for _ in c[1:])}))

if __name__ == "__main__":
    main()
