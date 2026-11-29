"""Week 12 - builds a self-contained HTML page of the defence demo from the saved Gate 6 outputs.

The page needs no Neo4j, no Python and no network on the presentation laptop: open docs/demo/demo_difesa.html with a
double click. It shows the same 7 queries as src/week12_demo.py, with the Cypher (copyable for the Neo4j Browser), the rows
returned by Neo4j v6.1, the layer-1 evidence of each row, the human verdict of the Gate 6 grading and a small graph view.

  python src/week12_demo_html.py                  # -> docs/demo/demo_difesa.html
"""
from __future__ import annotations
import csv, json, re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QD = ROOT / "outputs/week10/v6_1/queries"
OUT = ROOT / "docs/demo/demo_difesa.html"
LAYER3 = "v6_1_conservative"
DEMO = ["Q04", "Q13", "Q11", "Q15", "Q16", "Q18", "Q20"]
TITLE = {"Q04": "Vista unificata su un attore",
         "Q13": "Provenienza di una relazione",
         "Q11": "Fatti confermati da più report",
         "Q15": "Non-fusioni: nomi simili tenuti separati",
         "Q16": "Malware condivisi da più attori",
         "Q18": "Catene attore → malware → vulnerabilità",
         "Q20": "Percorso tra APT28 e APT29"}
WHY = {"Q04": "Il grafo riunisce sotto un'unica entità canonica tutti i nomi di APT28 e mostra, per ogni fatto, quanti report e quali editori lo sostengono.",
       "Q13": "Ogni relazione del livello 3 risale alle asserzioni del livello 1: frase, report, editore e data.",
       "Q11": "Aggregazione tra report: fatti affermati da più fonti indipendenti.",
       "Q15": "La regola prudente tiene separati nomi simili ma diversi (DISTINCT_FROM), e il grafo dice quale regola lo ha deciso.",
       "Q16": "Multi-hop tra report: lo stesso malware collegato ad attori diversi da report diversi.",
       "Q18": "Multi-hop su due passi, ciascuno sostenuto da un report diverso.",
       "Q20": "Percorso più breve tra due attori attraverso relazioni osservate."}
MULTI = {"Q16", "Q18", "Q20"}
SKIP = {"_evidence", "aids", "aliases", "assertion_id", "evidence"}
PRED = {"predicate", "predicates", "p1", "p2"}
LABEL = {"target": "oggetto", "kind": "tipo", "predicate": "predicato", "reports": "report", "publishers": "editori",
         "malware": "malware", "publisher": "editore", "date": "data", "subject": "soggetto", "object": "oggetto",
         "name": "nome", "kept_distinct_from": "tenuto separato da", "rule": "regola", "actors": "attori", "actor": "attore",
         "p1": "passo 1", "p2": "passo 2", "cve": "vulnerabilità", "reports_hop1": "report passo 1",
         "reports_hop2": "report passo 2", "path": "percorso", "predicates": "predicati"}
KIND = {"ACTOR": "actor", "MALWARE": "malware", "TOOL": "malware", "VULNERABILITY": "cve"}
CVE = re.compile(r"^CVE-\d{4}-\d+$", re.I)

pretty = lambda v: re.sub(r"_\d+$", "", str(v)).replace("_", " ")
rid = lambda s: re.sub(r"^(\w+):([0-9a-f]{8})[0-9a-f-]*$", r"\1:\2", str(s))


def verdicts():
    v = {}
    for r in csv.DictReader(open(QD / "human_full_gate6_annotated.csv", encoding="utf-8-sig")):
        tag = {"CORRECT": "V", "INCORRECT": "X", "UNSURE": "?"}.get(r["human_verdict"], "")
        v[(r["query"], int(r["row"]))] = (tag, (r.get("note") or "").strip())
    return v


def fmt(k, v):
    if k in PRED: v = [pretty(x) for x in v] if isinstance(v, list) else pretty(v)
    if k in ("reports_hop1", "reports_hop2") or (k == "reports" and isinstance(v, list)): v = [rid(x) for x in v]
    if k == "path": return " → ".join(v)
    if k == "predicates": return " · ".join(v)
    if k == "kind": return {"ACTOR": "attore", "MALWARE": "malware", "IOC_IPV4": "IoC (IPv4)", "OTHER": "altro"}.get(v, str(v))
    return ", ".join(map(str, v)) if isinstance(v, list) else str(v)


