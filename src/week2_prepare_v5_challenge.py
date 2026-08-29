from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import yaml


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, start=1):
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    seed = int(cfg["experiment"]["seed"])
    rng = random.Random(seed)

    qa = read_csv(Path(cfg["paths"]["human_qa_csv"]))
    invalid = read_csv(Path(cfg["paths"]["invalid_chunks_csv"]))
    chunks = read_jsonl(Path(cfg["paths"]["test20_chunks"]))
    chunk_by_id = {r["chunk_id"]: r for r in chunks}

    bad_rows = [r for r in qa if r["review_overall_ok"] in {"NO", "UNCERTAIN"}]
    yes_rows = [r for r in qa if r["review_overall_ok"] == "YES"]

    problem_by_chunk = defaultdict(list)
    for r in bad_rows:
        problem_by_chunk[r["chunk_id"]].append(r)

    roles = {}
    notes = {}

    for chunk_id, rr in sorted(problem_by_chunk.items()):
        roles[chunk_id] = "PROBLEM_QA"
        labels = sorted({r["review_overall_ok"] for r in rr})
        qa_ids = sorted(r["qa_id"] for r in rr)
        notes[chunk_id] = f"Confirmed QA problem/uncertain items: {','.join(qa_ids)}; labels={','.join(labels)}"

    for r in invalid:
        cid = r["chunk_id"]
        roles[cid] = "V4R1_INVALID"
        notes[cid] = "V4+R1 produced zero accepted items; human review said that outcome was not expected."

    positive_candidates = sorted({
        r["chunk_id"] for r in yes_rows
        if r["chunk_id"] not in roles
    })

    control_n = int(cfg["challenge"]["positive_control_chunks"])
    if len(positive_candidates) < control_n:
        raise RuntimeError(
            f"Need {control_n} positive-control chunks, found {len(positive_candidates)}."
        )

    chosen_controls = sorted(rng.sample(positive_candidates, control_n))
    for cid in chosen_controls:
        roles[cid] = "POSITIVE_CONTROL"
        qa_ids = sorted(r["qa_id"] for r in yes_rows if r["chunk_id"] == cid)
        notes[cid] = f"Human-confirmed positive control; QA ids: {','.join(qa_ids)}"

    missing = sorted(set(roles) - set(chunk_by_id))
    if missing:
        raise RuntimeError(f"{len(missing)} challenge chunk IDs are missing from test20_chunks.jsonl")

    selected = [chunk_by_id[cid] for cid in sorted(roles)]
    expected = int(cfg["challenge"]["expected_total_chunks"])
    if len(selected) != expected:
        raise RuntimeError(
            f"Expected {expected} challenge chunks, produced {len(selected)}. "
            "Check that the confirmed QA files are the frozen versions."
        )

    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "challenge_chunks.jsonl", selected)

    manifest = []
    for c in selected:
        cid = c["chunk_id"]
        manifest.append({
            "report_id": c["report_id"],
            "chunk_id": cid,
            "chunk_index": c.get("chunk_index", ""),
            "role": roles[cid],
            "selection_note": notes[cid],
        })

    write_csv(
        out / "challenge_manifest.csv",
        manifest,
        ["report_id", "chunk_id", "chunk_index", "role", "selection_note"],
    )

    role_counts = {}
    for role in roles.values():
        role_counts[role] = role_counts.get(role, 0) + 1

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "challenge_chunks": len(selected),
        "role_counts": role_counts,
        "construction": {
            "all_unique_chunks_with_human_confirmed_NO_or_UNCERTAIN_items": len(problem_by_chunk),
            "all_v4r1_invalid_chunks": len(invalid),
            "positive_controls_seed42": control_n,
        },
        "note": (
            "This is a deterministic engineering challenge set, not a representative sample "
            "and not the Week-4 gold set."
        ),
    }

    (out / "challenge_prepare_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_V5_CHALLENGE_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Challenge written to: {out / 'challenge_chunks.jsonl'}")


if __name__ == "__main__":
    main()
