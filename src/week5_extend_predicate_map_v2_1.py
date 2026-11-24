"""Week 5 — extend the frozen Week 4b v2 predicate map to unseen predicate strings (spec v2.1 §5).

Gold predicates (A/B/arbitrator) and baseline predicates are not all in the corpus map.
Each missing raw predicate is passed through the frozen Week 4b v2 Step-1 normalizer
(week4b_v2_step0_1.normalize_predicate, spaCy en_core_web_sm). Its canonical value is then
assigned deterministically:
  * norm_key already present in the frozen map -> the canonical of that norm_key;
  * otherwise -> identity canonical (= norm_key), like the frozen TAIL_SELF_CANONICAL rows.
No LLM call, no use of Gold-prediction matches. Run on the machine where spaCy is installed:

  python src/week5_extend_predicate_map_v2_1.py
"""
from __future__ import annotations
import csv, glob, hashlib, json, sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from week4b_v2_step0_1 import normalize_predicate, _load_nlp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/week4/week4b/week4b-v2-step4-qa/raw_to_canonical_v2_validated.csv"
G = ROOT / "outputs/week5/gold25-v2_1"
OUT = G / "predicate_map"

def key(s: str) -> str:
    return " ".join(str(s).casefold().split()).strip(" \t\n\r.,;:()[]{}\"'")

def main() -> int:
    with open(BASE, encoding="utf-8-sig", newline="") as f:
        base = list(csv.DictReader(f))
    fields = list(base[0].keys())
    known = {key(r["predicate_raw"]) for r in base}
    norm2can = {}
    for r in base:
        norm2can.setdefault(r["norm_key"], (r["canonical_id"], r["canonical_name"]))
    sources = sorted(glob.glob(str(G / "inputs/gold_relation_alternatives_*.csv"))) + \
              sorted(glob.glob(str(G / "predictions/*/pred_relations.csv")))
    wanted = {}
    for p in sources:
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                raw = r.get("predicate", "")
                if raw and key(raw) not in known:
                    wanted.setdefault(key(raw), raw)
    nlp = _load_nlp("en_core_web_sm")
    new = []
    for k in sorted(wanted):
        n = asdict(normalize_predicate(wanted[k], nlp))
        cid, cname = norm2can.get(n["norm_key"], (f"ID::{n['norm_key']}", n["norm_key"]))
        new.append({**{f: "" for f in fields}, "predicate_raw": wanted[k], "norm_key": n["norm_key"],
                    "canonical_id": cid, "canonical_name": cname, "modality": n["modality"], "status": n["status"],
                    "polarity": n["polarity"], "direction": n["direction"], "n_assertions": 0,
                    "scope": "WEEK5_EXTENSION_KNOWN_NORM_KEY" if n["norm_key"] in norm2can else "WEEK5_EXTENSION_IDENTITY",
                    "qa_status": ""})
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "raw_to_canonical_v2_1_extended.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, quoting=csv.QUOTE_ALL)
        w.writeheader(); w.writerows(base + new)
    summ = {"base_rows": len(base), "new_rows": len(new),
            "new_known_norm_key": sum(1 for r in new if r["scope"] == "WEEK5_EXTENSION_KNOWN_NORM_KEY"),
            "new_identity": sum(1 for r in new if r["scope"] == "WEEK5_EXTENSION_IDENTITY"),
            "sources": [Path(s).relative_to(ROOT).as_posix() for s in sources],
            "base_sha256": hashlib.sha256(BASE.read_bytes()).hexdigest(),
            "output_sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
    (OUT / "extension_summary.json").write_text(json.dumps(summ, indent=2), encoding="utf-8")
    print(json.dumps(summ, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
