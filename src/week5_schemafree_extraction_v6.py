from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from dotenv import load_dotenv
from openai import OpenAI

from week5_extraction_prompt_v6 import SYSTEM_PROMPT_V6
from week2_extraction_schema_v5_2 import ChunkExtractionOutput


ROOT = Path(__file__).resolve().parents[1]
_thread_local = threading.local()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSONL at {path}:{n}: {exc}") from exc
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def make_units(text: str) -> list[dict]:
    units = []
    start = 0
    idx = 1
    for part in text.splitlines(keepends=True):
        end = start + len(part)
        units.append({
            "unit_id": f"U{idx:03d}",
            "unit_index": idx,
            "start": start,
            "end": end,
            "visible_text": part.rstrip("\r\n"),
            "original_text": text[start:end],
        })
        start = end
        idx += 1

    if start < len(text):
        units.append({
            "unit_id": f"U{idx:03d}",
            "unit_index": idx,
            "start": start,
            "end": len(text),
            "visible_text": text[start:],
            "original_text": text[start:],
        })

    if "".join(u["original_text"] for u in units) != text:
        raise RuntimeError("Lossless evidence-unit coverage check failed.")
    return units


def render_units(units: list[dict]) -> str:
    return "\n".join(
        f"{u['unit_id']}: {json.dumps(u['visible_text'], ensure_ascii=False)}"
        for u in units
    )


def resolve_units(ids: list[str], unit_by_id: dict[str, dict], label: str, require_contiguous: bool = False):
    if not ids:
        return None, None, f"{label} is empty"

    missing = [uid for uid in ids if uid not in unit_by_id]
    if missing:
        return None, None, f"{label} contains unknown unit IDs: {missing}"

    if len(ids) != len(set(ids)):
        return None, None, f"{label} contains duplicate unit IDs"

    selected = [unit_by_id[uid] for uid in ids]
    indexes = [u["unit_index"] for u in selected]

    if indexes != sorted(indexes):
        return None, None, f"{label} is not in document order"

    gap_count = sum(max(0, b - a - 1) for a, b in zip(indexes, indexes[1:]))

    if require_contiguous and gap_count > 0:
        return None, None, f"{label} is not contiguous"

    return selected, {
        "gap_count": gap_count,
        "resolved_ids": [u["unit_id"] for u in selected],
        "mode": "CONTIGUOUS" if gap_count == 0 else "BOUNDING_SPAN_WITH_GAPS",
    }, None


def normalize_ws_with_map(text: str):
    out = []
    map_start = []
    map_end = []
    i = 0
    n = len(text)

    while i < n:
        if text[i].isspace():
            j = i + 1
            while j < n and text[j].isspace():
                j += 1
            out.append(" ")
            map_start.append(i)
            map_end.append(j)
            i = j
        else:
            out.append(text[i])
            map_start.append(i)
            map_end.append(i + 1)
            i += 1

    return "".join(out), map_start, map_end


def find_all(text: str, needle: str):
    if not needle:
        return []
    out = []
    pos = text.find(needle)
    while pos != -1:
        out.append(pos)
        pos = text.find(needle, pos + 1)
    return out


def resolve_multiline_surface(
    surface: str,
    mention_units: list[dict],
    chunk_text: str,
):
    window_start = mention_units[0]["start"]
    window_end = mention_units[-1]["end"]
    original_window = chunk_text[window_start:window_end]

    # First prefer literal exact matching.
    exact = find_all(original_window, surface)
    if len(exact) == 1:
        s = window_start + exact[0]
        return {
            "start": s,
            "end": s + len(surface),
            "surface_text_original": chunk_text[s:s+len(surface)],
            "match_mode": "EXACT_WITHIN_MENTION_WINDOW",
        }, None
    if len(exact) > 1:
        return None, f"surface/trigger is ambiguous in mention window: exact occurs {len(exact)} times"

    # Then allow whitespace-run normalization only.
    norm_window, map_start, map_end = normalize_ws_with_map(original_window)
    norm_surface = " ".join(surface.split())
    hits = find_all(norm_window, norm_surface)

    if len(hits) == 0:
        return None, "surface/trigger not found by exact or whitespace-normalized matching in mention window"
    if len(hits) > 1:
        return None, f"surface/trigger is ambiguous in mention window: whitespace-normalized occurs {len(hits)} times"

    a = hits[0]
    b = a + len(norm_surface) - 1
    orig_rel_start = map_start[a]
    orig_rel_end = map_end[b]
    s = window_start + orig_rel_start
    e = window_start + orig_rel_end

    return {
        "start": s,
        "end": e,
        "surface_text_original": chunk_text[s:e],
        "match_mode": "WHITESPACE_NORMALIZED_WITHIN_MENTION_WINDOW",
    }, None


