from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from dotenv import load_dotenv
from openai import OpenAI

from week2_extraction_prompt_v1 import SYSTEM_PROMPT_V1
from week2_extraction_schema_v1 import ChunkExtractionOutput


ROOT = Path(__file__).resolve().parents[1]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def choose_test20_reports(document_rows: list[dict], cfg: dict) -> list[dict]:
    """
    Deterministic engineering sample, not an evaluation sample.

    It is intentionally balanced across the three corpus collections and avoids
    extremely long reports so the Standard-deployment test remains bounded.
    """
    seed = int(cfg["experiment"]["seed"])
    requested = cfg["test20"]["reports_per_collection"]
    max_chunks = int(cfg["test20"]["max_chunks_per_report"])

    by_collection = defaultdict(list)
    for row in document_rows:
        collection = (row.get("collection") or "").strip().casefold()
        chunk_count = int(row["chunk_count"])
        if chunk_count <= max_chunks:
            by_collection[collection].append(row)

    rng = random.Random(seed)
    selected = []

    for collection in ["aptnotes", "cybermonitor", "panza"]:
        candidates = sorted(
            by_collection[collection],
            key=lambda r: (
                (r.get("publisher_raw") or "").casefold(),
                r.get("date") or "",
                r["report_id"],
            ),
        )
        n = int(requested[collection])
        if len(candidates) < n:
            raise RuntimeError(
                f"Not enough eligible {collection} reports for test20: "
                f"need {n}, found {len(candidates)} with <= {max_chunks} chunks."
            )
        picked_indexes = sorted(rng.sample(range(len(candidates)), n))
        selected.extend(candidates[i] for i in picked_indexes)

    selected = sorted(selected, key=lambda r: r["report_id"])
    if len(selected) != 20:
        raise RuntimeError(f"Expected exactly 20 reports, selected {len(selected)}.")
    return selected


def validate_span(text: str, start: int, end: int, surface: str) -> str | None:
    if start < 0 or end < 0 or end <= start or end > len(text):
        return f"invalid bounds [{start},{end}) for chunk length {len(text)}"
    actual = text[start:end]
    if actual != surface:
        return (
            f"surface mismatch at [{start},{end}): "
            f"expected {surface!r}, actual {actual!r}"
        )
    return None


def validate_extraction(chunk_text: str, parsed: ChunkExtractionOutput) -> list[str]:
    errors: list[str] = []

    mentions = {}
    for entity in parsed.entities:
        if entity.local_id in mentions:
            errors.append(f"duplicate local_id: {entity.local_id}")
        mentions[entity.local_id] = ("entity", entity)

        err = validate_span(
            chunk_text,
            entity.start_char,
            entity.end_char_exclusive,
            entity.surface_form,
        )
        if err:
            errors.append(f"entity {entity.local_id}: {err}")

    for event in parsed.events:
        if event.local_id in mentions:
            errors.append(f"duplicate local_id: {event.local_id}")
        mentions[event.local_id] = ("event", event)

        err = validate_span(
            chunk_text,
            event.start_char,
            event.end_char_exclusive,
            event.trigger_surface,
        )
        if err:
            errors.append(f"event {event.local_id}: {err}")

    relation_ids = set()
    for relation in parsed.relations:
        if relation.local_id in relation_ids:
            errors.append(f"duplicate relation local_id: {relation.local_id}")
        relation_ids.add(relation.local_id)

        if relation.subject_local_id not in mentions:
            errors.append(
                f"relation {relation.local_id}: unknown subject_local_id "
                f"{relation.subject_local_id!r}"
            )
        if relation.object_local_id not in mentions:
            errors.append(
                f"relation {relation.local_id}: unknown object_local_id "
                f"{relation.object_local_id!r}"
            )

        err = validate_span(
            chunk_text,
            relation.evidence_start_char,
            relation.evidence_end_char_exclusive,
            relation.evidence_text,
        )
        if err:
            errors.append(f"relation {relation.local_id}: {err}")

    return errors


