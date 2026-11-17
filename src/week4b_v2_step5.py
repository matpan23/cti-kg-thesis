from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

PATCH_VERSION = "week4b-v2-step5-v1-20261117"
PROTOCOL_VERSION = "week4b-v2-step5"
DEFAULT_CONFIG = Path("configs/week4b_v2_step5.json")


def s(v: Any) -> str:
    return str(v or "").strip()


def as_int(v: Any, label: str) -> int:
    try:
        return int(str(v).strip())
    except Exception as e:
        raise SystemExit(f"Invalid integer for {label}: {v!r}") from e


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"Config not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def effective_norm_key(raw: str, norm_key: str) -> str:
    """Mirror the Step 2/4 tail fallback for an empty normalized key."""
    nk = s(norm_key)
    return nk if nk else f"raw::{s(raw)}"


def pct(x: float) -> float:
    return round(100.0 * x, 6)


def ratio(a: int, b: int) -> float:
    if b <= 0:
        raise SystemExit("Cannot compute compression ratio with zero output units.")
    return round(a / b, 9)


def coverage_stats(groups: list[dict[str, Any]], total_assertions: int, thresholds: list[float]) -> dict[str, Any]:
    ordered = sorted(
        groups,
        key=lambda r: (-int(r["n_assertions"]), str(r["label"]))
    )
    result: dict[str, Any] = {}
    cumulative = 0
    threshold_idx = 0
    thresholds_sorted = sorted(thresholds)
    curve: list[dict[str, Any]] = []

    for rank, row in enumerate(ordered, start=1):
        cumulative += int(row["n_assertions"])
        share = cumulative / total_assertions
        curve.append({
            "rank": rank,
            "label": row["label"],
            "n_assertions": int(row["n_assertions"]),
            "n_members": int(row["n_members"]),
            "cumulative_assertions": cumulative,
            "cumulative_share": round(share, 9),
        })
        while threshold_idx < len(thresholds_sorted) and share >= thresholds_sorted[threshold_idx]:
            t = thresholds_sorted[threshold_idx]
            key = f"cover_{int(round(t * 100))}_pct"
            result[key] = {
                "n_units": rank,
                "cumulative_assertions": cumulative,
                "cumulative_share": round(share, 9),
            }
            threshold_idx += 1

    if cumulative != total_assertions:
        raise SystemExit(
            f"Coverage sum mismatch: {cumulative} != total assertions {total_assertions}"
        )
    return {"thresholds": result, "curve": curve}


