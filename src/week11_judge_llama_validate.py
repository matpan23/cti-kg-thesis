"""Week 11 — Amendment J (eval spec v2.1 §8): different-family LLM judge (Llama-3.3-70B) validated on the
human-graded Gate 6 v6.1 rows. The judge sees what the human saw (question, graph answer, evidence) + frozen rubric.
Usage (Windows): python src/week11_judge_llama_validate.py [--limit 3]
Outputs: outputs/week11/judge/llama_judge_rows.csv, judge_agreement.json
"""
from __future__ import annotations
import argparse, csv, json, os, random, re, time
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI
from week10_gate6_judge import MODE, RUBRIC

ROOT = Path(__file__).resolve().parents[1]
QD = ROOT / "outputs/week10/v6_1/queries"
OUT = ROOT / "outputs/week11/judge"
LAB = ["CORRECT", "INCORRECT", "UNSURE"]
SYS = ("You are a strict cyber threat intelligence reviewer. Judge only what is asked. Return ONLY a JSON object "
       '{"verdict": "CORRECT" | "INCORRECT" | "UNSURE", "reason": "<one or two sentences>"}.')

def kappa(a, b, labels):
    n = len(a)
    if not n: return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[l] * cb[l] for l in labels) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)

def measures(h, j, seed=42):
    hb = ["C" if x == "CORRECT" else "N" for x in h]; jb = ["C" if x == "CORRECT" else "N" for x in j]
    rng = random.Random(seed); idx = range(len(h)); ks = []
    for _ in range(2000):
        s = [rng.choice(idx) for _ in idx]; k = kappa([hb[i] for i in s], [jb[i] for i in s], ["C", "N"])
        if k is not None: ks.append(k)
    ks.sort()
    return {"n": len(h), "agreement_3class": round(sum(x == y for x, y in zip(h, j)) / len(h), 3),
            "kappa_3class": round(kappa(h, j, LAB), 3), "kappa_binary": round(kappa(hb, jb, ["C", "N"]), 3),
            "kappa_binary_ci95": [round(ks[int(.025 * len(ks))], 3), round(ks[int(.975 * len(ks)) - 1], 3)],
            "confusion_human_x_judge": {hl: {jl: sum(1 for x, y in zip(h, j) if x == hl and y == jl) for jl in LAB} for hl in LAB}}

def ask(cl, dep, msg):
    msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": msg}]
    for _ in range(2):
        c = cl.chat.completions.create(model=dep, messages=msgs, temperature=0, seed=42, max_tokens=400,
                                       response_format={"type": "json_object"})
        t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (c.choices[0].message.content or "").strip())
        try:
            d = json.loads(t)
            if d.get("verdict") in LAB: return d["verdict"], str(d.get("reason", ""))[:400]
        except Exception:
            pass
        msgs += [{"role": "assistant", "content": t[:2000]}, {"role": "user", "content": 'Invalid. Return ONLY {"verdict": ..., "reason": ...}.'}]
    return "UNSURE", "judge output invalid after retry"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--limit", type=int, default=0); a = ap.parse_args()
    load_dotenv(ROOT / ".env"); ep = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
    cl = OpenAI(base_url=f"{ep}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=8)
    dep = os.environ["OPEN_WEIGHT_DEPLOYMENT_NAME"]
    rows = [r for r in csv.DictReader(open(QD / "human_full_gate6_annotated.csv", encoding="utf-8-sig"))
            if r["human_verdict"] in LAB and MODE.get(r["query"]) != "construct"]
    if a.limit: rows = rows[:a.limit]
    OUT.mkdir(parents=True, exist_ok=True); outp = OUT / "llama_judge_rows.csv"
    done = {}
    if outp.exists() and not a.limit:
        done = {(r["query"], r["row"]): r for r in csv.DictReader(open(outp, encoding="utf-8-sig"))}
    res = []
    for i, r in enumerate(rows):
        key = (r["query"], r["row"]); mode = MODE[r["query"]]
        if key in done: res.append(done[key]); continue
        msg = (f"QUESTION: {r['question']}\nRUBRIC: {RUBRIC[mode]}\nGRAPH ANSWER: {r['graph_answer']}\n"
               + (f"EVIDENCE:\n{r['evidence']}\n" if r["evidence"].strip() else ""))
        v, why = ask(cl, dep, msg)
        res.append({"query": r["query"], "row": r["row"], "mode": mode, "human": r["human_verdict"], "judge": v, "reason": why})
        print(i + 1, len(rows), r["query"], r["row"], r["human_verdict"], "->", v, flush=True)
        with open(outp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
    h = [x["human"] for x in res]; j = [x["judge"] for x in res]
    out = {"judge": "Llama-3.3-70B-Instruct", "overall": measures(h, j),
           "per_mode": {m: {"n": sum(1 for x in res if x["mode"] == m),
                            "agreement_3class": round(sum(1 for x in res if x["mode"] == m and x["human"] == x["judge"]) / max(1, sum(1 for x in res if x["mode"] == m)), 3)}
                        for m in sorted({x["mode"] for x in res})}}
    old = QD / "judge_rows.csv"
    if old.exists():
        om = {(r["query"], r["row"]): r["judge"] for r in csv.DictReader(open(old, encoding="utf-8-sig"))}
        pairs = [(x["human"], om[(x["query"], x["row"])]) for x in res if (x["query"], x["row"]) in om]
        if pairs: out["gpt41mini_same_rows"] = measures([p[0] for p in pairs], [p[1] for p in pairs])
    k, lo = out["overall"]["kappa_binary"], out["overall"]["kappa_binary_ci95"][0]
    out["decision"] = "PASS (usable for QA grading)" if (k >= 0.60 and lo >= 0.40) else "FAIL (grading stays human)"
    if a.limit: out["note"] = "smoke run, not the official result"
    (OUT / ("judge_agreement_smoke.json" if a.limit else "judge_agreement.json")).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
