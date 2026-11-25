"""Freeze the v6.1 full-corpus grounded extraction and write the layer-1 loader config for it.

Writes, in outputs/week5/extraction_v6/full/grounding_r2/: artifact_hashes_sha256.csv and freeze_receipt.json
(same format as the frozen v5.2 grounding), then configs/week3_evidence_graph_v6_1.yaml for the unchanged
week3_evidence_graph_loader.py, pointing to a second Neo4j instance (env NEO4J_URI_V61). Counts in the config
are read from the frozen files, so the loader validates against exactly what was frozen.
"""
from __future__ import annotations
import csv, hashlib, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
G = ROOT / "outputs/week5/extraction_v6/full/grounding_r2"; RAW = ROOT / "outputs/week5/extraction_v6/full/raw"
FILES = ["chunk_validation.csv", "entity_mentions.csv", "event_mentions.csv", "entity_relations.csv", "event_arguments.csv", "item_rejections.csv", "summary.json"]

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def rows(p):
    csv.field_size_limit(1 << 30)
    with open(p, encoding="utf-8-sig", newline="") as f: return sum(1 for _ in csv.DictReader((l.replace("\0", "") for l in f)))

def main():
    if (G / "freeze_receipt.json").exists(): sys.exit("already frozen: " + str(G / "freeze_receipt.json"))
    man = G / "artifact_hashes_sha256.csv"
    with open(man, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL); w.writerow(["File", "SHA256", "Bytes"])
        for n in FILES: w.writerow([n, sha(G / n), (G / n).stat().st_size])
    c = {k: rows(G / f"{k}.csv") for k in ("chunk_validation", "entity_mentions", "event_mentions", "entity_relations", "event_arguments", "item_rejections")}
    fails = rows(RAW / "failures.csv")
    receipt = {"status": "WEEK5_FULL_CORPUS_V6_1_GROUNDING_R2_R1_FROZEN", "experiment_id": "week5-v6-1-grounding-r2-full",
               "source_run": "week5-schemafree-extraction-v6-1-full-batch", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "azure_calls_grounding": 0, "corpus_chunks": 24570, "chunks_revalidated": c["chunk_validation"],
               "upstream_extraction_failures": fails,
               "accepted_items": c["entity_mentions"] + c["event_mentions"] + c["entity_relations"] + c["event_arguments"],
               "item_rejections": c["item_rejections"], "artifact_manifest": man.name, "artifact_manifest_sha256": sha(man)}
    (G / "freeze_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    base = (ROOT / "configs/week3_evidence_graph_v1.yaml").read_text(encoding="utf-8-sig")
    rep = {"id: week3-evidence-graph-v1": "id: week3-evidence-graph-v6-1",
           "outputs/week2/extraction_full_v5_2_grounding_r1/": "outputs/week5/extraction_v6/full/grounding_r2/",
           "outputs/week2/extraction_full_v5_2/failures.csv": "outputs/week5/extraction_v6/full/raw/failures.csv",
           "outputs/week2/extraction_full_v5_2/run_summary.json": "outputs/week5/extraction_v6/full/raw/run_summary.json",
           "outputs/week5/extraction_v6/full/grounding_r2/summary.json": "outputs/week5/extraction_v6/full/grounding_r2/summary.json",
           "uri_env: NEO4J_URI": "uri_env: NEO4J_URI_V61", "directory: outputs/week3/evidence_graph_v1": "directory: outputs/week3/evidence_graph_v6_1"}
    for k, v in rep.items(): base = base.replace(k, v)
    out = []; section = ""
    for line in base.splitlines():
        s = line.strip()
        if line and not line.startswith(" "): section = s.rstrip(":")
        if section != "expected": out.append(line); continue
        for key, val in [("grounded_chunks", c["chunk_validation"]), ("upstream_failures", fails), ("entity_mentions", c["entity_mentions"]),
                         ("event_mentions", c["event_mentions"]), ("entity_relations", c["entity_relations"]), ("event_arguments", c["event_arguments"]),
                         ("accepted_items", receipt["accepted_items"]), ("assertions_total", c["entity_relations"] + c["event_arguments"]),
                         ("grounding_manifest_sha256", receipt["artifact_manifest_sha256"])]:
            if s.startswith(key + ":") and line.startswith("  "): line = f"  {key}: {val}"
        out.append(line)
    (ROOT / "configs/week3_evidence_graph_v6_1.yaml").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps({**receipt, "counts": c}, indent=1)); print("config -> configs/week3_evidence_graph_v6_1.yaml")

if __name__ == "__main__":
    main()