def group_raw(norm_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    by: dict[str, int] = defaultdict(int)
    for r in norm_rows:
        by[s(r["predicate_raw"])] += as_int(r["n_assertions"], "predicate_normalized.n_assertions")
    return [{"label": k, "n_assertions": v, "n_members": 1} for k, v in by.items()]


def group_normalized(norm_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    assertions: dict[str, int] = defaultdict(int)
    members: dict[str, set[str]] = defaultdict(set)
    for r in norm_rows:
        raw = s(r["predicate_raw"])
        key = effective_norm_key(raw, r.get("norm_key", ""))
        assertions[key] += as_int(r["n_assertions"], "predicate_normalized.n_assertions")
        members[key].add(raw)
    return [
        {"label": key, "n_assertions": assertions[key], "n_members": len(members[key])}
        for key in assertions
    ]


def group_canonical(mapping_rows: list[dict[str, str]], member_unit: str) -> list[dict[str, Any]]:
    assertions: dict[str, int] = defaultdict(int)
    names: dict[str, str] = {}
    raw_members: dict[str, set[str]] = defaultdict(set)
    norm_members: dict[str, set[str]] = defaultdict(set)

    for r in mapping_rows:
        cid = s(r["canonical_id"])
        raw = s(r["predicate_raw"])
        nk = effective_norm_key(raw, r.get("norm_key", ""))
        assertions[cid] += as_int(r["n_assertions"], "raw_to_canonical.n_assertions")
        names[cid] = s(r["canonical_name"])
        raw_members[cid].add(raw)
        norm_members[cid].add(nk)

    groups = []
    for cid in assertions:
        if member_unit == "normalized_keys":
            n_members = len(norm_members[cid])
        elif member_unit == "raw_predicates":
            n_members = len(raw_members[cid])
        else:
            raise ValueError(member_unit)
        groups.append({
            "label": cid,
            "canonical_name": names[cid],
            "n_assertions": assertions[cid],
            "n_members": n_members,
        })
    return groups


def validate_inputs(
    norm_rows: list[dict[str, str]],
    reg_rows: list[dict[str, str]],
    map_rows: list[dict[str, str]],
    expected: dict[str, int],
) -> dict[str, Any]:
    required_norm = {"predicate_raw", "norm_key", "n_assertions"}
    required_reg = {"canonical_id", "name", "n_members", "n_assertions_covered", "scope", "member_norm_keys"}
    required_map = {"predicate_raw", "norm_key", "canonical_id", "canonical_name", "n_assertions", "scope"}

    for name, rows, required in [
        ("predicate_normalized", norm_rows, required_norm),
        ("canonical_register", reg_rows, required_reg),
        ("raw_to_canonical", map_rows, required_map),
    ]:
        if not rows:
            raise SystemExit(f"{name} is empty")
        missing = required - set(rows[0])
        if missing:
            raise SystemExit(f"{name} missing columns: {sorted(missing)}")

    if len(norm_rows) != expected["raw_mapping_rows"]:
        raise SystemExit(f"predicate_normalized row count {len(norm_rows)} != expected {expected['raw_mapping_rows']}")
    if len(map_rows) != expected["raw_mapping_rows"]:
        raise SystemExit(f"raw_to_canonical row count {len(map_rows)} != expected {expected['raw_mapping_rows']}")
    if len(reg_rows) != expected["canonical_rows"]:
        raise SystemExit(f"canonical register row count {len(reg_rows)} != expected {expected['canonical_rows']}")

    norm_by_raw = {s(r["predicate_raw"]): r for r in norm_rows}
    map_by_raw = {s(r["predicate_raw"]): r for r in map_rows}
    if len(norm_by_raw) != len(norm_rows):
        raise SystemExit("predicate_normalized contains duplicate predicate_raw values")
    if len(map_by_raw) != len(map_rows):
        raise SystemExit("raw_to_canonical contains duplicate predicate_raw values")
    if set(norm_by_raw) != set(map_by_raw):
        raise SystemExit("predicate_raw universe differs between normalized input and validated mapping")

    total_norm = 0
    total_map = 0
    for raw, nr in norm_by_raw.items():
        mr = map_by_raw[raw]
        na = as_int(nr["n_assertions"], f"{raw}.normalized.n_assertions")
        ma = as_int(mr["n_assertions"], f"{raw}.mapping.n_assertions")
        total_norm += na
        total_map += ma
        if na != ma:
            raise SystemExit(f"Assertion-count mismatch for raw predicate {raw!r}: {na} != {ma}")
        expected_nk = effective_norm_key(raw, nr.get("norm_key", ""))
        actual_nk = effective_norm_key(raw, mr.get("norm_key", ""))
        if expected_nk != actual_nk:
            raise SystemExit(
                f"Normalized-key mismatch for {raw!r}: {expected_nk!r} != {actual_nk!r}"
            )

    if total_norm != expected["total_assertions"] or total_map != expected["total_assertions"]:
        raise SystemExit(
            f"Total assertion mismatch: normalized={total_norm}, mapping={total_map}, "
            f"expected={expected['total_assertions']}"
        )

    reg_by_id = {s(r["canonical_id"]): r for r in reg_rows}
    if len(reg_by_id) != len(reg_rows):
        raise SystemExit("canonical_register contains duplicate canonical_id values")

    map_assertions: dict[str, int] = defaultdict(int)
    for r in map_rows:
        cid = s(r["canonical_id"])
        if cid not in reg_by_id:
            raise SystemExit(f"Mapping references missing canonical_id: {cid}")
        if s(r["canonical_name"]) != s(reg_by_id[cid]["name"]):
            raise SystemExit(
                f"canonical_name mismatch for {cid}: mapping={r['canonical_name']!r}, "
                f"register={reg_by_id[cid]['name']!r}"
            )
        map_assertions[cid] += as_int(r["n_assertions"], "mapping.n_assertions")

    for cid, rr in reg_by_id.items():
        declared = as_int(rr["n_assertions_covered"], f"{cid}.n_assertions_covered")
        actual = map_assertions.get(cid, 0)
        if declared != actual:
            raise SystemExit(
                f"Canonical assertion mismatch for {cid}: register={declared}, mapping={actual}"
            )

    duplicate_name_groups: dict[str, list[str]] = defaultdict(list)
    for r in reg_rows:
        duplicate_name_groups[s(r["name"])].append(s(r["canonical_id"]))
    duplicate_names = {
        name: ids for name, ids in duplicate_name_groups.items() if len(ids) > 1
    }

    return {
        "total_assertions": total_norm,
        "duplicate_canonical_names": duplicate_names,
    }


def level_metrics(
    level_name: str,
    input_units: int,
    groups: list[dict[str, Any]],
    total_assertions: int,
    member_unit: str,
    thresholds: list[float],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    output_units = len(groups)
    shared = [r for r in groups if int(r["n_members"]) >= 2]
    shared_assertions = sum(int(r["n_assertions"]) for r in shared)
    coverage = coverage_stats(groups, total_assertions, thresholds)
    metric = {
        "level": level_name,
        "input_distinct_units": input_units,
        "output_distinct_units": output_units,
        "compression_ratio": ratio(input_units, output_units),
        "distinct_reduction": input_units - output_units,
        "distinct_reduction_pct": pct((input_units - output_units) / input_units),
        "shared_member_unit": member_unit,
        "shared_units_min_2_members": len(shared),
        "assertions_on_shared_units": shared_assertions,
        "assertion_share_on_shared_units": round(shared_assertions / total_assertions, 9),
        "assertion_share_on_shared_units_pct": pct(shared_assertions / total_assertions),
        **coverage["thresholds"],
    }
    for row in coverage["curve"]:
        row["level"] = level_name
    return metric, coverage["curve"]


def render_report(metrics: dict[str, Any]) -> str:
    a = metrics["levels"]["normalization_only"]
    b = metrics["levels"]["canonicalization_increment"]
    c = metrics["levels"]["total_raw_to_canonical"]
    dup = metrics["quality_checks"]["duplicate_canonical_names"]
    return f"""# Week4b v2 — Step 5 metrics

Protocol: `{metrics['protocol_version']}`  
Patch: `{metrics['patch_version']}`

## Universe

- Entity-relation assertions: **{metrics['universe']['total_assertions']:,}**
- Distinct raw predicates: **{metrics['universe']['raw_predicates']:,}**
- Effective normalized keys: **{metrics['universe']['normalized_keys']:,}**
- Validated canonical IDs: **{metrics['universe']['canonical_ids']:,}**

## Three levels

| Level | Input | Output | Compression | Reduction | Assertions on shared units | 80% coverage | 90% coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| Normalization only | {a['input_distinct_units']:,} | {a['output_distinct_units']:,} | {a['compression_ratio']:.3f}x | {a['distinct_reduction_pct']:.2f}% | {a['assertion_share_on_shared_units_pct']:.2f}% | {a['cover_80_pct']['n_units']:,} | {a['cover_90_pct']['n_units']:,} |
| Canonicalization increment | {b['input_distinct_units']:,} | {b['output_distinct_units']:,} | {b['compression_ratio']:.3f}x | {b['distinct_reduction_pct']:.2f}% | {b['assertion_share_on_shared_units_pct']:.2f}% | {b['cover_80_pct']['n_units']:,} | {b['cover_90_pct']['n_units']:,} |
| Total raw → canonical | {c['input_distinct_units']:,} | {c['output_distinct_units']:,} | {c['compression_ratio']:.3f}x | {c['distinct_reduction_pct']:.2f}% | {c['assertion_share_on_shared_units_pct']:.2f}% | {c['cover_80_pct']['n_units']:,} | {c['cover_90_pct']['n_units']:,} |

### Operationalization of "shared"

- **Normalization only:** a normalized key is shared when it contains at least 2 distinct raw predicates.
- **Canonicalization increment:** a canonical ID is shared when it contains at least 2 distinct normalized keys.
- **Total raw → canonical:** a canonical ID is shared when at least 2 distinct raw predicates map to it.

This keeps the three levels comparable without conflating deterministic normalization
with LLM canonicalization.

## Interpretation

Deterministic normalization contributes the large majority of distinct-string
compression: {a['input_distinct_units']:,} → {a['output_distinct_units']:,}.
The validated EDC canonicalization then reduces {b['input_distinct_units']:,}
normalized keys to {b['output_distinct_units']:,} canonical IDs. The total
raw-to-canonical compression is **{c['compression_ratio']:.3f}x**.

After the final validated mapping, **{c['assertion_share_on_shared_units_pct']:.2f}%**
of assertions land on a canonical ID shared by at least two raw predicate strings.
The most frequent **{c['cover_80_pct']['n_units']:,}** canonical IDs cover at least 80%
of all assertions, and **{c['cover_90_pct']['n_units']:,}** cover at least 90%.

## QA notes

Canonical identity is `canonical_id`, not the human-readable `name`.
Duplicate canonical names are therefore warnings, not identity collisions.

Duplicate names observed: {json.dumps(dup, ensure_ascii=False)}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Week4b v2 Step 5 canonicalization metrics.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--predicate-normalized", type=Path)
    ap.add_argument("--canonical-register", type=Path)
    ap.add_argument("--raw-to-canonical", type=Path)
    ap.add_argument("--output-dir", type=Path)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    cfg = load_json(args.config)
    paths = cfg["paths"]
    p_norm = args.predicate_normalized or Path(paths["predicate_normalized"])
    p_reg = args.canonical_register or Path(paths["canonical_register"])
    p_map = args.raw_to_canonical or Path(paths["raw_to_canonical"])
    out_dir = args.output_dir or Path(paths["output_dir"])

    norm_rows = read_csv(p_norm)
    reg_rows = read_csv(p_reg)
    map_rows = read_csv(p_map)

    qc = validate_inputs(norm_rows, reg_rows, map_rows, cfg["expected"])
    total_assertions = qc["total_assertions"]

    raw_groups = group_raw(norm_rows)
    normalized_groups = group_normalized(norm_rows)
    canonical_by_norm = group_canonical(map_rows, "normalized_keys")
    canonical_by_raw = group_canonical(map_rows, "raw_predicates")

    raw_n = len(raw_groups)
    norm_n = len(normalized_groups)
    canon_n = len(canonical_by_norm)

    if raw_n != cfg["expected"]["raw_predicates"]:
        raise SystemExit(f"Distinct raw predicates {raw_n} != expected {cfg['expected']['raw_predicates']}")
    if norm_n != cfg["expected"]["normalized_keys"]:
        raise SystemExit(f"Normalized keys {norm_n} != expected {cfg['expected']['normalized_keys']}")
    if canon_n != cfg["expected"]["canonical_rows"]:
        raise SystemExit(f"Canonical IDs {canon_n} != expected {cfg['expected']['canonical_rows']}")

    thresholds = [float(x) for x in cfg["coverage_thresholds"]]

    level_a, curve_a = level_metrics(
        "normalization_only",
        raw_n,
        normalized_groups,
        total_assertions,
        "raw_predicates_per_normalized_key",
        thresholds,
    )
    level_b, curve_b = level_metrics(
        "canonicalization_increment",
        norm_n,
        canonical_by_norm,
        total_assertions,
        "normalized_keys_per_canonical_id",
        thresholds,
    )
    level_c, curve_c = level_metrics(
        "total_raw_to_canonical",
        raw_n,
        canonical_by_raw,
        total_assertions,
        "raw_predicates_per_canonical_id",
        thresholds,
    )

    raw_baseline_cov = coverage_stats(raw_groups, total_assertions, thresholds)["thresholds"]

    scopes: dict[str, int] = defaultdict(int)
    for r in reg_rows:
        scopes[s(r["scope"])] += 1

    metrics = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "complete": True,
        "universe": {
            "total_assertions": total_assertions,
            "raw_predicates": raw_n,
            "normalized_keys": norm_n,
            "canonical_ids": canon_n,
            "canonical_scopes": dict(sorted(scopes.items())),
        },
        "levels": {
            "normalization_only": level_a,
            "canonicalization_increment": level_b,
            "total_raw_to_canonical": level_c,
        },
        "raw_baseline_distribution": raw_baseline_cov,
        "quality_checks": {
            "raw_mapping_rows": len(map_rows),
            "canonical_register_rows": len(reg_rows),
            "predicate_raw_universe_exact_match": True,
            "assertion_counts_exact_match": True,
            "all_mapping_canonical_ids_exist": True,
            "register_mapping_assertion_totals_exact_match": True,
            "canonical_identity_field": "canonical_id",
            "duplicate_canonical_names": qc["duplicate_canonical_names"],
        },
        "definitions": {
            "compression_ratio": "input distinct units / output distinct units",
            "normalization_shared": "normalized key has >=2 distinct raw predicates",
            "canonicalization_shared": "canonical ID has >=2 distinct normalized keys",
            "total_shared": "canonical ID has >=2 distinct raw predicates",
            "coverage": "minimum number of units, sorted by assertion count descending, whose cumulative assertions reach the threshold",
        },
    }

    print(
        "PASS | "
        f"assertions={total_assertions} | raw={raw_n} | norm={norm_n} | canon={canon_n}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")
    print(
        "METRICS | "
        f"normalization={level_a['compression_ratio']:.6f}x | "
        f"canonicalization={level_b['compression_ratio']:.6f}x | "
        f"total={level_c['compression_ratio']:.6f}x"
    )
    print(
        "COVERAGE FINAL | "
        f"shared_raw_assertions={level_c['assertion_share_on_shared_units_pct']:.4f}% | "
        f"80%={level_c['cover_80_pct']['n_units']} canonicals | "
        f"90%={level_c['cover_90_pct']['n_units']} canonicals"
    )

    if args.check_only:
        print("CHECK_ONLY: all inputs validated; no output files written.")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics_v2.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    curve_rows = []
    for row in curve_a + curve_b + curve_c:
        curve_rows.append(row)
    write_csv(
        out_dir / "coverage_curve_step5.csv",
        curve_rows,
        [
            "level", "rank", "label", "n_assertions", "n_members",
            "cumulative_assertions", "cumulative_share"
        ],
    )

    (out_dir / "step5_summary.md").write_text(render_report(metrics), encoding="utf-8")

    run_config = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "inputs": {
            "predicate_normalized": str(p_norm),
            "canonical_register": str(p_reg),
            "raw_to_canonical": str(p_map),
        },
        "output_dir": str(out_dir),
        "coverage_thresholds": thresholds,
    }
    (out_dir / "run_config.json").write_text(
        json.dumps(run_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"RESULTS: {out_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
