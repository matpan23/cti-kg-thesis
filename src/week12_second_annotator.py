"""Week 12 — second human annotator on a subset of the single-annotator evaluations (engineer's review, 29/11).

  python src/week12_second_annotator.py prepare   # blind package for the second annotator
  python src/week12_second_annotator.py score --ann <filled .xlsx or folder with the two filled .csv>

Samples (seed 42, fixed before any second judgement is seen):
  ER   30 of the 100 blind ER pairs (outputs/week6/v5_2/precision_review), stratified 12/9/9 like the 40/30/30 strata
  G6   40 of the 131 hand-graded Gate 6 rows (outputs/week10/v6_1/queries), allocated across queries in proportion
The second annotator sees the same material the first one saw (names and contexts; question, answer and evidence),
plus the rubric fixed for each query type before grading, and never the first annotator's decisions.
Agreement: Cohen's kappa on the three classes and on the binary decision (SAME vs not; CORRECT vs not),
95% bootstrap interval over items (2,000 draws, seed 42). Output: outputs/week12/second_annotator/.
"""
from __future__ import annotations
import argparse, csv, json, random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ER = ROOT / "outputs/week6/v5_2/precision_review"
G6 = ROOT / "outputs/week10/v6_1/queries"
OUT = ROOT / "outputs/week12/second_annotator"
MODE = {"Q01": "alias", "Q02": "identity", "Q04": "relation", "Q05": "relation", "Q06": "relation", "Q07": "relation",
        "Q09": "actor", "Q11": "relation", "Q13": "relation", "Q14": "relation", "Q15": "identity", "Q16": "multihop",
        "Q17": "indicator", "Q18": "multihop", "Q20": "multihop"}
RUBRIC = {
 "relation": "CORRECT se l'evidenza allegata sostiene la relazione della riga con la direzione indicata (chi fa cosa a chi). Una formulazione incerta conta se la riga conserva l'incertezza. Se l'evidenza non la afferma: INCORRECT. Q14: la relazione deve essere negata nel testo.",
 "multihop": "CORRECT solo se ogni passo è sostenuto dalla sua evidenza (direzione compresa) e i passi citano almeno due report diversi.",
 "alias": "CORRECT solo se tutti i nomi elencati indicano lo stesso gruppo dell'entità interrogata.",
 "identity": "CORRECT se la decisione è giusta: SAME/POSSIBLY_SAME -> stessa entità reale; DISTINCT_FROM -> entità diverse.",
 "actor": "CORRECT se il nome restituito indica uno specifico threat actor o gruppo, non una descrizione generica.",
 "indicator": "CORRECT se l'indicatore restituito è un vero IoC di rete o di file (dominio, IP, hash, URL), non un nome di file, un servizio generico o una frase.",
}
def rd(p): return list(csv.DictReader(open(p, encoding="utf-8-sig")))
def wr(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def prepare():
    rng = random.Random(42)
    key = {k["item_id"]: k for k in rd(ER / "key_100.csv")}
    review = {r["item_id"]: r for r in rd(ER / "review_100.csv")}
    by = defaultdict(list)
    for iid, k in sorted(key.items()): by[k["stratum"]].append(iid)
    pick = []
    for stratum, n in (("S1_score_same", 12), ("S2_llm_same", 9), ("S3_llm_different", 9)): pick += rng.sample(by[stratum], n)
    rng.shuffle(pick)
    er_sheet, er_key = [], []
    for i, iid in enumerate(pick, 1):
        r = dict(review[iid]); bid = f"E{i:02d}"
        er_sheet.append({"item_id": bid, **{k: r[k] for k in ("family", "name_a", "context_a1", "context_a2", "name_b", "context_b1", "context_b2")},
                         "giudizio": "", "nota": ""})
        er_key.append({"item_id": bid, "orig_item_id": iid, "stratum": key[iid]["stratum"]})
    rows = rd(G6 / "human_full_gate6.csv")
    byq = defaultdict(list)
    for r in rows: byq[r["query"]].append(r)
    total = len(rows); quota = {q: 40 * len(v) / total for q, v in byq.items()}
    alloc = {q: int(x) for q, x in quota.items()}
    for q in sorted(quota, key=lambda q: (-(quota[q] - alloc[q]), q))[: 40 - sum(alloc.values())]: alloc[q] += 1
    g = []
    for q in sorted(byq): g += rng.sample(byq[q], alloc[q])
    rng.shuffle(g)
    g_sheet, g_key = [], []
    for i, r in enumerate(g, 1):
        bid = f"G{i:02d}"
        g_sheet.append({"item_id": bid, "query": r["query"], "domanda": r["question"], "criterio": RUBRIC[MODE[r["query"]]],
                        "risposta_del_grafo": r["graph_answer"], "evidenza": r["evidence"], "giudizio": "", "nota": ""})
        g_key.append({"item_id": bid, "query": r["query"], "row": r["row"]})
    wr(OUT / "er_30_blind.csv", er_sheet); wr(OUT / "gate6_40_blind.csv", g_sheet)
    wr(OUT / "key_er_30.csv", er_key); wr(OUT / "key_gate6_40.csv", g_key)
    write_xlsx(er_sheet, g_sheet)
    (OUT / "sample_summary.json").write_text(json.dumps({"er_strata": Counter(k["stratum"] for k in er_key),
        "gate6_alloc": alloc, "seed": 42}, indent=1), encoding="utf-8")
    print("PREPARE_OK er", len(er_sheet), "gate6", len(g_sheet), "->", OUT.relative_to(ROOT))

ISTR = [
 "Pacchetto per il secondo annotatore — valutazione cieca",
 "",
 "Due fogli da compilare nella colonna «giudizio»; la colonna «nota» è facoltativa. Non ci sono giudizi del primo annotatore né informazioni sul sistema che ha prodotto le coppie.",
 "",
 "Foglio ER (30 coppie). Due nomi estratti da report diversi o dallo stesso report, ciascuno con fino a due frasi di contesto e l'identificativo del report.",
 "  SAME = indicano la stessa entità reale (stesso gruppo, stesso malware, stessa campagna...).",
 "  DIFFERENT = indicano entità diverse, oppure almeno uno dei due è una descrizione generica e non un'entità.",
 "  UNSURE = il contesto non basta per decidere.",
 "  Si può usare la conoscenza del dominio (per esempio gli alias noti di un gruppo).",
 "",
 "Foglio Cancello6 (40 righe). Per ogni riga: la domanda posta al grafo, la risposta del grafo e l'evidenza allegata (editore, data, report, soggetto | predicato | oggetto come estratti, e la frase del report).",
 "  Il criterio di ogni riga è nella colonna «criterio» ed era fissato prima della valutazione.",
 "  CORRECT = la riga soddisfa il criterio.  INCORRECT = non lo soddisfa.  UNSURE = non si riesce a decidere.",
 "",
 "Scrivere i giudizi esattamente come sopra (SAME, DIFFERENT, UNSURE; CORRECT, INCORRECT, UNSURE). Tempo stimato: 60–90 minuti.",
]
def write_xlsx(er, g):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook(); ws = wb.active; ws.title = "Istruzioni"
    for i, line in enumerate(ISTR, 1): ws.cell(i, 1, line)
    ws["A1"].font = Font(bold=True, size=14); ws.column_dimensions["A"].width = 140
    for name, rows, opts, widths in (("ER", er, "SAME,DIFFERENT,UNSURE", {"A": 8, "B": 10, "C": 28, "D": 60, "E": 60, "F": 28, "G": 60, "H": 60, "I": 14, "J": 30}),
                                     ("Cancello6", g, "CORRECT,INCORRECT,UNSURE", {"A": 8, "B": 8, "C": 40, "D": 45, "E": 55, "F": 90, "G": 14, "H": 30})):
        s = wb.create_sheet(name); cols = list(rows[0])
        s.append(cols)
        for c in s[1]: c.font = Font(bold=True)
        for r in rows: s.append([r[c] for c in cols])
        for col, w in widths.items(): s.column_dimensions[col].width = w
        for row in s.iter_rows(min_row=2):
            for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")
        gcol = chr(ord("A") + cols.index("giudizio"))
        dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True); s.add_data_validation(dv)
        dv.add(f"{gcol}2:{gcol}{len(rows) + 1}"); s.freeze_panes = "B2"
    wb.save(OUT / "pacchetto_secondo_annotatore.xlsx")

