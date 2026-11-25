"""Week 10 — embeddings of all 24,570 frozen chunks for vector and hybrid retrieval (RQ4).

Model: the same text-embedding-3-large deployment used for entity resolution, with dimensions=1024 (native
Matryoshka truncation of text-embedding-3, to keep the matrix at ~100 MB). Input: chunk text as frozen
(chunks.jsonl), NUL removed. Resumable: the matrix is saved every 20 batches and the run continues from the last
saved row. Output: outputs/week10/chunk_embeddings_1024.npy (gitignored) + chunk_ids.txt + embed_summary.json.
Run on Windows: python src/week10_embed_chunks.py
"""
from __future__ import annotations
import json, os, time
from pathlib import Path
import numpy as np
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/week10"; DIM = 1024; BATCH = 64

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    chunks = [json.loads(l) for l in open(ROOT / "outputs/week2/chunking_v1/chunks.jsonl", encoding="utf-8") if l.strip()]
    ids = [c["chunk_id"] for c in chunks]; texts = [c["text"].replace("\x00", " ") for c in chunks]
    (OUT / "chunk_ids.txt").write_text("\n".join(ids), encoding="utf-8")
    load_dotenv(ROOT / ".env")
    ep = (os.getenv("AZURE_OPENAI_EMBEDDING_ENDPOINT") or os.environ["AZURE_OPENAI_ENDPOINT"]).rstrip("/")
    base = ep + "/" if ep.endswith("/openai/v1") else ep + "/openai/v1/"
    key = os.getenv("AZURE_OPENAI_EMBEDDING_API_KEY") or os.environ["AZURE_OPENAI_API_KEY"]
    dep = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") or "text-embedding-3-large"
    cl = OpenAI(base_url=base, api_key=key, max_retries=8, timeout=120)
    cache = OUT / "chunk_embeddings_1024.npy"
    done = np.load(cache) if cache.is_file() else np.zeros((0, DIM), dtype=np.float32)
    parts = [done]; t0 = time.time(); tokens = 0
    for i in range(len(done), len(texts), BATCH):
        r = cl.embeddings.create(model=dep, input=texts[i:i + BATCH], dimensions=DIM)
        parts.append(np.array([d.embedding for d in r.data], dtype=np.float32)); tokens += r.usage.total_tokens
        if (i // BATCH) % 20 == 0:
            np.save(cache, np.vstack(parts)); print(f"{i + BATCH}/{len(texts)} chunks, {tokens} tokens, {time.time() - t0:.0f}s", flush=True)
    m = np.vstack(parts); np.save(cache, m)
    (OUT / "embed_summary.json").write_text(json.dumps({"chunks": len(ids), "rows": int(m.shape[0]), "dim": DIM, "deployment": dep,
                                                         "tokens_this_run": tokens, "seconds": round(time.time() - t0)}, indent=1), encoding="utf-8")
    print("DONE", m.shape)

if __name__ == "__main__":
    main()
