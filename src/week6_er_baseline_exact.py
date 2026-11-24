"""Weeks 6–8 — EXACT baseline (GraphRAG-style): one cluster per normalized surface string.
IoC mentions use their refanged identifier. Reads only mentions.csv."""
from __future__ import annotations
import argparse
from week6_er_common import ROOT, read_csv, write_csv

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    rows = [{"mention_id": m["mention_id"], "cluster_id": "X::" + (m["ioc_id"] or m["norm"])} for m in read_csv(base / "mentions.csv")]
    write_csv(base / "systems/EXACT/assignments.csv", rows, ["mention_id", "cluster_id"])
    print(len(rows), "mentions,", len({r["cluster_id"] for r in rows}), "clusters")

if __name__ == "__main__":
    main()
