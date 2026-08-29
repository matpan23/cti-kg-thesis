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

from week2_extraction_prompt_v5 import SYSTEM_PROMPT_V5
from week2_extraction_schema_v5 import ChunkExtractionOutput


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


def exact_starts(text: str, needle: str) -> list[int]:
    if not needle:
        return []
    out = []
    pos = text.find(needle)
    while pos != -1:
        out.append(pos)
        pos = text.find(needle, pos + 1)
    return out


def resolve_evidence_units(
    ids: list[str],
    unit_by_id: dict[str, dict],
    label: str,
) -> tuple[list[dict] | None, dict | None, str | None]:
    if not ids:
        return None, None, f"{label} is empty"

    missing = [uid for uid in ids if uid not in unit_by_id]
    if missing:
        return None, None, f"{label} contains unknown unit IDs: {missing}"

    unique = {uid for uid in ids}
    selected = sorted(
        (unit_by_id[uid] for uid in unique),
        key=lambda u: u["unit_index"],
    )
    indexes = [u["unit_index"] for u in selected]

    gap_count = sum(
        max(0, b - a - 1)
        for a, b in zip(indexes, indexes[1:])
    )

    input_indexes = [unit_by_id[uid]["unit_index"] for uid in ids]
    order_changed = input_indexes != sorted(input_indexes)
    duplicates_removed = len(ids) != len(unique)

    if gap_count > 0:
        mode = "BOUNDING_SPAN_WITH_GAPS"
    elif order_changed or duplicates_removed:
        mode = "ORDER_CANONICALIZED"
    else:
        mode = "CONTIGUOUS"

    return selected, {
        "mode": mode,
        "gap_count": gap_count,
        "resolved_ids": [u["unit_id"] for u in selected],
    }, None


def evidence_span(selected: list[dict], chunk_text: str) -> tuple[int, int, str]:
    start = selected[0]["start"]
    end = selected[-1]["end"]
    return start, end, chunk_text[start:end]


def resolve_surface(
    surface: str,
    mention_unit_id: str,
    evidence_units: list[dict],
    unit_by_id: dict[str, dict],
) -> tuple[int, int, str, str, str | None]:
    declared = unit_by_id.get(mention_unit_id)
    if declared is not None:
        starts = exact_starts(declared["original_text"], surface)
        if len(starts) == 1:
            s = declared["start"] + starts[0]
            return s, s + len(surface), declared["unit_id"], "DECLARED_UNIT_EXACT_UNIQUE", None

    occurrences = []
    for unit in evidence_units:
        for rel in exact_starts(unit["original_text"], surface):
            occurrences.append((unit, rel))

    if len(occurrences) == 1:
        unit, rel = occurrences[0]
        s = unit["start"] + rel
        return (
            s, s + len(surface), unit["unit_id"],
            "RECOVERED_EXACT_UNIQUE_WITHIN_CITED_EVIDENCE", None
        )

    if len(occurrences) == 0:
        return -1, -1, "", "", "surface/trigger is not exact in any cited evidence unit"

    return (
        -1, -1, "", "",
        f"surface/trigger is ambiguous across cited evidence units: occurs {len(occurrences)} times"
    )


