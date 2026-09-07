from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml

EXPECTED = {
    "qa_rows": 100,
    "grounding": {"YES": 100},
    "semantic_label": {"YES": 72, "NO": 15, "UNCERTAIN": 13},
    "overall": {"YES": 70, "NO": 18, "UNCERTAIN": 12},
    "assertion_supported_nonblank": {"YES": 37, "NO": 12, "UNCERTAIN": 6},
    "overall_by_kind": {
        "entity": {"YES": 16, "NO": 5, "UNCERTAIN": 4},
        "event": {"YES": 18, "NO": 1, "UNCERTAIN": 1},
        "entity_relation": {"YES": 10, "NO": 4},
        "event_argument": {"YES": 26, "NO": 8, "UNCERTAIN": 7},
    },
    "residual_rows": 3,
    "residual_recall_misses": 2,
    "residual_acceptable_empty": 1,
}

REVIEW_FIELDS = [
    "review_grounding_correct",
    "review_semantic_label_correct",
    "review_assertion_supported",
    "review_overall_correct",
    "review_notes",
]


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def norm_counts(counter: Counter) -> dict:
    order = ("YES", "NO", "UNCERTAIN")
    return {k: counter[k] for k in order if counter[k]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    qa_src = Path(cfg["paths"]["candidate_manual_qa"])
    residual_src = Path(cfg["paths"]["candidate_residual_review"])
    qa_patch_path = Path(cfg["paths"]["human_confirmed_qa_patch"])
    residual_patch_path = Path(cfg["paths"]["human_confirmed_residual_patch"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    qa = read_csv(qa_src)
    qa_patch = read_csv(qa_patch_path)
    residual = read_csv(residual_src)
    residual_patch = read_csv(residual_patch_path)

    if len(qa) != EXPECTED["qa_rows"]:
        raise SystemExit(f"Expected {EXPECTED['qa_rows']} QA rows, found {len(qa)}")
    if len(qa_patch) != EXPECTED["qa_rows"]:
        raise SystemExit(f"Expected {EXPECTED['qa_rows']} QA patch rows, found {len(qa_patch)}")
    if len(residual) != EXPECTED["residual_rows"]:
        raise SystemExit(f"Expected {EXPECTED['residual_rows']} residual rows, found {len(residual)}")
    if len(residual_patch) != EXPECTED["residual_rows"]:
        raise SystemExit(f"Expected {EXPECTED['residual_rows']} residual patch rows, found {len(residual_patch)}")

    qa_by_id = {r["qa_id"]: r for r in qa}
    patch_by_id = {r["qa_id"]: r for r in qa_patch}
    if len(qa_by_id) != len(qa) or len(patch_by_id) != len(qa_patch):
        raise SystemExit("Duplicate qa_id detected")
    if set(qa_by_id) != set(patch_by_id):
        raise SystemExit("QA IDs and HUMAN_CONFIRMED patch IDs differ")

    # Preserve the original candidate rows and fill only the review columns.
    merged_qa = []
    for row in qa:
        r = dict(row)
        p = patch_by_id[row["qa_id"]]
        for field in REVIEW_FIELDS:
            r[field] = p.get(field, "")
        r["human_review_status"] = "HUMAN_CONFIRMED"
        merged_qa.append(r)

    resid_by_id = {r["chunk_id"]: r for r in residual}
    resid_patch_by_id = {r["chunk_id"]: r for r in residual_patch}
    if set(resid_by_id) != set(resid_patch_by_id):
        raise SystemExit("Residual chunk IDs and HUMAN_CONFIRMED patch IDs differ")

    merged_resid = []
    for row in residual:
        r = dict(row)
        p = resid_patch_by_id[row["chunk_id"]]
        for field in (
            "review_final_empty_expected",
            "review_contains_required_semantic_item",
            "review_notes",
        ):
            r[field] = p.get(field, "")
        r["human_review_status"] = "HUMAN_CONFIRMED"
        merged_resid.append(r)

    grounding = norm_counts(Counter(r["review_grounding_correct"] for r in merged_qa))
    semantic = norm_counts(Counter(r["review_semantic_label_correct"] for r in merged_qa))
    overall = norm_counts(Counter(r["review_overall_correct"] for r in merged_qa))
    assertion = norm_counts(Counter(
        r["review_assertion_supported"] for r in merged_qa if r["review_assertion_supported"]
    ))

    by_kind_raw = defaultdict(Counter)
    for r in merged_qa:
        by_kind_raw[r["item_kind"]][r["review_overall_correct"]] += 1
    by_kind = {k: norm_counts(v) for k, v in by_kind_raw.items()}

    recall_misses = sum(
        1 for r in merged_resid
        if r["review_final_empty_expected"] == "NO"
        and r["review_contains_required_semantic_item"] == "YES"
    )
    acceptable_empty = sum(
        1 for r in merged_resid
        if r["review_final_empty_expected"] == "YES"
        and r["review_contains_required_semantic_item"] == "NO"
    )

    observed = {
        "qa_rows": len(merged_qa),
        "grounding": grounding,
        "semantic_label": semantic,
        "overall": overall,
        "assertion_supported_nonblank": assertion,
        "overall_by_kind": by_kind,
        "residual_rows": len(merged_resid),
        "residual_recall_misses": recall_misses,
        "residual_acceptable_empty": acceptable_empty,
    }

    mismatches = {}
    for key in (
        "qa_rows", "grounding", "semantic_label", "overall",
        "assertion_supported_nonblank", "overall_by_kind",
        "residual_rows", "residual_recall_misses", "residual_acceptable_empty",
    ):
        if observed[key] != EXPECTED[key]:
            mismatches[key] = {"observed": observed[key], "expected": EXPECTED[key]}
    if mismatches:
        raise SystemExit("HUMAN_CONFIRMED integrity mismatch:\n" + json.dumps(mismatches, indent=2))

    qa_out = out / "manual_recovery_semantic_qa_100_HUMAN_CONFIRMED.csv"
    residual_out = out / "manual_residual_valid_empty_review_3_HUMAN_CONFIRMED.csv"
    qa_fields = list(merged_qa[0].keys())
    residual_fields = list(merged_resid[0].keys())
    write_csv(qa_out, merged_qa, qa_fields)
    write_csv(residual_out, merged_resid, residual_fields)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "HUMAN_CONFIRMED",
        "azure_calls_made": 0,
        "human_confirmation": {
            "confirmed_by_user": True,
            "review_scope": "100-item recovery semantic QA + 3 residual VALID_EMPTY review",
        },
        "qa": {
            "rows": len(merged_qa),
            "grounding": grounding,
            "semantic_label": semantic,
            "overall": overall,
            "assertion_supported_nonblank": assertion,
            "overall_by_kind": by_kind,
        },
        "residual_valid_empty": {
            "rows": len(merged_resid),
            "remaining_recall_misses": recall_misses,
            "acceptable_empty_under_refined_policy": acceptable_empty,
        },
        "methodological_guardrails": {
            "qa_is_not_global_accuracy": True,
            "100_rows_are_manual_recovery_QA": True,
            "all_14_entity_relations_were_reviewed": True,
            "all_41_event_arguments_were_reviewed": True,
            "entity_and_event_mentions_are_sampled": True,
            "no_unreviewed_candidate_items_are_silently_reclassified": True,
            "full_corpus_scale_not_started": True,
        },
        "next_gate": "Build authoritative combined Test20 recovery policy using the HUMAN_CONFIRMED QA; do not scale full corpus yet.",
        "outputs": {
            "qa": str(qa_out).replace("\\", "/"),
            "residual_review": str(residual_out).replace("\\", "/"),
        },
    }
    summary_path = out / "human_confirmed_recovery_qa_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("WEEK2_V5_2_RECOVERY_HUMAN_QA_FREEZE_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
