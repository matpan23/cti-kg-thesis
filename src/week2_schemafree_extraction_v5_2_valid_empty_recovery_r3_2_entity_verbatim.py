from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from dotenv import load_dotenv

from week2_extraction_prompt_v5_2_valid_empty_recovery_r3_2_entity_verbatim import (
    SYSTEM_PROMPT_V52_VALID_EMPTY_RECOVERY_R32_ENTITY_VERBATIM,
)
from week2_extraction_schema_v5_2 import ChunkExtractionOutput
from week2_schemafree_extraction_v5_2 import (
    ROOT,
    get_client,
    localize,
    make_units,
    read_jsonl,
    render_units,
    sha256_text,
    write_csv,
    write_jsonl,
)


def call_one(chunk, cfg, endpoint, key, deployment, prompt_hash):
    client = get_client(endpoint, key, int(cfg["run"]["sdk_max_retries"]))
    units = make_units(chunk["text"])

    user_message = (
        f"REPORT_ID: {chunk['report_id']}\n"
        f"CHUNK_ID: {chunk['chunk_id']}\n"
        f"EVIDENCE_UNIT_COUNT: {len(units)}\n"
        "RECOVERY_CONTEXT: The first pass returned zero items; human audit confirmed that "
        "this chunk contains explicit semantic CTI. Re-scan every evidence unit systematically. "
        "Keep the exact same strict grounding rules and return only explicitly supported items.\n\n"
        "----- EVIDENCE UNITS START -----\n"
        f"{render_units(units)}\n"
        "----- EVIDENCE UNITS END -----"
    )

    t0 = time.perf_counter()
    try:
        completion = client.beta.chat.completions.parse(
            model=deployment,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_V52_VALID_EMPTY_RECOVERY_R32_ENTITY_VERBATIM},
                {"role": "user", "content": user_message},
            ],
            response_format=ChunkExtractionOutput,
            temperature=float(cfg["generation"]["temperature"]),
            seed=int(cfg["experiment"]["seed"]),
        )
        latency = time.perf_counter() - t0
        message = completion.choices[0].message
        parsed = message.parsed
        if parsed is None:
            raise RuntimeError(
                f"No parsed structured output; refusal={getattr(message, 'refusal', None)!r}"
            )

        localized, rejections = localize(chunk, parsed)
        usage = getattr(completion, "usage", None)
        pt = int(getattr(usage, "prompt_tokens", 0) or 0)
        ct = int(getattr(usage, "completion_tokens", 0) or 0)

        raw = {
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "chunk_index": chunk.get("chunk_index"),
            "chunk_start_absolute": chunk["start_char"],
            "chunk_end_absolute": chunk["end_char_exclusive"],
            "chunk_sha256": chunk.get("chunk_sha256", ""),
            "prompt_version": cfg["prompt"]["version"],
            "prompt_sha256": prompt_hash,
            "deployment_requested": deployment,
            "model_returned": getattr(completion, "model", ""),
            "seed": int(cfg["experiment"]["seed"]),
            "temperature": float(cfg["generation"]["temperature"]),
            "latency_seconds": latency,
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "validation_status": localized["status"],
            "validation_errors": [r["reason"] for r in rejections],
            "recovery_origin_status": chunk.get("recovery_origin_status", "VALID_EMPTY"),
            "recovery_reason": chunk.get("recovery_reason", ""),
            "parsed": parsed.model_dump(mode="json"),
        }

        return {
            "status": localized["status"],
            "raw": raw,
            "localized": localized,
            "rejections": rejections,
            "pt": pt,
            "ct": ct,
            "api": 1,
            "failure": None,
        }

    except Exception as exc:
        return {
            "status": "FAILED",
            "raw": None,
            "localized": {
                "entities": [],
                "events": [],
                "entity_relations": [],
                "event_arguments": [],
                "proposed": {
                    "entities": 0,
                    "events": 0,
                    "entity_relations": 0,
                    "event_arguments": 0,
                },
            },
            "rejections": [],
            "pt": 0,
            "ct": 0,
            "api": 0,
            "failure": {
                "report_id": chunk["report_id"],
                "chunk_id": chunk["chunk_id"],
                "failure_type": type(exc).__name__,
                "details": str(exc),
            },
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--max-chunks", type=int, default=None)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    chunks = read_jsonl(Path(cfg["paths"]["input_chunks"]))

    if args.max_chunks is not None:
        if args.max_chunks < 1:
            raise SystemExit("--max-chunks must be >= 1")
        chunks = chunks[:args.max_chunks]

    load_dotenv(ROOT / ".env")
    endpoint = os.getenv(cfg["azure"]["endpoint_env"], "").rstrip("/")
    key = os.getenv(cfg["azure"]["api_key_env"], "")
    deployment = os.getenv(cfg["azure"]["deployment_env"], "")

    if not endpoint or not key or not deployment:
        raise RuntimeError("Azure OpenAI environment variables are incomplete in .env")

    prompt_hash = sha256_text(SYSTEM_PROMPT_V52_VALID_EMPTY_RECOVERY_R32_ENTITY_VERBATIM)
    workers = 1 if len(chunks) == 1 else int(cfg["run"]["max_workers"])

    results = []
    done = usable = bad = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(call_one, c, cfg, endpoint, key, deployment, prompt_hash)
            for c in chunks
        ]
        for future in as_completed(futures):
            r = future.result()
            results.append(r)
            done += 1
            if r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}:
                usable += 1
            else:
                bad += 1
            if done % 10 == 0 or done == len(chunks):
                print(
                    f"[{done:04d}/{len(chunks):04d}] recovery chunks completed; "
                    f"usable={usable}; invalid_or_failed={bad}"
                )

    def keyfun(r):
        if r["raw"] is not None:
            return (r["raw"]["report_id"], int(r["raw"]["chunk_index"] or 0))
        return (r["failure"]["report_id"], r["failure"]["chunk_id"])

    results.sort(key=keyfun)

    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    raws = [r["raw"] for r in results if r["raw"] is not None]
    entities = [x for r in results for x in r["localized"]["entities"]]
    events = [x for r in results for x in r["localized"]["events"]]
    entity_relations = [x for r in results for x in r["localized"]["entity_relations"]]
    event_arguments = [x for r in results for x in r["localized"]["event_arguments"]]
    rejections = [x for r in results for x in r["rejections"]]
    failures = [r["failure"] for r in results if r["failure"]]

    write_jsonl(out / "raw_chunk_extractions.jsonl", raws)

    write_csv(out / "entity_mentions.csv", entities, [
        "report_id","chunk_id","local_id","surface_form","surface_text_original","semantic_type",
        "mention_unit_ids_model","mention_unit_ids_resolved","mention_match_mode",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "chunk_start_char","chunk_end_char_exclusive",
        "absolute_start_char","absolute_end_char_exclusive","confidence",
    ])
    write_csv(out / "event_mentions.csv", events, [
        "report_id","chunk_id","local_id","trigger_surface","trigger_text_original","event_type",
        "mention_unit_ids_model","mention_unit_ids_resolved","mention_match_mode",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "chunk_start_char","chunk_end_char_exclusive",
        "absolute_start_char","absolute_end_char_exclusive","confidence",
    ])
    write_csv(out / "entity_relations.csv", entity_relations, [
        "report_id","chunk_id","local_id",
        "subject_entity_local_id","subject_surface","relation_label",
        "object_entity_local_id","object_surface",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
        "evidence_absolute_start_char","evidence_absolute_end_char_exclusive","confidence",
    ])
    write_csv(out / "event_arguments.csv", event_arguments, [
        "report_id","chunk_id","local_id",
        "event_local_id","event_trigger_surface",
        "argument_entity_local_id","argument_surface","role_label",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
        "evidence_absolute_start_char","evidence_absolute_end_char_exclusive","confidence",
    ])
    write_csv(
        out / "item_rejections.csv",
        rejections,
        ["report_id","chunk_id","item_kind","local_id","reason"],
    )
    write_csv(
        out / "failures.csv",
        failures,
        ["report_id","chunk_id","failure_type","details"],
    )

    proposed = Counter()
    for r in results:
        proposed.update(r["localized"]["proposed"])

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": int(cfg["experiment"]["seed"]),
        "prompt_version": cfg["prompt"]["version"],
        "prompt_sha256": prompt_hash,
        "deployment": deployment,
        "run_scope": cfg["experiment"]["scope"],
        "max_chunks_argument": args.max_chunks,
        "max_workers": workers,
        "chunks_attempted": len(chunks),
        "api_calls_completed": sum(r["api"] for r in results),
        "chunk_status_counts": dict(Counter(r["status"] for r in results)),
        "usable_chunks": sum(
            r["status"] in {"VALID","VALID_WITH_REJECTIONS","VALID_EMPTY"}
            for r in results
        ),
        "invalid_or_failed_chunks": sum(
            r["status"] in {"INVALID","FAILED"} for r in results
        ),
        "proposed": dict(proposed),
        "accepted": {
            "entities": len(entities),
            "events": len(events),
            "entity_relations": len(entity_relations),
            "event_arguments": len(event_arguments),
        },
        "item_rejections": len(rejections),
        "rejections_by_kind": dict(Counter(r["item_kind"] for r in rejections)),
        "mention_match_modes": dict(Counter(
            r["mention_match_mode"] for r in entities + events
        )),
        "usage": {
            "prompt_tokens": sum(r["pt"] for r in results),
            "completion_tokens": sum(r["ct"] for r in results),
            "total_tokens": sum(r["pt"] + r["ct"] for r in results),
        },
        "recovery_policy": {
            "targets_are_human_confirmed_first_pass_valid_empty_semantic_omissions": True,
            "same_v5_2_structured_schema": True,
            "same_v5_2_raw_localizer": True,
            "systematic_full_chunk_scan_prompt": True,
            "dense_ioc_only_lists_excluded_from_recovery_targets": True,
            "fuzzy_matching": False,
            "spelling_repair": False,
            "token_insertion_deletion": False,
            "whole_chunk_grounding_rescue": False,
            "all_offsets_derived_from_immutable_chunk": True,
        },
    }

    (out / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK2_V5_2_VALID_EMPTY_RECOVERY_RUN_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


if __name__ == "__main__":
    main()
