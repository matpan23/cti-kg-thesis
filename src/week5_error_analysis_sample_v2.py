from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

PATCH_VERSION = "week5-posteval-v2-v1-20261117"
PROTOCOL_VERSION = "week5-error-analysis-v2"

ERROR_CATEGORIES = [
    "SPAN_WRONG",
    "PREDICATE_TOO_GENERIC",
    "HALLUCINATED_RELATION",
    "MISSING_RELATION",
    "GOLD_ERROR",
]


def s(v: Any) -> str:
    return str(v or "").strip()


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


def first_value(row: dict[str, str], names: list[str], default: str = "") -> str:
    for n in names:
        if n in row and s(row[n]):
            return s(row[n])
    return default


def build_gold_index(gold_relations: list[dict[str, str]], gold_entities: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    ent = {}
    for r in gold_entities:
        key = (s(r.get("report_id")), s(r.get("candidate_id") or r.get("entity_candidate_id")))
        if key[0] and key[1]:
            ent[key] = r

    out = {}
    for r in gold_relations:
        rid = s(r["report_id"])
        rel_id = f"{s(r['relation_candidate_id'])}::{s(r['assertion_index'])}"
        se = ent.get((rid, s(r["subject_candidate_id"])), {})
        oe = ent.get((rid, s(r["object_candidate_id"])), {})
        out[rel_id] = {
            "report_id": rid,
            "subject_surface": first_value(se, ["surface", "surface_form", "text"]),
            "predicate": s(r.get("predicate")),
            "object_surface": first_value(oe, ["surface", "surface_form", "text"]),
            "evidence_text": s(r.get("evidence_text")),
            "assertion_status": s(r.get("assertion_status")),
        }
    return out


def build_pred_index(pred_relations: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    out = {}
    for i, r in enumerate(pred_relations, 1):
        kind = first_value(r, ["assertion_kind", "kind", "relation_kind"], "ENTITY_RELATION").upper()
        if kind != "ENTITY_RELATION":
            continue
        pid = first_value(r, ["assertion_id", "relation_id", "id"], f"PRED-R-{i}")
        out[pid] = {
            "report_id": s(r.get("report_id")),
            "subject_surface": first_value(r, ["subject_surface", "subject"]),
            "predicate": first_value(r, ["predicate", "relation_label", "relation"]),
            "object_surface": first_value(r, ["object_surface", "object"]),
            "evidence_text": s(r.get("evidence_text")),
            "assertion_status": first_value(r, ["assertion_status", "status"]),
        }
    return out


def sample_errors(errors: list[dict[str, str]], n_each: int, seed: int) -> list[dict[str, str]]:
    fps = sorted([r for r in errors if s(r.get("error_type")).upper() == "FP"], key=lambda r: (s(r.get("report_id")), s(r.get("id"))))
    fns = sorted([r for r in errors if s(r.get("error_type")).upper() == "FN"], key=lambda r: (s(r.get("report_id")), s(r.get("id"))))
    if len(fps) < n_each or len(fns) < n_each:
        raise SystemExit(
            f"Not enough errors for requested sample: FP={len(fps)}, FN={len(fns)}, requested each={n_each}."
        )
    rng = random.Random(seed)
    sfp = rng.sample(fps, n_each)
    sfn = rng.sample(fns, n_each)
    rows = sfp + sfn
    rng.shuffle(rows)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Week 5 v2 deterministic 50 FP + 50 FN error-analysis sample.")
    ap.add_argument("--errors", type=Path, required=True, help="relation_partial_errors.csv from the v2 harness")
    ap.add_argument("--gold-relations", type=Path, required=True)
    ap.add_argument("--gold-entities", type=Path, required=True)
    ap.add_argument("--pred-relations", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, default=Path("outputs/week5/full-gold-error-analysis-v2"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n-each", type=int, default=50)
    args = ap.parse_args()

    errors = read_csv(args.errors)
    if not errors:
        raise SystemExit("Error file is empty.")
    required = {"criterion", "error_type", "report_id", "id"}
    missing = required - set(errors[0])
    if missing:
        raise SystemExit(f"Error file missing columns: {sorted(missing)}")
    criteria = {s(r["criterion"]).upper() for r in errors}
    if criteria != {"RELATION_PARTIAL"}:
        raise SystemExit(f"Expected only RELATION_PARTIAL errors, found {sorted(criteria)}")

    gold_idx = build_gold_index(read_csv(args.gold_relations), read_csv(args.gold_entities))
    pred_idx = build_pred_index(read_csv(args.pred_relations))

    sampled = sample_errors(errors, args.n_each, args.seed)
    review = []
    unresolved = []

    for rank, e in enumerate(sampled, 1):
        et = s(e["error_type"]).upper()
        eid = s(e["id"])
        src = pred_idx.get(eid) if et == "FP" else gold_idx.get(eid)
        if not src:
            unresolved.append((et, eid))
            src = {
                "report_id": s(e.get("report_id")),
                "subject_surface": "",
                "predicate": s(e.get("surface_or_predicate")),
                "object_surface": "",
                "evidence_text": "",
                "assertion_status": "",
            }
        review.append({
            "review_id": f"E{rank:03d}",
            "error_type": et,
            "report_id": src["report_id"],
            "source_id": eid,
            "subject_surface": src["subject_surface"],
            "predicate": src["predicate"],
            "object_surface": src["object_surface"],
            "evidence_text": src["evidence_text"],
            "assertion_status": src["assertion_status"],
            "error_category": "",
            "review_notes": "",
        })

    if unresolved:
        raise SystemExit(
            "Could not enrich all sampled errors from source files. "
            f"First unresolved: {unresolved[:10]}"
        )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "review_id", "error_type", "report_id", "source_id",
        "subject_surface", "predicate", "object_surface",
        "evidence_text", "assertion_status", "error_category", "review_notes",
    ]
    write_csv(args.output_dir / "error_review_100.csv", review, fields)

    instructions = f"""WEEK 5 V2 — ERROR ANALYSIS

Sample:
- {args.n_each} false positives (FP)
- {args.n_each} false negatives (FN)
- deterministic random seed: {args.seed}

For each row choose exactly one error_category:

SPAN_WRONG
PREDICATE_TOO_GENERIC
HALLUCINATED_RELATION
MISSING_RELATION
GOLD_ERROR

Definitions:
- SPAN_WRONG: endpoint/entity anchoring is incorrect or materially mislocalized.
- PREDICATE_TOO_GENERIC: relation is present but the predicted predicate is too broad/generic for the gold relation.
- HALLUCINATED_RELATION: predicted relation is unsupported by the source text.
- MISSING_RELATION: a relation supported by the text/gold was not extracted.
- GOLD_ERROR: manual review indicates the reference gold item itself should be corrected.

Use review_notes for a short rationale.
Do not change source_id, report_id, or the source text fields.
"""
    (args.output_dir / "ERROR_ANALYSIS_INSTRUCTIONS.txt").write_text(instructions, encoding="utf-8")

    metrics = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "complete_sampling_stage": True,
        "seed": args.seed,
        "n_fp": sum(r["error_type"] == "FP" for r in review),
        "n_fn": sum(r["error_type"] == "FN" for r in review),
        "n_total": len(review),
        "allowed_categories": ERROR_CATEGORIES,
        "sampling": "uniform random without replacement within FP and FN strata; deterministic sorted source pool; final seeded shuffle",
        "classification_status": "PENDING_HUMAN_REVIEW",
    }
    (args.output_dir / "metrics_error_sample.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(
        f"PASS | total={len(review)} | FP={metrics['n_fp']} | FN={metrics['n_fn']} | "
        f"seed={args.seed} | classification=PENDING"
    )
    print(f"RESULTS: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
