"""Extend the Gold25 v2.1 predicate map to every predicate of a full-corpus extraction (for layer 3).
Same deterministic rule as week5_extend_predicate_map_v2_1.py (frozen Week 4b v2 normalizer; known norm_key ->
its canonical, else identity). The Gold25 map is read, never modified. Run on Windows (spaCy).
Usage: python src/week9_extend_predicate_map_full.py --relations outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv --tag v6_1
"""
from __future__ import annotations
import argparse, csv, hashlib, json, sys
from dataclasses import asdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from week4b_v2_step0_1 import normalize_predicate, _load_nlp  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/week5/gold25-v2_1/predicate_map/raw_to_canonical_v2_1_extended.csv"
key = lambda s: " ".join(str(s).casefold().split()).strip(" \t\n\r.,;:()[]{}\"'")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--relations", required=True); ap.add_argument("--tag", required=True); a = ap.parse_args()
    csv.field_size_limit(1 << 30)
    base = list(csv.DictReader(open(BASE, encoding="utf-8-sig", newline=""))); fields = list(base[0])
    known = {key(r["predicate_raw"]) for r in base}; norm2can = {}
    for r in base: norm2can.setdefault(r["norm_key"], (r["canonical_id"], r["canonical_name"]))
    wanted = {}
    with open(ROOT / a.relations, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader((l.replace("\0", "") for l in f)):
            raw = r["relation_label"]
            if raw and key(raw) not in known: wanted.setdefault(key(raw), raw)
    nlp = _load_nlp("en_core_web_sm"); new = []
    for k in sorted(wanted):
        n = asdict(normalize_predicate(wanted[k], nlp))
        cid, cname = norm2can.get(n["norm_key"], (f"ID::{n['norm_key']}", n["norm_key"]))
        new.append({**{f: "" for f in fields}, "predicate_raw": wanted[k], "norm_key": n["norm_key"], "canonical_id": cid,
                    "canonical_name": cname, "modality": n["modality"], "status": n["status"], "polarity": n["polarity"],
                    "direction": n["direction"], "n_assertions": 0,
                    "scope": "WEEK9_EXTENSION_KNOWN_NORM_KEY" if n["norm_key"] in norm2can else "WEEK9_EXTENSION_IDENTITY", "qa_status": ""})
    out = ROOT / "outputs/week9/predicate_map"; out.mkdir(parents=True, exist_ok=True); p = out / f"raw_to_canonical_{a.tag}_full.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, quoting=csv.QUOTE_ALL); w.writeheader(); w.writerows(base + new)
    s = {"base_rows": len(base), "new_rows": len(new), "new_known_norm_key": sum(r["scope"].endswith("KNOWN_NORM_KEY") for r in new),
         "base_sha256": hashlib.sha256(BASE.read_bytes()).hexdigest(), "output_sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    (out / f"extension_summary_{a.tag}.json").write_text(json.dumps(s, indent=2), encoding="utf-8"); print(json.dumps(s, indent=1))

if __name__ == "__main__":
    main()
