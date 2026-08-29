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


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
    return rows


def as_int(value: str | int | None, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def classify_mention(row: dict) -> str:
    recovered = row.get("mention_resolution_mode", "").startswith("RECOVERED_")
    gapped = row.get("evidence_resolution_mode", "") == "BOUNDING_SPAN_WITH_GAPS"
    mismatch = str(row.get("mention_membership_mismatch", "")).strip().casefold() in {"true", "1", "yes"}

    tags = []
    if recovered:
        tags.append("RECOVERED_POINTER")
    if gapped:
        tags.append("GAPPED_EVIDENCE")
    if mismatch:
        tags.append("MENTION_UNIT_MEMBERSHIP_MISMATCH")
    return "+".join(tags) if tags else "STANDARD"


def classify_relation(row: dict) -> str:
    mode = row.get("evidence_resolution_mode", "")
    if mode == "BOUNDING_SPAN_WITH_GAPS":
        return "GAPPED_EVIDENCE"
    if mode == "ORDER_CANONICALIZED":
        return "ORDER_CANONICALIZED"
    return "STANDARD"


def deterministic_pick(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    if n <= 0 or not rows:
        return []
    rows = sorted(rows, key=lambda r: (
        r.get("report_id", ""),
        r.get("chunk_id", ""),
        r.get("local_id", ""),
    ))
    if len(rows) <= n:
        return rows
    idxs = sorted(rng.sample(range(len(rows)), n))
    return [rows[i] for i in idxs]


def stratified_kind_sample(
    rows: list[dict],
    total: int,
    rng: random.Random,
    priority_targets: dict[str, int],
) -> list[dict]:
    by_stratum = defaultdict(list)
    for r in rows:
        by_stratum[r["qa_stratum"]].append(r)

    picked = []
    picked_keys = set()

    for stratum, target in priority_targets.items():
        chosen = deterministic_pick(by_stratum.get(stratum, []), target, rng)
        for row in chosen:
            key = (row["item_kind"], row["report_id"], row["chunk_id"], row["local_id"])
            if key not in picked_keys:
                picked.append(row)
                picked_keys.add(key)

    remaining = [
        r for r in rows
        if (r["item_kind"], r["report_id"], r["chunk_id"], r["local_id"]) not in picked_keys
    ]
    need = max(0, total - len(picked))
    for row in deterministic_pick(remaining, need, rng):
        key = (row["item_kind"], row["report_id"], row["chunk_id"], row["local_id"])
        if key not in picked_keys:
            picked.append(row)
            picked_keys.add(key)

    return picked[:total]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    seed = int(cfg["experiment"]["seed"])
    rng = random.Random(seed)

    r1 = Path(cfg["paths"]["r1_dir"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    entities = read_csv(r1 / "entity_mentions.csv")
    events = read_csv(r1 / "event_mentions.csv")
    relations = read_csv(r1 / "relation_assertions.csv")
    chunk_validation = read_csv(r1 / "chunk_validation.csv")
    test20_chunks = read_jsonl(Path(cfg["paths"]["test20_chunks"]))
    chunk_by_id = {c["chunk_id"]: c for c in test20_chunks}

    mention_lookup = {}
    normalized_entities = []
    normalized_events = []
    normalized_relations = []

    for row in entities:
        qa = {
            "item_kind": "entity",
            "report_id": row["report_id"],
            "chunk_id": row["chunk_id"],
            "local_id": row["local_id"],
            "surface_or_trigger": row["surface_form"],
            "free_form_label": row["semantic_type"],
            "subject_local_id": "",
            "subject_surface": "",
            "relation_label": "",
            "object_local_id": "",
            "object_surface": "",
            "description": row.get("description", ""),
            "confidence": row.get("confidence", ""),
            "mention_resolution_mode": row.get("mention_resolution_mode", ""),
            "evidence_resolution_mode": row.get("evidence_resolution_mode", ""),
            "evidence_gap_count": row.get("evidence_gap_count", ""),
            "evidence_unit_ids_resolved": row.get("evidence_unit_ids_resolved", ""),
            "evidence_text_original": row.get("evidence_text_original", ""),
            "absolute_start_char": row.get("absolute_start_char", ""),
            "absolute_end_char_exclusive": row.get("absolute_end_char_exclusive", ""),
        }
        qa["qa_stratum"] = classify_mention(row)
        normalized_entities.append(qa)
        mention_lookup[(row["chunk_id"], row["local_id"])] = row["surface_form"]

    for row in events:
        qa = {
            "item_kind": "event",
            "report_id": row["report_id"],
            "chunk_id": row["chunk_id"],
            "local_id": row["local_id"],
            "surface_or_trigger": row["trigger_surface"],
            "free_form_label": row["event_type"],
            "subject_local_id": "",
            "subject_surface": "",
            "relation_label": "",
            "object_local_id": "",
            "object_surface": "",
            "description": row.get("description", ""),
            "confidence": row.get("confidence", ""),
            "mention_resolution_mode": row.get("mention_resolution_mode", ""),
            "evidence_resolution_mode": row.get("evidence_resolution_mode", ""),
            "evidence_gap_count": row.get("evidence_gap_count", ""),
            "evidence_unit_ids_resolved": row.get("evidence_unit_ids_resolved", ""),
            "evidence_text_original": row.get("evidence_text_original", ""),
            "absolute_start_char": row.get("absolute_start_char", ""),
            "absolute_end_char_exclusive": row.get("absolute_end_char_exclusive", ""),
        }
        qa["qa_stratum"] = classify_mention(row)
        normalized_events.append(qa)
        mention_lookup[(row["chunk_id"], row["local_id"])] = row["trigger_surface"]

    for row in relations:
        qa = {
            "item_kind": "relation",
            "report_id": row["report_id"],
            "chunk_id": row["chunk_id"],
            "local_id": row["local_id"],
            "surface_or_trigger": "",
            "free_form_label": "",
            "subject_local_id": row["subject_local_id"],
            "subject_surface": mention_lookup.get((row["chunk_id"], row["subject_local_id"]), ""),
            "relation_label": row["relation_label"],
            "object_local_id": row["object_local_id"],
            "object_surface": mention_lookup.get((row["chunk_id"], row["object_local_id"]), ""),
            "description": "",
            "confidence": row.get("confidence", ""),
            "mention_resolution_mode": "",
            "evidence_resolution_mode": row.get("evidence_resolution_mode", ""),
            "evidence_gap_count": row.get("evidence_gap_count", ""),
            "evidence_unit_ids_resolved": row.get("evidence_unit_ids_resolved", ""),
            "evidence_text_original": row.get("evidence_text_original", ""),
            "absolute_start_char": row.get("evidence_absolute_start_char", ""),
            "absolute_end_char_exclusive": row.get("evidence_absolute_end_char_exclusive", ""),
        }
        qa["qa_stratum"] = classify_relation(row)
        normalized_relations.append(qa)

    quotas = cfg["sample"]["items_per_kind"]

    entity_sample = stratified_kind_sample(
        normalized_entities,
        int(quotas["entity"]),
        rng,
        {
            "RECOVERED_POINTER": int(cfg["sample"]["entity_priority"]["recovered"]),
            "GAPPED_EVIDENCE": int(cfg["sample"]["entity_priority"]["gapped"]),
            "RECOVERED_POINTER+GAPPED_EVIDENCE": int(cfg["sample"]["entity_priority"]["recovered_and_gapped"]),
        },
    )
    event_sample = stratified_kind_sample(
        normalized_events,
        int(quotas["event"]),
        rng,
        {
            "RECOVERED_POINTER": int(cfg["sample"]["event_priority"]["recovered"]),
            "GAPPED_EVIDENCE": int(cfg["sample"]["event_priority"]["gapped"]),
            "RECOVERED_POINTER+GAPPED_EVIDENCE": int(cfg["sample"]["event_priority"]["recovered_and_gapped"]),
        },
    )
    relation_sample = stratified_kind_sample(
        normalized_relations,
        int(quotas["relation"]),
        rng,
        {
            "GAPPED_EVIDENCE": int(cfg["sample"]["relation_priority"]["gapped"]),
            "ORDER_CANONICALIZED": int(cfg["sample"]["relation_priority"]["order_canonicalized"]),
        },
    )

    sample = entity_sample + event_sample + relation_sample
    sample.sort(key=lambda r: (
        {"entity": 0, "event": 1, "relation": 2}[r["item_kind"]],
        r["qa_stratum"],
        r["report_id"],
        r["chunk_id"],
        r["local_id"],
    ))

    for i, row in enumerate(sample, start=1):
        row["qa_id"] = f"QA{i:03d}"
        row["review_grounding_ok"] = ""
        row["review_semantic_label_ok"] = ""
        row["review_description_supported"] = ""
        row["review_relation_supported"] = ""
        row["review_overall_ok"] = ""
        row["review_notes"] = ""

    fieldnames = [
        "qa_id","item_kind","qa_stratum",
        "report_id","chunk_id","local_id",
        "surface_or_trigger","free_form_label",
        "subject_local_id","subject_surface","relation_label",
        "object_local_id","object_surface",
        "description","confidence",
        "mention_resolution_mode","evidence_resolution_mode","evidence_gap_count",
        "evidence_unit_ids_resolved","evidence_text_original",
        "absolute_start_char","absolute_end_char_exclusive",
        "review_grounding_ok","review_semantic_label_ok",
        "review_description_supported","review_relation_supported",
        "review_overall_ok","review_notes",
    ]
    write_csv(out / "manual_semantic_qa_60.csv", sample, fieldnames)

    invalid_ids = {
        r["chunk_id"] for r in chunk_validation if r.get("status") == "INVALID"
    }
    invalid_rows = []
    for chunk_id in sorted(invalid_ids):
        c = chunk_by_id[chunk_id]
        invalid_rows.append({
            "report_id": c["report_id"],
            "chunk_id": chunk_id,
            "chunk_index": c.get("chunk_index", ""),
            "start_char": c.get("start_char", ""),
            "end_char_exclusive": c.get("end_char_exclusive", ""),
            "text": c.get("text", ""),
            "review_invalid_reason_expected": "",
            "review_notes": "",
        })
    write_csv(
        out / "manual_invalid_chunks_3.csv",
        invalid_rows,
        [
            "report_id","chunk_id","chunk_index","start_char","end_char_exclusive",
            "text","review_invalid_reason_expected","review_notes",
        ],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "accepted_item_sample_size": len(sample),
        "sample_by_kind": dict(Counter(r["item_kind"] for r in sample)),
        "sample_by_stratum": dict(Counter(r["qa_stratum"] for r in sample)),
        "invalid_chunks_included": len(invalid_rows),
        "review_labels": ["YES", "NO", "UNCERTAIN"],
        "purpose": (
            "Engineering manual QA of the Standard Test20 extraction before full-corpus scaling. "
            "This is not the Week-4 gold set."
        ),
    }
    (out / "qa_prepare_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_MANUAL_SEMANTIC_QA_R1_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Review file: {out / 'manual_semantic_qa_60.csv'}")
    print(f"Invalid chunks: {out / 'manual_invalid_chunks_3.csv'}")


if __name__ == "__main__":
    main()