def kappa(pairs):
    n = len(pairs)
    if not n: return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)
def measures(pairs, pos):
    rng = random.Random(42); bin_ = [(a == pos, b == pos) for a, b in pairs]
    def ci(ps):
        ks = sorted(k for k in (kappa([ps[rng.randrange(len(ps))] for _ in ps]) for _ in range(2000)) if k is not None)
        return [round(ks[int(0.025 * len(ks))], 3), round(ks[int(0.975 * len(ks)) - 1], 3)]
    conf = Counter(f"{a}|{b}" for a, b in pairs)
    return {"n": len(pairs), "agreement": round(sum(a == b for a, b in pairs) / len(pairs), 3),
            "kappa_3class": round(kappa(pairs), 3), "kappa_3class_ci95": ci(pairs),
            f"kappa_binary_{pos}": round(kappa(bin_), 3), "kappa_binary_ci95": ci(bin_),
            "confusion_first|second": dict(sorted(conf.items()))}

def load_second(ann):
    p = Path(ann)
    if p.suffix == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(p, data_only=True); out = {}
        for name in ("ER", "Cancello6"):
            rows = list(wb[name].iter_rows(values_only=True)); h = list(rows[0])
            out[name] = {r[h.index("item_id")]: str(r[h.index("giudizio")] or "").strip().upper() for r in rows[1:] if r[0]}
        return out["ER"], out["Cancello6"]
    er = {r["item_id"]: r["giudizio"].strip().upper() for r in rd(p / "er_30_blind.csv")}
    g = {r["item_id"]: r["giudizio"].strip().upper() for r in rd(p / "gate6_40_blind.csv")}
    return er, g

def score(ann):
    er2, g2 = load_second(ann)
    first_er = {r["item_id"]: r["human_judgment"].strip().upper() for r in rd(ER / "review_100_annotated.csv")}
    first_g = {(r["query"], r["row"]): r["human_verdict"].strip().upper() for r in rd(G6 / "human_full_gate6_annotated.csv")}
    ep = [(first_er[k["orig_item_id"]], er2[k["item_id"]]) for k in rd(OUT / "key_er_30.csv") if er2.get(k["item_id"])]
    gp = [(first_g[(k["query"], k["row"])], g2[k["item_id"]]) for k in rd(OUT / "key_gate6_40.csv") if g2.get(k["item_id"])]
    res = {"er": measures(ep, "SAME"), "gate6": measures(gp, "CORRECT"), "missing": {"er": 30 - len(ep), "gate6": 40 - len(gp)}}
    (OUT / "agreement.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prepare", "score"]); ap.add_argument("--ann", default="")
    a = ap.parse_args()
    prepare() if a.cmd == "prepare" else score(a.ann)
