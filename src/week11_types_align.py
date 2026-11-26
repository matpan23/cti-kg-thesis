"""Entity types, alignment with STIX 2.1 / ATT&CK as a measuring stick (eval spec v2.1 §10).
  map        gpt-4.1-mini maps every head canonical type to one STIX 2.1 object type and one ATT&CK class (or NONE)
  sheet      human verification sheet: canonical types covering 80% of head mentions (max 60)
  finalize   alignment rate (by type, by mention) on human-verified mappings; LLM-human agreement
Usage: python src/week11_types_align.py map|sheet
       python src/week11_types_align.py finalize --annotated outputs/week11/types/alignment_sheet_annotated.csv
"""
from __future__ import annotations
import argparse, json, time
from typing import Literal
from pydantic import BaseModel, Field
from week11_types_common import OUT, rcsv, wcsv, jl_read, jl_append

STIX = ("threat-actor", "intrusion-set", "campaign", "malware", "tool", "vulnerability", "attack-pattern", "identity", "location",
        "infrastructure", "indicator", "course-of-action", "software", "domain-name", "ipv4-addr", "ipv6-addr", "url", "email-addr",
        "file", "directory", "windows-registry-key", "process", "mutex", "autonomous-system", "user-account", "x509-certificate", "NONE")
ATTACK = ("Group", "Software", "Campaign", "Technique", "Tactic", "Mitigation", "Data Source", "Asset", "NONE")
SYSTEM = f"""You align entity types induced from Cyber Threat Intelligence reports with two external vocabularies.
For the given type (name, member labels, definition) choose:
- stix_type: the ONE STIX 2.1 object type whose instances are the same kind of thing ({", ".join(STIX)}).
- attack_class: the ONE MITRE ATT&CK object class whose instances are the same kind of thing ({", ".join(ATTACK)}).
Answer NONE when no type of that vocabulary denotes the same kind of thing. A type only loosely related (e.g. a
person, a country sector label, a document) is NONE unless the vocabulary has an object for it (person/sector/
organization -> identity; country/region/city -> location; hash or file name -> file).
"""
class Align(BaseModel):
    stix_type: Literal[STIX]
    attack_class: Literal[ATTACK]
    reason: str = Field(min_length=5)

def do_map():
    from week11_types_common import azure_chat
    reg = rcsv(OUT / "full/canonical_register.csv"); outp = OUT / "alignment_llm.jsonl"; done = {d["canonical_id"] for d in jl_read(outp)}
    cl, dep = azure_chat()
    for r in reg:
        if r["canonical_id"] in done: continue
        msg = f"TYPE: {r['canonical_name']}\nMEMBER LABELS: {r['member_keys'][:400]}\nDEFINITION: {r['definition']}"
        for att in range(5):
            try:
                p = cl.beta.chat.completions.parse(model=dep, temperature=0, seed=42, response_format=Align,
                        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}]).choices[0].message.parsed; break
            except Exception as exc:
                print("retry", r["canonical_id"], type(exc).__name__, flush=True); time.sleep(2 ** att)
        else:
            raise SystemExit(f"failed {r['canonical_id']}")
        jl_append(outp, {"canonical_id": r["canonical_id"], "stix_type": p.stix_type, "attack_class": p.attack_class, "reason": p.reason})
    print("MAP_OK", len(reg))

def sheet():
    reg = sorted(rcsv(OUT / "full/canonical_register.csv"), key=lambda r: -int(r["n_mentions"])); llm = {d["canonical_id"]: d for d in jl_read(OUT / "alignment_llm.jsonl")}
    tot = sum(int(r["n_mentions"]) for r in reg); cum = 0; rows = []
    for r in reg:
        if cum / tot >= 0.80 or len(rows) >= 60: break
        cum += int(r["n_mentions"]); d = llm[r["canonical_id"]]
        rows.append({"canonical_id": r["canonical_id"], "name": r["canonical_name"], "n_mentions": r["n_mentions"], "member_keys": r["member_keys"][:300],
                     "definition": r["definition"], "llm_stix": d["stix_type"], "llm_attack": d["attack_class"], "human_stix": "", "human_attack": "", "note": ""})
    wcsv(OUT / "alignment_sheet.csv", rows); print(json.dumps({"rows": len(rows), "head_mention_coverage": round(cum / tot, 3)}))

def finalize(path):
    rows = rcsv(path); n = len(rows); ok = lambda v: v and v != "NONE"
    for r in rows:
        r["hs"] = (r["human_stix"].strip() or r["llm_stix"]); r["ha"] = (r["human_attack"].strip() or r["llm_attack"])
        if r["hs"] not in STIX or r["ha"] not in ATTACK: raise SystemExit(f"invalid value in {r['canonical_id']}: {r['hs']!r} / {r['ha']!r}")
    m = sum(int(r["n_mentions"]) for r in rows)
    out = {"verified_types": n, "verified_mentions": m,
           "stix_aligned_types": round(sum(ok(r["hs"]) for r in rows) / n, 3), "stix_aligned_mentions": round(sum(int(r["n_mentions"]) for r in rows if ok(r["hs"])) / m, 3),
           "attack_aligned_types": round(sum(ok(r["ha"]) for r in rows) / n, 3), "attack_aligned_mentions": round(sum(int(r["n_mentions"]) for r in rows if ok(r["ha"])) / m, 3),
           "either_aligned_types": round(sum(ok(r["hs"]) or ok(r["ha"]) for r in rows) / n, 3),
           "llm_human_agreement_stix": round(sum(r["hs"] == r["llm_stix"] for r in rows) / n, 3),
           "llm_human_agreement_attack": round(sum(r["ha"] == r["llm_attack"] for r in rows) / n, 3),
           "unaligned_types": [r["name"] for r in rows if not ok(r["hs"])], "reference": "AutoSchemaKG 92%",
           "note": "empty human cell = human confirmed the LLM mapping"}
    (OUT / "alignment.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); print(json.dumps(out, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["map", "sheet", "finalize"]); ap.add_argument("--annotated", default=""); a = ap.parse_args()
    {"map": do_map, "sheet": sheet}.get(a.cmd, lambda: finalize(a.annotated))()
