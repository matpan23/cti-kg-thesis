from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path


PATCH_VERSION = "week4b-v2-step2-v1-20261116"

DEFAULT_INPUT = Path(
    "outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv"
)
DEFAULT_OUTPUT_DIR = Path(
    "outputs/week4/week4b/week4b-v2-step2"
)
DEFAULT_CONFIG = Path("configs/week4b_v2_step2.json")


def normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def identity_fallback(raw: str) -> str:
    """Conservative fallback for a parser-empty norm_key.

    No semantic merge is attempted: the raw predicate itself becomes the key.
    """
    s = normalize_spaces((raw or "").replace("_", " ").lower())
    return f"raw::{s}" if s else "raw::<empty>"


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_config(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def aggregate_norm_keys(rows: list[dict]) -> tuple[list[dict], dict]:
    groups: dict[str, dict] = {}
    empty_raw_predicates = 0
    empty_assertions = 0
    total_assertions = 0

    for row in rows:
        try:
            n_assertions = int(row["n_assertions"])
        except Exception as exc:
            raise SystemExit(
                f"Invalid n_assertions for predicate {row.get('predicate_raw')!r}: "
                f"{row.get('n_assertions')!r}"
            ) from exc

        if n_assertions < 0:
            raise SystemExit("n_assertions cannot be negative.")

        total_assertions += n_assertions
        raw = normalize_spaces(row.get("predicate_raw", ""))
        original_key = normalize_spaces(row.get("norm_key", ""))

        if original_key:
            key = original_key
            fallback = False
        else:
            key = identity_fallback(raw)
            fallback = True
            empty_raw_predicates += 1
            empty_assertions += n_assertions

        g = groups.setdefault(
            key,
            {
                "norm_key": key,
                "n_assertions": 0,
                "n_raw_predicates": 0,
                "raw_variants": [],
                "fallback_identity_key": False,
                "weighted_forward": 0,
                "weighted_inverse": 0,
                "weighted_positive": 0,
                "weighted_negated": 0,
                "weighted_asserted_status": 0,
                "weighted_hedged": 0,
                "weighted_asserted_modality": 0,
                "weighted_attempted": 0,
            },
        )

        g["n_assertions"] += n_assertions
        g["n_raw_predicates"] += 1
        g["raw_variants"].append(raw)
        g["fallback_identity_key"] = g["fallback_identity_key"] or fallback

        direction = normalize_spaces(row.get("direction", "")).lower()
        polarity = normalize_spaces(row.get("polarity", "")).lower()
        status = normalize_spaces(row.get("status", "")).lower()
        modality = normalize_spaces(row.get("modality", "")).lower()

        if direction == "inverse":
            g["weighted_inverse"] += n_assertions
        else:
            g["weighted_forward"] += n_assertions

        if polarity == "negated":
            g["weighted_negated"] += n_assertions
        else:
            g["weighted_positive"] += n_assertions

        if status == "hedged":
            g["weighted_hedged"] += n_assertions
        else:
            g["weighted_asserted_status"] += n_assertions

        if modality == "attempted":
            g["weighted_attempted"] += n_assertions
        else:
            g["weighted_asserted_modality"] += n_assertions

    aggregated = []
    for g in groups.values():
        g["raw_variants"] = " || ".join(sorted(set(g["raw_variants"]), key=str.lower))
        aggregated.append(g)

    aggregated.sort(
        key=lambda r: (-int(r["n_assertions"]), str(r["norm_key"]).lower())
    )

    diagnostics = {
        "total_assertions": total_assertions,
        "n_input_raw_predicates": len(rows),
        "n_norm_keys_after_fallback": len(aggregated),
        "empty_norm_key_raw_predicates": empty_raw_predicates,
        "empty_norm_key_assertions": empty_assertions,
    }
    return aggregated, diagnostics


def add_coverage(rows: list[dict], total_assertions: int) -> list[dict]:
    cumulative = 0
    out = []
    for rank, row in enumerate(rows, start=1):
        cumulative += int(row["n_assertions"])
        item = dict(row)
        item["rank"] = rank
        item["cumulative_assertions"] = cumulative
        item["coverage"] = (
            cumulative / total_assertions if total_assertions else 0.0
        )
        out.append(item)
    return out


def select_head(
    coverage_rows: list[dict],
    target_coverage: float,
    max_keys: int,
) -> tuple[list[dict], dict]:
    if not 0 < target_coverage <= 1:
        raise ValueError("target_coverage must be in (0, 1].")
    if max_keys < 1:
        raise ValueError("max_keys must be >= 1.")

    needed = None
    for row in coverage_rows:
        if float(row["coverage"]) >= target_coverage:
            needed = int(row["rank"])
            break

    if needed is None:
        needed = len(coverage_rows)

    selected_count = min(needed, max_keys, len(coverage_rows))
    selected = [dict(r) for r in coverage_rows[:selected_count]]
    selected_coverage = (
        float(selected[-1]["coverage"]) if selected else 0.0
    )

    metrics = {
        "target_coverage": target_coverage,
        "max_keys": max_keys,
        "keys_needed_for_target_without_cap": needed,
        "selected_keys": selected_count,
        "selected_coverage": selected_coverage,
        "target_reached_with_cap": selected_coverage >= target_coverage,
        "cap_binding": needed > max_keys,
    }
    return selected, metrics


def _esc(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_coverage_svg(
    path: Path,
    rows: list[dict],
    target_coverage: float,
    selected_keys: int,
    width: int = 1000,
    height: int = 620,
) -> None:
    """Write a dependency-free SVG coverage curve suitable for thesis use."""
    path.parent.mkdir(parents=True, exist_ok=True)

    margin_left = 90
    margin_right = 40
    margin_top = 45
    margin_bottom = 80
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom

    max_rank = max(1, len(rows))

    def x(rank: int) -> float:
        return margin_left + (rank - 1) / max(1, max_rank - 1) * plot_w

    def y(cov: float) -> float:
        return margin_top + (1.0 - cov) * plot_h

    points = " ".join(
        f"{x(int(r['rank'])):.2f},{y(float(r['coverage'])):.2f}"
        for r in rows
    )

    target_y = y(target_coverage)
    selected_x = x(max(1, selected_keys))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="white"/>',
        f'<text x="{width/2}" y="28" text-anchor="middle" '
        f'font-family="Arial" font-size="20">Week4b v2 — cumulative assertion coverage</text>',
    ]

    # Horizontal grid / y labels.
    for pct in [0, 20, 40, 60, 80, 85, 90, 100]:
        cov = pct / 100
        yy = y(cov)
        dash = ' stroke-dasharray="6,6"' if pct == 85 else ""
        parts.append(
            f'<line x1="{margin_left}" y1="{yy:.2f}" x2="{width-margin_right}" '
            f'y2="{yy:.2f}" stroke="#cccccc"{dash}/>'
        )
        parts.append(
            f'<text x="{margin_left-12}" y="{yy+5:.2f}" text-anchor="end" '
            f'font-family="Arial" font-size="13">{pct}%</text>'
        )

    # Axes.
    parts.append(
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" '
        f'y2="{height-margin_bottom}" stroke="black"/>'
    )
    parts.append(
        f'<line x1="{margin_left}" y1="{height-margin_bottom}" '
        f'x2="{width-margin_right}" y2="{height-margin_bottom}" stroke="black"/>'
    )

    # Curve.
    if points:
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="black" stroke-width="2"/>'
        )

    # Target and selected cutoff.
    parts.append(
        f'<line x1="{margin_left}" y1="{target_y:.2f}" x2="{width-margin_right}" '
        f'y2="{target_y:.2f}" stroke="black" stroke-dasharray="6,6"/>'
    )
    parts.append(
        f'<text x="{width-margin_right-5}" y="{target_y-8:.2f}" text-anchor="end" '
        f'font-family="Arial" font-size="13">target {target_coverage*100:.1f}%</text>'
    )
    if selected_keys:
        parts.append(
            f'<line x1="{selected_x:.2f}" y1="{margin_top}" '
            f'x2="{selected_x:.2f}" y2="{height-margin_bottom}" '
            f'stroke="black" stroke-dasharray="3,5"/>'
        )
        parts.append(
            f'<text x="{selected_x+6:.2f}" y="{margin_top+18}" '
            f'font-family="Arial" font-size="13">selected = {selected_keys}</text>'
        )

    # Labels.
    parts.append(
        f'<text x="{width/2}" y="{height-22}" text-anchor="middle" '
        f'font-family="Arial" font-size="15">Number of normalized predicate keys</text>'
    )
    parts.append(
        f'<text transform="translate(22 {height/2}) rotate(-90)" '
        f'text-anchor="middle" font-family="Arial" font-size="15">'
        f'Cumulative share of ENTITY_RELATION assertions</text>'
    )
    parts.append("</svg>")

    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Week4b v2 Step 2: select the high-frequency head by cumulative coverage."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    config = read_config(args.config)
    target_coverage = float(config.get("target_coverage", 0.85))
    max_keys = int(config.get("max_keys", 400))
    seed = int(config.get("seed", 42))

    raw_rows = read_csv(args.input)
    aggregated, diagnostics = aggregate_norm_keys(raw_rows)

    if diagnostics["total_assertions"] <= 0:
        raise SystemExit("No assertions found in input.")

    coverage_rows = add_coverage(
        aggregated,
        diagnostics["total_assertions"],
    )
    selected, selection = select_head(
        coverage_rows,
        target_coverage=target_coverage,
        max_keys=max_keys,
    )

    print(
        "PASS | "
        f"assertions={diagnostics['total_assertions']} | "
        f"raw predicates={diagnostics['n_input_raw_predicates']} | "
        f"norm keys={diagnostics['n_norm_keys_after_fallback']} | "
        f"keys for 85%={selection['keys_needed_for_target_without_cap']} | "
        f"selected={selection['selected_keys']} | "
        f"coverage={selection['selected_coverage']:.6f}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")
    print(
        "EMPTY NORM FALLBACK | "
        f"raw predicates={diagnostics['empty_norm_key_raw_predicates']} | "
        f"assertions={diagnostics['empty_norm_key_assertions']}"
    )
    print(
        "CAP STATUS | "
        f"binding={selection['cap_binding']} | "
        f"target_reached={selection['target_reached_with_cap']}"
    )

    if args.check_only:
        print("CHECK_ONLY: no output files written.")
        return 0

    args.output_dir.mkdir(parents=True, exist_ok=True)

    coverage_fields = [
        "rank",
        "norm_key",
        "n_assertions",
        "n_raw_predicates",
        "raw_variants",
        "fallback_identity_key",
        "weighted_forward",
        "weighted_inverse",
        "weighted_positive",
        "weighted_negated",
        "weighted_asserted_status",
        "weighted_hedged",
        "weighted_asserted_modality",
        "weighted_attempted",
        "cumulative_assertions",
        "coverage",
    ]
    write_csv(
        args.output_dir / "coverage_by_norm_key.csv",
        coverage_rows,
        coverage_fields,
    )
    write_csv(
        args.output_dir / "head_norm_keys.csv",
        selected,
        coverage_fields,
    )

    metrics = {
        "protocol_version": "week4b-v2-step2",
        "patch_version": PATCH_VERSION,
        "scope": "ENTITY_RELATION_ONLY",
        "seed": seed,
        "input": str(args.input),
        "diagnostics": diagnostics,
        "selection": selection,
        "tail": {
            "n_keys": diagnostics["n_norm_keys_after_fallback"] - selection["selected_keys"],
            "n_assertions": diagnostics["total_assertions"]
            - (selected[-1]["cumulative_assertions"] if selected else 0),
            "coverage": 1.0 - selection["selected_coverage"],
        },
    }
    (args.output_dir / "metrics_step2.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    run_config = {
        "protocol_version": "week4b-v2-step2",
        "patch_version": PATCH_VERSION,
        "seed": seed,
        "target_coverage": target_coverage,
        "max_keys": max_keys,
        "input": str(args.input),
        "outputs": [
            "coverage_by_norm_key.csv",
            "head_norm_keys.csv",
            "coverage_curve.svg",
            "metrics_step2.json",
            "run_config.json",
        ],
    }
    (args.output_dir / "run_config.json").write_text(
        json.dumps(run_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    write_coverage_svg(
        args.output_dir / "coverage_curve.svg",
        coverage_rows,
        target_coverage=target_coverage,
        selected_keys=selection["selected_keys"],
    )

    print(f"RESULTS: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
