"""Weeks 6–8 — over/under-merge curve on DEV (false-merge vs missed-merge across tau) from threshold_sweep.csv."""
from __future__ import annotations
import argparse
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from week6_er_common import ROOT, read_csv

SERIES = [("EMB", "#257de0", "o"), ("EMB_GRAPH", "#f47230", "s"), ("EMB_GRAPH_T", "#00b894", "^")]
# FULL_LLM is a single point: LLM judgments exist only for the band around the tau selected for EMB_GRAPH_T.
TEXT, GRID = "#222222", "#e6e6e6"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); ap.add_argument("--split", default="DEV"); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag; S = a.split
    rows = read_csv(base / "threshold_sweep.csv")
    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=200)
    for name, col, mk in SERIES:
        r = sorted([x for x in rows if x["config"] == name], key=lambda x: float(x["tau"]))
        xs = [float(x[f"{S}_missed_merge"]) for x in r]; ys = [float(x[f"{S}_false_merge"]) for x in r]
        ax.plot(xs, ys, color=col, lw=2, marker=mk, ms=5, mec="white", mew=1, label=name, zorder=3)
        if name == "EMB":
            ax.annotate(f"τ={float(r[0]['tau']):.2f}", (xs[0], ys[0]), textcoords="offset points", xytext=(6, 0), fontsize=7, color=TEXT)
            ax.annotate(f"τ={float(r[-1]['tau']):.2f}", (xs[-1], ys[-1]), textcoords="offset points", xytext=(-8, 8), fontsize=7, color=TEXT)
    import json
    m = json.load(open(base / "systems/FULL_LLM/metrics.json"))
    ax.scatter([m[S]["missed_merge_rate"]], [m[S]["false_merge_rate"]], s=55, color="#f2a600", marker="D", edgecolors="white", linewidths=1, zorder=5, label=f"FULL_LLM (τ={m['tau_selected_on_DEV']:.2f})")
    for name in ("STRING", "ALIAS_TEXT"):
        x = next(x for x in rows if x["config"] == name)
        ax.scatter([float(x[f"{S}_missed_merge"])], [float(x[f"{S}_false_merge"])], s=40, color=TEXT, marker="x", zorder=4)
        ax.annotate(name, (float(x[f"{S}_missed_merge"]), float(x[f"{S}_false_merge"])), textcoords="offset points", xytext=(5, -10), fontsize=8, color=TEXT)
    ax.set_xlabel(f"{S} missed-merge rate (under-merge)", color=TEXT); ax.set_ylabel(f"{S} false-merge rate (over-merge)", color=TEXT)
    ax.grid(color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=TEXT, labelsize=8)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    out = base / "figures"; out.mkdir(exist_ok=True); fig.tight_layout()
    for ext in ("pdf", "png"): fig.savefig(out / f"er_over_under_merge_{S.lower()}.{ext}")
    print("saved", out)

if __name__ == "__main__":
    main()
