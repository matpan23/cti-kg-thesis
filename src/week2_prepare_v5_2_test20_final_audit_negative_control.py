from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import yaml

EXPECTED = {
    "authoritative_chunks": 310,
    "authoritative_status_counts": {
        "VALID": 46,
        "VALID_EMPTY": 12,
        "VALID_WITH_REJECTIONS": 243,
        "INVALID": 9,
    },
    "accepted": {
        "entities": 2977,
        "events": 1128,
        "entity_relations": 394,
        "event_arguments": 953,
    },
    "accepted_total": 5452,
    "item_rejections": 1892,
    "recovery_targets": 29,
    "recovery_source_counts": {
        "RECOVERY_R2_GROUNDING_R1": 26,
        "RECOVERY_R3_1_TITLE_GROUNDING_R1": 1,
        "RECOVERY_R3_HARD_GROUNDING_R1": 2,
    },
    "human_reasonable_valid_empty_controls": 9,
}

SEMANTIC_INVALID_IDS = {
    "AN:1486155a4fdba37407cb86965e3a5e894a7fe0a1::chunk-00007",
    "AN:821e2036f0c3d06c508ad8c3442ef789d86d5bd6::chunk-00019",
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
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL {path}:{n}: {exc}") from exc
    return rows


def discover_problem_audit(search_root: Path) -> Path:
    matches = list(search_root.rglob("test20_problem_chunks_47_human_confirmed.csv"))
    if not matches:
        raise SystemExit(
            "Could not find test20_problem_chunks_47_human_confirmed.csv under "
            f"{search_root}. Do not recreate it; place the existing HUMAN_CONFIRMED audit "
            "under outputs/week2 and rerun."
        )
    if len(matches) > 1:
        raise SystemExit(
            "Found multiple test20_problem_chunks_47_human_confirmed.csv files:\n"
            + "\n".join(str(p) for p in matches)
        )
    return matches[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    auth_dir = Path(cfg["paths"]["authoritative_combined_dir"])
    policy_dir = Path(cfg["paths"]["authoritative_policy_dir"])
    test20_chunks_path = Path(cfg["paths"]["test20_chunks"])
    search_root = Path(cfg["paths"]["problem_audit_search_root"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    summary_path = auth_dir / "authoritative_combined_test20_summary.json"
    validation_path = auth_dir / "chunk_validation.csv"
    provenance_path = auth_dir / "authoritative_chunk_provenance.csv"
    qa_overlay_path = auth_dir / "authoritative_recovery_qa_overlay.csv"
    residual_policy_path = auth_dir / "authoritative_recovery_residual_chunk_policy.csv"
    recovery_policy_path = policy_dir / "authoritative_test20_recovery_policy.json"

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    validation = read_csv(validation_path)
    provenance = read_csv(provenance_path)
    qa_overlay = read_csv(qa_overlay_path)
    residual_policy = read_csv(residual_policy_path)
    recovery_policy = json.loads(recovery_policy_path.read_text(encoding="utf-8"))
    chunks = read_jsonl(test20_chunks_path)
    chunk_by_id = {r["chunk_id"]: r for r in chunks}

    checks = {}

    checks["status"] = summary["status"]
    if summary["status"] != "AUTHORITATIVE_COMBINED_TEST20_MATERIALIZED":
        raise SystemExit(f"Unexpected authoritative status: {summary['status']}")

    checks["azure_calls_made"] = summary["azure_calls_made"]
    if summary["azure_calls_made"] != 0:
        raise SystemExit("Authoritative materialization unexpectedly records Azure calls")

    if len(validation) != EXPECTED["authoritative_chunks"]:
        raise SystemExit(f"Expected 310 validation rows, got {len(validation)}")
    if len(provenance) != EXPECTED["authoritative_chunks"]:
        raise SystemExit(f"Expected 310 provenance rows, got {len(provenance)}")
    if len(chunk_by_id) != EXPECTED["authoritative_chunks"]:
        raise SystemExit(f"Expected 310 Test20 chunk rows, got {len(chunk_by_id)}")

    val_ids = [r["chunk_id"] for r in validation]
    prov_ids = [r["chunk_id"] for r in provenance]
    if len(set(val_ids)) != EXPECTED["authoritative_chunks"]:
        raise SystemExit("Duplicate chunk_id in authoritative validation")
    if len(set(prov_ids)) != EXPECTED["authoritative_chunks"]:
        raise SystemExit("Duplicate chunk_id in authoritative provenance")
    if set(val_ids) != set(prov_ids) or set(val_ids) != set(chunk_by_id):
        raise SystemExit("Validation/provenance/Test20 chunk ID sets differ")

    status_counts = Counter(r["status"] for r in validation)
    observed_status = {
        k: status_counts[k]
        for k in ("VALID", "VALID_EMPTY", "VALID_WITH_REJECTIONS", "INVALID")
        if status_counts[k]
    }
    if observed_status != EXPECTED["authoritative_status_counts"]:
        raise SystemExit(
            "Authoritative status counts mismatch:\n"
            + json.dumps({"observed": observed_status, "expected": EXPECTED["authoritative_status_counts"]}, indent=2)
        )

    if summary["accepted"] != EXPECTED["accepted"]:
        raise SystemExit(
            "Accepted item counts mismatch:\n"
            + json.dumps({"observed": summary["accepted"], "expected": EXPECTED["accepted"]}, indent=2)
        )
    if summary["accepted_total"] != EXPECTED["accepted_total"]:
        raise SystemExit("accepted_total mismatch")
    if summary["item_rejections"] != EXPECTED["item_rejections"]:
        raise SystemExit("item_rejections mismatch")
    if summary["recovery_source_chunk_counts"] != EXPECTED["recovery_source_counts"]:
        raise SystemExit(
            "Recovery source counts mismatch:\n"
            + json.dumps(
                {"observed": summary["recovery_source_chunk_counts"], "expected": EXPECTED["recovery_source_counts"]},
                indent=2,
            )
        )

    replaced = [r for r in provenance if r["baseline_valid_empty_replaced"] == "YES"]
    if len(replaced) != EXPECTED["recovery_targets"]:
        raise SystemExit(f"Expected 29 replaced recovery chunks, got {len(replaced)}")

    if len(qa_overlay) != 100:
        raise SystemExit(f"Expected 100 HUMAN_CONFIRMED QA overlay rows, got {len(qa_overlay)}")
    if recovery_policy["human_qa"]["status"] != "HUMAN_CONFIRMED":
        raise SystemExit("Recovery policy does not contain HUMAN_CONFIRMED QA")

    resid_disposition = Counter(r["authoritative_chunk_disposition"] for r in residual_policy)
    if resid_disposition["HUMAN_CONFIRMED_RESIDUAL_RECALL_MISS"] != 2:
        raise SystemExit("Expected 2 residual recovery recall misses")
    if resid_disposition["HUMAN_CONFIRMED_ACCEPTABLE_EMPTY"] != 1:
        raise SystemExit("Expected 1 acceptable recovery empty")

    # Known semantic INVALIDs must still be preserved among the 9 baseline INVALID chunks.
    invalid_ids = {r["chunk_id"] for r in validation if r["status"] == "INVALID"}
    if not SEMANTIC_INVALID_IDS.issubset(invalid_ids):
        missing = sorted(SEMANTIC_INVALID_IDS - invalid_ids)
        raise SystemExit("Known semantic INVALID IDs are not preserved: " + ", ".join(missing))

    # Locate the previously HUMAN_CONFIRMED 47-problem audit and derive the 9
    # reasonable first-pass VALID_EMPTY chunks. These are negative controls for
    # testing whether the R2 recovery prompt over-extracts from legitimately empty text.
    audit_path = discover_problem_audit(search_root)
    audit = read_csv(audit_path)

    required_cols = {
        "chunk_id", "status", "review_status_expected", "review_contains_extractable_cti"
    }
    missing_cols = required_cols - set(audit[0].keys() if audit else [])
    if missing_cols:
        raise SystemExit(
            "Problem audit is missing required columns: " + ", ".join(sorted(missing_cols))
        )

    neg_rows = [
        r for r in audit
        if r["status"] == "VALID_EMPTY"
        and r["review_status_expected"] == "YES"
        and r["review_contains_extractable_cti"] == "NO"
    ]
    if len(neg_rows) != EXPECTED["human_reasonable_valid_empty_controls"]:
        raise SystemExit(
            f"Expected 9 HUMAN_CONFIRMED reasonable VALID_EMPTY negative controls, got {len(neg_rows)}"
        )

    neg_ids = [r["chunk_id"] for r in neg_rows]
    if len(set(neg_ids)) != len(neg_ids):
        raise SystemExit("Duplicate negative-control chunk ID in problem audit")
    missing_chunks = [cid for cid in neg_ids if cid not in chunk_by_id]
    if missing_chunks:
        raise SystemExit("Negative-control IDs missing from Test20 chunks: " + ", ".join(missing_chunks))

    # They should still be VALID_EMPTY in the materialized authoritative Test20 because
    # only the 29 confirmed semantic omissions were replaced.
    validation_by_id = {r["chunk_id"]: r for r in validation}
    not_empty = [
        cid for cid in neg_ids
        if validation_by_id[cid]["status"] != "VALID_EMPTY"
    ]
    if not_empty:
        raise SystemExit(
            "Expected all 9 negative controls to remain VALID_EMPTY in authoritative Test20: "
            + ", ".join(not_empty)
        )

    neg_chunks = [chunk_by_id[cid] for cid in neg_ids]
    neg_chunks.sort(key=lambda r: r["chunk_id"])

    neg_jsonl = out / "negative_control_valid_empty_9.jsonl"
    with neg_jsonl.open("w", encoding="utf-8") as f:
        for r in neg_chunks:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    audit_manifest = out / "negative_control_valid_empty_9_manifest.csv"
    fields = [
        "report_id", "chunk_id", "status",
        "review_status_expected", "review_contains_extractable_cti"
    ]
    with audit_manifest.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in sorted(neg_rows, key=lambda x: x["chunk_id"]):
            w.writerow({k: r.get(k, "") for k in fields})

    final = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "AUTHORITATIVE_TEST20_AUDIT_PASS_NEGATIVE_CONTROL_PREPARED",
        "azure_calls_made": 0,
        "authoritative_integrity": {
            "chunks_total": len(validation),
            "status_counts": observed_status,
            "accepted": summary["accepted"],
            "accepted_total": summary["accepted_total"],
            "item_rejections": summary["item_rejections"],
            "recovery_chunks_replaced": len(replaced),
            "recovery_source_chunk_counts": summary["recovery_source_chunk_counts"],
            "human_qa_overlay_rows": len(qa_overlay),
        },
        "known_residuals": {
            "invalid_total": len(invalid_ids),
            "known_semantic_invalid_preserved": len(SEMANTIC_INVALID_IDS),
            "known_other_invalid_from_prior_human_audit": len(invalid_ids) - len(SEMANTIC_INVALID_IDS),
            "valid_empty_total": observed_status["VALID_EMPTY"],
            "recovery_residual_recall_misses": 2,
            "recovery_acceptable_empty": 1,
        },
        "negative_control": {
            "human_confirmed_reasonable_valid_empty_chunks": len(neg_chunks),
            "selection_rule": (
                "status=VALID_EMPTY AND review_status_expected=YES "
                "AND review_contains_extractable_cti=NO"
            ),
            "source_problem_audit": str(audit_path).replace("\\", "/"),
            "output": str(neg_jsonl).replace("\\", "/"),
            "azure_calls_made": 0,
        },
        "scale_gate": {
            "full_corpus_scale_started": False,
            "recovery_prompt_not_yet_proven_safe_for_automatic_scale": True,
            "reason": (
                "The R2 recovery prompt has only been tested on HUMAN_CONFIRMED omission positives. "
                "Before using it automatically after full-corpus extraction, it must be tested on "
                "the 9 HUMAN_CONFIRMED reasonable VALID_EMPTY negative controls to measure over-extraction."
            ),
            "next_step": "Run exactly 9 R2 recovery calls on the prepared negative controls, then Grounding R1.",
        },
    }

    (out / "authoritative_test20_final_audit_negctrl_prepare_summary.json").write_text(
        json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("WEEK2_V5_2_TEST20_FINAL_AUDIT_NEGCTRL_PREPARE_OK")
    print(json.dumps(final, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
