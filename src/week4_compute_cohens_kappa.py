#!/usr/bin/env python3
"""
Deterministic Cohen's kappa calculator for Week 4 annotation files.

Supports:
- single JSON file
- directory containing JSON annotation files
- ZIP containing JSON annotation files

Default schema:
- report identifier: report_id
- candidate array: mentions
- candidate identifier: candidate_id
- decision field: decision
- allowed decisions: PRESENT / ABSENT

The script matches reports by report_id and candidates by candidate_id.
It computes per-report statistics and a pooled candidate-level Cohen's kappa.
No fuzzy matching is performed.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ALLOWED = {"PRESENT", "ABSENT"}


@dataclass(frozen=True)
class AnnotationDoc:
    source: str
    report_id: str
    universe_hash: str | None
    decisions: dict[str, str]


def load_json_bytes(raw: bytes, source: str) -> dict[str, Any]:
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except Exception as exc:
        raise ValueError(f"{source}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{source}: top-level JSON must be an object")
    return data


def extract_doc(data: dict[str, Any], source: str, args) -> AnnotationDoc:
    if args.report_field not in data:
        raise ValueError(f"{source}: missing top-level field '{args.report_field}'")
    report_id = str(data[args.report_field])

    arr = data.get(args.array_field)
    if not isinstance(arr, list):
        raise ValueError(f"{source}: field '{args.array_field}' must be a list")

    decisions: dict[str, str] = {}
    for idx, item in enumerate(arr):
        if not isinstance(item, dict):
            raise ValueError(f"{source}: {args.array_field}[{idx}] is not an object")
        if args.id_field not in item:
            raise ValueError(f"{source}: {args.array_field}[{idx}] missing '{args.id_field}'")
        if args.decision_field not in item:
            raise ValueError(f"{source}: {args.array_field}[{idx}] missing '{args.decision_field}'")

        cid = str(item[args.id_field])
        decision = str(item[args.decision_field]).upper()

        if cid in decisions:
            raise ValueError(f"{source}: duplicate candidate id '{cid}'")
        if decision not in ALLOWED:
            raise ValueError(
                f"{source}: candidate '{cid}' has invalid decision '{decision}'. "
                "Only PRESENT/ABSENT are accepted; UNREVIEWED is not allowed."
            )
        decisions[cid] = decision

    universe_hash = data.get(args.universe_hash_field)
    if universe_hash is not None:
        universe_hash = str(universe_hash)

    return AnnotationDoc(source, report_id, universe_hash, decisions)


def read_source(path: Path, args) -> list[AnnotationDoc]:
    docs: list[AnnotationDoc] = []

    def maybe_add(data: dict[str, Any], source: str) -> None:
        if args.array_field not in data:
            return
        docs.append(extract_doc(data, source, args))

    if path.is_file() and path.suffix.lower() == ".json":
        docs.append(extract_doc(load_json_bytes(path.read_bytes(), str(path)), str(path), args))

    elif path.is_file() and path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, "r") as z:
            for name in sorted(z.namelist()):
                if name.lower().endswith(".json") and not name.endswith("/"):
                    data = load_json_bytes(z.read(name), f"{path}!{name}")
                    maybe_add(data, f"{path}!{name}")

    elif path.is_dir():
        for p in sorted(path.rglob("*.json")):
            maybe_add(load_json_bytes(p.read_bytes(), str(p)), str(p))

    else:
        raise ValueError(f"Unsupported input '{path}'. Use a JSON file, directory, or ZIP.")

    if not docs:
        raise ValueError(
            f"No usable annotation documents found in '{path}' "
            f"(expected top-level array field '{args.array_field}')."
        )

    seen: dict[str, str] = {}
    for d in docs:
        if d.report_id in seen:
            raise ValueError(
                f"Duplicate report_id '{d.report_id}' in input '{path}': "
                f"{seen[d.report_id]} and {d.source}"
            )
        seen[d.report_id] = d.source
    return docs


def confusion(a: dict[str, str], b: dict[str, str]) -> dict[str, int]:
    if set(a) != set(b):
        only_a = sorted(set(a) - set(b))
        only_b = sorted(set(b) - set(a))
        raise ValueError(
            "Candidate ID sets differ. "
            f"Only in A: {only_a[:10]}{' ...' if len(only_a) > 10 else ''}; "
            f"Only in B: {only_b[:10]}{' ...' if len(only_b) > 10 else ''}"
        )

    c = Counter((a[cid], b[cid]) for cid in sorted(a))
    return {
        "n11": c[("PRESENT", "PRESENT")],
        "n10": c[("PRESENT", "ABSENT")],
        "n01": c[("ABSENT", "PRESENT")],
        "n00": c[("ABSENT", "ABSENT")],
    }


def metrics(counts: dict[str, int]) -> dict[str, Any]:
    n11, n10, n01, n00 = counts["n11"], counts["n10"], counts["n01"], counts["n00"]
    n = n11 + n10 + n01 + n00
    if n == 0:
        raise ValueError("Cannot calculate statistics with zero candidates.")

    po = (n11 + n00) / n
    p_a = (n11 + n10) / n
    p_b = (n11 + n01) / n
    pe = p_a * p_b + (1 - p_a) * (1 - p_b)
    kappa = None if math.isclose(pe, 1.0, abs_tol=1e-15) else (po - pe) / (1 - pe)

    dice_den = 2 * n11 + n10 + n01
    jacc_den = n11 + n10 + n01

    return {
        "N": n,
        **counts,
        "observed_agreement": po,
        "expected_agreement": pe,
        "A_present_rate": p_a,
        "B_present_rate": p_b,
        "kappa": kappa,
        "positive_dice": None if dice_den == 0 else (2 * n11) / dice_den,
        "positive_jaccard": None if jacc_den == 0 else n11 / jacc_den,
        "raw_agreement_count": n11 + n00,
        "disagreement_count": n10 + n01,
    }


def fmt(x: Any) -> str:
    if x is None:
        return "undefined"
    if isinstance(x, float):
        return f"{x:.6f}"
    return str(x)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic pooled Cohen's kappa for Week 4 annotation files.")
    ap.add_argument("--a", required=True, help="Annotator A: JSON file, directory, or ZIP")
    ap.add_argument("--b", required=True, help="Annotator B: JSON file, directory, or ZIP")
    ap.add_argument("--out-dir", default="outputs/week4/iaa", help="Output directory")
    ap.add_argument("--gate", type=float, default=0.70, help="Kappa pass threshold")
    ap.add_argument("--report-field", default="report_id")
    ap.add_argument("--array-field", default="mentions")
    ap.add_argument("--id-field", default="candidate_id")
    ap.add_argument("--decision-field", default="decision")
    ap.add_argument("--universe-hash-field", default="entity_candidate_universe_sha256")
    args = ap.parse_args()

    try:
        docs_a = read_source(Path(args.a), args)
        docs_b = read_source(Path(args.b), args)
        map_a = {d.report_id: d for d in docs_a}
        map_b = {d.report_id: d for d in docs_b}

        if set(map_a) != set(map_b):
            raise ValueError(
                f"Report sets differ. Only in A: {sorted(set(map_a)-set(map_b))}; "
                f"Only in B: {sorted(set(map_b)-set(map_a))}"
            )

        pooled_counts = Counter({"n11": 0, "n10": 0, "n01": 0, "n00": 0})
        per_report: dict[str, Any] = {}

        for report_id in sorted(map_a):
            da, db = map_a[report_id], map_b[report_id]
            if da.universe_hash and db.universe_hash and da.universe_hash != db.universe_hash:
                raise ValueError(
                    f"{report_id}: candidate universe hash mismatch:\n"
                    f"  A: {da.universe_hash}\n  B: {db.universe_hash}"
                )

            c = confusion(da.decisions, db.decisions)
            pooled_counts.update(c)
            per_report[report_id] = {
                "source_A": da.source,
                "source_B": db.source,
                "candidate_universe_sha256_A": da.universe_hash,
                "candidate_universe_sha256_B": db.universe_hash,
                **metrics(c),
            }

        pooled = metrics(dict(pooled_counts))
        gate_status = "UNDEFINED" if pooled["kappa"] is None else ("PASS" if pooled["kappa"] >= args.gate else "FAIL")

        result = {
            "status": "WEEK4_COHENS_KAPPA_COMPLETE",
            "method": "exact candidate_id matching; no fuzzy alignment",
            "gate_threshold": args.gate,
            "gate_status": gate_status,
            "reports": per_report,
            "pooled": pooled,
        }

        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "cohens_kappa_summary.json"
        csv_path = out_dir / "cohens_kappa_per_report.csv"

        json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

        fields = [
            "report_id", "N", "n11", "n10", "n01", "n00", "observed_agreement",
            "expected_agreement", "A_present_rate", "B_present_rate", "kappa",
            "positive_dice", "positive_jaccard", "raw_agreement_count", "disagreement_count"
        ]
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for rid, row in per_report.items():
                w.writerow({"report_id": rid, **{k: row[k] for k in fields if k != "report_id"}})

        print("WEEK4_COHENS_KAPPA_COMPLETE")
        print(f"Reports: {len(per_report)}")
        print(f"N pooled: {pooled['N']}")
        print(f"Pooled contingency: n11={pooled['n11']} n10={pooled['n10']} n01={pooled['n01']} n00={pooled['n00']}")
        print(f"Po: {fmt(pooled['observed_agreement'])}")
        print(f"Pe: {fmt(pooled['expected_agreement'])}")
        print(f"A PRESENT rate: {fmt(pooled['A_present_rate'])}")
        print(f"B PRESENT rate: {fmt(pooled['B_present_rate'])}")
        print(f"Cohen's kappa: {fmt(pooled['kappa'])}")
        print(f"Positive Dice: {fmt(pooled['positive_dice'])}")
        print(f"Jaccard: {fmt(pooled['positive_jaccard'])}")
        print(f"Gate >= {args.gate:.2f}: {gate_status}")
        print(f"JSON: {json_path}")
        print(f"CSV:  {csv_path}")
        return 0 if gate_status == "PASS" else 2

    except Exception as exc:
        print("WEEK4_COHENS_KAPPA_ERROR", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
