"""Entity types, step 3 DEFINE (eval spec v2.1 §10). gpt-4.1-mini, temperature 0, structured output, resumable.
Usage: python src/week11_types_step3_define.py [--keys-file outputs/week11/types/extra_keys.csv] [--limit 3]
Input: head_norm_keys.csv (or a keys file with the same columns). Output: outputs/week11/types/definitions.jsonl
"""
from __future__ import annotations
import argparse, json, time
from pydantic import BaseModel, Field
from week11_types_common import OUT, rcsv, azure_chat, jl_read, jl_append

PROMPT_VERSION = "week11-types-define-v1"
SYSTEM = """You are defining entity TYPES produced by a schema-free extractor of Cyber Threat Intelligence (CTI) reports.

This is the DEFINE stage only. Do NOT canonicalize, merge, rename, or map the type to an external ontology.

Given one normalized type label and up to three real mentions (entity surface + source sentence) that received it,
write:
- definition: one concise English sentence defining the class of referents this type denotes in CTI text.

Rules:
- Ground the definition in the label and the mentions only; do not invent facts.
- Define the CLASS, not the specific entities in the examples.
- Preserve meaningful distinctions (actor vs malware vs tool, file vs file path vs hash, domain vs IP vs URL,
  organization vs sector vs country, product vs vendor) when the label and examples support them.
- If the examples are heterogeneous or contradict the label, define what the label says and stay conservative.
- Avoid vacuous wording such as "an entity mentioned in a report".
"""

class TypeDefinition(BaseModel):
    definition: str = Field(min_length=8, description="One concise English sentence defining the class of referents.")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--keys-file", default=str(OUT / "head_norm_keys.csv")); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(); rows = rcsv(a.keys_file)
    if a.limit: rows = rows[:a.limit]
    outp = OUT / "definitions.jsonl"; done = {d["norm_key"] for d in jl_read(outp)}
    cl, dep = azure_chat(); n = 0
    for r in rows:
        if r["norm_key"] in done: continue
        exs = json.loads(r.get("examples_json") or "[]")
        msg = f"TYPE LABEL: {r['norm_key']}\n" + "\n".join(f"MENTION {i+1}: surface={e['surface']!r} | sentence: {e['evidence']}" for i, e in enumerate(exs))
        for att in range(5):
            try:
                c = cl.beta.chat.completions.parse(model=dep, temperature=0, seed=42, response_format=TypeDefinition,
                        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}])
                d = c.choices[0].message.parsed; break
            except Exception as exc:
                print("retry", r["norm_key"], type(exc).__name__, flush=True); time.sleep(2 ** att)
        else:
            raise SystemExit(f"failed: {r['norm_key']}")
        jl_append(outp, {"norm_key": r["norm_key"], "definition": d.definition, "prompt_version": PROMPT_VERSION,
                         "n_examples": len(exs), "model": getattr(c, "model", "")})
        n += 1; done.add(r["norm_key"])
        if n % 25 == 0: print("defined", n, flush=True)
    print("DEFINE_OK new", n, "total", len(done))

if __name__ == "__main__":
    main()
