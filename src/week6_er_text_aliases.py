"""Weeks 6–8 — in-text alias assertions (system side, Option A compliant).

Two deterministic sources of SAME_AS evidence stated in the reports themselves:
 1. Layer-1 entity relations whose predicate is an explicit naming statement
    ("also known as", "aka", "alias", "also called", "referred to as", "tracked as", "dubbed",
    "known as", "same as", ...). "overlaps with" is NOT treated as identity.
 2. Mention surfaces of the form  NAME (ALIAS[, ALIAS / ALIAS])  for ACTOR/MALWARE/CAMPAIGN
    mentions, e.g. "UAC-0056 (SaintBear, UNC2589, TA471)", when the outer name has <= 5 tokens and
    the surface contains no conjunction.
Filters (amendment v1.2, fixed after a DEV-only diagnosis, all system-side):
 F1 entity-family filter: both names must have, among ALL their mentions, a majority system
    semantic_type family in {ACTOR, MALWARE, CAMPAIGN} (drops vendors/organisations such as
    "Darkhotel (Kaspersky)", "FIN7 ... RSA IR").
 F2 attribution-hub filter: a parenthetical string that follows >= 3 distinct outer names is an
    attribution source (vendor, country, sector), not an alias; all its parenthetical pairs are dropped.
 F3 pairs where either side contains an IoC-like token (hash/IP/URL) or no letters are dropped.
Output: outputs/week6/<tag>/text_alias_pairs.csv (a, b, source, count). No reference list is read.
"""
from __future__ import annotations
import argparse, re
from collections import Counter, defaultdict
from week6_er_common import ROOT, read_csv, write_csv, norm_surface, family_of, ioc_kind

NAMING = re.compile(r"\b(also known as|a\.?k\.?a\.?|aka|alias(es| of)?|has alias|known as|tracked as|also tracked as|referred to as|also referred to as|dubbed|also called|called|same as|other names?|nicknamed|codenamed)\b", re.I)
PAREN = re.compile(r"^\s*([^()]{2,80}?)\s*\(([^()]{2,120})\)\s*$")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2")
    ap.add_argument("--relations", default="outputs/week2/extraction_full_v5_2_grounding_r1/entity_relations.csv")
    a = ap.parse_args()
    cnt = Counter()
    mentions = read_csv(ROOT / "outputs/week6" / a.tag / "mentions.csv")
    fam = defaultdict(Counter)
    for m in mentions: fam[m["norm"]][family_of(m["semantic_type"])] += 1
    def entity_like(n):
        c = fam.get(n)
        if not c: return False
        top, k = c.most_common(1)[0]
        return top in ("ACTOR", "MALWARE", "CAMPAIGN")
    def clean(n): return bool(re.search(r"[a-z]", n)) and not any(ioc_kind(t) for t in n.split())
    for r in read_csv(ROOT / a.relations):
        lab = r["relation_label"]
        if NAMING.search(lab) and not re.search(r"\boverlap", lab, re.I):
            x, y = norm_surface(r["subject_surface"]), norm_surface(r["object_surface"])
            if x and y and x != y: cnt[(min(x, y), max(x, y), "relation")] += 1
    outers = defaultdict(set); paren = []
    for m in mentions:
        if family_of(m["semantic_type"]) not in ("ACTOR", "MALWARE", "CAMPAIGN"): continue
        s = " ".join(m["surface"].split())
        mm = PAREN.match(s)
        if not mm or re.search(r"\b(and|or|groups|including)\b", s, re.I): continue
        outer = norm_surface(mm.group(1))
        if len(outer.split()) > 5: continue
        for part in re.split(r"[,/;]", mm.group(2)):
            p = norm_surface(part)
            if p and p != outer and len(p) >= 3:
                paren.append((outer, p)); outers[p].add(outer)
    hubs = {p for p, o in outers.items() if len(o) >= 3}
    for outer, p in paren:
        if p not in hubs: cnt[(min(outer, p), max(outer, p), "parenthetical")] += 1
    raw = len(cnt)
    cnt = Counter({k: v for k, v in cnt.items() if clean(k[0]) and clean(k[1]) and entity_like(k[0]) and entity_like(k[1])})
    print("hubs", len(hubs), sorted(hubs)[:25], "pairs before F1/F3", raw)
    rows = [{"a": x, "b": y, "source": s, "count": c} for (x, y, s), c in sorted(cnt.items())]
    write_csv(ROOT / "outputs/week6" / a.tag / "text_alias_pairs.csv", rows, ["a", "b", "source", "count"])
    print(len(rows), Counter(r["source"] for r in rows))

if __name__ == "__main__":
    main()
