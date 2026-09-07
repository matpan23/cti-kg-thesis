from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import yaml

EXPECTED = {
    "reports": 988,
    "chunks": 24570,
    "chunks_sha256": "38a06fc4d308eccd06f6fee84bf538a6ca44cbbb53279a1f4db17c37c7944d63",
    "deployment": "cti-gpt41mini-standard",
    "prompt_version": "week2-schemafree-cti-v5-2-multiline-mentions",
    "seed": 42,
    "temperature": 0.0,
    "max_workers": 4,
    "sdk_max_retries": 2,
}

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def count_jsonl_unique(path: Path) -> tuple[int, int]:
    count = 0
    ids = set()
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            cid = row["chunk_id"]
            if cid in ids:
                raise SystemExit(f"Duplicate chunk_id at line {n}: {cid}")
            ids.add(cid)
            count += 1
    return count, len(ids)

def parse_dotenv(path: Path) -> dict[str, str]:
    vals = {}
    if not path.exists():
        return vals
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in ("'", '"')
        ):
            value = value[1:-1]
        vals[key] = value
    return vals

def env_value(name: str, dotenv: dict[str, str]) -> str:
    return os.environ.get(name) or dotenv.get(name, "")

def dir_is_safe_for_new_run(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return True, "ABSENT_READY"
    if path.is_dir() and not any(path.iterdir()):
        return True, "EXISTS_EMPTY_READY"
    return False, "EXISTS_NONEMPTY_BLOCKED"

def discover_runners(src_dir: Path, prompt_version: str) -> dict:
    extraction = []
    grounding = []
    if not src_dir.exists():
        return {"extraction_candidates": [], "grounding_candidates": []}

    for p in sorted(src_dir.glob("*.py")):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        lname = p.name.lower()

        if (
            prompt_version in text
            and "recovery" not in lname
            and "freeze" not in lname
            and "materialize" not in lname
            and "audit" not in lname
        ):
            extraction.append(str(p).replace("\\", "/"))

        if (
            ("grounding_r1" in lname or "GROUNDING_R1_OK" in text)
            and "freeze" not in lname
            and "materialize" not in lname
            and "audit" not in lname
        ):
            grounding.append(str(p).replace("\\", "/"))

    return {
        "extraction_candidates": extraction,
        "grounding_candidates": grounding,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    chunks_path = Path(cfg["paths"]["full_chunks"])
    chunk_summary_path = Path(cfg["paths"]["chunking_summary"])
    freeze_summary_path = Path(cfg["paths"]["scale_freeze_summary"])
    source_extract_cfg = Path(cfg["paths"]["frozen_extraction_source"])
    source_ground_cfg = Path(cfg["paths"]["frozen_grounding_source"])
    dest_extract_cfg = Path(cfg["paths"]["frozen_extraction_config"])
    dest_ground_cfg = Path(cfg["paths"]["frozen_grounding_config"])
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    # -------- immutable inputs / previous gates --------
    freeze = json.loads(freeze_summary_path.read_text(encoding="utf-8"))
    if freeze["status"] != "FULL_CORPUS_V5_2_PLUS_GROUNDING_R1_CONFIG_FROZEN_READY_FOR_SCALE_DECISION":
        raise SystemExit("Scale freeze is not in the expected frozen state")
    if freeze["full_corpus_scale_started"] is not False:
        raise SystemExit("Scale freeze unexpectedly says the full-corpus run already started")
    if freeze["azure_calls_made"] != 0:
        raise SystemExit("Scale freeze unexpectedly recorded Azure calls")

    chunk_summary = json.loads(chunk_summary_path.read_text(encoding="utf-8"))
    if chunk_summary.get("input_reports") != EXPECTED["reports"]:
        raise SystemExit("input_reports mismatch")
    if chunk_summary.get("total_chunks") != EXPECTED["chunks"]:
        raise SystemExit("total_chunks mismatch")
    if chunk_summary.get("validation", {}).get("reports_with_full_coverage") != EXPECTED["reports"]:
        raise SystemExit("Full-coverage report count mismatch")
    for key in ("raw_or_text_hash_failures", "chunk_slice_failures", "chunk_coverage_failures"):
        if chunk_summary.get("validation", {}).get(key) != 0:
            raise SystemExit(f"Chunking validation failure is nonzero: {key}")

    rows, unique = count_jsonl_unique(chunks_path)
    digest = sha256_file(chunks_path)
    if rows != EXPECTED["chunks"] or unique != EXPECTED["chunks"]:
        raise SystemExit(
            f"Chunk corpus count mismatch: rows={rows}, unique={unique}"
        )
    if digest != EXPECTED["chunks_sha256"]:
        raise SystemExit(
            "Chunk corpus SHA-256 changed:\n"
            f"observed={digest}\nexpected={EXPECTED['chunks_sha256']}"
        )

    # -------- validate generated frozen YAMLs before copying --------
    ex = yaml.safe_load(source_extract_cfg.read_text(encoding="utf-8"))
    gr = yaml.safe_load(source_ground_cfg.read_text(encoding="utf-8"))

    checks = {
        "extraction_experiment_id": ex["experiment"]["id"] == "week2-schemafree-extraction-full-v5-2",
        "extraction_scope": ex["experiment"]["scope"] == "FULL_CORPUS_24570",
        "seed": ex["experiment"]["seed"] == EXPECTED["seed"],
        "prompt_version": ex["prompt"]["version"] == EXPECTED["prompt_version"],
        "temperature": ex["generation"]["temperature"] == EXPECTED["temperature"],
        "max_workers": ex["run"]["max_workers"] == EXPECTED["max_workers"],
        "sdk_max_retries": ex["run"]["sdk_max_retries"] == EXPECTED["sdk_max_retries"],
        "input_chunks": ex["paths"]["input_chunks"] == "outputs/week2/chunking_v1/chunks.jsonl",
        "extraction_output": ex["paths"]["output_dir"] == "outputs/week2/extraction_full_v5_2",
        "r2_disabled_extraction": ex["frozen_scale_policy"]["R2_indiscriminate_second_pass"] is False,
        "auto_valid_empty_recovery_disabled": ex["frozen_scale_policy"]["automatic_valid_empty_recovery"] is False,
        "grounding_source_run": gr["experiment"]["source_run"] == "week2-schemafree-extraction-full-v5-2",
        "grounding_raw_input": gr["paths"]["raw_extractions"] == "outputs/week2/extraction_full_v5_2/raw_chunk_extractions.jsonl",
        "grounding_chunks_input": gr["paths"]["challenge_chunks"] == "outputs/week2/chunking_v1/chunks.jsonl",
        "grounding_output": gr["paths"]["output_dir"] == "outputs/week2/extraction_full_v5_2_grounding_r1",
        "grounding_adjacent_expansion": gr["grounding"]["max_adjacent_mention_expansion_units"] == 1,
        "grounding_endpoint_closure": gr["grounding"]["max_assertion_endpoint_closure_extra_units"] == 2,
        "r2_disabled_grounding": gr["frozen_scale_policy"]["R2_indiscriminate_second_pass"] is False,
    }
    failed = [k for k, v in checks.items() if not v]
    if failed:
        raise SystemExit("Frozen YAML consistency failed: " + ", ".join(failed))

    # -------- Azure environment presence only: NO network call --------
    dotenv = parse_dotenv(Path(".env"))
    endpoint = env_value("AZURE_OPENAI_ENDPOINT", dotenv)
    api_key = env_value("AZURE_OPENAI_API_KEY", dotenv)
    deployment = env_value("AZURE_OPENAI_DEPLOYMENT", dotenv)

    env_checks = {
        "AZURE_OPENAI_ENDPOINT_present": bool(endpoint.strip()),
        "AZURE_OPENAI_API_KEY_present": bool(api_key.strip()),
        "AZURE_OPENAI_DEPLOYMENT_present": bool(deployment.strip()),
        "AZURE_OPENAI_DEPLOYMENT_matches_frozen": deployment.strip() == EXPECTED["deployment"],
    }
    failed_env = [k for k, v in env_checks.items() if not v]
    if failed_env:
        raise SystemExit(
            "Azure environment preflight failed (no network call made): "
            + ", ".join(failed_env)
        )

    # -------- output collision guard --------
    extraction_out = Path(ex["paths"]["output_dir"])
    grounding_out = Path(gr["paths"]["output_dir"])
    ex_safe, ex_state = dir_is_safe_for_new_run(extraction_out)
    gr_safe, gr_state = dir_is_safe_for_new_run(grounding_out)
    if not ex_safe or not gr_safe:
        raise SystemExit(
            "Output collision guard failed. Do not overwrite prior full-corpus outputs.\n"
            f"{extraction_out}: {ex_state}\n"
            f"{grounding_out}: {gr_state}"
        )

    # -------- copy the two already-frozen YAMLs into configs/ --------
    dest_extract_cfg.parent.mkdir(parents=True, exist_ok=True)
    dest_ground_cfg.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_extract_cfg, dest_extract_cfg)
    shutil.copy2(source_ground_cfg, dest_ground_cfg)

    if sha256_file(source_extract_cfg) != sha256_file(dest_extract_cfg):
        raise SystemExit("Extraction frozen YAML copy hash mismatch")
    if sha256_file(source_ground_cfg) != sha256_file(dest_ground_cfg):
        raise SystemExit("Grounding frozen YAML copy hash mismatch")

    runners = discover_runners(Path("src"), EXPECTED["prompt_version"])

    disk = shutil.disk_usage(".")
    free_gib = disk.free / (1024 ** 3)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "status": "FULL_CORPUS_V5_2_PREFLIGHT_PASS_READY_FOR_EXPLICIT_SCALE_START",
        "azure_calls_made": 0,
        "full_corpus_scale_started": False,
        "corpus": {
            "reports": EXPECTED["reports"],
            "chunks": rows,
            "unique_chunk_ids": unique,
            "chunks_sha256": digest,
            "chunking_validation_failures": 0,
        },
        "frozen_configs": {
            "copied_into_configs": True,
            "extraction": str(dest_extract_cfg).replace("\\", "/"),
            "grounding": str(dest_ground_cfg).replace("\\", "/"),
            "source_and_destination_hashes_match": True,
            "consistency_checks_passed": len(checks),
        },
        "azure_environment_offline_check": {
            **env_checks,
            "network_request_made": False,
            "deployment_expected": EXPECTED["deployment"],
            "secrets_printed": False,
        },
        "output_collision_guard": {
            "extraction_output": str(extraction_out).replace("\\", "/"),
            "extraction_state": ex_state,
            "grounding_output": str(grounding_out).replace("\\", "/"),
            "grounding_state": gr_state,
            "safe_to_start_new_run": True,
        },
        "frozen_policy": {
            "first_pass": "V5.2 schema-free extraction",
            "offline_postprocess": "Grounding R1",
            "automatic_R2_on_VALID_EMPTY": False,
            "automatic_R3_or_R3_1": False,
            "preserve_raw_and_grounded_outputs_separately": True,
        },
        "runner_discovery": runners,
        "disk_free_gib": round(free_gib, 2),
        "next_gate": (
            "Review runner_discovery. Only after identifying the exact baseline V5.2 runner "
            "should the 24,570-call Azure run be explicitly started. Grounding R1 remains a "
            "separate offline command after extraction completes."
        ),
    }

    (out / "preflight_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK2_V5_2_FULL_CORPUS_PREFLIGHT_OK")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
