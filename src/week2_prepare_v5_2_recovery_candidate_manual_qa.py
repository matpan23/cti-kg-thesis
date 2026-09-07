from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from pathlib import Path
from typing import Iterable

import yaml

TITLE_ID = "AN:42917d2bb4535fc6369cdd68bf82b7e7d28ebadf::chunk-00001"
WEAPONIZATION_ID = "AN:821e2036f0c3d06c508ad8c3442ef789d86d5bd6::chunk-00029"
SIS_SCENARIO_ID = "AN:c9534efcbf1a9c020ba864ee090e0c0b03d32181::chunk-00013"

OVERRIDE_IDS = {TITLE_ID, WEAPONIZATION_ID, SIS_SCENARIO_ID}
R3_VALID_IDS = {WEAPONIZATION_ID, SIS_SCENARIO_ID}

EXPECTED = {
    "chunks": 29,
    "nonempty_chunks": 26,
    "valid_empty_chunks": 3,
    "entities": 98,
    "events": 55,
    "entity_relations": 14,
    "event_arguments": 41,
    "accepted_total": 208,
    "qa_rows": 100,
}

KINDS = ("entity", "event", "entity_relation", "event_argument")


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL {path}:{n}: {exc}") from exc
    return rows


def write_csv(path: Path, rows: list[dict], preferred: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = []
    seen = set()
    for f in (preferred or []):
        if f not in seen:
            fields.append(f)
            seen.add(f)
    for r in rows:
        for k in r.keys():
            if k not in seen:
                fields.append(k)
                seen.add(k)
    if not fields:
        fields = preferred or ["empty"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def source_rows(directory: Path, filename: str, stage: str, include_ids: set[str] | None = None,
                exclude_ids: set[str] | None = None) -> list[dict]:
    rows = read_csv(directory / filename)
    out = []
    for r in rows:
        cid = r["chunk_id"]
        if include_ids is not None and cid not in include_ids:
            continue
        if exclude_ids is not None and cid in exclude_ids:
            continue
        x = dict(r)
        x["recovery_stage"] = stage
        out.append(x)
    return out


def merge_kind(base: Path, r3: Path, r31: Path, filename: str) -> list[dict]:
    rows = []
    rows += source_rows(base, filename, "R2_GROUNDING_R1", exclude_ids=OVERRIDE_IDS)
    rows += source_rows(r3, filename, "R3_HARD_GROUNDING_R1", include_ids=R3_VALID_IDS)
    rows += source_rows(r31, filename, "R3_1_TITLE_GROUNDING_R1", include_ids={TITLE_ID})
    return rows


def merge_validation(base: Path, r3: Path, r31: Path) -> list[dict]:
    rows = []
    rows += source_rows(base, "chunk_validation.csv", "R2_GROUNDING_R1", exclude_ids=OVERRIDE_IDS)
    rows += source_rows(r3, "chunk_validation.csv", "R3_HARD_GROUNDING_R1", include_ids=R3_VALID_IDS)
    rows += source_rows(r31, "chunk_validation.csv", "R3_1_TITLE_GROUNDING_R1", include_ids={TITLE_ID})
    rows.sort(key=lambda r: r["chunk_id"])
    return rows


def merge_rejections(base: Path, r3: Path, r31: Path) -> list[dict]:
    rows = []
    rows += source_rows(base, "item_rejections.csv", "R2_GROUNDING_R1", exclude_ids=OVERRIDE_IDS)
    rows += source_rows(r3, "item_rejections.csv", "R3_HARD_GROUNDING_R1", include_ids=R3_VALID_IDS)
    rows += source_rows(r31, "item_rejections.csv", "R3_1_TITLE_GROUNDING_R1", include_ids={TITLE_ID})
    return rows


def compact_item(kind: str, row: dict, chunk_text: str) -> dict:
    common = {
        "recovery_stage": row.get("recovery_stage", ""),
        "item_kind": kind,
        "report_id": row.get("report_id", ""),
        "chunk_id": row.get("chunk_id", ""),
        "local_id": row.get("local_id", ""),
        "surface_or_trigger": "",
        "semantic_or_event_type": "",
        "subject_or_event": "",
        "relation_or_role": "",
        "object_or_argument": "",
        "mention_match_mode": row.get("mention_match_mode", ""),
        "mention_window_mode": row.get("mention_window_mode", ""),
        "evidence_resolution_mode": row.get("evidence_resolution_mode", ""),
        "evidence_text_original": row.get("evidence_text_original", ""),
        "chunk_text": chunk_text,
        "review_grounding_correct": "",
        "review_semantic_label_correct": "",
        "review_assertion_supported": "",
        "review_overall_correct": "",
        "review_notes": "",
    }
    if kind == "entity":
        common["surface_or_trigger"] = row.get("surface_text_original") or row.get("surface_form", "")
        common["semantic_or_event_type"] = row.get("semantic_type", "")
    elif kind == "event":
        common["surface_or_trigger"] = row.get("trigger_text_original") or row.get("trigger_surface", "")
        common["semantic_or_event_type"] = row.get("event_type", "")
    elif kind == "entity_relation":
        common["subject_or_event"] = row.get("subject_surface", "")
        common["relation_or_role"] = row.get("relation_label", "")
        common["object_or_argument"] = row.get("object_surface", "")
    elif kind == "event_argument":
        common["subject_or_event"] = row.get("event_trigger_surface", "")
        common["relation_or_role"] = row.get("role_label", "")
        common["object_or_argument"] = row.get("argument_surface", "")
    return common


def deterministic_sample(rows: list[dict], n: int, seed: int, force_non_r2: bool = True) -> list[dict]:
    if n >= len(rows):
        return list(rows)
    forced = []
    if force_non_r2:
        forced = [r for r in rows if r.get("recovery_stage") != "R2_GROUNDING_R1"]
    if len(forced) > n:
        # deterministic ordering for special recovery rows; no random dropping of special rows
        return sorted(forced, key=lambda r: (r["chunk_id"], r.get("local_id", "")))[:n]
    forced_keys = {(r["chunk_id"], r.get("local_id", "")) for r in forced}
    pool = [r for r in rows if (r["chunk_id"], r.get("local_id", "")) not in forced_keys]
    rng = random.Random(seed)
    rng.shuffle(pool)
    return forced + pool[: n - len(forced)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    seed = int(cfg["experiment"].get("seed", 42))

    base = Path(cfg["paths"]["r2_grounding_r1"])
    r3 = Path(cfg["paths"]["r3_hard_grounding_r1"])
    r31 = Path(cfg["paths"]["r3_1_title_grounding_r1"])
    chunks_path = Path(cfg["paths"]["recovery_chunks"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    chunks = read_jsonl(chunks_path)
    chunk_by_id = {c["chunk_id"]: c for c in chunks}
    if len(chunk_by_id) != EXPECTED["chunks"]:
        raise SystemExit(f"Expected {EXPECTED['chunks']} recovery chunks, got {len(chunk_by_id)}")

    entities = merge_kind(base, r3, r31, "entity_mentions.csv")
    events = merge_kind(base, r3, r31, "event_mentions.csv")
    relations = merge_kind(base, r3, r31, "entity_relations.csv")
    arguments = merge_kind(base, r3, r31, "event_arguments.csv")
    validation = merge_validation(base, r3, r31)
    rejections = merge_rejections(base, r3, r31)

    counts = {
        "entities": len(entities),
        "events": len(events),
        "entity_relations": len(relations),
        "event_arguments": len(arguments),
    }
    accepted_total = sum(counts.values())
    status_counts = Counter(r["status"] for r in validation)
    nonempty = len(validation) - status_counts.get("VALID_EMPTY", 0)

    # Hard integrity gates from the runs already inspected interactively.
    checks = {
        "chunk_validation_rows": len(validation),
        "nonempty_chunks": nonempty,
        "valid_empty_chunks": status_counts.get("VALID_EMPTY", 0),
        **counts,
        "accepted_total": accepted_total,
    }
    expected_checks = {
        "chunk_validation_rows": EXPECTED["chunks"],
        "nonempty_chunks": EXPECTED["nonempty_chunks"],
        "valid_empty_chunks": EXPECTED["valid_empty_chunks"],
        "entities": EXPECTED["entities"],
        "events": EXPECTED["events"],
        "entity_relations": EXPECTED["entity_relations"],
        "event_arguments": EXPECTED["event_arguments"],
        "accepted_total": EXPECTED["accepted_total"],
    }
    mismatch = {k: (checks[k], expected_checks[k]) for k in expected_checks if checks[k] != expected_checks[k]}
    if mismatch:
        raise SystemExit(f"Candidate merge integrity mismatch: {mismatch}")

    # Ensure exactly one validation row per recovery chunk and no unknown chunks.
    val_ids = [r["chunk_id"] for r in validation]
    if len(val_ids) != len(set(val_ids)):
        raise SystemExit("Duplicate chunk_id in candidate validation")
    if set(val_ids) != set(chunk_by_id):
        raise SystemExit("Candidate validation chunk IDs do not equal the 29 recovery target IDs")

    # Write candidate merged artifacts. This is explicitly NOT authoritative until human QA.
    write_csv(out / "candidate_entity_mentions.csv", entities)
    write_csv(out / "candidate_event_mentions.csv", events)
    write_csv(out / "candidate_entity_relations.csv", relations)
    write_csv(out / "candidate_event_arguments.csv", arguments)
    write_csv(out / "candidate_item_rejections.csv", rejections)
    write_csv(out / "candidate_chunk_validation.csv", validation)

    # Manual QA: all assertions (14 relation + 41 event-argument = 55),
    # plus 25 entity mentions and 20 event mentions = 100 total.
    entity_sample = deterministic_sample(entities, 25, seed + 1, force_non_r2=True)
    event_sample = deterministic_sample(events, 20, seed + 2, force_non_r2=True)
    relation_sample = list(relations)
    argument_sample = list(arguments)

    qa = []
    for kind, rows in (
        ("entity", entity_sample),
        ("event", event_sample),
        ("entity_relation", relation_sample),
        ("event_argument", argument_sample),
    ):
        for row in rows:
            ctext = chunk_by_id[row["chunk_id"]]["text"]
            qa.append(compact_item(kind, row, ctext))

    if len(qa) != EXPECTED["qa_rows"]:
        raise SystemExit(f"Expected {EXPECTED['qa_rows']} QA rows, got {len(qa)}")

    # Stable interleaving by kind then chunk/local id keeps review reproducible.
    kind_order = {"entity": 0, "event": 1, "entity_relation": 2, "event_argument": 3}
    qa.sort(key=lambda r: (
        kind_order[r["item_kind"]],
        r["recovery_stage"],
        r["chunk_id"],
        r["local_id"],
    ))
    for i, row in enumerate(qa, 1):
        row["qa_id"] = f"RECQA-{i:03d}"

    qa_fields = [
        "qa_id", "recovery_stage", "item_kind", "report_id", "chunk_id", "local_id",
        "surface_or_trigger", "semantic_or_event_type", "subject_or_event",
        "relation_or_role", "object_or_argument",
        "mention_match_mode", "mention_window_mode", "evidence_resolution_mode",
        "evidence_text_original", "chunk_text",
        "review_grounding_correct", "review_semantic_label_correct",
        "review_assertion_supported", "review_overall_correct", "review_notes",
    ]
    write_csv(out / "manual_recovery_semantic_qa_100.csv", qa, qa_fields)

    # The 3 still-empty chunks are kept separate; do not silently change the previous
    # HUMAN_CONFIRMED audit. Human can decide whether each remains a known recall miss
    # or should be reclassified under the refined extraction policy.
    residual = []
    for r in validation:
        if r["status"] != "VALID_EMPTY":
            continue
        c = chunk_by_id[r["chunk_id"]]
        residual.append({
            "chunk_id": r["chunk_id"],
            "report_id": r["report_id"],
            "status": r["status"],
            "chunk_text": c["text"],
            "review_final_empty_expected": "",
            "review_contains_required_semantic_item": "",
            "review_notes": "",
        })
    residual.sort(key=lambda r: r["chunk_id"])
    if len(residual) != EXPECTED["valid_empty_chunks"]:
        raise SystemExit(f"Expected 3 residual empty chunks, got {len(residual)}")
    write_csv(out / "manual_residual_valid_empty_review_3.csv", residual)

    qa_kind_counts = Counter(r["item_kind"] for r in qa)
    qa_stage_counts = Counter(r["recovery_stage"] for r in qa)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "CANDIDATE_NOT_AUTHORITATIVE_PENDING_HUMAN_QA",
        "azure_calls_made": 0,
        "candidate_merge_policy": {
            "default": "R2 + Grounding R1",
            "override_weaponization_and_sis_scenario": "R3 hard + Grounding R1",
            "override_title_chunk": "R3.1 title-verbatim + Grounding R1",
            "r3_2_excluded": "R3.2 regressed to INVALID and is not used",
        },
        "chunks_total": len(validation),
        "chunk_status_counts": dict(sorted(status_counts.items())),
        "nonempty_recovered_chunks": nonempty,
        "recovery_coverage_of_29": nonempty / EXPECTED["chunks"],
        "accepted": counts,
        "accepted_total": accepted_total,
        "item_rejections": len(rejections),
        "manual_qa": {
            "rows": len(qa),
            "kind_counts": dict(qa_kind_counts),
            "recovery_stage_counts": dict(qa_stage_counts),
            "all_entity_relations_included": len(relation_sample) == len(relations),
            "all_event_arguments_included": len(argument_sample) == len(arguments),
            "special_recovery_mentions_forced_into_sample": True,
        },
        "residual_valid_empty_review_rows": len(residual),
    }
    (out / "candidate_recovery_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("WEEK2_V5_2_RECOVERY_CANDIDATE_QA_PREPARE_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"QA: {out / 'manual_recovery_semantic_qa_100.csv'}")
    print(f"Residual review: {out / 'manual_residual_valid_empty_review_3.csv'}")


if __name__ == "__main__":
    main()
