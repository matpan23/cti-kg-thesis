"""Weeks 9–10 — build layer 3 (canonical entities) as CSV files, ready for week9_layer3_load.py.

Inputs (outputs/week6/<tag>/): mentions.csv, systems/<cfg>/assignments.csv + decisions.csv, llm_judgments.csv;
layer-1 entity_relations.csv of the same extraction; predicate map (raw -> norm_key/canonical/direction/attributes).
Policies:
  conservative  clusters = ALIAS_TEXT (string identity + in-text aliases) -> SAME_AS;
                LLM SAME between different clusters -> POSSIBLY_SAME_AS (not merged);
                digit-conflict guards and LLM DIFFERENT -> DISTINCT_FROM;
                embedding similarity alone never merges.
  protocol      clusters = FULL_LLM (the configuration selected by the DEV protocol); all its SAME_AS as SAME_AS.
Outputs (outputs/week9/layer3_<tag>_<policy>/):
  canonical_entities.csv  canonical_id, kind, name, aliases, n_mentions, n_reports, first_date, last_date
  resolves_to.csv         mention_id (layer-1 id <chunk>::ENTITY::<local>), canonical_id
  name_groups.csv         name_key, canonical_id, n_mentions
  identity_edges.csv      a, b (name_key), type, stage, score
  observed_relations.csv  src, dst (canonical_id), predicate (canonical name), canonical_predicate_id, norm_key,
                          polarity, n_assertions, n_hedged, n_reports, assertion_ids (layer-1 ids, |-joined)
  build_summary.json
"""
from __future__ import annotations
import argparse, json
from collections import Counter, defaultdict
from week6_er_common import ROOT, read_csv, write_csv, family_of
from week5_evaluation_harness_v2 import lexical_norm

def l1_id(er_mid):  # <chunk>::E1 -> <chunk>::ENTITY::E1
    chunk, local = er_mid.rsplit("::", 1); return f"{chunk}::ENTITY::{local}"

FILE_EXT = {"exe", "dll", "sys", "bat", "cmd", "ps1", "psm1", "vbs", "vbe", "js", "jse", "wsf", "hta", "jar", "scr", "lnk", "msi",
            "doc", "docx", "docm", "xls", "xlsx", "xlsm", "ppt", "pptx", "rtf", "pdf", "txt", "log", "ini", "cfg", "conf", "dat",
            "bin", "tmp", "zip", "rar", "7z", "gz", "tar", "iso", "img", "py", "sh", "elf", "so", "ocx", "cpl", "drv", "xml", "json",
            "html", "htm", "php", "asp", "aspx", "jsp", "db", "sqlite", "pdb", "inf", "reg", "dmp", "pf", "evtx", "lock", "pem", "key", "crt"}

def not_a_domain(norm):
    """The week-6 IoC pattern accepts any name.ext and strips spaces before matching, so file names (cmd.exe,
    kernel32.dll) and phrases ("u.s. government") were typed DOMAIN. Their ER is unaffected (exact identity, as
    EXACT); in layer 3 they are re-typed FILE_NAME when the last label is a file extension or the surface has a space."""
    n = norm.strip()
    return " " in n or n.rsplit(".", 1)[-1] in FILE_EXT

