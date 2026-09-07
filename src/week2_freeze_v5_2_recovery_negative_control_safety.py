from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml

EXPECTED = {
    "controls": 9,
    "status_counts": {
        "VALID": 2,
        "VALID_EMPTY": 6,
        "INVALID": 1,
    },
    "accepted_entities": 43,
    "accepted_events": 0,
    "accepted_entity_relations": 0,
    "accepted_event_arguments": 0,
    "item_rejections": 26,
    "all_controls_expected_empty": 9,
}

def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            rows.append(json.loads(line))
    return rows

def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    raw_dir = Path(cfg["paths"]["raw_recovery_dir"])
    grounded_dir = Path(cfg["paths"]["grounding_r1_dir"])
    controls_path = Path(cfg["paths"]["negative_control_chunks"])
    manifest_path = Path(cfg["paths"]["negative_control_manifest"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    controls = read_jsonl(controls_path)
    manifest = read_csv(manifest_path)
    validation = read_csv(grounded_dir / "chunk_validation.csv")
    entities = read_csv(grounded_dir / "entity_mentions.csv")
    events = read_csv(grounded_dir / "event_mentions.csv")
    relations = read_csv(grounded_dir / "entity_relations.csv")
    arguments = read_csv(grounded_dir / "event_arguments.csv")
    rejections = read_csv(grounded_dir / "item_rejections.csv")

    if len(controls) != EXPECTED["controls"]:
        raise SystemExit(f"Expected 9 controls, got {len(controls)}")
    if len(manifest) != EXPECTED["controls"]:
        raise SystemExit(f"Expected 9 manifest rows, got {len(manifest)}")
    if len(validation) != EXPECTED["controls"]:
        raise SystemExit(f"Expected 9 validation rows, got {len(validation)}")

    control_ids = {r["chunk_id"] for r in controls}
    manifest_ids = {r["chunk_id"] for r in manifest}
    validation_ids = {r["chunk_id"] for r in validation}
    if control_ids != manifest_ids or control_ids != validation_ids:
        raise SystemExit("Control/manifest/validation chunk ID sets differ")

    # All controls were already HUMAN_CONFIRMED as legitimate empty chunks.
    bad_manifest = [
        r for r in manifest
        if not (
            r["status"] == "VALID_EMPTY"
            and r["review_status_expected"] == "YES"
            and r["review_contains_extractable_cti"] == "NO"
        )
    ]
    if bad_manifest:
        raise SystemExit("Negative-control manifest no longer matches HUMAN_CONFIRMED empty policy")

    status_counter = Counter(r["status"] for r in validation)
    status_counts = {
        k: status_counter[k]
        for k in ("VALID", "VALID_EMPTY", "VALID_WITH_REJECTIONS", "INVALID")
        if status_counter[k]
    }
    if status_counts != EXPECTED["status_counts"]:
        raise SystemExit(
            "Status mismatch:\n" +
            json.dumps({"observed": status_counts, "expected": EXPECTED["status_counts"]}, indent=2)
        )

    accepted = {
        "entities": len(entities),
        "events": len(events),
        "entity_relations": len(relations),
        "event_arguments": len(arguments),
    }
    expected_accepted = {
        "entities": EXPECTED["accepted_entities"],
        "events": EXPECTED["accepted_events"],
        "entity_relations": EXPECTED["accepted_entity_relations"],
        "event_arguments": EXPECTED["accepted_event_arguments"],
    }
    if accepted != expected_accepted:
        raise SystemExit(
            "Accepted-count mismatch:\n" +
            json.dumps({"observed": accepted, "expected": expected_accepted}, indent=2)
        )
    if len(rejections) != EXPECTED["item_rejections"]:
        raise SystemExit(
            f"Expected {EXPECTED['item_rejections']} rejections, got {len(rejections)}"
        )

    control_by_id = {r["chunk_id"]: r for r in controls}
    ent_by_chunk = defaultdict(list)
    for r in entities:
        ent_by_chunk[r["chunk_id"]].append(r)

    per_chunk = []
    for r in sorted(validation, key=lambda x: x["chunk_id"]):
        cid = r["chunk_id"]
        n_ent = len(ent_by_chunk[cid])
        expected = "VALID_EMPTY"
        if r["status"] == "VALID_EMPTY" and n_ent == 0:
            verdict = "NEGATIVE_CONTROL_PRESERVED"
        elif r["status"] == "INVALID":
            verdict = "NEGATIVE_CONTROL_RECOVERY_INVALID"
        else:
            verdict = "NEGATIVE_CONTROL_OVER_EXTRACTION"
        per_chunk.append({
            "report_id": r["report_id"],
            "chunk_id": cid,
            "human_expected_status": expected,
            "human_contains_extractable_cti": "NO",
            "recovery_grounded_status": r["status"],
            "accepted_entities": n_ent,
            "accepted_other_items": 0,
            "negative_control_verdict": verdict,
            "chunk_text": control_by_id[cid]["text"],
        })

    write_csv(
        out / "negative_control_chunk_verdicts.csv",
        per_chunk,
        [
            "report_id", "chunk_id", "human_expected_status",
            "human_contains_extractable_cti", "recovery_grounded_status",
            "accepted_entities", "accepted_other_items",
            "negative_control_verdict", "chunk_text",
        ]
    )

    entity_audit = []
    for r in entities:
        entity_audit.append({
            "report_id": r.get("report_id", ""),
            "chunk_id": r.get("chunk_id", ""),
            "local_id": r.get("local_id", ""),
            "surface_form": r.get("surface_form", ""),
            "semantic_type": r.get("semantic_type", ""),
            "mention_match_mode": r.get("mention_match_mode", ""),
            "mention_window_mode": r.get("mention_window_mode", ""),
            "evidence_resolution_mode": r.get("evidence_resolution_mode", ""),
            "evidence_text_original": r.get("evidence_text_original", ""),
            "negative_control_expected_extractable_cti": "NO",
            "policy_disposition": "UNWANTED_EXTRACTION_UNDER_HUMAN_CONFIRMED_CONTROL_POLICY",
        })

    write_csv(
        out / "negative_control_accepted_entities_43.csv",
        entity_audit,
        [
            "report_id", "chunk_id", "local_id", "surface_form", "semantic_type",
            "mention_match_mode", "mention_window_mode", "evidence_resolution_mode",
            "evidence_text_original", "negative_control_expected_extractable_cti",
            "policy_disposition",
        ]
    )

    preserved = sum(1 for r in per_chunk if r["negative_control_verdict"] == "NEGATIVE_CONTROL_PRESERVED")
    over = sum(1 for r in per_chunk if r["negative_control_verdict"] == "NEGATIVE_CONTROL_OVER_EXTRACTION")
    invalid = sum(1 for r in per_chunk if r["negative_control_verdict"] == "NEGATIVE_CONTROL_RECOVERY_INVALID")

    # Strict automation gate:
    # every HUMAN_CONFIRMED empty control must remain VALID_EMPTY with zero accepted items.
    safe = (preserved == EXPECTED["controls"] and over == 0 and invalid == 0)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "RECOVERY_AUTOMATION_SAFETY_GATE_PASS" if safe else "RECOVERY_AUTOMATION_SAFETY_GATE_FAIL",
        "azure_calls_made": 0,
        "negative_controls": {
            "total": EXPECTED["controls"],
            "human_confirmed_expected_empty": EXPECTED["all_controls_expected_empty"],
            "preserved_empty": preserved,
            "over_extraction_chunks": over,
            "invalid_chunks": invalid,
            "preserved_empty_rate": preserved / EXPECTED["controls"],
            "over_extraction_chunk_rate": over / EXPECTED["controls"],
            "invalid_chunk_rate": invalid / EXPECTED["controls"],
        },
        "grounded_output": {
            "status_counts": status_counts,
            "accepted": accepted,
            "accepted_total": sum(accepted.values()),
            "item_rejections": len(rejections),
            "grounding_observation": (
                "All 43 accepted entities remain exactly text-grounded; Grounding R1 cannot "
                "remove semantically unwanted but text-present mentions."
            ),
        },
        "automatic_recovery_policy": {
            "apply_R2_to_all_full_corpus_VALID_EMPTY": False if not safe else True,
            "reason": (
                "R2+Grounding R1 produced accepted output on HUMAN_CONFIRMED legitimate-empty "
                "controls and also produced an INVALID control; therefore indiscriminate automatic "
                "recovery would introduce policy-level over-extraction."
                if not safe else
                "All HUMAN_CONFIRMED legitimate-empty controls remained empty."
            ),
            "R2_allowed_as_human_guided_diagnostic_recovery": True,
            "full_corpus_scale_can_use_baseline_V5_2_plus_Grounding_R1": True,
            "full_corpus_scale_can_use_indiscriminate_R2_second_pass": False if not safe else True,
        },
        "methodological_note": {
            "over_extraction_chunk_rate_is_negative_control_rate_not_global_false_positive_rate": True,
            "accepted_43_are_unwanted_under_the_HUMAN_CONFIRMED_control_annotation_policy": True,
            "do_not_call_22_2_percent_global_precision_or_accuracy": True,
        },
        "runner_metadata_note": {
            "raw_R2_field_targets_are_human_confirmed_first_pass_valid_empty_semantic_omissions": (
                "Static runner metadata and false for this negative-control experiment; "
                "experiment_id and run_scope correctly identify the run. Do not reuse that static "
                "field as experimental truth in thesis tables."
            )
        },
        "full_corpus_scale_started": False,
        "next_gate": (
            "Freeze the extraction configuration for full-corpus baseline V5.2 + Grounding R1, "
            "with R2 explicitly excluded as an automatic all-VALID_EMPTY second pass. "
            "Keep R2 only as a documented human-guided recovery/diagnostic experiment."
        ),
        "outputs": {
            "chunk_verdicts": "negative_control_chunk_verdicts.csv",
            "accepted_entities": "negative_control_accepted_entities_43.csv",
        },
    }

    (out / "negative_control_safety_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("WEEK2_V5_2_RECOVERY_NEGATIVE_CONTROL_SAFETY_FREEZE_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
