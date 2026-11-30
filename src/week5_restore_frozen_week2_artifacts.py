"""Restore missing frozen Week 2 artifacts deterministically and verify them by SHA-256.

Missing on disk: outputs/week2/chunking_v1/chunks.jsonl and
outputs/week2/extraction_full_v5_2_grounding_r1/entity_relations.csv.

Step 1 rebuilds chunks.jsonl from chunk_manifest.csv + document_text/, checking every
chunk_sha256 and document_sha256 already frozen in the manifest.
Step 2 (separate command) reruns the frozen offline grounding config (0 Azure calls)
into a scratch dir; the regenerated entity_relations.csv must match the SHA-256 in
outputs/week2/extraction_full_v5_2_grounding_r1/artifact_hashes_sha256.csv.
"""
from __future__ import annotations
import argparse, csv, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CH = ROOT / "outputs/week2/chunking_v1"

def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def rebuild_chunks(out: Path) -> dict:
    docs: dict[str, str] = {}
    rows = list(csv.DictReader(open(CH / "chunk_manifest.csv", encoding="utf-8-sig", newline="")))
    bad_chunk = bad_doc = 0
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            rid = r["report_id"]
            if rid not in docs:
                p = CH / "document_text" / (rid.replace(":", "_") + ".txt")
                docs[rid] = p.read_text(encoding="utf-8")
                if sha(docs[rid]) != r["document_sha256"]:
                    bad_doc += 1
            s, e = int(r["start_char"]), int(r["end_char_exclusive"])
            text = docs[rid][s:e]
            if sha(text) != r["chunk_sha256"]:
                bad_chunk += 1
            rec = dict(r)
            rec["text"] = text
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"chunks": len(rows), "reports": len(docs), "chunk_sha_failures": bad_chunk, "document_sha_failures": bad_doc}

def verify(path: Path, expected: str) -> bool:
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"{path.name}: {h} expected {expected} -> {'MATCH' if h == expected else 'MISMATCH'}")
    return h == expected

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks-out", required=True)
    ap.add_argument("--verify-relations", default="")
    a = ap.parse_args()
    if a.verify_relations:
        exp = {r["File"]: r["SHA256"] for r in csv.DictReader(open(ROOT / "outputs/week2/extraction_full_v5_2_grounding_r1/artifact_hashes_sha256.csv", encoding="utf-8-sig"))}
        ok = verify(Path(a.verify_relations), exp["entity_relations.csv"])
        raise SystemExit(0 if ok else 1)
    print(json.dumps(rebuild_chunks(Path(a.chunks_out))))
