"""Weeks 6–8 — IoC guard regression test (exact identity only, never fuzzy).

Unit part: refanging and kind detection on defanged / near-identical indicators.
System part: for every system under outputs/week6/<tag>/systems/, check on all IoC mentions that
 (1) mentions with the same refanged identifier share one cluster,
 (2) mentions with different identifiers never share a cluster,
 (3) no IoC mention shares a cluster with a non-IoC mention.
Exit code 1 on any violation; summary written to ioc_guard_test.json.
"""
from __future__ import annotations
import argparse, json, sys
from collections import defaultdict
from week6_er_common import ROOT, read_csv, ioc_kind

UNIT = [
    ("hxxp://evil[.]com/a", ("URL", "http://evil.com/a")), ("evil[.]com", ("DOMAIN", "evil.com")),
    ("evil(.)com", ("DOMAIN", "evil.com")), ("192.168.1[.]10", ("IPV4", "192.168.1.10")),
    ("CVE-2021-44228".casefold(), ("CVE", "cve-2021-44228")), ("d41d8cd98f00b204e9800998ecf8427e", ("HASH", "d41d8cd98f00b204e9800998ecf8427e")),
    ("apt28", None), ("cobalt strike", None),
]
NEAR = [("d41d8cd98f00b204e9800998ecf8427e", "d41d8cd98f00b204e9800998ecf8427f"), ("192.168.1.10", "192.168.1.11"), ("evil.com", "evil.co")]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); a = ap.parse_args()
    fails = [f"unit {s!r}: {ioc_kind(s)} != {exp}" for s, exp in UNIT if ioc_kind(s) != exp]
    fails += [f"near-identical collapsed: {x} {y}" for x, y in NEAR if ioc_kind(x) == ioc_kind(y)]
    base = ROOT / "outputs/week6" / a.tag
    M = read_csv(base / "mentions.csv"); ioc = {m["mention_id"]: m["ioc_id"] for m in M if m["ioc_kind"]}
    out = {"unit_failures": len(fails), "ioc_mentions": len(ioc), "systems": {}}
    for sd in sorted((base / "systems").iterdir()):
        f = sd / "assignments.csv"
        if not f.is_file(): continue
        asg = {r["mention_id"]: r["cluster_id"] for r in read_csv(f)}
        by_id, by_cl = defaultdict(set), defaultdict(set)
        for mid, c in asg.items(): by_cl[c].add(mid)
        for mid, i in ioc.items(): by_id[i].add(asg[mid])
        v1 = sum(1 for cs in by_id.values() if len(cs) > 1)
        v2 = v3 = 0
        for c, ms in by_cl.items():
            ids = {ioc[m] for m in ms if m in ioc}
            if len(ids) > 1: v2 += 1
            if ids and any(m not in ioc for m in ms): v3 += 1
        out["systems"][sd.name] = {"split_same_id": v1, "merged_different_ids": v2, "ioc_with_name": v3}
        if v1 or v2 or v3: fails.append(f"{sd.name}: {v1}/{v2}/{v3}")
    out["failures"] = fails
    (base / "ioc_guard_test.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1)); sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
