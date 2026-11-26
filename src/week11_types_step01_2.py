"""Entity types, steps 0-2 (eval spec v2.1 §10): counts, deterministic normalisation, head. Run on Windows (spaCy).
Usage: python src/week11_types_step01_2.py
Outputs (outputs/week11/types/): type_normalized.csv, per_report_counts.csv, coverage_by_norm_key.csv,
head_norm_keys.csv (with 3 examples per key), key_examples_top1200.csv, metrics_step01_2.json
"""
from __future__ import annotations
import json
from collections import Counter, defaultdict
import spacy
from week11_types_common import OUT, MENTIONS, rcsv, wcsv, pre_clean, head_of

def main():
    rows = rcsv(MENTIONS); print("mentions", len(rows), flush=True)
    raw_n, raw_rep, ex = Counter(), defaultdict(set), defaultdict(list)
    for r in rows:
        t = " ".join(str(r["semantic_type"]).split()); raw_n[t] += 1; raw_rep[t].add(r["report_id"])
        if len(ex[t]) < 6 and all(e["report_id"] != r["report_id"] and e["surface"].casefold() != r["surface_form"].casefold() for e in ex[t]):
            ex[t].append({"report_id": r["report_id"], "surface": r["surface_form"], "evidence": " ".join(r["evidence_text_original"].split())[:300]})
    nlp = spacy.load("en_core_web_sm", disable=["ner", "parser"])
    raws = sorted(raw_n); cleaned = [pre_clean(t) for t in raws]; norm = {}
    for t, c, doc in zip(raws, cleaned, nlp.pipe(cleaned, batch_size=512)):
        k = " ".join((tok.lemma_.casefold() if tok.pos_ == "NOUN" else tok.text) for tok in doc).strip()
        norm[t] = k if k else f"raw::{t}"
    # mandatory checks (as in 4b v2 step 1)
    for a, b in (("Threat Actors", "threat actor"), ("IP addresses", "ip address"), ("threat_actor", "threat actor"), ("Malware", "malware")):
        got = " ".join((tok.lemma_.casefold() if tok.pos_ == "NOUN" else tok.text) for tok in nlp(pre_clean(a)))
        if got != b: raise SystemExit(f"normalisation check failed: {a!r} -> {got!r}, expected {b!r}")
    key_n, key_rep, key_raws = Counter(), defaultdict(set), defaultdict(list)
    for t in raws:
        k = norm[t]; key_n[k] += raw_n[t]; key_rep[k] |= raw_rep[t]; key_raws[k].append(t)
    per_rep = Counter((r["report_id"], norm[" ".join(str(r["semantic_type"]).split())]) for r in rows)
    order, head, m = head_of(key_n)
    wcsv(OUT / "type_normalized.csv", [{"type_raw": t, "norm_key": norm[t], "n_mentions": raw_n[t], "n_reports": len(raw_rep[t])} for t in sorted(raws, key=lambda x: -raw_n[x])])
    wcsv(OUT / "per_report_counts.csv", [{"report_id": r, "norm_key": k, "n": n} for (r, k), n in sorted(per_rep.items())])
    cum = 0; cov = []
    for i, k in enumerate(order):
        cum += key_n[k]; cov.append({"rank": i + 1, "norm_key": k, "n_mentions": key_n[k], "n_reports": len(key_rep[k]),
                                     "n_raw_types": len(key_raws[k]), "coverage": round(cum / m["total_mentions"], 6), "in_head": i < len(head)})
    wcsv(OUT / "coverage_by_norm_key.csv", cov)
    hr = []
    for i, k in enumerate(order[:1200]):   # examples for the head and for keys that may enter a bootstrap head
        exs = []
        for t in sorted(key_raws[k], key=lambda x: -raw_n[x]):
            for e in ex[t]:
                if len(exs) < 3 and all(x["report_id"] != e["report_id"] and x["surface"].casefold() != e["surface"].casefold() for x in exs):
                    exs.append({**e, "type_raw": t})
        hr.append({"rank": i + 1, "norm_key": k, "n_mentions": key_n[k], "n_reports": len(key_rep[k]),
                   "raw_types_top": " | ".join(sorted(key_raws[k], key=lambda x: -raw_n[x])[:8]), "examples_json": json.dumps(exs, ensure_ascii=False)})
    wcsv(OUT / "key_examples_top1200.csv", hr)
    wcsv(OUT / "head_norm_keys.csv", hr[:len(head)])
    m.update({"mentions": len(rows), "distinct_raw_types": len(raws), "distinct_norm_keys": len(order),
              "compression_raw_to_key": round(len(raws) / len(order), 3), "empty_norm_key": sum(1 for t in raws if norm[t].startswith("raw::"))})
    (OUT / "metrics_step01_2.json").write_text(json.dumps(m, indent=1), encoding="utf-8"); print(json.dumps(m, indent=1))

if __name__ == "__main__":
    main()
