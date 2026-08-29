from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import statistics
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from dotenv import load_dotenv
from openai import OpenAI

from week2_extraction_prompt_v4 import SYSTEM_PROMPT_V4
from week2_extraction_schema_v4 import ChunkExtractionOutput


ROOT = Path(__file__).resolve().parents[1]
_thread_local = threading.local()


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
    with path.open("r", encoding="utf-8-sig") as f:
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
    seed = int(cfg["experiment"]["seed"])
    requested = cfg["test20"]["reports_per_collection"]
    max_chunks = int(cfg["test20"]["max_chunks_per_report"])

    by_collection = defaultdict(list)
    for row in document_rows:
        collection = (row.get("collection") or "").strip().casefold()
        if int(row["chunk_count"]) <= max_chunks:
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
                f"Not enough eligible {collection} reports: need {n}, found {len(candidates)}."
            )
        picked = sorted(rng.sample(range(len(candidates)), n))
        selected.extend(candidates[i] for i in picked)

    selected = sorted(selected, key=lambda r: r["report_id"])
    if len(selected) != 20:
        raise RuntimeError(f"Expected exactly 20 reports, selected {len(selected)}.")
    return selected


def make_units(text: str) -> list[dict]:
    """
    Losslessly split a chunk into newline-bounded units while retaining original offsets.
    Newline characters remain part of the unit's original span, but are not displayed
    inside the JSON-encoded unit text.
    """
    units = []
    start = 0
    unit_index = 1

    # splitlines(keepends=True) preserves exact coverage including \n, \r\n, form-feed lines, etc.
    parts = text.splitlines(keepends=True)
    if not parts and text == "":
        return []

    # splitlines can return [] only for empty text. Handle any trailing uncovered text defensively.
    for part in parts:
        end = start + len(part)
        visible = part.rstrip("\r\n")
        units.append({
            "unit_id": f"U{unit_index:03d}",
            "unit_index": unit_index,
            "start": start,
            "end": end,
            "visible_text": visible,
            "original_text": text[start:end],
        })
        start = end
        unit_index += 1

    if start < len(text):
        units.append({
            "unit_id": f"U{unit_index:03d}",
            "unit_index": unit_index,
            "start": start,
            "end": len(text),
            "visible_text": text[start:],
            "original_text": text[start:],
        })

    # Exact lossless coverage check.
    rebuilt = "".join(u["original_text"] for u in units)
    if rebuilt != text:
        raise RuntimeError("Evidence-unit construction failed lossless coverage validation.")

    return units


def render_units_for_model(units: list[dict]) -> str:
    lines = []
    for u in units:
        # JSON string encoding makes tabs/backslashes/control chars explicit without altering data.
        encoded = json.dumps(u["visible_text"], ensure_ascii=False)
        lines.append(f"{u['unit_id']}: {encoded}")
    return "\n".join(lines)


def validate_unit_ids(
    requested_ids: list[str],
    unit_by_id: dict[str, dict],
    label: str,
) -> tuple[list[dict] | None, str | None]:
    if not requested_ids:
        return None, f"{label} is empty"

    if len(requested_ids) != len(set(requested_ids)):
        return None, f"{label} contains duplicate unit IDs"

    missing = [uid for uid in requested_ids if uid not in unit_by_id]
    if missing:
        return None, f"{label} contains unknown unit IDs: {missing}"

    selected = [unit_by_id[uid] for uid in requested_ids]
    indexes = [u["unit_index"] for u in selected]

    if indexes != sorted(indexes):
        return None, f"{label} is not in document order"

    expected = list(range(indexes[0], indexes[-1] + 1))
    if indexes != expected:
        return None, f"{label} is not contiguous"

    return selected, None


def evidence_span_from_units(
    selected_units: list[dict],
    chunk_text: str,
) -> tuple[int, int, str]:
    start = selected_units[0]["start"]
    end = selected_units[-1]["end"]
    return start, end, chunk_text[start:end]


