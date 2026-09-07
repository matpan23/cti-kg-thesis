from __future__ import annotations

import argparse
import csv
import json
import shutil
from collections import Counter
from pathlib import Path

import yaml

EXPECTED = {
    "test20_chunks": 310,
    "recovery_targets": 29,
    "baseline_target_valid_empty": 29,
    "combined_status_counts": {
        "VALID": 46,
        "VALID_EMPTY": 12,
        "VALID_WITH_REJECTIONS": 243,
        "INVALID": 9,
    },
    "combined_accepted": {
        "entities": 2977,
        "events": 1128,
        "entity_relations": 394,
        "event_arguments": 953,
    },
    "combined_accepted_total": 5452,
    "combined_item_rejections": 1892,
}

BASELINE_SOURCE = "BASELINE_V5_2_GROUNDING_R1"
RECOVERY_PREFIX = "RECOVERY_"

KINDS = {
    "entity_mentions": ("entity_mentions.csv", "candidate_entity_mentions.csv"),
    "event_mentions": ("event_mentions.csv", "candidate_event_mentions.csv"),
    "entity_relations": ("entity_relations.csv", "candidate_entity_relations.csv"),
    "event_arguments": ("event_arguments.csv", "candidate_event_arguments.csv"),
}


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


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


def union_fields(rows: list[dict], preferred: list[str] | None = None) -> list[str]:
    fields = []
    seen = set()
    for f in (preferred or []):
        if f not in seen:
            fields.append(f)
            seen.add(f)
    for r in rows:
        for k in r:
            if k not in seen:
                fields.append(k)
                seen.add(k)
    return fields


def normalize_status_counts(rows: list[dict]) -> dict:
    c = Counter(r["status"] for r in rows)
    return {k: c[k] for k in ("VALID", "VALID_EMPTY", "VALID_WITH_REJECTIONS", "INVALID") if c[k]}


