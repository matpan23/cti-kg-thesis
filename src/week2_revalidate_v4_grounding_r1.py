from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import yaml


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
            "original_text": text[start:],
        })

    if "".join(u["original_text"] for u in units) != text:
        raise RuntimeError("Lossless evidence-unit coverage check failed.")

    return units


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
) -> tuple[list[dict] | None, dict | None, str | None]:
    if not ids:
        return None, None, "evidence_unit_ids is empty"

    unknown = [uid for uid in ids if uid not in unit_by_id]
    if unknown:
        return None, None, f"evidence_unit_ids contains unknown IDs: {unknown}"

    # Unit IDs are citations, so their sequence order is not semantically meaningful.
    # Canonicalize deterministically by document position and remove duplicates.
    unique = {uid for uid in ids}
    selected = sorted((unit_by_id[uid] for uid in unique), key=lambda u: u["unit_index"])
    indexes = [u["unit_index"] for u in selected]

    gap_count = 0
    for a, b in zip(indexes, indexes[1:]):
        if b > a + 1:
            gap_count += b - a - 1

    input_indexes = [unit_by_id[uid]["unit_index"] for uid in ids]
    order_changed = input_indexes != sorted(input_indexes)
    duplicates_removed = len(ids) != len(unique)

    if gap_count > 0:
        mode = "BOUNDING_SPAN_WITH_GAPS"
    elif order_changed or duplicates_removed:
        mode = "ORDER_CANONICALIZED"
    else:
        mode = "CONTIGUOUS"

    meta = {
        "mode": mode,
        "gap_count": gap_count,
        "order_changed": order_changed,
        "duplicates_removed": duplicates_removed,
        "resolved_ids": [u["unit_id"] for u in selected],
    }
    return selected, meta, None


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
    # Primary path: exact and unique in the model-declared mention unit.
    declared = unit_by_id.get(mention_unit_id)
    if declared is not None:
        starts = exact_starts(declared["original_text"], surface)
        if len(starts) == 1:
            s = declared["start"] + starts[0]
            return (
                s, s + len(surface), declared["unit_id"],
                "DECLARED_UNIT_EXACT_UNIQUE", None
            )

    # Conservative recovery path:
    # search ONLY the evidence units cited by the model, never the whole chunk.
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
        return (
            -1, -1, "", "",
            "surface/trigger is not an exact substring of any cited evidence unit"
        )

    return (
        -1, -1, "", "",
        f"surface/trigger is ambiguous across cited evidence units: occurs {len(occurrences)} times"
    )


