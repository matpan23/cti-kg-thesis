from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml

EXPECTED = {
    "reports": 988,
    "chunks": 24570,
    "authoritative_test20_chunks": 310,
    "authoritative_test20_accepted_total": 5452,
    "negative_controls": 9,
    "negative_control_preserved_empty": 6,
    "negative_control_over_extraction": 2,
    "negative_control_invalid": 1,
}

def read_jsonl_count(path: Path) -> tuple[int, int]:
    n = 0
    unique = set()
    with path.open("r", encoding="utf-8-sig") as f:
        for lineno, line in enumerate(f, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            cid = row["chunk_id"]
            if cid in unique:
                raise SystemExit(f"Duplicate chunk_id in full corpus at line {lineno}: {cid}")
            unique.add(cid)
            n += 1
    return n, len(unique)

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    chunks_path = Path(cfg["paths"]["full_chunks"])
    chunk_summary_path = Path(cfg["paths"]["chunking_summary"])
    test20_summary_path = Path(cfg["paths"]["authoritative_test20_summary"])
    safety_summary_path = Path(cfg["paths"]["negative_control_safety_summary"])
    test20_raw_summary_path = Path(cfg["paths"]["test20_v5_2_raw_summary"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    chunk_summary = json.loads(chunk_summary_path.read_text(encoding="utf-8"))
    test20_summary = json.loads(test20_summary_path.read_text(encoding="utf-8"))
    safety_summary = json.loads(safety_summary_path.read_text(encoding="utf-8"))
    test20_raw = json.loads(test20_raw_summary_path.read_text(encoding="utf-8"))

    count, unique_count = read_jsonl_count(chunks_path)

    # ---- corpus integrity ----
    if count != EXPECTED["chunks"] or unique_count != EXPECTED["chunks"]:
        raise SystemExit(
            f"Full chunk corpus mismatch: rows={count}, unique={unique_count}, "
            f"expected={EXPECTED['chunks']}"
        )

    observed_reports = chunk_summary.get("input_reports")
    if observed_reports is None:
        observed_reports = chunk_summary.get("reports_processed")
    if observed_reports is None:
        observed_reports = chunk_summary.get("reports")
    if observed_reports != EXPECTED["reports"]:
        raise SystemExit(
            f"Chunking summary report count mismatch: {observed_reports} != {EXPECTED['reports']}"
        )

    observed_chunks = chunk_summary.get("total_chunks")
    if observed_chunks is None:
        observed_chunks = chunk_summary.get("chunks_total")
    if observed_chunks != EXPECTED["chunks"]:
        raise SystemExit(
            f"Chunking summary chunk count mismatch: {observed_chunks} != {EXPECTED['chunks']}"
        )

    # ---- authoritative Test20 gate ----
    if test20_summary["status"] != "AUTHORITATIVE_COMBINED_TEST20_MATERIALIZED":
        raise SystemExit("Authoritative Test20 is not materialized")
    if test20_summary["chunks_total"] != EXPECTED["authoritative_test20_chunks"]:
        raise SystemExit("Authoritative Test20 chunk count mismatch")
    if test20_summary["accepted_total"] != EXPECTED["authoritative_test20_accepted_total"]:
        raise SystemExit("Authoritative Test20 accepted_total mismatch")
    if test20_summary["full_corpus_scale_started"] is not False:
        raise SystemExit("Test20 summary unexpectedly says full corpus scale already started")

    # ---- negative-control safety gate ----
    if safety_summary["status"] != "RECOVERY_AUTOMATION_SAFETY_GATE_FAIL":
        raise SystemExit(
            "Expected recovery automation safety FAIL; do not silently change the frozen policy"
        )

    nc = safety_summary["negative_controls"]
    expected_nc = {
        "total": EXPECTED["negative_controls"],
        "preserved_empty": EXPECTED["negative_control_preserved_empty"],
        "over_extraction_chunks": EXPECTED["negative_control_over_extraction"],
        "invalid_chunks": EXPECTED["negative_control_invalid"],
    }
    for k, v in expected_nc.items():
        if nc[k] != v:
            raise SystemExit(f"Negative-control mismatch for {k}: {nc[k]} != {v}")

    apol = safety_summary["automatic_recovery_policy"]
    if apol["apply_R2_to_all_full_corpus_VALID_EMPTY"] is not False:
        raise SystemExit("R2 automatic all-VALID_EMPTY recovery must remain disabled")
    if apol["full_corpus_scale_can_use_indiscriminate_R2_second_pass"] is not False:
        raise SystemExit("Indiscriminate R2 second pass must remain disabled")
    if apol["full_corpus_scale_can_use_baseline_V5_2_plus_Grounding_R1"] is not True:
        raise SystemExit("Baseline V5.2 + Grounding R1 is not authorized by safety freeze")

    # ---- extraction reproducibility anchors ----
    if test20_raw["prompt_version"] != "week2-schemafree-cti-v5-2-multiline-mentions":
        raise SystemExit(
            "Unexpected Test20 V5.2 prompt version: " + test20_raw["prompt_version"]
        )
    if test20_raw["seed"] != 42:
        raise SystemExit("Unexpected Test20 seed")
    if test20_raw["max_workers"] != 4:
        raise SystemExit(
            "Test20 max_workers changed; full-corpus config is intentionally frozen to the same value"
        )

    full_extraction_cfg = {
        "experiment": {
            "id": "week2-schemafree-extraction-full-v5-2",
            "seed": 42,
            "scope": "FULL_CORPUS_24570",
        },
        "paths": {
            "input_chunks": "outputs/week2/chunking_v1/chunks.jsonl",
            "output_dir": "outputs/week2/extraction_full_v5_2",
        },
        "azure": {
            "endpoint_env": "AZURE_OPENAI_ENDPOINT",
            "api_key_env": "AZURE_OPENAI_API_KEY",
            "deployment_env": "AZURE_OPENAI_DEPLOYMENT",
        },
        "prompt": {
            "version": test20_raw["prompt_version"],
        },
        "generation": {
            "temperature": 0.0,
        },
        "run": {
            "max_workers": 4,
            "sdk_max_retries": 2,
        },
        "frozen_scale_policy": {
            "authoritative_baseline": "V5.2 extraction + Grounding R1",
            "automatic_valid_empty_recovery": False,
            "R2_indiscriminate_second_pass": False,
            "R2_human_guided_diagnostic_only": True,
            "schema_free_semantic_categories": True,
            "no_fuzzy_grounding": True,
            "no_spelling_repair": True,
        },
    }

    full_grounding_cfg = {
        "experiment": {
            "id": "week2-v5-2-grounding-r1-full-corpus",
            "source_run": "week2-schemafree-extraction-full-v5-2",
        },
        "paths": {
            "raw_extractions": "outputs/week2/extraction_full_v5_2/raw_chunk_extractions.jsonl",
            "challenge_chunks": "outputs/week2/chunking_v1/chunks.jsonl",
            "output_dir": "outputs/week2/extraction_full_v5_2_grounding_r1",
        },
        "grounding": {
            "max_adjacent_mention_expansion_units": 1,
            "max_assertion_endpoint_closure_extra_units": 2,
        },
        "frozen_scale_policy": {
            "automatic_valid_empty_recovery": False,
            "R2_indiscriminate_second_pass": False,
        },
    }

    extraction_cfg_path = out / "week2_extraction_full_v5_2_FROZEN.yaml"
    grounding_cfg_path = out / "week2_v5_2_grounding_r1_full_corpus_FROZEN.yaml"

    extraction_cfg_path.write_text(
        yaml.safe_dump(full_extraction_cfg, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    grounding_cfg_path.write_text(
        yaml.safe_dump(full_grounding_cfg, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )

    freeze = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "FULL_CORPUS_V5_2_PLUS_GROUNDING_R1_CONFIG_FROZEN_READY_FOR_SCALE_DECISION",
        "azure_calls_made": 0,
        "full_corpus_scale_started": False,
        "corpus": {
            "reports": EXPECTED["reports"],
            "chunks": count,
            "unique_chunk_ids": unique_count,
            "chunks_sha256": sha256_file(chunks_path),
        },
        "authoritative_test20": {
            "status": test20_summary["status"],
            "chunks": test20_summary["chunks_total"],
            "accepted_total": test20_summary["accepted_total"],
            "known_invalid": test20_summary["known_residuals"]["baseline_invalid_chunks_preserved"],
            "known_recovery_residual_recall_misses": (
                test20_summary["known_residuals"]["human_confirmed_recovery_residual_recall_misses"]
            ),
        },
        "recovery_safety": {
            "status": safety_summary["status"],
            "negative_controls": nc,
            "R2_automatic_all_valid_empty": False,
            "R2_human_guided_diagnostic_only": True,
        },
        "frozen_extraction": {
            "model_deployment_from_test20": test20_raw["deployment"],
            "prompt_version": test20_raw["prompt_version"],
            "prompt_sha256_from_test20": test20_raw["prompt_sha256"],
            "seed": 42,
            "temperature": 0.0,
            "max_workers": 4,
            "sdk_max_retries": 2,
            "input_chunks": "outputs/week2/chunking_v1/chunks.jsonl",
            "output_dir": "outputs/week2/extraction_full_v5_2",
        },
        "frozen_grounding_r1": {
            "max_adjacent_mention_expansion_units": 1,
            "max_assertion_endpoint_closure_extra_units": 2,
            "fuzzy_matching": False,
            "spelling_repair": False,
            "token_insertion_deletion": False,
            "whole_chunk_search": False,
            "output_dir": "outputs/week2/extraction_full_v5_2_grounding_r1",
        },
        "scale_policy": {
            "run_full_corpus_first_pass_with_V5_2": True,
            "then_apply_Grounding_R1_offline": True,
            "do_not_run_R2_automatically_on_valid_empty": True,
            "do_not_run_R3_or_R3_1_automatically": True,
            "preserve_raw_and_grounded_outputs_separately": True,
            "full_corpus_scale_not_started_by_this_freeze": True,
        },
        "generated_configs": {
            "extraction": str(extraction_cfg_path).replace("\\", "/"),
            "grounding": str(grounding_cfg_path).replace("\\", "/"),
        },
        "next_gate": (
            "Copy the two frozen YAMLs into configs/ only after reviewing this freeze JSON. "
            "Then run a zero-Azure preflight against environment/path/config consistency before "
            "starting the 24,570-call extraction."
        ),
    }

    (out / "full_corpus_v5_2_scale_freeze_summary.json").write_text(
        json.dumps(freeze, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK2_V5_2_FULL_CORPUS_SCALE_CONFIG_FREEZE_OK")
    print(json.dumps(freeze, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