def provenance_for_recovery(row: dict) -> str:
    stage = row.get("recovery_stage", "").strip()
    if not stage:
        raise SystemExit(
            f"Recovery row is missing recovery_stage: chunk={row.get('chunk_id')} "
            f"local_id={row.get('local_id', '')}"
        )
    return RECOVERY_PREFIX + stage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    baseline_dir = Path(cfg["paths"]["baseline_grounding_r1_dir"])
    candidate_dir = Path(cfg["paths"]["candidate_recovery_dir"])
    policy_dir = Path(cfg["paths"]["authoritative_policy_dir"])
    test20_chunks_path = Path(cfg["paths"]["test20_chunks"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    policy_path = policy_dir / "authoritative_test20_recovery_policy.json"
    qa_overlay_path = policy_dir / "authoritative_recovery_qa_overlay.csv"
    residual_policy_path = policy_dir / "authoritative_recovery_residual_chunk_policy.csv"

    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    if policy["status"] != "AUTHORITATIVE_RECOVERY_POLICY_FROZEN_NOT_YET_MATERIALIZED_IN_COMBINED_TEST20":
        raise SystemExit("Authoritative recovery policy is not in the expected frozen state")
    if policy["azure_calls_made"] != 0:
        raise SystemExit("Unexpected Azure calls recorded in policy")

    test20_chunks = read_jsonl(test20_chunks_path)
    if len(test20_chunks) != EXPECTED["test20_chunks"]:
        raise SystemExit(
            f"Expected {EXPECTED['test20_chunks']} Test20 chunks, got {len(test20_chunks)}"
        )
    test20_ids = [r["chunk_id"] for r in test20_chunks]
    if len(test20_ids) != len(set(test20_ids)):
        raise SystemExit("Duplicate chunk IDs in Test20 chunks")
    test20_id_set = set(test20_ids)

    baseline_validation = read_csv(baseline_dir / "chunk_validation.csv")
    candidate_validation = read_csv(candidate_dir / "candidate_chunk_validation.csv")

    if len(baseline_validation) != EXPECTED["test20_chunks"]:
        raise SystemExit(
            f"Expected {EXPECTED['test20_chunks']} baseline validation rows, "
            f"got {len(baseline_validation)}"
        )
    baseline_ids = [r["chunk_id"] for r in baseline_validation]
    if len(baseline_ids) != len(set(baseline_ids)):
        raise SystemExit("Duplicate chunk IDs in baseline validation")
    if set(baseline_ids) != test20_id_set:
        raise SystemExit("Baseline validation chunk IDs do not exactly match Test20 chunk IDs")

    recovery_ids = {r["chunk_id"] for r in candidate_validation}
    if len(recovery_ids) != EXPECTED["recovery_targets"]:
        raise SystemExit(
            f"Expected {EXPECTED['recovery_targets']} recovery target chunk IDs, "
            f"got {len(recovery_ids)}"
        )
    if not recovery_ids.issubset(test20_id_set):
        raise SystemExit("Recovery target IDs are not a subset of Test20")

    baseline_target_rows = [r for r in baseline_validation if r["chunk_id"] in recovery_ids]
    if len(baseline_target_rows) != EXPECTED["baseline_target_valid_empty"]:
        raise SystemExit("Baseline recovery-target row count mismatch")
    bad_targets = [
        r for r in baseline_target_rows
        if r["status"] != "VALID_EMPTY" or int(r["accepted_items"]) != 0
    ]
    if bad_targets:
        raise SystemExit(
            "Recovery replacement safety gate failed: all 29 baseline target chunks must "
            "be VALID_EMPTY with accepted_items=0. Examples:\n"
            + json.dumps(bad_targets[:5], indent=2)
        )

    # ------------------------------------------------------------------
    # Materialize chunk validation: preserve baseline for 281 chunks,
    # replace exactly the 29 recovery targets with the frozen candidate.
    # ------------------------------------------------------------------
    combined_validation = []
    for r in baseline_validation:
        if r["chunk_id"] in recovery_ids:
            continue
        x = dict(r)
        x["authoritative_source_stage"] = BASELINE_SOURCE
        x["replaced_baseline_valid_empty"] = "NO"
        combined_validation.append(x)

    for r in candidate_validation:
        x = dict(r)
        x["authoritative_source_stage"] = provenance_for_recovery(r)
        x["replaced_baseline_valid_empty"] = "YES"
        combined_validation.append(x)

    order = {cid: i for i, cid in enumerate(test20_ids)}
    combined_validation.sort(key=lambda r: order[r["chunk_id"]])

    if len(combined_validation) != EXPECTED["test20_chunks"]:
        raise SystemExit("Combined validation does not contain exactly 310 rows")
    if len({r["chunk_id"] for r in combined_validation}) != EXPECTED["test20_chunks"]:
        raise SystemExit("Combined validation chunk IDs are not unique")

    combined_status_counts = normalize_status_counts(combined_validation)
    if combined_status_counts != EXPECTED["combined_status_counts"]:
        raise SystemExit(
            "Combined status-count mismatch:\n"
            + json.dumps(
                {"observed": combined_status_counts,
                 "expected": EXPECTED["combined_status_counts"]},
                indent=2,
            )
        )

    write_csv(
        out / "chunk_validation.csv",
        combined_validation,
        union_fields(
            combined_validation,
            [
                "report_id", "chunk_id", "proposed_items", "accepted_items",
                "rejections", "status", "authoritative_source_stage",
                "replaced_baseline_valid_empty",
            ],
        ),
    )

    # ------------------------------------------------------------------
    # Materialize accepted item CSVs. Baseline target chunks are known
    # VALID_EMPTY/accepted=0, so their accepted-item rows must be absent.
    # Still gate explicitly against accidental target rows.
    # ------------------------------------------------------------------
    accepted_counts = {}
    for kind, (baseline_name, candidate_name) in KINDS.items():
        baseline_rows = read_csv(baseline_dir / baseline_name)
        candidate_rows = read_csv(candidate_dir / candidate_name)

        accidental_baseline_target_rows = [
            r for r in baseline_rows if r["chunk_id"] in recovery_ids
        ]
        if accidental_baseline_target_rows:
            raise SystemExit(
                f"{baseline_name} unexpectedly contains rows for baseline VALID_EMPTY "
                f"recovery targets"
            )

        combined = []
        for r in baseline_rows:
            x = dict(r)
            x["authoritative_source_stage"] = BASELINE_SOURCE
            combined.append(x)
        for r in candidate_rows:
            x = dict(r)
            x["authoritative_source_stage"] = provenance_for_recovery(r)
            combined.append(x)

        combined.sort(
            key=lambda r: (
                order[r["chunk_id"]],
                r.get("local_id", ""),
            )
        )
        write_csv(
            out / baseline_name,
            combined,
            union_fields(combined, ["report_id", "chunk_id", "local_id"]),
        )
        accepted_counts[kind.replace("_mentions", "").replace("_", "_")] = len(combined)

    normalized_accepted = {
        "entities": accepted_counts["entity"],
        "events": accepted_counts["event"],
        "entity_relations": accepted_counts["entity_relations"],
        "event_arguments": accepted_counts["event_arguments"],
    }
    if normalized_accepted != EXPECTED["combined_accepted"]:
        raise SystemExit(
            "Combined accepted-count mismatch:\n"
            + json.dumps(
                {"observed": normalized_accepted,
                 "expected": EXPECTED["combined_accepted"]},
                indent=2,
            )
        )
    accepted_total = sum(normalized_accepted.values())
    if accepted_total != EXPECTED["combined_accepted_total"]:
        raise SystemExit(
            f"Combined accepted total mismatch: {accepted_total} != "
            f"{EXPECTED['combined_accepted_total']}"
        )

    # ------------------------------------------------------------------
    # Rejections: baseline target VALID_EMPTY chunks have no proposed items
    # and therefore should not contribute baseline rejection rows. Gate this.
    # ------------------------------------------------------------------
    baseline_rejections = read_csv(baseline_dir / "item_rejections.csv")
    candidate_rejections = read_csv(candidate_dir / "candidate_item_rejections.csv")

    accidental_target_rejections = [
        r for r in baseline_rejections if r["chunk_id"] in recovery_ids
    ]
    if accidental_target_rejections:
        raise SystemExit(
            "Baseline rejection file unexpectedly contains rows for recovery-target VALID_EMPTY chunks"
        )

    combined_rejections = []
    for r in baseline_rejections:
        x = dict(r)
        x["authoritative_source_stage"] = BASELINE_SOURCE
        combined_rejections.append(x)
    for r in candidate_rejections:
        x = dict(r)
        x["authoritative_source_stage"] = provenance_for_recovery(r)
        combined_rejections.append(x)

    combined_rejections.sort(
        key=lambda r: (
            order[r["chunk_id"]],
            r.get("item_kind", ""),
            r.get("local_id", ""),
        )
    )
    if len(combined_rejections) != EXPECTED["combined_item_rejections"]:
        raise SystemExit(
            f"Combined item rejection mismatch: {len(combined_rejections)} != "
            f"{EXPECTED['combined_item_rejections']}"
        )
    write_csv(
        out / "item_rejections.csv",
        combined_rejections,
        union_fields(
            combined_rejections,
            ["report_id", "chunk_id", "item_kind", "local_id", "reason"],
        ),
    )

    # ------------------------------------------------------------------
    # Explicit per-chunk provenance ledger.
    # ------------------------------------------------------------------
    provenance = []
    candidate_by_id = {r["chunk_id"]: r for r in candidate_validation}
    for cid in test20_ids:
        chunk = next(r for r in test20_chunks if r["chunk_id"] == cid)
        if cid in recovery_ids:
            source = provenance_for_recovery(candidate_by_id[cid])
            replaced = "YES"
        else:
            source = BASELINE_SOURCE
            replaced = "NO"
        provenance.append({
            "report_id": chunk["report_id"],
            "chunk_id": cid,
            "authoritative_source_stage": source,
            "baseline_valid_empty_replaced": replaced,
        })
    write_csv(
        out / "authoritative_chunk_provenance.csv",
        provenance,
        [
            "report_id", "chunk_id", "authoritative_source_stage",
            "baseline_valid_empty_replaced",
        ],
    )

    # Keep the frozen HUMAN_CONFIRMED overlay/policy beside the materialized output.
    shutil.copy2(qa_overlay_path, out / "authoritative_recovery_qa_overlay.csv")
    shutil.copy2(
        residual_policy_path,
        out / "authoritative_recovery_residual_chunk_policy.csv",
    )
    shutil.copy2(
        policy_path,
        out / "authoritative_test20_recovery_policy.json",
    )

    recovery_source_counts = Counter(
        r["authoritative_source_stage"]
        for r in combined_validation
        if r["replaced_baseline_valid_empty"] == "YES"
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "AUTHORITATIVE_COMBINED_TEST20_MATERIALIZED",
        "azure_calls_made": 0,
        "chunks_total": len(combined_validation),
        "replacement_policy": {
            "baseline": "V5.2 + Grounding R1 Test20",
            "baseline_chunks_kept": EXPECTED["test20_chunks"] - EXPECTED["recovery_targets"],
            "recovery_chunks_replaced": EXPECTED["recovery_targets"],
            "replacement_precondition_verified": (
                "all 29 replaced baseline chunks were VALID_EMPTY with accepted_items=0"
            ),
            "r3_2_used": False,
        },
        "chunk_status_counts": combined_status_counts,
        "accepted": normalized_accepted,
        "accepted_total": accepted_total,
        "item_rejections": len(combined_rejections),
        "recovery_source_chunk_counts": dict(sorted(recovery_source_counts.items())),
        "human_qa_overlay": {
            "preserved_non_mutating": True,
            "status": "HUMAN_CONFIRMED",
            "overall": {"YES": 70, "NO": 18, "UNCERTAIN": 12},
            "not_global_accuracy": True,
        },
        "known_residuals": {
            "valid_empty_total_after_materialization": combined_status_counts["VALID_EMPTY"],
            "human_confirmed_recovery_residual_recall_misses": 2,
            "human_confirmed_recovery_acceptable_empty": 1,
            "baseline_invalid_chunks_preserved": combined_status_counts["INVALID"],
            "note": (
                "The 9 baseline INVALID chunks remain unchanged. The previously identified "
                "2 semantic INVALID Test20 chunks are not repaired by this recovery materialization."
            ),
        },
        "provenance": {
            "per_chunk_ledger_written": True,
            "item_source_stage_written": True,
            "original_report_chunk_ids_preserved": True,
        },
        "full_corpus_scale_started": False,
        "next_gate": (
            "Audit the materialized authoritative Test20 counts and known residual INVALID/VALID_EMPTY "
            "cases; only then decide whether the extraction prompt is frozen for full-corpus scale."
        ),
        "outputs": {
            "output_dir": str(out).replace("\\", "/"),
            "chunk_validation": "chunk_validation.csv",
            "entity_mentions": "entity_mentions.csv",
            "event_mentions": "event_mentions.csv",
            "entity_relations": "entity_relations.csv",
            "event_arguments": "event_arguments.csv",
            "item_rejections": "item_rejections.csv",
            "chunk_provenance": "authoritative_chunk_provenance.csv",
            "qa_overlay": "authoritative_recovery_qa_overlay.csv",
            "residual_policy": "authoritative_recovery_residual_chunk_policy.csv",
        },
    }

    (out / "authoritative_combined_test20_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK2_V5_2_TEST20_AUTHORITATIVE_MATERIALIZE_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
