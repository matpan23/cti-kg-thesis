from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from pathlib import Path

import yaml


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            rows.append(json.loads(line))
    return rows


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def pick(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    rows = sorted(rows, key=lambda r: (
        r.get("report_id",""),
        r.get("chunk_id",""),
        r.get("local_id",""),
    ))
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

    r1 = Path(cfg["paths"]["r1_dir"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    entities = read_csv(r1/"entity_mentions.csv")
    events = read_csv(r1/"event_mentions.csv")
    relations = read_csv(r1/"entity_relations.csv")
    arguments = read_csv(r1/"event_arguments.csv")
    chunk_validation = read_csv(r1/"chunk_validation.csv")
    chunks = read_jsonl(Path(cfg["paths"]["challenge_chunks"]))
    chunk_by_id = {c["chunk_id"]: c for c in chunks}

    # Build deterministic, stress-oriented samples.
    entity_priority = [
        r for r in entities
        if r.get("mention_window_mode","") != "MODEL_WINDOW"
        or r.get("mention_match_mode","") == "PDF_LIGATURE_AND_WHITESPACE_NORMALIZED"
    ]
    entity_rest = [r for r in entities if r not in entity_priority]
    entity_sample = pick(entity_priority, int(cfg["sample"]["entities_priority"]), rng)
    remaining = int(cfg["sample"]["entities_total"]) - len(entity_sample)
    entity_sample += pick(
        [r for r in entity_rest if r not in entity_sample],
        max(0, remaining), rng
    )

    event_priority = [
        r for r in events
        if r.get("mention_window_mode","") != "MODEL_WINDOW"
        or r.get("mention_match_mode","") == "PDF_LIGATURE_AND_WHITESPACE_NORMALIZED"
    ]
    event_rest = [r for r in events if r not in event_priority]
    event_sample = pick(event_priority, int(cfg["sample"]["events_priority"]), rng)
    remaining = int(cfg["sample"]["events_total"]) - len(event_sample)
    event_sample += pick(
        [r for r in event_rest if r not in event_sample],
        max(0, remaining), rng
    )

    rel_priority = [
        r for r in relations
        if r.get("evidence_resolution_mode","") == "LOCAL_ENDPOINT_CLOSURE"
    ]
    rel_rest = [r for r in relations if r not in rel_priority]
    rel_sample = pick(rel_priority, int(cfg["sample"]["relations_priority"]), rng)
    remaining = int(cfg["sample"]["relations_total"]) - len(rel_sample)
    rel_sample += pick(
        [r for r in rel_rest if r not in rel_sample],
        max(0, remaining), rng
    )

    arg_priority = [
        r for r in arguments
        if r.get("evidence_resolution_mode","") == "LOCAL_ENDPOINT_CLOSURE"
    ]
    arg_rest = [r for r in arguments if r not in arg_priority]
    arg_sample = pick(arg_priority, int(cfg["sample"]["arguments_priority"]), rng)
    remaining = int(cfg["sample"]["arguments_total"]) - len(arg_sample)
    arg_sample += pick(
        [r for r in arg_rest if r not in arg_sample],
        max(0, remaining), rng
    )

    qa_rows = []

    for r in entity_sample:
        qa_rows.append({
            "item_kind":"entity",
            "report_id":r["report_id"], "chunk_id":r["chunk_id"], "local_id":r["local_id"],
            "surface_or_trigger":r["surface_form"], "free_form_label":r["semantic_type"],
            "subject_surface":"", "relation_or_role":"", "object_or_argument_surface":"",
            "mention_match_mode":r.get("mention_match_mode",""),
            "mention_window_mode":r.get("mention_window_mode",""),
            "evidence_resolution_mode":r.get("evidence_resolution_mode",""),
            "evidence_text_original":r.get("evidence_text_original",""),
        })

    for r in event_sample:
        qa_rows.append({
            "item_kind":"event",
            "report_id":r["report_id"], "chunk_id":r["chunk_id"], "local_id":r["local_id"],
            "surface_or_trigger":r["trigger_surface"], "free_form_label":r["event_type"],
            "subject_surface":"", "relation_or_role":"", "object_or_argument_surface":"",
            "mention_match_mode":r.get("mention_match_mode",""),
            "mention_window_mode":r.get("mention_window_mode",""),
            "evidence_resolution_mode":r.get("evidence_resolution_mode",""),
            "evidence_text_original":r.get("evidence_text_original",""),
        })

    for r in rel_sample:
        qa_rows.append({
            "item_kind":"entity_relation",
            "report_id":r["report_id"], "chunk_id":r["chunk_id"], "local_id":r["local_id"],
            "surface_or_trigger":"", "free_form_label":"",
            "subject_surface":r["subject_surface"],
            "relation_or_role":r["relation_label"],
            "object_or_argument_surface":r["object_surface"],
            "mention_match_mode":"",
            "mention_window_mode":"",
            "evidence_resolution_mode":r.get("evidence_resolution_mode",""),
            "evidence_text_original":r.get("evidence_text_original",""),
        })

    for r in arg_sample:
        qa_rows.append({
            "item_kind":"event_argument",
            "report_id":r["report_id"], "chunk_id":r["chunk_id"], "local_id":r["local_id"],
            "surface_or_trigger":r["event_trigger_surface"], "free_form_label":"",
            "subject_surface":r["event_trigger_surface"],
            "relation_or_role":r["role_label"],
            "object_or_argument_surface":r["argument_surface"],
            "mention_match_mode":"",
            "mention_window_mode":"",
            "evidence_resolution_mode":r.get("evidence_resolution_mode",""),
            "evidence_text_original":r.get("evidence_text_original",""),
        })

    qa_rows.sort(key=lambda r: (
        {"entity":0,"event":1,"entity_relation":2,"event_argument":3}[r["item_kind"]],
        r["chunk_id"], r["local_id"]
    ))

    for i, r in enumerate(qa_rows, start=1):
        r["qa_id"] = f"V52R1QA{i:03d}"
        r["review_grounding_ok"] = ""
        r["review_semantic_label_ok"] = ""
        r["review_assertion_supported"] = ""
        r["review_overall_ok"] = ""
        r["review_notes"] = ""

    fields = [
        "qa_id","item_kind","report_id","chunk_id","local_id",
        "surface_or_trigger","free_form_label",
        "subject_surface","relation_or_role","object_or_argument_surface",
        "mention_match_mode","mention_window_mode","evidence_resolution_mode",
        "evidence_text_original",
        "review_grounding_ok","review_semantic_label_ok",
        "review_assertion_supported","review_overall_ok","review_notes",
    ]
    write_csv(out/"manual_v5_2_r1_qa.csv", qa_rows, fields)

    problem_statuses = {"INVALID","VALID_EMPTY"}
    problem_rows = []
    for r in chunk_validation:
        if r["status"] in problem_statuses:
            c = chunk_by_id[r["chunk_id"]]
            problem_rows.append({
                "report_id":r["report_id"],
                "chunk_id":r["chunk_id"],
                "status":r["status"],
                "proposed_items":r["proposed_items"],
                "accepted_items":r["accepted_items"],
                "rejections":r["rejections"],
                "text":c["text"],
                "review_status_expected":"",  # YES if the status is reasonable
                "review_notes":"",
            })

    write_csv(
        out/"manual_v5_2_r1_problem_chunks.csv",
        problem_rows,
        [
            "report_id","chunk_id","status","proposed_items","accepted_items","rejections",
            "text","review_status_expected","review_notes",
        ]
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "qa_rows": len(qa_rows),
        "qa_by_kind": dict(Counter(r["item_kind"] for r in qa_rows)),
        "problem_chunks": len(problem_rows),
        "problem_chunk_statuses": dict(Counter(r["status"] for r in problem_rows)),
        "sample_policy": {
            "entities_total": int(cfg["sample"]["entities_total"]),
            "events_total": int(cfg["sample"]["events_total"]),
            "relations_total": int(cfg["sample"]["relations_total"]),
            "arguments_total": int(cfg["sample"]["arguments_total"]),
            "oversample_adjacent_window_and_pdf_ligature_mentions": True,
            "oversample_local_endpoint_closure_assertions": True,
        },
        "review_labels": ["YES","NO","UNCERTAIN"],
        "purpose": (
            "Human engineering QA of V5.2+Grounding-R1 on the 30-chunk challenge "
            "before any 310-chunk Test20 run."
        ),
    }

    (out/"qa_prepare_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("WEEK2_V5_2_R1_MANUAL_QA_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"QA file: {out/'manual_v5_2_r1_qa.csv'}")
    print(f"Problem chunks: {out/'manual_v5_2_r1_problem_chunks.csv'}")


if __name__ == "__main__":
    main()
