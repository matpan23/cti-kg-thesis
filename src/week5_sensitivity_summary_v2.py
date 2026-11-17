from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

PATCH_VERSION = "week5-posteval-v2-v1-20261117"
PROTOCOL_VERSION = "week5-sensitivity-v2"


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def extract(name: str, metrics: dict[str, Any]) -> dict[str, Any]:
    rp = metrics.get("relation_partial", {})
    if rp.get("status") != "ASSESSED":
        raise SystemExit(f"{name}: relation_partial is not ASSESSED.")
    if metrics.get("scope") != "FULL_GOLD":
        raise SystemExit(f"{name}: sensitivity analysis is only valid on FULL_GOLD, found {metrics.get('scope')!r}.")
    return {
        "reference": name,
        "reports": metrics["counts"]["reports"],
        "gold_relations": metrics["counts"]["gold_relations"],
        "pred_relations": metrics["counts"]["pred_relations"],
        "tp": rp["tp"],
        "fp": rp["fp"],
        "fn": rp["fn"],
        "precision": rp["precision"],
        "recall": rp["recall"],
        "f1": rp["f1"],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Week 5 v2 sensitivity summary: arbitrated vs A-only vs B-only.")
    ap.add_argument("--arbitrated", type=Path, required=True)
    ap.add_argument("--a-only", type=Path, required=True)
    ap.add_argument("--b-only", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, default=Path("outputs/week5/full-gold-sensitivity-v2"))
    args = ap.parse_args()

    rows = [
        extract("ARBITRATED", read_json(args.arbitrated)),
        extract("A_ONLY", read_json(args.a_only)),
        extract("B_ONLY", read_json(args.b_only)),
    ]

    # Prediction side must be identical across the three evaluations.
    pred_counts = {r["pred_relations"] for r in rows}
    report_counts = {r["reports"] for r in rows}
    if len(pred_counts) != 1 or len(report_counts) != 1:
        raise SystemExit("The three evaluations do not use the same reports/predictions.")

    arb = rows[0]
    for r in rows:
        r["delta_f1_vs_arbitrated"] = round(r["f1"] - arb["f1"], 9)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        args.output_dir / "sensitivity_partial_f1.csv",
        rows,
        [
            "reference", "reports", "gold_relations", "pred_relations",
            "tp", "fp", "fn", "precision", "recall", "f1",
            "delta_f1_vs_arbitrated",
        ],
    )

    out = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "complete": True,
        "metric": "pooled relation Partial F1",
        "official_reference": "ARBITRATED",
        "rows": rows,
        "diagnostic": {
            "b_minus_a_f1": round(rows[2]["f1"] - rows[1]["f1"], 9),
            "interpretation_rule": (
                "If B-only F1 is markedly higher than A-only F1, report it as a possible "
                "annotator/model-family favorability signal; do not replace the arbitrated official result."
            ),
        },
    }
    (args.output_dir / "metrics_week5_sensitivity_v2.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    md = [
        "# Week 5 v2 — sensitivity analysis",
        "",
        "| Reference | Partial P | Partial R | Partial F1 | ΔF1 vs arbitrated |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in rows:
        md.append(
            f"| {r['reference']} | {r['precision']:.4f} | {r['recall']:.4f} | "
            f"{r['f1']:.4f} | {r['delta_f1_vs_arbitrated']:+.4f} |"
        )
    md += [
        "",
        "The arbitrated gold is the official result. A-only and B-only are sensitivity diagnostics.",
    ]
    (args.output_dir / "sensitivity_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(
        "PASS | "
        f"ARBITRATED_F1={rows[0]['f1']:.6f} | "
        f"A_ONLY_F1={rows[1]['f1']:.6f} | "
        f"B_ONLY_F1={rows[2]['f1']:.6f} | "
        f"B_MINUS_A={out['diagnostic']['b_minus_a_f1']:.6f}"
    )
    print(f"RESULTS: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