def revalidate_chunk(chunk: dict, raw: dict) -> dict:
    text = chunk["text"]
    abs0 = int(chunk["start_char"])
    units = make_units(text)
    unit_by_id = {u["unit_id"]: u for u in units}
    parsed = raw["parsed"]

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

    for e in parsed.get("entities", []):
        selected, emeta, err = resolve_evidence_units(
            e.get("evidence_unit_ids", []), unit_by_id
        )
        if err:
            reject("entity", e["local_id"], err)
            continue

        if e.get("mention_unit_id") not in e.get("evidence_unit_ids", []):
            # Do not reject solely for this serialization inconsistency;
            # recovery still stays inside model-cited evidence units.
            mention_membership_mismatch = True
        else:
            mention_membership_mismatch = False

        s, t, resolved_unit, mention_mode, err = resolve_surface(
            e["surface_form"],
            e.get("mention_unit_id", ""),
            selected,
            unit_by_id,
        )
        if err:
            reject("entity", e["local_id"], err)
            continue

        es, ee, ev_text = evidence_span(selected, text)
        accepted[e["local_id"]] = ("entity", s, t)
        entities.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": e["local_id"],
            "surface_form": e["surface_form"],
            "semantic_type": e["semantic_type"],
            "mention_unit_id_model": e.get("mention_unit_id", ""),
            "mention_unit_id_resolved": resolved_unit,
            "mention_resolution_mode": mention_mode,
            "mention_membership_mismatch": mention_membership_mismatch,
            "evidence_unit_ids_model": "|".join(e.get("evidence_unit_ids", [])),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "description": e["description"],
            "confidence": e["confidence"],
        })

    for ev in parsed.get("events", []):
        selected, emeta, err = resolve_evidence_units(
            ev.get("evidence_unit_ids", []), unit_by_id
        )
        if err:
            reject("event", ev["local_id"], err)
            continue

        if ev.get("mention_unit_id") not in ev.get("evidence_unit_ids", []):
            mention_membership_mismatch = True
        else:
            mention_membership_mismatch = False

        s, t, resolved_unit, mention_mode, err = resolve_surface(
            ev["trigger_surface"],
            ev.get("mention_unit_id", ""),
            selected,
            unit_by_id,
        )
        if err:
            reject("event", ev["local_id"], err)
            continue

        es, ee, ev_text = evidence_span(selected, text)
        accepted[ev["local_id"]] = ("event", s, t)
        events.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": ev["local_id"],
            "trigger_surface": ev["trigger_surface"],
            "event_type": ev["event_type"],
            "mention_unit_id_model": ev.get("mention_unit_id", ""),
            "mention_unit_id_resolved": resolved_unit,
            "mention_resolution_mode": mention_mode,
            "mention_membership_mismatch": mention_membership_mismatch,
            "evidence_unit_ids_model": "|".join(ev.get("evidence_unit_ids", [])),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "chunk_start_char": s,
            "chunk_end_char_exclusive": t,
            "absolute_start_char": abs0 + s,
            "absolute_end_char_exclusive": abs0 + t,
            "description": ev["description"],
            "confidence": ev["confidence"],
        })

    for r in parsed.get("relations", []):
        if r["subject_local_id"] not in accepted:
            reject(
                "relation", r["local_id"],
                f"subject_local_id {r['subject_local_id']!r} was not accepted"
            )
            continue

        if r["object_local_id"] not in accepted:
            reject(
                "relation", r["local_id"],
                f"object_local_id {r['object_local_id']!r} was not accepted"
            )
            continue

        selected, emeta, err = resolve_evidence_units(
            r.get("evidence_unit_ids", []), unit_by_id
        )
        if err:
            reject("relation", r["local_id"], err)
            continue

        es, ee, ev_text = evidence_span(selected, text)
        relations.append({
            "report_id": chunk["report_id"],
            "chunk_id": chunk["chunk_id"],
            "local_id": r["local_id"],
            "subject_local_id": r["subject_local_id"],
            "relation_label": r["relation_label"],
            "object_local_id": r["object_local_id"],
            "evidence_unit_ids_model": "|".join(r.get("evidence_unit_ids", [])),
            "evidence_unit_ids_resolved": "|".join(emeta["resolved_ids"]),
            "evidence_resolution_mode": emeta["mode"],
            "evidence_gap_count": emeta["gap_count"],
            "evidence_text_original": ev_text,
            "evidence_chunk_start_char": es,
            "evidence_chunk_end_char_exclusive": ee,
            "evidence_absolute_start_char": abs0 + es,
            "evidence_absolute_end_char_exclusive": abs0 + ee,
            "confidence": r["confidence"],
        })

    proposed = (
        len(parsed.get("entities", []))
        + len(parsed.get("events", []))
        + len(parsed.get("relations", []))
    )
    accepted_count = len(entities) + len(events) + len(relations)

    if not rejections:
        status = "VALID"
    elif accepted_count > 0:
        status = "VALID_WITH_REJECTIONS"
    elif proposed == 0:
        status = "VALID_EMPTY"
    else:
        status = "INVALID"

    return {
        "report_id": chunk["report_id"],
        "chunk_id": chunk["chunk_id"],
        "status": status,
        "entities": entities,
        "events": events,
        "relations": relations,
        "rejections": rejections,
        "proposed_entities": len(parsed.get("entities", [])),
        "proposed_events": len(parsed.get("events", [])),
        "proposed_relations": len(parsed.get("relations", [])),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))

    chunks = read_jsonl(Path(cfg["paths"]["test20_chunks"]))
    raws = read_jsonl(Path(cfg["paths"]["raw_chunk_extractions"]))
    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    chunk_by_id = {c["chunk_id"]: c for c in chunks}
    raw_by_id = {r["chunk_id"]: r for r in raws}

    missing_raw = sorted(set(chunk_by_id) - set(raw_by_id))
    if missing_raw:
        raise RuntimeError(f"Missing raw extraction rows for {len(missing_raw)} chunks.")

    results = []
    for chunk_id in sorted(chunk_by_id):
        results.append(revalidate_chunk(chunk_by_id[chunk_id], raw_by_id[chunk_id]))

    entities = [x for r in results for x in r["entities"]]
    events = [x for r in results for x in r["events"]]
    relations = [x for r in results for x in r["relations"]]
    rejections = [x for r in results for x in r["rejections"]]

    write_csv(
        out / "entity_mentions.csv",
        entities,
        [
            "report_id","chunk_id","local_id","surface_form","semantic_type",
            "mention_unit_id_model","mention_unit_id_resolved",
            "mention_resolution_mode","mention_membership_mismatch",
            "evidence_unit_ids_model","evidence_unit_ids_resolved",
            "evidence_resolution_mode","evidence_gap_count",
            "evidence_text_original",
            "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
            "chunk_start_char","chunk_end_char_exclusive",
            "absolute_start_char","absolute_end_char_exclusive",
            "description","confidence",
        ],
    )
    write_csv(
        out / "event_mentions.csv",
        events,
        [
            "report_id","chunk_id","local_id","trigger_surface","event_type",
            "mention_unit_id_model","mention_unit_id_resolved",
            "mention_resolution_mode","mention_membership_mismatch",
            "evidence_unit_ids_model","evidence_unit_ids_resolved",
            "evidence_resolution_mode","evidence_gap_count",
            "evidence_text_original",
            "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
            "chunk_start_char","chunk_end_char_exclusive",
            "absolute_start_char","absolute_end_char_exclusive",
            "description","confidence",
        ],
    )
    write_csv(
        out / "relation_assertions.csv",
        relations,
        [
            "report_id","chunk_id","local_id","subject_local_id",
            "relation_label","object_local_id",
            "evidence_unit_ids_model","evidence_unit_ids_resolved",
            "evidence_resolution_mode","evidence_gap_count",
            "evidence_text_original",
            "evidence_chunk_start_char","evidence_chunk_end_char_exclusive",
            "evidence_absolute_start_char","evidence_absolute_end_char_exclusive",
            "confidence",
        ],
    )
    write_csv(
        out / "item_rejections.csv",
        rejections,
        ["report_id","chunk_id","item_kind","local_id","reason"],
    )
    write_csv(
        out / "chunk_validation.csv",
        [
            {
                "report_id": r["report_id"],
                "chunk_id": r["chunk_id"],
                "status": r["status"],
                "proposed_entities": r["proposed_entities"],
                "accepted_entities": len(r["entities"]),
                "proposed_events": r["proposed_events"],
                "accepted_events": len(r["events"]),
                "proposed_relations": r["proposed_relations"],
                "accepted_relations": len(r["relations"]),
                "rejections": len(r["rejections"]),
            }
            for r in results
        ],
        [
            "report_id","chunk_id","status",
            "proposed_entities","accepted_entities",
            "proposed_events","accepted_events",
            "proposed_relations","accepted_relations","rejections",
        ],
    )

    proposed_entities = sum(r["proposed_entities"] for r in results)
    proposed_events = sum(r["proposed_events"] for r in results)
    proposed_relations = sum(r["proposed_relations"] for r in results)
    proposed_mentions = proposed_entities + proposed_events
    accepted_mentions = len(entities) + len(events)

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "source_experiment": "week2-schemafree-extraction-test20-v4",
        "validator_version": cfg["experiment"]["validator_version"],
        "azure_calls_made": 0,
        "chunks_revalidated": len(results),
        "chunk_status_counts": dict(Counter(r["status"] for r in results)),
        "entities": {
            "proposed": proposed_entities,
            "accepted": len(entities),
            "acceptance_rate": len(entities) / proposed_entities if proposed_entities else 1.0,
        },
        "events": {
            "proposed": proposed_events,
            "accepted": len(events),
            "acceptance_rate": len(events) / proposed_events if proposed_events else 1.0,
        },
        "mentions_combined": {
            "proposed": proposed_mentions,
            "accepted": accepted_mentions,
            "acceptance_rate": accepted_mentions / proposed_mentions if proposed_mentions else 1.0,
        },
        "relations": {
            "proposed": proposed_relations,
            "accepted": len(relations),
            "acceptance_rate": len(relations) / proposed_relations if proposed_relations else 1.0,
        },
        "item_rejections": len(rejections),
        "rejections_by_kind": dict(Counter(r["item_kind"] for r in rejections)),
        "mention_resolution_modes": dict(Counter(
            r["mention_resolution_mode"] for r in entities + events
        )),
        "evidence_resolution_modes_mentions": dict(Counter(
            r["evidence_resolution_mode"] for r in entities + events
        )),
        "evidence_resolution_modes_relations": dict(Counter(
            r["evidence_resolution_mode"] for r in relations
        )),
        "grounding_policy": {
            "fuzzy_matching": False,
            "lexical_repair": False,
            "chunk_wide_surface_recovery": False,
            "surface_recovery_scope": "model-cited evidence units only",
            "evidence_unit_order": "canonicalized by original document position",
            "noncontiguous_evidence": "converted to original-text bounding span; gap count logged",
            "all_offsets": "derived from immutable chunk text",
        },
        "next_action": "Inspect summary and manual semantic QA before scaling to full corpus.",
    }

    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_V4_GROUNDING_R1_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


if __name__ == "__main__":
    main()