def evidence_span(selected: list[dict], text: str):
    start = selected[0]["start"]
    end = selected[-1]["end"]
    return start, end, text[start:end]


def localize(chunk: dict, parsed: ChunkExtractionOutput):
    text = chunk["text"]
    abs0 = int(chunk["start_char"])
    units = make_units(text)
    unit_by_id = {u["unit_id"]: u for u in units}

    accepted_entities = {}
    accepted_events = {}
    entities, events, entity_relations, event_arguments, rejections = [], [], [], [], []

    def reject(kind: str, local_id: str, reason: str):
        rejections.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "item_kind": kind,
            "local_id": local_id,
            "reason": reason,
        })

    seen_entity_ids = set()
    for e in parsed.entities:
        if e.local_id in seen_entity_ids:
            reject("entity", e.local_id, "duplicate entity local_id")
            continue
        seen_entity_ids.add(e.local_id)

        mus, mmeta, err = resolve_units(
            e.mention_unit_ids, unit_by_id, "mention_unit_ids", require_contiguous=True
        )
        if err:
            reject("entity", e.local_id, err)
            continue

        resolved, err = resolve_multiline_surface(e.surface_form, mus, text)
        if err:
            reject("entity", e.local_id, err)
            continue

        eus, emeta, err = resolve_units(
            e.evidence_unit_ids, unit_by_id, "evidence_unit_ids", require_contiguous=False
        )
        if err:
            reject("entity", e.local_id, err)
            continue
        es, ee, ev_text = evidence_span(eus, text)

        s, t = resolved["start"], resolved["end"]
        if not (es <= s and t <= ee):
            reject("entity", e.local_id, "resolved mention lies outside cited evidence span")
            continue

        accepted_entities[e.local_id] = {
            "start": s, "end": t, "surface": e.surface_form
        }
        entities.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": e.local_id,
            "surface_form": e.surface_form,
            "surface_text_original": resolved["surface_text_original"],
            "semantic_type": e.semantic_type,
            "mention_unit_ids_model": "|".join(e.mention_unit_ids),
            "mention_unit_ids_resolved": "|".join(mmeta["resolved_ids"]),
            "mention_match_mode": resolved["match_mode"],
            "evidence_unit_ids_model": "|".join(e.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "confidence": e.confidence,
        })

    seen_event_ids = set()
    for ev in parsed.events:
        if ev.local_id in seen_event_ids:
            reject("event", ev.local_id, "duplicate event local_id")
            continue
        seen_event_ids.add(ev.local_id)

        mus, mmeta, err = resolve_units(
            ev.mention_unit_ids, unit_by_id, "mention_unit_ids", require_contiguous=True
        )
        if err:
            reject("event", ev.local_id, err)
            continue

        resolved, err = resolve_multiline_surface(ev.trigger_surface, mus, text)
        if err:
            reject("event", ev.local_id, err)
            continue

        eus, emeta, err = resolve_units(
            ev.evidence_unit_ids, unit_by_id, "evidence_unit_ids", require_contiguous=False
        )
        if err:
            reject("event", ev.local_id, err)
            continue

        es, ee, ev_text = evidence_span(eus, text)
        s, t = resolved["start"], resolved["end"]
        if not (es <= s and t <= ee):
            reject("event", ev.local_id, "resolved trigger lies outside cited evidence span")
            continue

        accepted_events[ev.local_id] = {
            "start": s, "end": t, "surface": ev.trigger_surface
        }
        events.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": ev.local_id,
            "trigger_surface": ev.trigger_surface,
            "trigger_text_original": resolved["surface_text_original"],
            "event_type": ev.event_type,
            "mention_unit_ids_model": "|".join(ev.mention_unit_ids),
            "mention_unit_ids_resolved": "|".join(mmeta["resolved_ids"]),
            "mention_match_mode": resolved["match_mode"],
            "evidence_unit_ids_model": "|".join(ev.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "confidence": ev.confidence,
        })

    seen_relation_ids = set()
    for r in parsed.entity_relations:
        if r.local_id in seen_relation_ids:
            reject("entity_relation", r.local_id, "duplicate relation local_id")
            continue
        seen_relation_ids.add(r.local_id)

        subj = accepted_entities.get(r.subject_entity_local_id)
        obj = accepted_entities.get(r.object_entity_local_id)

        if subj is None:
            reject("entity_relation", r.local_id, f"subject entity {r.subject_entity_local_id!r} was not accepted")
            continue
        if obj is None:
            reject("entity_relation", r.local_id, f"object entity {r.object_entity_local_id!r} was not accepted")
            continue

        eus, emeta, err = resolve_units(
            r.evidence_unit_ids, unit_by_id, "entity relation evidence_unit_ids", require_contiguous=False
        )
        if err:
            reject("entity_relation", r.local_id, err)
            continue

        es, ee, ev_text = evidence_span(eus, text)
        if not (es <= subj["start"] and subj["end"] <= ee):
            reject("entity_relation", r.local_id, "relation evidence span does not contain subject entity")
            continue
        if not (es <= obj["start"] and obj["end"] <= ee):
            reject("entity_relation", r.local_id, "relation evidence span does not contain object entity")
            continue

        entity_relations.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": r.local_id,
            "subject_entity_local_id": r.subject_entity_local_id,
            "subject_surface": subj["surface"],
            "relation_label": r.relation_label,
            "object_entity_local_id": r.object_entity_local_id,
            "object_surface": obj["surface"],
            "evidence_unit_ids_model": "|".join(r.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "evidence_absolute_start_char": abs0 + es,
            "evidence_absolute_end_char_exclusive": abs0 + ee,
            "confidence": r.confidence,
        })

    seen_arg_ids = set()
    for a in parsed.event_arguments:
        if a.local_id in seen_arg_ids:
            reject("event_argument", a.local_id, "duplicate event argument local_id")
            continue
        seen_arg_ids.add(a.local_id)

        ev = accepted_events.get(a.event_local_id)
        ent = accepted_entities.get(a.argument_entity_local_id)

        if ev is None:
            reject("event_argument", a.local_id, f"event {a.event_local_id!r} was not accepted")
            continue
        if ent is None:
            reject("event_argument", a.local_id, f"argument entity {a.argument_entity_local_id!r} was not accepted")
            continue

        eus, emeta, err = resolve_units(
            a.evidence_unit_ids, unit_by_id, "event argument evidence_unit_ids", require_contiguous=False
        )
        if err:
            reject("event_argument", a.local_id, err)
            continue

        es, ee, ev_text = evidence_span(eus, text)
        if not (es <= ev["start"] and ev["end"] <= ee):
            reject("event_argument", a.local_id, "argument evidence span does not contain event trigger")
            continue
        if not (es <= ent["start"] and ent["end"] <= ee):
            reject("event_argument", a.local_id, "argument evidence span does not contain entity argument")
            continue

        event_arguments.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": a.local_id,
            "event_local_id": a.event_local_id,
            "event_trigger_surface": ev["surface"],
            "argument_entity_local_id": a.argument_entity_local_id,
            "argument_surface": ent["surface"],
            "role_label": a.role_label,
            "evidence_unit_ids_model": "|".join(a.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "evidence_absolute_start_char": abs0 + es,
            "evidence_absolute_end_char_exclusive": abs0 + ee,
            "confidence": a.confidence,
        })

    proposed_total = (
        len(parsed.entities) + len(parsed.events)
        + len(parsed.entity_relations) + len(parsed.event_arguments)
    )
    accepted_total = len(entities) + len(events) + len(entity_relations) + len(event_arguments)

    if proposed_total == 0:
        status = "VALID_EMPTY"
    elif not rejections:
        status = "VALID"
    elif accepted_total > 0:
        status = "VALID_WITH_REJECTIONS"
    else:
        status = "INVALID"

    return {
        "status": status,
        "entities": entities,
        "events": events,
        "entity_relations": entity_relations,
        "event_arguments": event_arguments,
        "proposed": {
            "entities": len(parsed.entities),
            "events": len(parsed.events),
            "entity_relations": len(parsed.entity_relations),
            "event_arguments": len(parsed.event_arguments),
        },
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


def call_one(chunk, cfg, endpoint, key, deployment, prompt_hash):
    client = get_client(endpoint, key, int(cfg["run"]["sdk_max_retries"]))
    units = make_units(chunk["text"])

    user_message = (
        f"REPORT_ID: {chunk['report_id']}\n"
        f"CHUNK_ID: {chunk['chunk_id']}\n"
        f"EVIDENCE_UNIT_COUNT: {len(units)}\n\n"
        "Extract only explicit evidence-graph items. Preserve complete multi-line entity mentions and "
        "emit an entity relation for every explicitly stated entity-to-entity relation (V6 policy).\n\n"
        "----- EVIDENCE UNITS START -----\n"
        f"{render_units(units)}\n"
        "----- EVIDENCE UNITS END -----"
    )

    t0 = time.perf_counter()
    try:
        completion = client.beta.chat.completions.parse(
            model=deployment,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_V6},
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
            raise RuntimeError(f"No parsed structured output; refusal={getattr(message, 'refusal', None)!r}")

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

    prompt_hash = sha256_text(SYSTEM_PROMPT_V6)
    workers = 1 if len(chunks) == 1 else int(cfg["run"]["max_workers"])

    # SAFE full-corpus execution:
    # - create output directory BEFORE Azure calls;
    # - append every completed chunk result to a durable JSONL checkpoint;
    # - on restart, load/deduplicate checkpoint rows and call Azure only for missing chunks;
    # - keep the original final output format unchanged.
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    checkpoint_path = out / "checkpoint_results.jsonl"
    checkpoint_state_path = out / "checkpoint_state.json"

    def result_chunk_id(r):
        if r.get("raw") is not None:
            return str(r["raw"]["chunk_id"])
        failure = r.get("failure") or {}
        return str(failure.get("chunk_id", ""))

    def checkpoint_load_dedup(path):
        if not path.exists():
            return []

        loaded = []
        bad_lines = 0
        with path.open("r", encoding="utf-8-sig") as f:
            for lineno, line in enumerate(f, start=1):
                if not line.strip():
                    continue
                try:
                    loaded.append(json.loads(line))
                except json.JSONDecodeError:
                    bad_lines += 1
                    print(
                        f"WARNING: ignoring malformed checkpoint line {lineno}; "
                        "checkpoint will be rewritten with valid rows only."
                    )

        latest = {}
        order = []
        for r in loaded:
            cid = result_chunk_id(r)
            if not cid:
                raise RuntimeError("Checkpoint row without chunk_id")
            if cid not in latest:
                order.append(cid)
            latest[cid] = r

        deduped = [latest[cid] for cid in order]

        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            for r in deduped:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)

        if bad_lines:
            print(f"CHECKPOINT_REPAIRED: malformed_lines_removed={bad_lines}")
        return deduped

    results = checkpoint_load_dedup(checkpoint_path)
    checkpoint_ids = {result_chunk_id(r) for r in results}

    input_ids = [str(c["chunk_id"]) for c in chunks]
    if len(input_ids) != len(set(input_ids)):
        raise RuntimeError("Duplicate chunk_id in input chunks")

    unknown_checkpoint_ids = checkpoint_ids - set(input_ids)
    if unknown_checkpoint_ids:
        raise RuntimeError(
            "Checkpoint contains chunk IDs outside current input/config scope: "
            + ", ".join(sorted(unknown_checkpoint_ids)[:10])
        )

    pending_chunks = [c for c in chunks if str(c["chunk_id"]) not in checkpoint_ids]

    done = len(results)
    usable = sum(
        1 for r in results
        if r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}
    )
    bad = done - usable
    api_calls_this_process = 0

    print(
        f"SAFE_RESUME_STATE: checkpoint_loaded={done}; "
        f"pending={len(pending_chunks)}; total={len(chunks)}"
    )

    checkpoint_state_path.write_text(
        json.dumps(
            {
                "status": "RUNNING",
                "chunks_total": len(chunks),
                "checkpoint_loaded": done,
                "pending_at_process_start": len(pending_chunks),
                "api_calls_this_process": 0,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with checkpoint_path.open("a", encoding="utf-8", newline="\n") as checkpoint_f:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(call_one, c, cfg, endpoint, key, deployment, prompt_hash)
                for c in pending_chunks
            ]
            for future in as_completed(futures):
                r = future.result()

                checkpoint_f.write(json.dumps(r, ensure_ascii=False) + "\n")
                checkpoint_f.flush()
                os.fsync(checkpoint_f.fileno())

                results.append(r)
                done += 1
                api_calls_this_process += int(r.get("api", 0))

                if r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}:
                    usable += 1
                else:
                    bad += 1

                if done % 10 == 0 or done == len(chunks):
                    print(
                        f"[{done:04d}/{len(chunks):04d}] chunks completed; "
                        f"usable={usable}; invalid_or_failed={bad}; "
                        f"api_calls_this_process={api_calls_this_process}"
                    )

    def keyfun(r):
        if r["raw"] is not None:
            report_id = str(r["raw"]["report_id"])
            chunk_id = str(r["raw"]["chunk_id"])
            raw_index = r["raw"].get("chunk_index")
        else:
            report_id = str(r["failure"]["report_id"])
            chunk_id = str(r["failure"]["chunk_id"])
            raw_index = None

        try:
            idx = int(raw_index) if raw_index not in (None, "") else int(chunk_id.rsplit("chunk-", 1)[1])
        except (ValueError, TypeError, IndexError):
            idx = 10**12

        return (report_id, idx, chunk_id)

    results.sort(key=keyfun)

    checkpoint_state_path.write_text(
        json.dumps(
            {
                "status": "ALL_CHUNKS_COMPLETED_IN_MEMORY_AND_CHECKPOINT",
                "chunks_total": len(chunks),
                "checkpoint_loaded_at_process_start": len(checkpoint_ids),
                "api_calls_this_process": api_calls_this_process,
                "results_available": len(results),
                "usable": usable,
                "invalid_or_failed": bad,
                "checkpoint_path": str(checkpoint_path),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    raws = [r["raw"] for r in results if r["raw"] is not None]
    entities = [x for r in results for x in r["localized"]["entities"]]
    events = [x for r in results for x in r["localized"]["events"]]
    entity_relations = [x for r in results for x in r["localized"]["entity_relations"]]
    event_arguments = [x for r in results for x in r["localized"]["event_arguments"]]
    rejections = [x for r in results for x in r["rejections"]]
    failures = [r["failure"] for r in results if r["failure"]]

    write_jsonl(out/"raw_chunk_extractions.jsonl", raws)

    write_csv(out/"entity_mentions.csv", entities, [
        "report_id","chunk_id","local_id","surface_form","surface_text_original","semantic_type",
        "mention_unit_ids_model","mention_unit_ids_resolved","mention_match_mode",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "chunk_start_char","chunk_end_char_exclusive",
        "absolute_start_char","absolute_end_char_exclusive","confidence",
    ])

    write_csv(out/"event_mentions.csv", events, [
        "report_id","chunk_id","local_id","trigger_surface","trigger_text_original","event_type",
        "mention_unit_ids_model","mention_unit_ids_resolved","mention_match_mode",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "chunk_start_char","chunk_end_char_exclusive",
        "absolute_start_char","absolute_end_char_exclusive","confidence",
    ])

    write_csv(out/"entity_relations.csv", entity_relations, [
        "report_id","chunk_id","local_id",
        "subject_entity_local_id","subject_surface","relation_label",
        "object_entity_local_id","object_surface",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
        "evidence_absolute_start_char","evidence_absolute_end_char_exclusive","confidence",
    ])

    write_csv(out/"event_arguments.csv", event_arguments, [
        "report_id","chunk_id","local_id",
        "event_local_id","event_trigger_surface",
        "argument_entity_local_id","argument_surface","role_label",
        "evidence_unit_ids_model","evidence_unit_ids_resolved","evidence_resolution_mode",
        "evidence_gap_count","evidence_text_original",
        "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
        "evidence_absolute_start_char","evidence_absolute_end_char_exclusive","confidence",
    ])

    write_csv(
        out/"item_rejections.csv",
        rejections,
        ["report_id","chunk_id","item_kind","local_id","reason"]
    )

    write_csv(
        out/"failures.csv",
        failures,
        ["report_id","chunk_id","failure_type","details"]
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
        "v5_2_changes": {
            "multiline_mentions_supported": True,
            "mention_windows_must_be_contiguous": True,
            "whitespace_only_surface_normalization": True,
            "line_fragments_discouraged": True,
            "entity_relation_event_argument_separation_preserved": True,
            "long_distance_repeated_table_relations_discouraged": True,
        },
        "grounding_policy": {
            "fuzzy_matching": False,
            "lexical_repair": False,
            "spelling_repair": False,
            "whitespace_only_normalization_within_model_cited_mention_window": True,
            "all_offsets_derived_from_immutable_chunk": True,
        },
    }

    (out/"run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK2_EXTRACTION_V5_2_RUN_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


if __name__ == "__main__":
    main()
