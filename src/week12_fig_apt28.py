"""Week 12 — figure: real fragment of the v6.1 conservative graph around APT28 (thesis 6.5.5).
Reads outputs/week9/layer3_v6_1_conservative and the document manifest; writes thesis/Figure/apt28_frammento.pdf.
The neighbours shown are a fixed selection (aliases, malware, targets, one IoC); counts and publishers are computed."""
import csv, math, textwrap
from pathlib import Path
import matplotlib
matplotlib.use("Agg"); matplotlib.rcParams["pdf.fonttype"] = 42; matplotlib.rcParams["font.family"] = "DejaVu Sans"
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
csv.field_size_limit(10**9)
ROOT = Path(__file__).resolve().parents[1]; L3 = ROOT / "outputs/week9/layer3_v6_1_conservative"
pub = {r["report_id"]: r["publisher_raw"] for r in csv.DictReader(open(ROOT / "outputs/week2/chunking_v1/document_manifest.csv", encoding="utf-8-sig"))}
ce = {r["canonical_id"]: r for r in csv.DictReader(open(L3 / "canonical_entities.csv", encoding="utf-8"))}
A = "CE::v6_1::N::apt-28"
SEL = [("FANCY BEAR", "alias_of"), ("Pawn Storm", "alias_of"), ("Sednit", "alias_of"), ("Zebrocy", "uses"), ("CORESHELL", "use in by"),
       ("NATO", "targets"), ("Ukraine", "targets"), ("Macron campaign", "targets"), ("89.32.40[.]238", "attributed_to")]
agg = {}
for r in csv.DictReader(open(L3 / "observed_relations.csv", encoding="utf-8")):
    if A not in (r["src"], r["dst"]): continue
    o = r["dst"] if r["src"] == A else r["src"]; key = (ce[o]["name"], r["predicate"])
    if key in SEL: agg.setdefault(key, {"o": o, "rep": set()})["rep"] |= set(r["report_ids"].split("|"))
COL = {"ACTOR": "#1F5FA8", "MALWARE": "#B4561A", "CAMPAIGN": "#2E7D5B", "IOC_IPV4": "#6A4C93", "OTHER": "#5B6470"}
KIND = {"ACTOR": "attore", "MALWARE": "malware", "CAMPAIGN": "campagna", "IOC_IPV4": "IoC", "OTHER": "altro"}
fig, ax = plt.subplots(figsize=(11, 6.6)); ax.set_xlim(-7.7, 7.8); ax.set_ylim(-4.15, 3.75); ax.axis("off")
def box(x, y, lines, kind, w, h, lw=1.2):
    ax.add_patch(FancyBboxPatch((x - w/2, y - h/2), w, h, boxstyle="round,pad=0.03,rounding_size=0.1", fc="white", ec=COL[kind], lw=lw, zorder=3))
    n = len(lines); step = 0.27
    for k, (txt, size, wt, col) in enumerate(lines):
        ax.text(x, y + (n - 1) * step / 2 - k * step, txt, ha="center", va="center", fontsize=size, weight=wt, color=col, zorder=4)
c = ce[A]; al = sorted(c["aliases"].split("|"))
box(0, 0, [("APT28", 13, "bold", "#13243A"), (f"attore · {c['n_mentions']} menzioni in {c['n_reports']} report", 8.5, "normal", "#3A4655"),
           ("alias: " + ", ".join(al[:3]) + ",", 8.5, "normal", "#3A4655"), (", ".join(al[3:]), 8.5, "normal", "#3A4655")], "ACTOR", 4.0, 1.5, lw=2.2)
LEFT = [k for k in SEL if k[1] == "alias_of"]; RIGHT = [k for k in SEL if k[1] != "alias_of"]
def place(keys, xs, ys, side):
    for key, y in zip(keys, ys):
        a = agg[key]; o = ce[a["o"]]; name, pred = key
        alias = [s for s in o["aliases"].split("|") if s.lower() != name.lower()]
        kind = KIND.get(o["kind"], o["kind"]) + (" · alias: " + ", ".join(alias) if alias and o["kind"] == "ACTOR" else f" · {o['n_reports']} report nel corpus")
        pubs = sorted({pub.get(r, "?") for r in a["rep"]})
        edge = f"{pred} · {len(a['rep'])} report: " + ", ".join(pubs[:3]) + (" …" if len(pubs) > 3 else "")
        lines = [(name, 10.5, "bold", "#13243A")] + [(t, 7.6, "normal", "#3A4655") for t in textwrap.wrap(kind, 42)] + [(t, 7.6, "normal", "#13243A") for t in textwrap.wrap(edge, 42)]
        w = 4.3 if side == "L" else 3.9
        box(xs, y, lines, o["kind"], w, 0.42 + 0.27 * (len(lines) - 1))
        x0 = -2.0 if side == "L" else 2.0; x1 = xs + (w/2 if side == "L" else -w/2)
        ax.plot([x0, x1], [0.0 if abs(y) < 0.01 else y * 0.25, y], ls="--" if pred == "alias_of" else "-", color="#8A94A3", lw=1.2, zorder=1)
place(LEFT, -5.2, [1.75, 0.0, -1.6], "L")
place(RIGHT, 5.6, [3.15, 1.9, 0.62, -0.62, -1.85, -3.1], "R")
ax.text(-7.6, -4.05, "Linea tratteggiata: alias dichiarato nei testi ma non fuso (relazione alias_of tra entità canoniche distinte). Per ogni arco: predicato canonico, numero di report ed editori.", fontsize=7.5, color="#3A4655")
out = ROOT / "thesis/Figure/apt28_frammento.pdf"; fig.savefig(out, bbox_inches="tight"); fig.savefig(out.with_suffix(".png"), dpi=130, bbox_inches="tight")
print("FIG_OK", out.relative_to(ROOT), {k: len(v["rep"]) for k, v in agg.items()})