def locate_unique_surface_in_unit(
    surface: str,
    mention_unit: dict,
) -> tuple[int, int, str | None]:
    text = mention_unit["original_text"]

    starts = []
    pos = text.find(surface)
    while pos != -1:
        starts.append(pos)
        pos = text.find(surface, pos + 1)

    if len(starts) == 0:
        return -1, -1, "surface/trigger is not an exact substring of mention_unit_id"
    if len(starts) > 1:
        return -1, -1, (
            f"surface/trigger is ambiguous within mention_unit_id: occurs {len(starts)} times"
        )

    s = mention_unit["start"] + starts[0]
    return s, s + len(surface), None


def localize(chunk: dict, parsed: ChunkExtractionOutput) -> tuple[dict, list[dict]]:
    text = chunk["text"]
    abs0 = int(chunk["start_char"])
    units = make_units(text)
    unit_by_id = {u["unit_id"]: u for u in units}

    accepted_mentions = {}
    entities = []
    events = []
    relations = []
    rejections = []

    def reject(kind: str, local_id: str, reason: str) -> None:
        rejections.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "item_kind": kind,
            "local_id": local_id,
            "reason": reason,
        })

    for entity in parsed.entities:
        if entity.local_id in accepted_mentions:
            reject("entity", entity.local_id, "duplicate local_id")
            continue

        evidence_units, err = validate_unit_ids(
            entity.evidence_unit_ids, unit_by_id, "evidence_unit_ids"
        )
        if err:
            reject("entity", entity.local_id, err)
            continue

        if entity.mention_unit_id not in unit_by_id:
            reject("entity", entity.local_id, "mention_unit_id is unknown")
            continue

        if entity.mention_unit_id not in entity.evidence_unit_ids:
            reject("entity", entity.local_id, "mention_unit_id is not included in evidence_unit_ids")
            continue

        mention_unit = unit_by_id[entity.mention_unit_id]
        s, e, err = locate_unique_surface_in_unit(entity.surface_form, mention_unit)
        if err:
            reject("entity", entity.local_id, err)
            continue

        es, ee, evidence_original = evidence_span_from_units(evidence_units, text)
        accepted_mentions[entity.local_id] = ("entity", s, e)

        entities.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": entity.local_id,
            "surface_form": entity.surface_form,
            "semantic_type": entity.semantic_type,
            "mention_unit_id": entity.mention_unit_id,
            "evidence_unit_ids": "|".join(entity.evidence_unit_ids),
            "evidence_text_original": evidence_original,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": e,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + e,
            "description": entity.description,
            "confidence": entity.confidence,
        })

    for event in parsed.events:
        if event.local_id in accepted_mentions:
            reject("event", event.local_id, "duplicate local_id")
            continue

        evidence_units, err = validate_unit_ids(
            event.evidence_unit_ids, unit_by_id, "evidence_unit_ids"
        )
        if err:
            reject("event", event.local_id, err)
            continue

        if event.mention_unit_id not in unit_by_id:
            reject("event", event.local_id, "mention_unit_id is unknown")
            continue

        if event.mention_unit_id not in event.evidence_unit_ids:
            reject("event", event.local_id, "mention_unit_id is not included in evidence_unit_ids")
            continue

        mention_unit = unit_by_id[event.mention_unit_id]
        s, e, err = locate_unique_surface_in_unit(event.trigger_surface, mention_unit)
        if err:
            reject("event", event.local_id, err)
            continue

        es, ee, evidence_original = evidence_span_from_units(evidence_units, text)
        accepted_mentions[event.local_id] = ("event", s, e)

        events.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": event.local_id,
            "trigger_surface": event.trigger_surface,
            "event_type": event.event_type,
            "mention_unit_id": event.mention_unit_id,
            "evidence_unit_ids": "|".join(event.evidence_unit_ids),
            "evidence_text_original": evidence_original,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": e,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + e,
            "description": event.description,
            "confidence": event.confidence,
        })

    relation_ids = set()
    for relation in parsed.relations:
        if relation.local_id in relation_ids:
            reject("relation", relation.local_id, "duplicate relation local_id")
            continue
        relation_ids.add(relation.local_id)

        if relation.subject_local_id not in accepted_mentions:
            reject(
                "relation",
                relation.local_id,
                f"subject_local_id {relation.subject_local_id!r} was not accepted",
            )
            continue

        if relation.object_local_id not in accepted_mentions:
            reject(
                "relation",
                relation.local_id,
                f"object_local_id {relation.object_local_id!r} was not accepted",
            )
            continue

        evidence_units, err = validate_unit_ids(
            relation.evidence_unit_ids, unit_by_id, "relation evidence_unit_ids"
        )
        if err:
            reject("relation", relation.local_id, err)
            continue

        es, ee, evidence_original = evidence_span_from_units(evidence_units, text)

        relations.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": relation.local_id,
            "subject_local_id": relation.subject_local_id,
            "relation_label": relation.relation_label,
            "object_local_id": relation.object_local_id,
            "evidence_unit_ids": "|".join(relation.evidence_unit_ids),
            "evidence_text_original": evidence_original,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "evidence_absolute_start_char": abs0 + es,
            "evidence_absolute_end_char_exclusive": abs0 + ee,
            "confidence": relation.confidence,
        })

    return {
        "entities": entities,
        "events": events,
        "relations": relations,
    }, rejections


