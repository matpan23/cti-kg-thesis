from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import yaml


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def norm(s: str | None) -> str:
    return " ".join((s or "").strip().casefold().split())


def signature(kind: str, row: dict) -> tuple:
    if kind == "entity":
        return ("entity", norm(row.get("surface_or_trigger") or row.get("surface_form")))
    if kind == "event":
        return ("event", norm(row.get("surface_or_trigger") or row.get("trigger_surface")))
    if kind == "relation":
        return (
            "relation",
            norm(row.get("subject_surface")),
            norm(row.get("relation_label")),
            norm(row.get("object_surface")),
        )
    raise ValueError(kind)


def pick(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    rows = sorted(
        rows,
        key=lambda r: (
            r.get("role", ""),
            r.get("report_id", ""),
            r.get("chunk_id", ""),
            r.get("item_kind", ""),
            r.get("local_id", ""),
        ),
    )
    if len(rows) <= n:
        return rows
    idxs = sorted(rng.sample(range(len(rows)), n))
    return [rows[i] for i in idxs]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    seed = int(cfg["experiment"]["seed"])
    rng = random.Random(seed)

    human_qa = read_csv(Path(cfg["paths"]["human_qa"]))
    invalid_review = read_csv(Path(cfg["paths"]["invalid_review"]))
    challenge_manifest = read_csv(Path(cfg["paths"]["challenge_manifest"]))
    v5_summary = read_json(Path(cfg["paths"]["v5_summary"]))

    v4_entities = read_csv(Path(cfg["paths"]["v4_entities"]))
    v4_events = read_csv(Path(cfg["paths"]["v4_events"]))
    v4_relations = read_csv(Path(cfg["paths"]["v4_relations"]))
    v4_chunk_validation = read_csv(Path(cfg["paths"]["v4_chunk_validation"]))

    v5_entities = read_csv(Path(cfg["paths"]["v5_entities"]))
    v5_events = read_csv(Path(cfg["paths"]["v5_events"]))
    v5_relations = read_csv(Path(cfg["paths"]["v5_relations"]))
    v5_rejections = read_csv(Path(cfg["paths"]["v5_rejections"]))

    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    role_by_chunk = {r["chunk_id"]: r["role"] for r in challenge_manifest}
    challenge_ids = set(role_by_chunk)

    # Filter V4+R1 to exactly the same 30 challenge chunks.
    v4e = [r for r in v4_entities if r["chunk_id"] in challenge_ids]
    v4ev = [r for r in v4_events if r["chunk_id"] in challenge_ids]
    v4r = [r for r in v4_relations if r["chunk_id"] in challenge_ids]

    # Basic integrity checks.
    v5_ids = {
        r["chunk_id"]
        for seq in (v5_entities, v5_events, v5_relations, v5_rejections)
        for r in seq
    }
    missing_v5 = sorted(challenge_ids - v5_ids)
    # Empty-but-valid chunks can have no row in the item files; do not fail on this.
    if int(v5_summary.get("chunks_attempted", -1)) != len(challenge_ids):
        raise RuntimeError(
            f"V5 summary says {v5_summary.get('chunks_attempted')} chunks, "
            f"challenge manifest has {len(challenge_ids)}."
        )

    # Per-chunk counts V4R1 vs V5.
    def count_by_chunk(rows: list[dict]) -> Counter:
        return Counter(r["chunk_id"] for r in rows)

    c_v4e, c_v4ev, c_v4r = map(count_by_chunk, (v4e, v4ev, v4r))
    c_v5e, c_v5ev, c_v5r = map(count_by_chunk, (v5_entities, v5_events, v5_relations))
    c_rej = count_by_chunk(v5_rejections)

    v4_status = {r["chunk_id"]: r["status"] for r in v4_chunk_validation if r["chunk_id"] in challenge_ids}

    per_chunk = []
    for cid in sorted(challenge_ids):
        per_chunk.append({
            "chunk_id": cid,
            "role": role_by_chunk[cid],
            "v4r1_status": v4_status.get(cid, ""),
            "v4r1_entities": c_v4e[cid],
            "v4r1_events": c_v4ev[cid],
            "v4r1_relations": c_v4r[cid],
            "v5_entities": c_v5e[cid],
            "v5_events": c_v5ev[cid],
            "v5_relations": c_v5r[cid],
            "v5_item_rejections": c_rej[cid],
            "delta_entities": c_v5e[cid] - c_v4e[cid],
            "delta_events": c_v5ev[cid] - c_v4ev[cid],
            "delta_relations": c_v5r[cid] - c_v4r[cid],
        })
    write_csv(
        out/"v4r1_vs_v5_counts_by_chunk.csv",
        per_chunk,
        [
            "chunk_id","role","v4r1_status",
            "v4r1_entities","v4r1_events","v4r1_relations",
            "v5_entities","v5_events","v5_relations","v5_item_rejections",
            "delta_entities","delta_events","delta_relations",
        ],
    )

    # Build V5 signatures and secondary indexes.
    v5_sig = defaultdict(list)
    v5_surface = defaultdict(list)

    for r in v5_entities:
        x = dict(r)
        x["item_kind"] = "entity"
        v5_sig[(r["chunk_id"], signature("entity", r))].append(x)
        v5_surface[(r["chunk_id"], "entity", norm(r["surface_form"]))].append(x)

    for r in v5_events:
        x = dict(r)
        x["item_kind"] = "event"
        v5_sig[(r["chunk_id"], signature("event", r))].append(x)
        v5_surface[(r["chunk_id"], "event", norm(r["trigger_surface"]))].append(x)

    for r in v5_relations:
        x = dict(r)
        x["item_kind"] = "relation"
        v5_sig[(r["chunk_id"], signature("relation", r))].append(x)

    # Check whether the exact old QA item survived into V5.
    qa_check = []
    for r in human_qa:
        if r["chunk_id"] not in challenge_ids:
            continue
        kind = r["item_kind"]
        sig = signature(kind, r)
        exact = v5_sig.get((r["chunk_id"], sig), [])

        same_surface_count = ""
        if kind in {"entity", "event"}:
            same_surface_count = len(
                v5_surface.get((r["chunk_id"], kind, norm(r["surface_or_trigger"])), [])
            )

        qa_check.append({
            "qa_id": r["qa_id"],
            "chunk_id": r["chunk_id"],
            "challenge_role": role_by_chunk[r["chunk_id"]],
            "item_kind": kind,
            "old_overall": r["review_overall_ok"],
            "old_surface_or_trigger": r.get("surface_or_trigger", ""),
            "old_free_form_label": r.get("free_form_label", ""),
            "old_subject_surface": r.get("subject_surface", ""),
            "old_relation_label": r.get("relation_label", ""),
            "old_object_surface": r.get("object_surface", ""),
            "v5_exact_signature_present": "YES" if exact else "NO",
            "v5_exact_signature_count": len(exact),
            "v5_same_surface_count": same_surface_count,
            "interpretation_hint": (
                "For old NO/UNCERTAIN: absence is encouraging but not sufficient proof of correction. "
                "For old YES: presence is encouraging but semantic review is still required."
            ),
        })

    write_csv(
        out/"human_qa_signature_check.csv",
        qa_check,
        [
            "qa_id","chunk_id","challenge_role","item_kind","old_overall",
            "old_surface_or_trigger","old_free_form_label",
            "old_subject_surface","old_relation_label","old_object_surface",
            "v5_exact_signature_present","v5_exact_signature_count",
            "v5_same_surface_count","interpretation_hint",
        ],
    )

    # Check previously invalid chunks.
    invalid_ids = {r["chunk_id"] for r in invalid_review}
    invalid_recovery = []
    for cid in sorted(invalid_ids):
        total = c_v5e[cid] + c_v5ev[cid] + c_v5r[cid]
        invalid_recovery.append({
            "chunk_id": cid,
            "v4r1_human_expected_invalid": next(
                r["review_invalid_reason_expected"] for r in invalid_review if r["chunk_id"] == cid
            ),
            "v5_entities": c_v5e[cid],
            "v5_events": c_v5ev[cid],
            "v5_relations": c_v5r[cid],
            "v5_total_accepted_items": total,
            "v5_recovered_nonempty": "YES" if total > 0 else "NO",
        })
    write_csv(
        out/"invalid_chunk_recovery.csv",
        invalid_recovery,
        [
            "chunk_id","v4r1_human_expected_invalid",
            "v5_entities","v5_events","v5_relations",
            "v5_total_accepted_items","v5_recovered_nonempty",
        ],
    )

    # Predicate-fragment regression scan.
    banned = {norm(x) for x in cfg["checks"]["predicate_fragment_surfaces"]}
    fragment_hits = []
    for r in v5_entities:
        if norm(r["surface_form"]) in banned:
            fragment_hits.append({
                "report_id": r["report_id"],
                "chunk_id": r["chunk_id"],
                "local_id": r["local_id"],
                "surface_form": r["surface_form"],
                "semantic_type": r["semantic_type"],
            })
    write_csv(
        out/"predicate_fragment_hits.csv",
        fragment_hits,
        ["report_id","chunk_id","local_id","surface_form","semantic_type"],
    )

    # V5 manual QA review set:
    # - all accepted relations (main V4 weakness);
    # - deterministic 20 accepted mentions, prioritizing problem/invalid chunks and nonstandard grounding.
    review_rows = []

    for r in v5_relations:
        review_rows.append({
            "item_kind": "relation",
            "role": role_by_chunk[r["chunk_id"]],
            "report_id": r["report_id"],
            "chunk_id": r["chunk_id"],
            "local_id": r["local_id"],
            "surface_or_trigger": "",
            "free_form_label": "",
            "subject_surface": r.get("subject_surface", ""),
            "relation_label": r["relation_label"],
            "object_surface": r.get("object_surface", ""),
            "mention_resolution_mode": "",
            "evidence_resolution_mode": r.get("evidence_resolution_mode", ""),
            "evidence_gap_count": r.get("evidence_gap_count", ""),
            "evidence_unit_ids_resolved": r.get("evidence_unit_ids_resolved", ""),
            "evidence_text_original": r.get("evidence_text_original", ""),
        })

    mention_candidates = []
    for kind, seq, surface_col, type_col in [
        ("entity", v5_entities, "surface_form", "semantic_type"),
        ("event", v5_events, "trigger_surface", "event_type"),
    ]:
        for r in seq:
            mention_candidates.append({
                "item_kind": kind,
                "role": role_by_chunk[r["chunk_id"]],
                "report_id": r["report_id"],
                "chunk_id": r["chunk_id"],
                "local_id": r["local_id"],
                "surface_or_trigger": r[surface_col],
                "free_form_label": r[type_col],
                "subject_surface": "",
                "relation_label": "",
                "object_surface": "",
                "mention_resolution_mode": r.get("mention_resolution_mode", ""),
                "evidence_resolution_mode": r.get("evidence_resolution_mode", ""),
                "evidence_gap_count": r.get("evidence_gap_count", ""),
                "evidence_unit_ids_resolved": r.get("evidence_unit_ids_resolved", ""),
                "evidence_text_original": r.get("evidence_text_original", ""),
            })

    # Prioritize items from problem/invalid chunks and recovered/gapped grounding.
    priority = [
        r for r in mention_candidates
        if r["role"] in {"PROBLEM_QA", "V4R1_INVALID"}
        and (
            r["mention_resolution_mode"].startswith("RECOVERED_")
            or r["evidence_resolution_mode"] == "BOUNDING_SPAN_WITH_GAPS"
        )
    ]
    chosen_mentions = pick(priority, int(cfg["manual_review"]["priority_mentions"]), rng)
    chosen_keys = {(r["item_kind"], r["chunk_id"], r["local_id"]) for r in chosen_mentions}

    remaining_problem = [
        r for r in mention_candidates
        if r["role"] in {"PROBLEM_QA", "V4R1_INVALID"}
        and (r["item_kind"], r["chunk_id"], r["local_id"]) not in chosen_keys
    ]
    need = int(cfg["manual_review"]["total_mentions"]) - len(chosen_mentions)
    extra = pick(remaining_problem, need, rng)
    chosen_mentions.extend(extra)
    chosen_keys |= {(r["item_kind"], r["chunk_id"], r["local_id"]) for r in extra}

    # If still short, fill from positive controls.
    need = int(cfg["manual_review"]["total_mentions"]) - len(chosen_mentions)
    if need > 0:
        controls = [
            r for r in mention_candidates
            if r["role"] == "POSITIVE_CONTROL"
            and (r["item_kind"], r["chunk_id"], r["local_id"]) not in chosen_keys
        ]
        chosen_mentions.extend(pick(controls, need, rng))

    review_rows.extend(chosen_mentions)

    review_rows.sort(
        key=lambda r: (
            0 if r["item_kind"] == "entity" else 1 if r["item_kind"] == "event" else 2,
            r["role"], r["chunk_id"], r["local_id"],
        )
    )

    for i, r in enumerate(review_rows, start=1):
        r["qa_id"] = f"V5QA{i:03d}"
        r["review_grounding_ok"] = ""
        r["review_semantic_label_ok"] = ""
        r["review_relation_supported"] = ""
        r["review_overall_ok"] = ""
        r["review_notes"] = ""

    write_csv(
        out/"v5_manual_challenge_qa.csv",
        review_rows,
        [
            "qa_id","item_kind","role","report_id","chunk_id","local_id",
            "surface_or_trigger","free_form_label",
            "subject_surface","relation_label","object_surface",
            "mention_resolution_mode","evidence_resolution_mode","evidence_gap_count",
            "evidence_unit_ids_resolved","evidence_text_original",
            "review_grounding_ok","review_semantic_label_ok",
            "review_relation_supported","review_overall_ok","review_notes",
        ],
    )

    # Summary.
    old_bad = [r for r in qa_check if r["old_overall"] in {"NO", "UNCERTAIN"}]
    old_yes = [r for r in qa_check if r["old_overall"] == "YES"]

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "challenge_chunks": len(challenge_ids),
        "v5_run_summary": {
            "usable_chunks": v5_summary.get("usable_chunks"),
            "invalid_or_failed_chunks": v5_summary.get("invalid_or_failed_chunks"),
            "accepted": v5_summary.get("accepted"),
            "item_rejections": v5_summary.get("item_rejections"),
        },
        "same_30_chunk_counts": {
            "v4r1": {
                "entities": len(v4e),
                "events": len(v4ev),
                "relations": len(v4r),
            },
            "v5": {
                "entities": len(v5_entities),
                "events": len(v5_events),
                "relations": len(v5_relations),
            },
        },
        "old_human_qa_signature_checks": {
            "old_NO_or_UNCERTAIN_rows_in_challenge": len(old_bad),
            "old_NO_or_UNCERTAIN_exact_signature_still_present_in_v5": sum(
                r["v5_exact_signature_present"] == "YES" for r in old_bad
            ),
            "old_YES_rows_in_challenge": len(old_yes),
            "old_YES_exact_signature_present_in_v5": sum(
                r["v5_exact_signature_present"] == "YES" for r in old_yes
            ),
            "warning": (
                "Signature persistence/absence is only a regression signal; it is not a semantic accuracy metric."
            ),
        },
        "previously_invalid_chunks": {
            "total": len(invalid_recovery),
            "recovered_nonempty_in_v5": sum(
                r["v5_recovered_nonempty"] == "YES" for r in invalid_recovery
            ),
        },
        "predicate_fragment_hits": len(fragment_hits),
        "manual_review_file": {
            "rows": len(review_rows),
            "relations": sum(r["item_kind"] == "relation" for r in review_rows),
            "mentions": sum(r["item_kind"] in {"entity", "event"} for r in review_rows),
            "purpose": (
                "Human-confirmed semantic comparison before deciding whether to run V5 on all 310 Test20 chunks."
            ),
        },
        "decision_rule": (
            "Do not run V5 on the 310 Test20 chunks until v5_manual_challenge_qa.csv "
            "has been reviewed and compared with the confirmed V4+R1 QA."
        ),
    }

    (out/"challenge_comparison_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_V5_CHALLENGE_COMPARISON_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


if __name__ == "__main__":
    main()