def prepare(cfg: dict) -> None:
    outdir = Path(cfg["paths"]["output_dir"])
    outdir.mkdir(parents=True, exist_ok=True)

    document_rows = read_csv(Path(cfg["paths"]["document_manifest"]))
    chunks = read_jsonl(Path(cfg["paths"]["chunks_jsonl"]))

    if len(document_rows) != int(cfg["validation"]["expected_corpus_reports"]):
        raise RuntimeError(
            f"Expected {cfg['validation']['expected_corpus_reports']} reports in "
            f"document manifest, found {len(document_rows)}."
        )

    selected_reports = choose_test20_reports(document_rows, cfg)
    selected_ids = {r["report_id"] for r in selected_reports}

    selected_chunks = [c for c in chunks if c["report_id"] in selected_ids]
    selected_chunks.sort(key=lambda c: (c["report_id"], int(c["chunk_index"])))

    chunks_by_report = Counter(c["report_id"] for c in selected_chunks)

    report_output = []
    for row in selected_reports:
        report_output.append({
            "report_id": row["report_id"],
            "collection": row.get("collection", ""),
            "publisher_raw": row.get("publisher_raw", ""),
            "date": row.get("date", ""),
            "title": row.get("title", ""),
            "document_chars": row.get("document_chars", ""),
            "chunk_count": chunks_by_report[row["report_id"]],
            "selection_role": "engineering_test20_standard",
        })

    write_csv(
        outdir / "test20_reports.csv",
        report_output,
        [
            "report_id",
            "collection",
            "publisher_raw",
            "date",
            "title",
            "document_chars",
            "chunk_count",
            "selection_role",
        ],
    )
    write_jsonl(outdir / "test20_chunks.jsonl", selected_chunks)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": int(cfg["experiment"]["seed"]),
        "mode": "PREPARE_ONLY",
        "selected_reports": len(selected_reports),
        "selected_chunks": len(selected_chunks),
        "collection_counts": dict(Counter(r["collection"] for r in selected_reports)),
        "chunks_per_selected_report": {
            "min": min(chunks_by_report.values()),
            "median": statistics.median(chunks_by_report.values()),
            "mean": statistics.mean(chunks_by_report.values()),
            "max": max(chunks_by_report.values()),
        },
        "selection_note": (
            "This is a deterministic bounded engineering sample for prompt/schema "
            "validation on the Standard deployment; it is not a gold evaluation sample."
        ),
    }
    (outdir / "prepare_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_EXTRACTION_TEST20_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Review selection: {outdir / 'test20_reports.csv'}")