def evidence(q, r):
    if r.get("_evidence"):
        return [{"pub": e.get("pub"), "date": e.get("date"), "ev": " ".join(str(e.get("ev") or "").split()),
                 "spo": " ".join(x for x in (e.get("s"), f"—{e.get('p')}→" if e.get("p") else None, e.get("o")) if x)}
                for e in r["_evidence"][:2 if q in MULTI else 1]]
    if r.get("evidence"):
        return [{"pub": r.get("publisher"), "date": r.get("date"), "ev": " ".join(str(r["evidence"]).split()), "spo": ""}]
    return []


def graph(q, rows):
    nodes, edges = {}, {}
    def n(name, kind):
        k = str(name).casefold()
        if CVE.match(str(name)): kind = "cve"
        nodes.setdefault(k, {"id": k, "label": str(name), "kind": kind})
        return k
    def e(a, b, label, i, style="dir"):
        if a == b: return
        x = edges.setdefault((a, b, label), {"s": a, "t": b, "label": label, "rows": [], "style": style})
        if i not in x["rows"]: x["rows"].append(i)
    for i, r in enumerate(rows, 1):
        if q == "Q04": e(n("APT28", "actor"), n(r["target"], KIND.get(r.get("kind"), "entity")), pretty(r["predicate"]), i)
        elif q == "Q13": e(n("APT28", "actor"), n(r["malware"], "malware"), pretty(r["predicate"]), i)
        elif q == "Q11": e(n(r["subject"], "entity"), n(r["object"], "entity"), pretty(r["predicate"]), i)
        elif q == "Q15": e(n(r["name"], "namegroup"), n(r["kept_distinct_from"], "namegroup"), f"DISTINCT_FROM ({r['rule']})", i, "distinct")
        elif q == "Q16":
            m = n(r["malware"], "malware")
            for a in r["actors"]: e(n(a, "actor"), m, "usa", i)
        elif q == "Q18":
            a, m, c = n(r["actor"], "actor"), n(r["malware"], "malware"), n(r["cve"], "cve")
            e(a, m, pretty(r["p1"]), i); e(m, c, pretty(r["p2"]), i)
        elif q == "Q20":
            p = r["path"]
            ks = [n(x, "actor" if j in (0, len(p) - 1) else "entity") for j, x in enumerate(p)]
            for j, pr in enumerate(r["predicates"]): e(ks[j], ks[j + 1], pretty(pr), i, "undir")
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def cy_params(p):
    lit = lambda v: "[" + ", ".join(lit(x) for x in v) + "]" if isinstance(v, list) else "'" + str(v).replace("'", "\\'") + "'"
    return ":params {" + ", ".join(f"{k}: {lit(v)}" for k, v in {"l": LAYER3, **p}.items()) + "}"


def main():
    V = verdicts()
    scores = json.loads((QD / "gate6_scores.json").read_text(encoding="utf-8"))
    out = []
    for q in DEMO:
        f = QD / f"{q}.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        rows = []
        for i, r in enumerate(d["rows"], 1):
            tag, note = V.get((q, i), ("", ""))
            rows.append({"i": i, "v": tag, "note": note, "ev": evidence(q, r),
                         "fields": [[LABEL.get(k, k), fmt(k, x)] for k, x in r.items() if k not in SKIP]})
        s = scores.get(q, {})
        out.append({"id": q, "title": TITLE[q], "why": WHY[q], "q": d["q"], "ms": d.get("ms"), "n": len(d["rows"]),
                    "params": cy_params(d.get("p") or {}), "cypher": d["cypher"].strip(), "rows": rows,
                    "prec": s.get("precision_excl_unsure"), "c": s.get("CORRECT", 0), "x": s.get("INCORRECT", 0),
                    "u": s.get("UNSURE", 0), "graph": graph(q, d["rows"]),
                    "run": datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m/%Y")})
    data = json.dumps({"layer3": LAYER3, "queries": out}, ensure_ascii=False).replace("</", "<\\/")
    tpl = (ROOT / "src/week12_demo_template.html").read_text(encoding="utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(tpl.replace("__DATA__", data), encoding="utf-8")
    print(f"DEMO_HTML_OK {OUT.relative_to(ROOT)} queries={len(out)} bytes={OUT.stat().st_size}")


if __name__ == "__main__":
    main()
