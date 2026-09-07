from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import yaml

EXPECTED = {
    "candidate_chunks_total": 29,
    "candidate_nonempty": 26,
    "candidate_valid_empty": 3,
    "accepted_total": 208,
    "qa_rows": 100,
    "qa_overall": {"YES": 70, "NO": 18, "UNCERTAIN": 12},
    "qa_grounding": {"YES": 100},
    "residual_recall_misses": 2,
    "residual_acceptable_empty": 1,
}

REVIEW_KEY_FIELDS = ("chunk_id", "item_kind", "local_id")


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def norm_counts(values) -> dict:
    c = Counter(values)
    return {k: c[k] for k in ("YES", "NO", "UNCERTAIN") if c[k]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    candidate_dir = Path(cfg["paths"]["candidate_dir"])
    human_dir = Path(cfg["paths"]["human_confirmed_dir"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    candidate_summary_path = candidate_dir / "candidate_recovery_summary.json"
    human_summary_path = human_dir / "human_confirmed_recovery_qa_summary.json"
    qa_path = human_dir / "manual_recovery_semantic_qa_100_HUMAN_CONFIRMED.csv"
    residual_path = human_dir / "manual_residual_valid_empty_review_3_HUMAN_CONFIRMED.csv"

    candidate_summary = json.loads(candidate_summary_path.read_text(encoding="utf-8"))
    human_summary = json.loads(human_summary_path.read_text(encoding="utf-8"))
    qa = read_csv(qa_path)
    residual = read_csv(residual_path)

    observed = {
        "candidate_chunks_total": candidate_summary["chunks_total"],
        "candidate_nonempty": candidate_summary["nonempty_recovered_chunks"],
        "candidate_valid_empty": candidate_summary["chunk_status_counts"].get("VALID_EMPTY", 0),
        "accepted_total": candidate_summary["accepted_total"],
        "qa_rows": len(qa),
        "qa_overall": norm_counts(r["review_overall_correct"] for r in qa),
        "qa_grounding": norm_counts(r["review_grounding_correct"] for r in qa),
        "residual_recall_misses": human_summary["residual_valid_empty"]["remaining_recall_misses"],
        "residual_acceptable_empty": human_summary["residual_valid_empty"]["acceptable_empty_under_refined_policy"],
    }

    mismatches = {
        k: {"observed": observed[k], "expected": EXPECTED[k]}
        for k in EXPECTED if observed[k] != EXPECTED[k]
    }
    if mismatches:
        raise SystemExit("AUTHORITATIVE POLICY integrity mismatch:\n" + json.dumps(mismatches, indent=2))

    if candidate_summary["status"] != "CANDIDATE_NOT_AUTHORITATIVE_PENDING_HUMAN_QA":
        raise SystemExit("Unexpected candidate summary status")
    if human_summary["status"] != "HUMAN_CONFIRMED":
        raise SystemExit("Human QA is not HUMAN_CONFIRMED")

    # QA overlay is deliberately non-mutating: it records quality labels without
    # manually editing the algorithmic extraction. This avoids selectively correcting
    # only sampled outputs and biasing the Test20 run.
    overlay = []
    for r in qa:
        overall = r["review_overall_correct"]
        if overall == "YES":
            disposition = "HUMAN_QA_YES_KEEP_ALGORITHMIC_OUTPUT"
        elif overall == "NO":
            disposition = "HUMAN_QA_NO_FLAG_ALGORITHMIC_OUTPUT"
        else:
            disposition = "HUMAN_QA_UNCERTAIN_FLAG_ALGORITHMIC_OUTPUT"
        overlay.append({
            "qa_id": r["qa_id"],
            "recovery_stage": r["recovery_stage"],
            "chunk_id": r["chunk_id"],
            "item_kind": r["item_kind"],
            "local_id": r["local_id"],
            "review_grounding_correct": r["review_grounding_correct"],
            "review_semantic_label_correct": r["review_semantic_label_correct"],
            "review_assertion_supported": r["review_assertion_supported"],
            "review_overall_correct": overall,
            "authoritative_qa_disposition": disposition,
            "review_notes": r["review_notes"],
        })

    write_csv(
        out / "authoritative_recovery_qa_overlay.csv",
        overlay,
        [
            "qa_id", "recovery_stage", "chunk_id", "item_kind", "local_id",
            "review_grounding_correct", "review_semantic_label_correct",
            "review_assertion_supported", "review_overall_correct",
            "authoritative_qa_disposition", "review_notes",
        ],
    )

    residual_policy = []
    for r in residual:
        if (
            r["review_final_empty_expected"] == "YES"
            and r["review_contains_required_semantic_item"] == "NO"
        ):
            disposition = "HUMAN_CONFIRMED_ACCEPTABLE_EMPTY"
        elif (
            r["review_final_empty_expected"] == "NO"
            and r["review_contains_required_semantic_item"] == "YES"
        ):
            disposition = "HUMAN_CONFIRMED_RESIDUAL_RECALL_MISS"
        else:
            raise SystemExit(
                f"Unexpected residual review combination for {r['chunk_id']}: "
                f"{r['review_final_empty_expected']} / "
                f"{r['review_contains_required_semantic_item']}"
            )
        residual_policy.append({
            "chunk_id": r["chunk_id"],
            "report_id": r["report_id"],
            "machine_status": r["status"],
            "review_final_empty_expected": r["review_final_empty_expected"],
            "review_contains_required_semantic_item": r["review_contains_required_semantic_item"],
            "authoritative_chunk_disposition": disposition,
            "review_notes": r["review_notes"],
        })

    write_csv(
        out / "authoritative_recovery_residual_chunk_policy.csv",
        residual_policy,
        [
            "chunk_id", "report_id", "machine_status",
            "review_final_empty_expected",
            "review_contains_required_semantic_item",
            "authoritative_chunk_disposition", "review_notes",
        ],
    )

    policy = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "AUTHORITATIVE_RECOVERY_POLICY_FROZEN_NOT_YET_MATERIALIZED_IN_COMBINED_TEST20",
        "azure_calls_made": 0,
        "scope": {
            "test20_chunks_total": 310,
            "recovery_targets": 29,
            "recovery_nonempty_machine_outputs": 26,
            "residual_valid_empty": 3,
            "full_corpus_scale_started": False,
        },
        "selected_recovery_sources": candidate_summary["candidate_merge_policy"],
        "r3_2_policy": "EXCLUDED_PERMANENTLY_FROM_AUTHORITATIVE_RECOVERY_POLICY",
        "human_qa": {
            "status": "HUMAN_CONFIRMED",
            "rows": 100,
            "grounding": human_summary["qa"]["grounding"],
            "semantic_label": human_summary["qa"]["semantic_label"],
            "overall": human_summary["qa"]["overall"],
            "assertion_supported_nonblank": human_summary["qa"]["assertion_supported_nonblank"],
            "overall_by_kind": human_summary["qa"]["overall_by_kind"],
            "interpretation": (
                "Manual recovery QA only; not a global accuracy estimate. "
                "All accepted entity relations and event arguments in the recovery candidate were reviewed; "
                "entity and event mentions were sampled."
            ),
        },
        "residual_valid_empty_policy": {
            "human_confirmed_recall_misses": 2,
            "human_confirmed_acceptable_empty": 1,
            "do_not_force_additional_prompt_iteration": True,
        },
        "authoritative_output_policy": {
            "machine_output_is_not_manually_rewritten_from_sampled_qa": True,
            "qa_overlay_is_non_mutating": True,
            "qa_NO_and_UNCERTAIN_are_preserved_as_quality_flags": True,
            "reason": (
                "Selective manual correction of only sampled items would bias the algorithmic Test20 output. "
                "The authoritative run preserves the chosen algorithmic recovery output and stores HUMAN_CONFIRMED "
                "QA as a separate evaluation overlay."
            ),
        },
        "future_materialization_policy": {
            "baseline_for_non_recovery_chunks": "V5.2 + Grounding R1 Test20",
            "replace_only_the_29_human_confirmed_first_pass_valid_empty_semantic_omission_chunks": True,
            "recovery_source_for_replaced_chunks": (
                "candidate merge: default R2+R1, R3+R1 overrides for weaponization/SIS scenario, "
                "R3.1+R1 override for title"
            ),
            "preserve_original_report_chunk_provenance": True,
            "preserve_recovery_stage_provenance": True,
            "preserve_human_QA_overlay": True,
            "do_not_use_R3_2": True,
            "do_not_start_full_corpus_scale_yet": True,
        },
        "next_gate": (
            "Materialize the authoritative combined Test20 (310 chunks) with provenance, "
            "then validate counts/status replacement consistency before any full-corpus scale."
        ),
        "outputs": {
            "policy": "authoritative_test20_recovery_policy.json",
            "qa_overlay": "authoritative_recovery_qa_overlay.csv",
            "residual_chunk_policy": "authoritative_recovery_residual_chunk_policy.csv",
        },
    }

    (out / "authoritative_test20_recovery_policy.json").write_text(
        json.dumps(policy, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("WEEK2_V5_2_TEST20_AUTHORITATIVE_RECOVERY_POLICY_FREEZE_OK")
    print(json.dumps(policy, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
