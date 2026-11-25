"""Week 11 — rewrite the templated QA questions into natural English (once, cached) and embed them.

Rewrite: same chat deployment, temperature 0, seed 42; the model must keep every entity name verbatim, must not add
information and must not include the answer (checked: the answer string must not appear in the rewrite; otherwise
the template question is kept). Embedding: same text-embedding-3-large deployment, dimensions=1024, as the chunks.
Outputs: outputs/week11/qa/qa_set_final.jsonl (field question_nl) and question_embeddings_1024.npy.
Run on Windows: python src/week11_prepare_questions.py
"""
from __future__ import annotations
import json, os
from pathlib import Path
import numpy as np
from pydantic import BaseModel
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]; D = ROOT / "outputs/week11/qa"

class Rewrite(BaseModel):
    question: str

def main():
    load_dotenv(ROOT / ".env")
    ep = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
    chat = OpenAI(base_url=f"{ep}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=5)
    eep = (os.getenv("AZURE_OPENAI_EMBEDDING_ENDPOINT") or ep).rstrip("/")
    emb = OpenAI(base_url=eep + "/" if eep.endswith("/openai/v1") else eep + "/openai/v1/",
                 api_key=os.getenv("AZURE_OPENAI_EMBEDDING_API_KEY") or os.environ["AZURE_OPENAI_API_KEY"], max_retries=5)
    Q = [json.loads(l) for l in open(D / "qa_set.jsonl", encoding="utf-8") if l.strip()]
    kept = 0
    for q in Q:
        r = chat.beta.chat.completions.parse(model=os.environ["AZURE_OPENAI_DEPLOYMENT"], temperature=0, seed=42, response_format=Rewrite,
              messages=[{"role": "system", "content": "Rewrite the question into one fluent English question for a threat-intelligence search system. "
                         "Keep every entity name, title, year and quoted text exactly as written. Do not add facts, do not answer, do not guess."},
                        {"role": "user", "content": q["question"]}])
        nl = r.choices[0].message.parsed.question.strip()
        if q.get("answer") and q["answer"].casefold() in nl.casefold(): nl = q["question"]; kept += 1
        q["question_nl"] = nl
    with open(D / "qa_set_final.jsonl", "w", encoding="utf-8") as f:
        for q in Q: f.write(json.dumps(q, ensure_ascii=False) + "\n")
    e = emb.embeddings.create(model=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") or "text-embedding-3-large",
                              input=[q["question_nl"] for q in Q], dimensions=1024)
    np.save(D / "question_embeddings_1024.npy", np.array([d.embedding for d in e.data], dtype=np.float32))
    print(len(Q), "questions rewritten; template kept (answer leak) for", kept)
    for q in Q[:6]: print(q["id"], "|", q["question_nl"])

if __name__ == "__main__":
    main()