def get_client(endpoint: str, key: str, retries: int) -> OpenAI:
    client = getattr(_thread_local, "client", None)
    if client is None:
        client = OpenAI(
            base_url=f"{endpoint}/openai/v1/",
            api_key=key,
            max_retries=retries,
        )
        _thread_local.client = client
    return client


def call_one(
    chunk: dict,
    cfg: dict,
    endpoint: str,
    key: str,
    deployment: str,
    prompt_hash: str,
) -> dict:
    client = get_client(endpoint, key, int(cfg["run"]["sdk_max_retries"]))

    units = make_units(chunk["text"])
    rendered_units = render_units_for_model(units)

    user_message = (
        f"REPORT_ID: {chunk['report_id']}\n"
        f"CHUNK_ID: {chunk['chunk_id']}\n"
        f"EVIDENCE_UNIT_COUNT: {len(units)}\n\n"
        "Extract explicit evidence-grounded mentions and relations from these numbered units.\n"
        "Each quoted unit is copied losslessly from the original chunk except that its terminating newline is represented by the next unit boundary.\n\n"
        "----- EVIDENCE UNITS START -----\n"
        f"{rendered_units}\n"
        "----- EVIDENCE UNITS END -----"
    )

    t0 = time.perf_counter()

    try:
        completion = client.beta.chat.completions.parse(
            model=deployment,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_V4},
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

        accepted_count = (
            len(localized["entities"])
            + len(localized["events"])
            + len(localized["relations"])
        )

        if not rejections:
            status = "VALID"
        elif accepted_count > 0:
            status = "VALID_WITH_REJECTIONS"
        else:
            status = "INVALID"

        usage = getattr(completion, "usage", None)
        pt = int(getattr(usage, "prompt_tokens", 0) or 0)
        ct = int(getattr(usage, "completion_tokens", 0) or 0)

        raw = {
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "chunk_index": chunk["chunk_index"],
            "chunk_start_absolute": chunk["start_char"],
            "chunk_end_absolute": chunk["end_char_exclusive"],
            "chunk_sha256": chunk["chunk_sha256"],
            "prompt_version": cfg["prompt"]["version"],
            "prompt_sha256": prompt_hash,
            "deployment_requested": deployment,
            "model_returned": getattr(completion, "model", ""),
            "seed": int(cfg["experiment"]["seed"]),
            "temperature": float(cfg["generation"]["temperature"]),
            "latency_seconds": latency,
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "evidence_unit_count": len(units),
            "validation_status": status,
            "validation_errors": [x["reason"] for x in rejections],
            "parsed": parsed.model_dump(mode="json"),
        }

        failure = None
        if rejections:
            failure = {
                "report_id": chunk["report_id"],
                "chunk_id": chunk["chunk_id"],
                "failure_type": "ITEM_REJECTIONS",
                "details": f"{len(rejections)} item(s) rejected; see item_rejections.csv",
            }

        return {
            "status": status,
            "raw": raw,
            "localized": localized,
            "failure": failure,
            "rejections": rejections,
            "pt": pt,
            "ct": ct,
            "api": 1,
        }

    except Exception as exc:
        return {
            "status": "FAILED",
            "raw": None,
            "localized": {"entities": [], "events": [], "relations": []},
            "failure": {
                "report_id": chunk["report_id"],
                "chunk_id": chunk["chunk_id"],
                "failure_type": type(exc).__name__,
                "details": str(exc),
            },
            "rejections": [],
            "pt": 0,
            "ct": 0,
            "api": 0,
        }