def date_key(d):  # MM/DD/YYYY (APTnotes) or YYYY-MM-DD (CyberMonitor, recent reports) -> YYYY-MM-DD ('' if unknown)
    d = (d or "").strip()
    p = d.split("/")
    if len(p) == 3 and len(p[2]) == 4: return f"{p[2]}-{p[0].zfill(2)}-{p[1].zfill(2)}"
    p = d.split("-")
    if len(p) == 3 and len(p[0]) == 4 and p[0].isdigit(): return f"{p[0]}-{p[1].zfill(2)}-{p[2].zfill(2)}"
    return ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v5_2"); ap.add_argument("--policy", choices=["conservative", "protocol"], default="conservative")
    ap.add_argument("--relations", default="outputs/week2/extraction_full_v5_2_grounding_r1/entity_relations.csv")
    ap.add_argument("--predicate-map", default="outputs/week5/gold25-v2_1/predicate_map/raw_to_canonical_v2_1_extended.csv")
    a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    cfg = "ALIAS_TEXT" if a.policy == "conservative" else "FULL_LLM"
    out = ROOT / "outputs/week9" / f"layer3_{a.tag}_{a.policy}"; out.mkdir(parents=True, exist_ok=True)
    M = read_csv(base / "mentions.csv")
    asg = {r["mention_id"]: r["cluster_id"] for r in read_csv(base / "systems" / cfg / "assignments.csv")}

    # canonical entities
    members = defaultdict(list)
    for m in M: members[asg[m["mention_id"]]].append(m)
    canon, cid_of = [], {}
    for k, ms in members.items():
        cid = f"CE::{a.tag}::{k}"; cid_of[k] = cid
        if k.startswith("IOC::"):
            kind = "IOC_" + ms[0]["ioc_kind"]
            if kind == "IOC_DOMAIN" and not_a_domain(ms[0]["norm"]): kind = "FILE_NAME"
        else:
            fam = Counter(family_of(m["semantic_type"]) for m in ms).most_common(1)[0][0]
            kind = fam
        surf = Counter(" ".join(m["surface"].split()) for m in ms)
        dates = sorted(d for d in (date_key(m["date"]) for m in ms) if d)
        canon.append({"canonical_id": cid, "kind": kind, "name": surf.most_common(1)[0][0],
                      "aliases": "|".join(sorted({m["norm"] for m in ms})[:50]), "n_aliases": len({m["norm"] for m in ms}),
                      "n_mentions": len(ms), "n_reports": len({m["report_id"] for m in ms}),
                      "first_date": dates[0] if dates else "", "last_date": dates[-1] if dates else ""})
    write_csv(out / "canonical_entities.csv", canon, list(canon[0]))
    write_csv(out / "resolves_to.csv", [{"mention_id": l1_id(m["mention_id"]), "canonical_id": cid_of[asg[m["mention_id"]]]} for m in M],
              ["mention_id", "canonical_id"])
    # name groups (decisions are taken between normalized names)
    ng = Counter(); ng_c = {}
    for m in M:
        if m["ioc_kind"]: continue
        ng[m["norm"]] += 1; ng_c[m["norm"]] = cid_of[asg[m["mention_id"]]]
    write_csv(out / "name_groups.csv", [{"name_key": n, "canonical_id": ng_c[n], "n_mentions": c} for n, c in ng.items()],
              ["name_key", "canonical_id", "n_mentions"])

    # identity edges
    nm = lambda x: x.split("::", 1)[1]
    edges = {}
    def add(x, y, t, stage, score):
        if x == y or x not in ng_c or y not in ng_c: return
        k = (min(x, y), max(x, y), t)
        if k not in edges: edges[k] = {"a": k[0], "b": k[1], "type": t, "stage": stage, "score": score}
    for d in read_csv(base / "systems" / cfg / "decisions.csv"):
        x, y = nm(d["a"]), nm(d["b"])
        if d["decision"] == "SAME_AS": add(x, y, "SAME_AS", d["stage"], d["score"])
        elif d["decision"] == "DISTINCT_FROM" and (d["stage"] == "llm" or a.policy == "conservative"): add(x, y, "DISTINCT_FROM", d["stage"], d["score"])
        elif d["decision"] == "DISTINCT_FROM": add(x, y, "DISTINCT_FROM", d["stage"], d["score"])
    if a.policy == "conservative":
        for j in read_csv(base / "llm_judgments.csv"):
            x, y = nm(j["a"]), nm(j["b"])
            if x not in ng_c or y not in ng_c: continue
            if j["judgment"] == "SAME" and ng_c[x] != ng_c[y]: add(x, y, "POSSIBLY_SAME_AS", "llm", j["score"])
            elif j["judgment"] == "DIFFERENT": add(x, y, "DISTINCT_FROM", "llm", j["score"])
    E = list(edges.values())
    write_csv(out / "identity_edges.csv", E, ["a", "b", "type", "stage", "score"])

    # observed relations between canonical entities
    pm = {}
    for r in read_csv(ROOT / a.predicate_map): pm[lexical_norm(r["predicate_raw"])] = r
    agg = {}; unmapped = Counter(); dropped = Counter()
    by_mid = {m["mention_id"]: asg[m["mention_id"]] for m in M}
    for r in read_csv(ROOT / a.relations):
        s = by_mid.get(f"{r['chunk_id']}::{r['subject_entity_local_id']}"); o = by_mid.get(f"{r['chunk_id']}::{r['object_entity_local_id']}")
        if s is None or o is None: dropped['endpoint_not_a_mention'] += 1; continue
        p = pm.get(lexical_norm(r["relation_label"]))
        if p is None:
            unmapped[lexical_norm(r["relation_label"])] += 1
            p = {"canonical_id": "", "canonical_name": lexical_norm(r["relation_label"]), "norm_key": lexical_norm(r["relation_label"]),
                 "direction": "forward", "polarity": "positive", "status": "asserted"}
        src, dst = (o, s) if p["direction"] == "inverse" else (s, o)
        if src == dst: dropped['same_canonical_entity (e.g. alias statements)'] += 1; continue
        k = (cid_of[src], p["canonical_name"], cid_of[dst], p["polarity"])
        e = agg.setdefault(k, {"src": k[0], "dst": k[2], "predicate": k[1], "canonical_predicate_id": p["canonical_id"], "norm_key": p["norm_key"],
                               "polarity": k[3], "n_assertions": 0, "n_hedged": 0, "reports": set(), "ids": []})
        e["n_assertions"] += 1; e["n_hedged"] += p["status"] == "hedged"; e["reports"].add(r["report_id"])
        e["ids"].append(f"{r['chunk_id']}::ENTITY_RELATION::{r['local_id']}")
    R = [{**{k: v for k, v in e.items() if k not in ("reports", "ids")}, "n_reports": len(e["reports"]),
          "report_ids": "|".join(sorted(e["reports"])), "assertion_ids": "|".join(e["ids"])} for e in agg.values()]
    write_csv(out / "observed_relations.csv", R, list(R[0]))
    summ = {"tag": a.tag, "policy": a.policy, "cluster_config": cfg, "mentions": len(M), "canonical_entities": len(canon),
            "kinds": dict(Counter(c["kind"] for c in canon).most_common()), "domain_retyped_file_name": sum(c["kind"] == "FILE_NAME" for c in canon), "multi_report_entities": sum(c["n_reports"] > 1 for c in canon),
            "name_groups": len(ng), "identity_edges": dict(Counter(e["type"] for e in E)),
            "observed_relations": len(R), "assertions_aggregated": sum(r["n_assertions"] for r in R),
            "cross_report_relations": sum(r["n_reports"] > 1 for r in R),
            "assertions_not_aggregated": dict(dropped), "unmapped_predicates": {"distinct": len(unmapped), "assertions": sum(unmapped.values())}}
    (out / "build_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8"); print(json.dumps(summ, indent=1))

if __name__ == "__main__":
    main()
