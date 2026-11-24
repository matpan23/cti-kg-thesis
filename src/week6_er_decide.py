"""Weeks 6–8 — ER cascade, decision stage (stage 7) + ablation A3 + threshold sweep. Stdlib only.

Reads candidates.csv / node_members.csv / mentions.csv (system side) and, only for scoring,
labels.csv through week6_er_evaluate. Writes decisions (SAME_AS / DISTINCT_FROM with score,
stage, config version) and mention→cluster assignments per configuration.

Configurations (cumulative, ablation A3):
  STRING       squash-equal, or token_sort_ratio >= 95 without digit conflict
  EMB          STRING + cos >= tau
  EMB_GRAPH    STRING + (cos + BETA * graph_jacc) >= tau
  EMB_GRAPH_T  EMB_GRAPH + temporal veto (year_gap > MAX_GAP -> DISTINCT_FROM)
  FULL_LLM     EMB_GRAPH_T + LLM adjudication of pairs in [tau-BAND, tau+BAND) (llm_judgments.csv)
Guards in every configuration: digit conflict -> DISTINCT_FROM; IoC merge only on exact refanged
identity; merges applied greedily by score with component-level cannot-link checks.
tau is chosen on DEV (amendment v1.1); BETA, MAX_GAP, BAND are fixed a priori.
"""
from __future__ import annotations
import argparse, json
from collections import defaultdict
from pathlib import Path
from week6_er_common import ROOT, read_csv, write_csv, split_of
from week6_er_evaluate import evaluate

BETA, MAX_GAP, BAND = 0.2, 3, 0.05
TAUS = [0.70, 0.72, 0.74, 0.76, 0.78, 0.80, 0.82, 0.84, 0.86, 0.88, 0.90, 0.92, 0.94]

class DSU:
    def __init__(self): self.p = {}; self.cannot = defaultdict(set)
    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def forbid(self, a, b):
        ra, rb = self.find(a), self.find(b)
        self.cannot[ra].add(rb); self.cannot[rb].add(ra)
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb: return True
        if rb in {self.find(x) for x in self.cannot[ra]}: return False
        self.p[rb] = ra
        self.cannot[ra] |= self.cannot.pop(rb, set())
        return True

def run_config(C, cfg, tau, llm):
    d = DSU(); decisions = []
    for c in C:
        if c["digit_conflict"] == "1" or (cfg in ("EMB_GRAPH_T", "FULL_LLM") and int(c["year_gap"]) > MAX_GAP):
            d.forbid(c["a"], c["b"]); decisions.append((c["a"], c["b"], "DISTINCT_FROM", 1.0, "guard"))
    if cfg == "FULL_LLM":
        for c in C:
            if llm.get((c["a"], c["b"])) == "DIFFERENT":
                d.forbid(c["a"], c["b"]); decisions.append((c["a"], c["b"], "DISTINCT_FROM", 1.0, "llm"))
    scored = []
    for c in C:
        if c["digit_conflict"] == "1": continue
        if c["squash_eq"] == "1" or float(c["str_ratio"]) >= 95:
            scored.append((2.0, c, "string")); continue
        if cfg == "STRING": continue
        s = float(c["cos"]) + (BETA * float(c["graph_jacc"]) if cfg != "EMB" else 0.0)
        if cfg == "FULL_LLM" and tau - BAND <= s < tau + BAND and (c["a"], c["b"]) in llm:
            if llm[(c["a"], c["b"])] == "SAME": scored.append((s, c, "llm"))
            continue
        if s >= tau: scored.append((s, c, "score"))
    for s, c, stage in sorted(scored, key=lambda x: -x[0]):
        ok = d.union(c["a"], c["b"])
        decisions.append((c["a"], c["b"], "SAME_AS" if ok else "BLOCKED_BY_DISTINCT", round(s, 4), stage))
    return d, decisions

def assignments(d, members, mentions):
    out = {}
    for m in mentions:
        mid = m["mention_id"]
        if m["ioc_kind"]: out[mid] = "IOC::" + m["ioc_id"]
        elif mid in members: out[mid] = "N::" + d.find(members[mid])
        else: out[mid] = "X::" + m["norm"]
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2")
    ap.add_argument("--configs", default="STRING,EMB,EMB_GRAPH,EMB_GRAPH_T,FULL_LLM")
    a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    C = read_csv(base / "candidates.csv")
    members = {r["mention_id"]: r["node"] for r in read_csv(base / "node_members.csv")}
    mentions = read_csv(base / "mentions.csv"); mby = {m["mention_id"]: m for m in mentions}
    labels = {r["mention_id"]: r["reference_cluster_id"] for r in read_csv(base / "labels.csv")}
    lab_split = {s: {m: c for m, c in labels.items() if split_of(c) == s} for s in ("DEV", "TEST")}
    llm = {}
    lp = base / "llm_judgments.csv"
    if lp.is_file():
        for r in read_csv(lp): llm[(r["a"], r["b"])] = r["judgment"]
    sweep, summary = [], {}
    for cfg in a.configs.split(","):
        if cfg == "FULL_LLM" and not llm: continue
        taus = [None] if cfg == "STRING" else TAUS
        best = None
        for tau in taus:
            d, dec = run_config(C, cfg, tau if tau is not None else 99, llm)
            asg = assignments(d, members, mentions)
            res = {s: evaluate(asg, lab_split[s], mby) for s in ("DEV", "TEST")}
            res["ALL"] = evaluate(asg, labels, mby)
            row = {"config": cfg, "tau": tau}
            for s in ("DEV", "TEST", "ALL"):
                row.update({f"{s}_b3_f1": res[s]["b3"]["f1"], f"{s}_false_merge": res[s]["false_merge_rate"],
                            f"{s}_missed_merge": res[s]["missed_merge_rate"], f"{s}_cross_alias_recall": res[s]["cross_alias_recall"]["recall"],
                            f"{s}_xreport_strict": res[s]["cross_report_linking"]["strict_rate"], f"{s}_trap_viol": res[s]["hard_negatives"]["violations"]})
            sweep.append(row)
            key = res["DEV"]["b3"]["f1"]
            if best is None or key > best[0]: best = (key, tau, d, dec, asg, res)
        _, tau, d, dec, asg, res = best
        out = base / "systems" / cfg
        write_csv(out / "assignments.csv", [{"mention_id": m, "cluster_id": c} for m, c in asg.items()], ["mention_id", "cluster_id"])
        write_csv(out / "decisions.csv", [{"a": x, "b": y, "decision": z, "score": s, "stage": st, "config": cfg, "tau": tau} for x, y, z, s, st in dec])
        (out / "metrics.json").write_text(json.dumps({"config": cfg, "tau_selected_on_DEV": tau, "BETA": BETA, "MAX_GAP": MAX_GAP, **res}, indent=1), encoding="utf-8")
        summary[cfg] = {"tau": tau, "TEST_b3_f1": res["TEST"]["b3"]["f1"], "TEST_false_merge": res["TEST"]["false_merge_rate"],
                        "TEST_cross_alias_recall": res["TEST"]["cross_alias_recall"]["recall"],
                        "TEST_xreport_strict": res["TEST"]["cross_report_linking"]["strict_rate"],
                        "TEST_trap_violations": res["TEST"]["hard_negatives"]["violations"]}
    write_csv(base / "threshold_sweep.csv", sweep)
    (base / "ablation_a3_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))

if __name__ == "__main__":
    main()