def prepare(cfg: dict) -> None:
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    docs = read_csv(Path(cfg["paths"]["document_manifest"]))
    chunks = read_jsonl(Path(cfg["paths"]["chunks_jsonl"]))

    if len(docs) != int(cfg["validation"]["expected_corpus_reports"]):
        raise RuntimeError(
            f"Expected {cfg['validation']['expected_corpus_reports']} reports, found {len(docs)}"
        )

    selected = choose_test20_reports(docs, cfg)
    selected_ids = {r["report_id"] for r in selected}

    selected_chunks = [c for c in chunks if c["report_id"] in selected_ids]
    selected_chunks.sort(key=lambda c: (c["report_id"], int(c["chunk_index"])))

    counts = Counter(c["report_id"] for c in selected_chunks)

    outrows = [
        {
            "report_id": r["report_id"],
            "collection": r.get("collection", ""),
            "publisher_raw": r.get("publisher_raw", ""),
            "date": r.get("date", ""),
            "title": r.get("title", ""),
            "document_chars": r.get("document_chars", ""),
            "chunk_count": counts[r["report_id"]],
            "selection_role": "engineering_test20_standard",
        }
        for r in selected
    ]

    write_csv(
        out / "test20_reports.csv",
        outrows,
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
    write_jsonl(out / "test20_chunks.jsonl", selected_chunks)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": int(cfg["experiment"]["seed"]),
        "mode": "PREPARE_ONLY",
        "selected_reports": len(selected),
        "selected_chunks": len(selected_chunks),
        "collection_counts": dict(Counter(r["collection"] for r in selected)),
        "chunks_per_selected_report": {
            "min": min(counts.values()),
            "median": statistics.median(counts.values()),
            "mean": statistics.mean(counts.values()),
            "max": max(counts.values()),
        },
        "selection_note": (
            "Same deterministic bounded engineering sample as V1-V3. "
            "V4 changes only evidence grounding: model cites numbered immutable units."
        ),
    }

    (out / "prepare_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_EXTRACTION_TEST20_V4_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def run(cfg: dict, max_chunks: int | None) -> None:
    out = Path(cfg["paths"]["output_dir"])
    selected_path = out / "test20_chunks.jsonl"

    if not selected_path.exists():
        raise RuntimeError("Run --prepare-only first.")

    load_dotenv(ROOT / ".env")

    endpoint = os.getenv(cfg["azure"]["endpoint_env"], "").rstrip("/")
    key = os.getenv(cfg["azure"]["api_key_env"], "")
    deployment = os.getenv(cfg["azure"]["deployment_env"], "")

    if not endpoint or not key or not deployment:
        raise RuntimeError("Azure OpenAI environment variables are incomplete in .env")

    chunks = read_jsonl(selected_path)
    if max_chunks is not None:
        chunks = chunks[:max_chunks]

    prompt_hash = sha256_text(SYSTEM_PROMPT_V4)
    workers = 1 if len(chunks) == 1 else int(cfg["run"]["max_workers"])

    results = []
    valid = 0
    failed = 0
    done = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                call_one,
                c,
                cfg,
                endpoint,
                key,
                deployment,
                prompt_hash,
            )
            for c in chunks
        ]

        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            done += 1

            if result["status"] in {"VALID", "VALID_WITH_REJECTIONS"}:
                valid += 1
            else:
                failed += 1

            if done % 10 == 0 or done == len(chunks):
                print(
                    f"[{done:04d}/{len(chunks):04d}] chunks completed; "
                    f"valid={valid}; failures={failed}"
                )

    def sort_key(result: dict):
        if result["raw"] is not None:
            return (result["raw"]["report_id"], int(result["raw"]["chunk_index"]))
        return (result["failure"]["report_id"], result["failure"]["chunk_id"])

    results.sort(key=sort_key)

    raws = [r["raw"] for r in results if r["raw"] is not None]
    entities = []
    events = []
    relations = []
    failures = []
    rejections = []

    for r in results:
        entities.extend(r["localized"]["entities"])
        events.extend(r["localized"]["events"])
        relations.extend(r["localized"]["relations"])
        rejections.extend(r.get("rejections", []))
        if r["failure"]:
            failures.append(r["failure"])

    write_jsonl(out / "raw_chunk_extractions.jsonl", raws)

    write_csv(
        out / "entity_mentions.csv",
        entities,
        [
            "report_id", "chunk_id", "local_id", "surface_form", "semantic_type",
            "mention_unit_id", "evidence_unit_ids", "evidence_text_original",
            "evidence_chunk_start_char", "evidence_chunk_end_char_exclusive",
            "chunk_start_char", "chunk_end_char_exclusive",
            "absolute_start_char", "absolute_end_char_exclusive",
            "description", "confidence",
        ],
    )

    write_csv(
        out / "event_mentions.csv",
        events,
        [
            "report_id", "chunk_id", "local_id", "trigger_surface", "event_type",
            "mention_unit_id", "evidence_unit_ids", "evidence_text_original",
            "evidence_chunk_start_char", "evidence_chunk_end_char_exclusive",
            "chunk_start_char", "chunk_end_char_exclusive",
            "absolute_start_char", "absolute_end_char_exclusive",
            "description", "confidence",
        ],
    )

    write_csv(
        out / "relation_assertions.csv",
        relations,
        [
            "report_id", "chunk_id", "local_id", "subject_local_id",
            "relation_label", "object_local_id", "evidence_unit_ids",
            "evidence_text_original", "evidence_chunk_start_char",
            "evidence_chunk_end_char_exclusive",
            "evidence_absolute_start_char",
            "evidence_absolute_end_char_exclusive",
            "confidence",
        ],
    )

    write_csv(
        out / "item_rejections.csv",
        rejections,
        ["report_id", "chunk_id", "item_kind", "local_id", "reason"],
    )

    write_csv(
        out / "failures.csv",
        failures,
        ["report_id", "chunk_id", "failure_type", "details"],
    )

    pt = sum(r["pt"] for r in results)
    ct = sum(r["ct"] for r in results)

    usable_chunks = sum(
        r["status"] in {"VALID", "VALID_WITH_REJECTIONS"} for r in results
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": int(cfg["experiment"]["seed"]),
        "prompt_version": cfg["prompt"]["version"],
        "prompt_sha256": prompt_hash,
        "deployment": deployment,
        "run_scope": "SMOKE" if max_chunks is not None else "FULL_TEST20",
        "max_chunks_argument": max_chunks,
        "max_workers": workers,
        "chunks_attempted": len(chunks),
        "api_calls_completed": sum(r["api"] for r in results),
        "valid_chunks": usable_chunks,
        "invalid_or_failed_chunks": len(chunks) - usable_chunks,
        "valid_chunk_rate": usable_chunks / len(chunks) if chunks else 0.0,
        "entity_mentions": len(entities),
        "event_mentions": len(events),
        "relation_assertions": len(relations),
        "usage": {
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "total_tokens": pt + ct,
        },
        "grounding": {
            "model_outputs_character_offsets": False,
            "model_outputs_evidence_text": False,
            "model_selects_numbered_evidence_units": True,
            "python_derives_evidence_spans_and_offsets": True,
            "entity_event_surface_must_be_exact_in_one_unit": True,
            "fuzzy_matching_used": False,
            "pdf_text_repair_used": False,
        },
        "item_rejections": len(rejections),
        "fully_valid_chunks": sum(r["status"] == "VALID" for r in results),
        "partially_valid_chunks": sum(
            r["status"] == "VALID_WITH_REJECTIONS" for r in results
        ),
        "invalid_chunks": sum(r["status"] == "INVALID" for r in results),
        "failed_api_chunks": sum(r["status"] == "FAILED" for r in results),
    }

    (out / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK2_EXTRACTION_TEST20_V4_RUN_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--max-chunks", type=int, default=None)
    args = ap.parse_args()

    if args.prepare_only == args.run:
        raise SystemExit("Choose exactly one mode: --prepare-only OR --run")

    if args.max_chunks is not None and not args.run:
        raise SystemExit("--max-chunks requires --run")

    if args.max_chunks is not None and args.max_chunks < 1:
        raise SystemExit("--max-chunks must be >= 1")

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    if args.prepare_only:
        prepare(cfg)
    else:
        run(cfg, args.max_chunks)


if __name__ == "__main__":
    main()