def localize(chunk: dict, parsed: ChunkExtractionOutput) -> tuple[dict, list[dict]]:
    text = chunk["text"]
    abs0 = int(chunk["start_char"])
    units = make_units(text)
    unit_by_id = {u["unit_id"]: u for u in units}

    accepted = {}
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

    for e in parsed.entities:
        if e.local_id in accepted:
            reject("entity", e.local_id, "duplicate local_id")
            continue

        eus, emeta, err = resolve_evidence_units(
            e.evidence_unit_ids, unit_by_id, "evidence_unit_ids"
        )
        if err:
            reject("entity", e.local_id, err)
            continue

        s, t, resolved_unit, mode, err = resolve_surface(
            e.surface_form, e.mention_unit_id, eus, unit_by_id
        )
        if err:
            reject("entity", e.local_id, err)
            continue

        es, ee, evidence_text = evidence_span(eus, text)
        if not (es <= s and t <= ee):
            reject("entity", e.local_id, "resolved mention lies outside cited evidence span")
            continue

        accepted[e.local_id] = {
            "kind": "entity", "start": s, "end": t, "surface": e.surface_form
        }
        entities.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": e.local_id,
            "surface_form": e.surface_form,
            "semantic_type": e.semantic_type,
            "mention_unit_id_model": e.mention_unit_id,
            "mention_unit_id_resolved": resolved_unit,
            "mention_resolution_mode": mode,
            "evidence_unit_ids_model": "|".join(e.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": evidence_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "confidence": e.confidence,
        })

    for ev in parsed.events:
        if ev.local_id in accepted:
            reject("event", ev.local_id, "duplicate local_id")
            continue

        eus, emeta, err = resolve_evidence_units(
            ev.evidence_unit_ids, unit_by_id, "evidence_unit_ids"
        )
        if err:
            reject("event", ev.local_id, err)
            continue

        s, t, resolved_unit, mode, err = resolve_surface(
            ev.trigger_surface, ev.mention_unit_id, eus, unit_by_id
        )
        if err:
            reject("event", ev.local_id, err)
            continue

        es, ee, evidence_text = evidence_span(eus, text)
        if not (es <= s and t <= ee):
            reject("event", ev.local_id, "resolved trigger lies outside cited evidence span")
            continue

        accepted[ev.local_id] = {
            "kind": "event", "start": s, "end": t, "surface": ev.trigger_surface
        }
        events.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": ev.local_id,
            "trigger_surface": ev.trigger_surface,
            "event_type": ev.event_type,
            "mention_unit_id_model": ev.mention_unit_id,
            "mention_unit_id_resolved": resolved_unit,
            "mention_resolution_mode": mode,
            "evidence_unit_ids_model": "|".join(ev.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": evidence_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "confidence": ev.confidence,
        })

    relation_ids = set()
    for r in parsed.relations:
        if r.local_id in relation_ids:
            reject("relation", r.local_id, "duplicate relation local_id")
            continue
        relation_ids.add(r.local_id)

        subj = accepted.get(r.subject_local_id)
        obj = accepted.get(r.object_local_id)

        if subj is None:
            reject(
                "relation", r.local_id,
                f"subject_local_id {r.subject_local_id!r} was not accepted"
            )
            continue
        if obj is None:
            reject(
                "relation", r.local_id,
                f"object_local_id {r.object_local_id!r} was not accepted"
            )
            continue

        eus, emeta, err = resolve_evidence_units(
            r.evidence_unit_ids, unit_by_id, "relation evidence_unit_ids"
        )
        if err:
            reject("relation", r.local_id, err)
            continue

        es, ee, evidence_text = evidence_span(eus, text)

        subject_inside = es <= subj["start"] and subj["end"] <= ee
        object_inside = es <= obj["start"] and obj["end"] <= ee

        if not subject_inside or not object_inside:
            missing = []
            if not subject_inside:
                missing.append("subject")
            if not object_inside:
                missing.append("object")
            reject(
                "relation", r.local_id,
                "relation evidence span does not contain accepted " + " and ".join(missing)
            )
            continue

        relations.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": r.local_id,
            "subject_local_id": r.subject_local_id,
            "subject_surface": subj["surface"],
            "relation_label": r.relation_label,
            "object_local_id": r.object_local_id,
            "object_surface": obj["surface"],
            "evidence_unit_ids_model": "|".join(r.evidence_unit_ids),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": evidence_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "evidence_absolute_start_char": abs0 + es,
            "evidence_absolute_end_char_exclusive": abs0 + ee,
            "subject_inside_evidence_span": subject_inside,
            "object_inside_evidence_span": object_inside,
            "confidence": r.confidence,
        })

    accepted_count = len(entities) + len(events) + len(relations)
    proposed_count = len(parsed.entities) + len(parsed.events) + len(parsed.relations)

    if proposed_count == 0:
        status = "VALID_EMPTY"
    elif not rejections:
        status = "VALID"
    elif accepted_count > 0:
        status = "VALID_WITH_REJECTIONS"
    else:
        status = "INVALID"

    return {
        "entities": entities,
        "events": events,
        "relations": relations,
        "status": status,
        "proposed": {
            "entities": len(parsed.entities),
            "events": len(parsed.events),
            "relations": len(parsed.relations),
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

    user_message = (
        f"REPORT_ID: {chunk['report_id']}\n"
        f"CHUNK_ID: {chunk['chunk_id']}\n"
        f"EVIDENCE_UNIT_COUNT: {len(units)}\n\n"
        "Extract only explicit evidence-graph items. Be especially conservative with relations.\n\n"
        "----- EVIDENCE UNITS START -----\n"
        f"{render_units(units)}\n"
        "----- EVIDENCE UNITS END -----"
    )

    t0 = time.perf_counter()
    try:
        completion = client.beta.chat.completions.parse(
            model=deployment,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_V5},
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
                "entities": [], "events": [], "relations": [],
                "proposed": {"entities": 0, "events": 0, "relations": 0},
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--max-chunks", type=int, default=None)
    args = ap.parse_args()

    if args.max_chunks is not None and args.max_chunks < 1:
        raise SystemExit("--max-chunks must be >= 1")

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    chunks = read_jsonl(Path(cfg["paths"]["input_chunks"]))
    if args.max_chunks is not None:
        chunks = chunks[:args.max_chunks]

    load_dotenv(ROOT / ".env")
    endpoint = os.getenv(cfg["azure"]["endpoint_env"], "").rstrip("/")
    key = os.getenv(cfg["azure"]["api_key_env"], "")
    deployment = os.getenv(cfg["azure"]["deployment_env"], "")

    if not endpoint or not key or not deployment:
        raise RuntimeError("Azure OpenAI environment variables are incomplete in .env")

    prompt_hash = sha256_text(SYSTEM_PROMPT_V5)
    workers = 1 if len(chunks) == 1 else int(cfg["run"]["max_workers"])

    results = []
    done = 0
    usable = 0
    failed_or_invalid = 0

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
                failed_or_invalid += 1
            if done % 10 == 0 or done == len(chunks):
                print(
                    f"[{done:04d}/{len(chunks):04d}] chunks completed; "
                    f"usable={usable}; invalid_or_failed={failed_or_invalid}"
                )

    def keyfun(r: dict):
        if r["raw"] is not None:
            return (r["raw"]["report_id"], int(r["raw"]["chunk_index"] or 0))
        return (r["failure"]["report_id"], r["failure"]["chunk_id"])

    results.sort(key=keyfun)

    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    raws = [r["raw"] for r in results if r["raw"] is not None]
    entities = [x for r in results for x in r["localized"]["entities"]]
    events = [x for r in results for x in r["localized"]["events"]]
    relations = [x for r in results for x in r["localized"]["relations"]]
    rejections = [x for r in results for x in r["rejections"]]
    failures = [r["failure"] for r in results if r["failure"]]

    write_jsonl(out / "raw_chunk_extractions.jsonl", raws)

    write_csv(
        out / "entity_mentions.csv", entities,
        [
            "report_id","chunk_id","local_id","surface_form","semantic_type",
            "mention_unit_id_model","mention_unit_id_resolved","mention_resolution_mode",
            "evidence_unit_ids_model","evidence_unit_ids_resolved",
            "evidence_resolution_mode","evidence_gap_count","evidence_text_original",
            "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
            "chunk_start_char","chunk_end_char_exclusive",
            "absolute_start_char","absolute_end_char_exclusive","confidence",
        ]
    )
    write_csv(
        out / "event_mentions.csv", events,
        [
            "report_id","chunk_id","local_id","trigger_surface","event_type",
            "mention_unit_id_model","mention_unit_id_resolved","mention_resolution_mode",
            "evidence_unit_ids_model","evidence_unit_ids_resolved",
            "evidence_resolution_mode","evidence_gap_count","evidence_text_original",
            "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
            "chunk_start_char","chunk_end_char_exclusive",
            "absolute_start_char","absolute_end_char_exclusive","confidence",
        ]
    )
    write_csv(
        out / "relation_assertions.csv", relations,
        [
            "report_id","chunk_id","local_id",
            "subject_local_id","subject_surface","relation_label",
            "object_local_id","object_surface",
            "evidence_unit_ids_model","evidence_unit_ids_resolved",
            "evidence_resolution_mode","evidence_gap_count","evidence_text_original",
            "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
            "evidence_absolute_start_char","evidence_absolute_end_char_exclusive",
            "subject_inside_evidence_span","object_inside_evidence_span","confidence",
        ]
    )
    write_csv(
        out / "item_rejections.csv", rejections,
        ["report_id","chunk_id","item_kind","local_id","reason"]
    )
    write_csv(
        out / "failures.csv", failures,
        ["report_id","chunk_id","failure_type","details"]
    )

    proposed_entities = sum(r["localized"]["proposed"]["entities"] for r in results)
    proposed_events = sum(r["localized"]["proposed"]["events"] for r in results)
    proposed_relations = sum(r["localized"]["proposed"]["relations"] for r in results)

    status_counts = Counter(r["status"] for r in results)
    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": int(cfg["experiment"]["seed"]),
        "prompt_version": cfg["prompt"]["version"],
        "prompt_sha256": prompt_hash,
        "deployment": deployment,
        "input_chunks": str(cfg["paths"]["input_chunks"]),
        "run_scope": cfg["experiment"]["scope"],
        "max_chunks_argument": args.max_chunks,
        "max_workers": workers,
        "chunks_attempted": len(chunks),
        "api_calls_completed": sum(r["api"] for r in results),
        "chunk_status_counts": dict(status_counts),
        "usable_chunks": sum(
            r["status"] in {"VALID", "VALID_WITH_REJECTIONS", "VALID_EMPTY"}
            for r in results
        ),
        "invalid_or_failed_chunks": sum(
            r["status"] in {"INVALID", "FAILED"} for r in results
        ),
        "proposed": {
            "entities": proposed_entities,
            "events": proposed_events,
            "relations": proposed_relations,
        },
        "accepted": {
            "entities": len(entities),
            "events": len(events),
            "relations": len(relations),
        },
        "item_rejections": len(rejections),
        "rejections_by_kind": dict(Counter(r["item_kind"] for r in rejections)),
        "usage": {
            "prompt_tokens": sum(r["pt"] for r in results),
            "completion_tokens": sum(r["ct"] for r in results),
            "total_tokens": sum(r["pt"] + r["ct"] for r in results),
        },
        "v5_semantic_changes": {
            "entity_event_description_removed": True,
            "predicate_fragments_discouraged_as_entities": True,
            "relations_require_explicit_support": True,
            "relation_endpoints_must_be_inside_relation_evidence_span": True,
        },
        "grounding_policy": {
            "r1_style_exact_recovery_within_model_cited_evidence_only": True,
            "fuzzy_matching": False,
            "lexical_repair": False,
            "chunk_wide_surface_recovery": False,
            "all_offsets_derived_from_immutable_chunk": True,
        },
    }

    (out / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK2_EXTRACTION_V5_RUN_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


if __name__ == "__main__":
    main()