def run_extraction(cfg: dict) -> None:
    outdir = Path(cfg["paths"]["output_dir"])
    selected_chunks_path = outdir / "test20_chunks.jsonl"
    if not selected_chunks_path.exists():
        raise RuntimeError(
            "Missing test20_chunks.jsonl. Run this script once with --prepare-only first."
        )

    load_dotenv(ROOT / ".env")

    endpoint = os.getenv(cfg["azure"]["endpoint_env"], "").rstrip("/")
    api_key = os.getenv(cfg["azure"]["api_key_env"], "")
    deployment = os.getenv(cfg["azure"]["deployment_env"], "")

    missing = [
        name
        for name, value in {
            cfg["azure"]["endpoint_env"]: endpoint,
            cfg["azure"]["api_key_env"]: api_key,
            cfg["azure"]["deployment_env"]: deployment,
        }.items()
        if not value or value.startswith("PASTE_") or value.startswith("YOUR_")
    ]
    if missing:
        raise RuntimeError(f"Complete these variables in .env: {', '.join(missing)}")

    client = OpenAI(
        base_url=f"{endpoint}/openai/v1/",
        api_key=api_key,
    )

    chunks = read_jsonl(selected_chunks_path)
    prompt_sha256 = sha256_text(SYSTEM_PROMPT_V1)

    raw_rows = []
    entity_rows = []
    event_rows = []
    relation_rows = []
    failure_rows = []

    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_calls = 0
    valid_chunks = 0

    for idx, chunk in enumerate(chunks, start=1):
        chunk_text = chunk["text"]
        user_message = (
            f"REPORT_ID: {chunk['report_id']}\n"
            f"CHUNK_ID: {chunk['chunk_id']}\n"
            f"CHUNK_ABSOLUTE_START: {chunk['start_char']}\n"
            f"CHUNK_TEXT_LENGTH: {len(chunk_text)}\n\n"
            "Extract explicit evidence-grounded mentions and relations from the "
            "following chunk.\n\n"
            "----- CHUNK START -----\n"
            f"{chunk_text}\n"
            "----- CHUNK END -----"
        )

        t0 = time.perf_counter()
        try:
            completion = client.beta.chat.completions.parse(
                model=deployment,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_V1},
                    {"role": "user", "content": user_message},
                ],
                response_format=ChunkExtractionOutput,
                temperature=float(cfg["generation"]["temperature"]),
                seed=int(cfg["experiment"]["seed"]),
            )
            latency = time.perf_counter() - t0
            total_calls += 1

            message = completion.choices[0].message
            parsed = message.parsed
            if parsed is None:
                raise RuntimeError(
                    f"No parsed structured output; refusal={getattr(message, 'refusal', None)!r}"
                )

            errors = validate_extraction(chunk_text, parsed)
            status = "VALID" if not errors else "INVALID"
            if status == "VALID":
                valid_chunks += 1

            usage = getattr(completion, "usage", None)
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
            total_prompt_tokens += prompt_tokens
            total_completion_tokens += completion_tokens

            raw_rows.append({
                "report_id": chunk["report_id"],
                "chunk_id": chunk["chunk_id"],
                "chunk_index": chunk["chunk_index"],
                "chunk_start_absolute": chunk["start_char"],
                "chunk_end_absolute": chunk["end_char_exclusive"],
                "chunk_sha256": chunk["chunk_sha256"],
                "prompt_version": cfg["prompt"]["version"],
                "prompt_sha256": prompt_sha256,
                "deployment_requested": deployment,
                "model_returned": getattr(completion, "model", ""),
                "seed": int(cfg["experiment"]["seed"]),
                "temperature": float(cfg["generation"]["temperature"]),
                "latency_seconds": latency,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "validation_status": status,
                "validation_errors": errors,
                "parsed": parsed.model_dump(mode="json"),
            })

            if errors:
                failure_rows.append({
                    "report_id": chunk["report_id"],
                    "chunk_id": chunk["chunk_id"],
                    "failure_type": "OUTPUT_VALIDATION",
                    "details": " | ".join(errors),
                })
            else:
                chunk_abs_start = int(chunk["start_char"])

                for e in parsed.entities:
                    entity_rows.append({
                        "report_id": chunk["report_id"],
                        "chunk_id": chunk["chunk_id"],
                        "local_id": e.local_id,
                        "surface_form": e.surface_form,
                        "semantic_type": e.semantic_type,
                        "chunk_start_char": e.start_char,
                        "chunk_end_char_exclusive": e.end_char_exclusive,
                        "absolute_start_char": chunk_abs_start + e.start_char,
                        "absolute_end_char_exclusive": chunk_abs_start + e.end_char_exclusive,
                        "description": e.description,
                        "confidence": e.confidence,
                    })

                for ev in parsed.events:
                    event_rows.append({
                        "report_id": chunk["report_id"],
                        "chunk_id": chunk["chunk_id"],
                        "local_id": ev.local_id,
                        "trigger_surface": ev.trigger_surface,
                        "event_type": ev.event_type,
                        "chunk_start_char": ev.start_char,
                        "chunk_end_char_exclusive": ev.end_char_exclusive,
                        "absolute_start_char": chunk_abs_start + ev.start_char,
                        "absolute_end_char_exclusive": chunk_abs_start + ev.end_char_exclusive,
                        "description": ev.description,
                        "confidence": ev.confidence,
                    })

                for r in parsed.relations:
                    relation_rows.append({
                        "report_id": chunk["report_id"],
                        "chunk_id": chunk["chunk_id"],
                        "local_id": r.local_id,
                        "subject_local_id": r.subject_local_id,
                        "relation_label": r.relation_label,
                        "object_local_id": r.object_local_id,
                        "evidence_text": r.evidence_text,
                        "evidence_chunk_start_char": r.evidence_start_char,
                        "evidence_chunk_end_char_exclusive": r.evidence_end_char_exclusive,
                        "evidence_absolute_start_char": chunk_abs_start + r.evidence_start_char,
                        "evidence_absolute_end_char_exclusive": (
                            chunk_abs_start + r.evidence_end_char_exclusive
                        ),
                        "confidence": r.confidence,
                    })

        except Exception as exc:
            latency = time.perf_counter() - t0
            failure_rows.append({
                "report_id": chunk["report_id"],
                "chunk_id": chunk["chunk_id"],
                "failure_type": type(exc).__name__,
                "details": str(exc),
            })

        if idx % 10 == 0 or idx == len(chunks):
            print(
                f"[{idx:04d}/{len(chunks):04d}] chunks attempted; "
                f"valid={valid_chunks}; failures={len(failure_rows)}"
            )

    write_jsonl(outdir / "raw_chunk_extractions.jsonl", raw_rows)

    write_csv(
        outdir / "entity_mentions.csv",
        entity_rows,
        [
            "report_id", "chunk_id", "local_id", "surface_form", "semantic_type",
            "chunk_start_char", "chunk_end_char_exclusive",
            "absolute_start_char", "absolute_end_char_exclusive",
            "description", "confidence",
        ],
    )
    write_csv(
        outdir / "event_mentions.csv",
        event_rows,
        [
            "report_id", "chunk_id", "local_id", "trigger_surface", "event_type",
            "chunk_start_char", "chunk_end_char_exclusive",
            "absolute_start_char", "absolute_end_char_exclusive",
            "description", "confidence",
        ],
    )
    write_csv(
        outdir / "relation_assertions.csv",
        relation_rows,
        [
            "report_id", "chunk_id", "local_id", "subject_local_id",
            "relation_label", "object_local_id", "evidence_text",
            "evidence_chunk_start_char", "evidence_chunk_end_char_exclusive",
            "evidence_absolute_start_char", "evidence_absolute_end_char_exclusive",
            "confidence",
        ],
    )
    write_csv(
        outdir / "failures.csv",
        failure_rows,
        ["report_id", "chunk_id", "failure_type", "details"],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": int(cfg["experiment"]["seed"]),
        "prompt_version": cfg["prompt"]["version"],
        "prompt_sha256": prompt_sha256,
        "deployment": deployment,
        "chunks_attempted": len(chunks),
        "api_calls_completed": total_calls,
        "valid_chunks": valid_chunks,
        "invalid_or_failed_chunks": len(chunks) - valid_chunks,
        "valid_chunk_rate": valid_chunks / len(chunks) if chunks else 0.0,
        "entity_mentions": len(entity_rows),
        "event_mentions": len(event_rows),
        "relation_assertions": len(relation_rows),
        "usage": {
            "prompt_tokens": total_prompt_tokens,
            "completion_tokens": total_completion_tokens,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
        },
        "validation_rule": (
            "No span is repaired silently. A model output is accepted only when "
            "its exact surface/evidence strings equal the declared chunk slices "
            "and relation references resolve to local mentions."
        ),
        "next_action": (
            "Inspect failures and a manual sample before scaling extraction. "
            "Do not start schema induction until evidence-grounded extraction "
            "quality is acceptable."
        ),
    }

    (outdir / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK2_EXTRACTION_TEST20_RUN_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {outdir}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()

    if args.prepare_only == args.run:
        raise SystemExit("Choose exactly one mode: --prepare-only OR --run")

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    if args.prepare_only:
        prepare(cfg)
    else:
        run_extraction(cfg)


if __name__ == "__main__":
    main()
