from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import yaml


PDF_LIGATURE_MAP = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}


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
        raise RuntimeError("Lossless unit coverage failed.")
    return units


def find_all(text: str, needle: str) -> list[int]:
    if not needle:
        return []
    out = []
    pos = text.find(needle)
    while pos != -1:
        out.append(pos)
        pos = text.find(needle, pos + 1)
    return out


def normalize_ws_with_map(text: str):
    out = []
    starts = []
    ends = []
    i = 0
    while i < len(text):
        if text[i].isspace():
            j = i + 1
            while j < len(text) and text[j].isspace():
                j += 1
            out.append(" ")
            starts.append(i)
            ends.append(j)
            i = j
        else:
            out.append(text[i])
            starts.append(i)
            ends.append(i + 1)
            i += 1
    return "".join(out), starts, ends


def normalize_pdf_ligatures_with_map(text: str):
    out = []
    starts = []
    ends = []
    for i, ch in enumerate(text):
        repl = PDF_LIGATURE_MAP.get(ch, ch)
        for out_ch in repl:
            out.append(out_ch)
            starts.append(i)
            ends.append(i + 1)
    return "".join(out), starts, ends


def compose_ws_after_char_map(text: str):
    # First normalize explicit PDF presentation ligatures while tracking original characters.
    lig_text, lig_starts, lig_ends = normalize_pdf_ligatures_with_map(text)

    out = []
    starts = []
    ends = []
    i = 0
    while i < len(lig_text):
        if lig_text[i].isspace():
            j = i + 1
            while j < len(lig_text) and lig_text[j].isspace():
                j += 1
            out.append(" ")
            starts.append(lig_starts[i])
            ends.append(lig_ends[j - 1])
            i = j
        else:
            out.append(lig_text[i])
            starts.append(lig_starts[i])
            ends.append(lig_ends[i])
            i += 1
    return "".join(out), starts, ends


def normalize_pdf_ligatures_and_ws_surface(surface: str) -> str:
    s = "".join(PDF_LIGATURE_MAP.get(ch, ch) for ch in surface)
    return " ".join(s.split())


def units_from_ids(ids: list[str], unit_by_id: dict[str, dict], label: str, require_contiguous: bool):
    if not ids:
        return None, f"{label} is empty"
    if len(ids) != len(set(ids)):
        return None, f"{label} contains duplicate IDs"
    missing = [x for x in ids if x not in unit_by_id]
    if missing:
        return None, f"{label} contains unknown IDs: {missing}"

    selected = [unit_by_id[x] for x in ids]
    indexes = [u["unit_index"] for u in selected]
    if indexes != sorted(indexes):
        return None, f"{label} is not in document order"

    if require_contiguous:
        for a, b in zip(indexes, indexes[1:]):
            if b != a + 1:
                return None, f"{label} is not contiguous"

    return selected, None


def match_surface_in_window(surface: str, window_text: str):
    # 1. literal exact
    hits = find_all(window_text, surface)
    if len(hits) == 1:
        s = hits[0]
        return {
            "rel_start": s,
            "rel_end": s + len(surface),
            "mode": "EXACT",
        }, None
    if len(hits) > 1:
        return None, f"ambiguous exact match: {len(hits)} occurrences"

    # 2. whitespace-only
    norm_text, starts, ends = normalize_ws_with_map(window_text)
    norm_surface = " ".join(surface.split())
    hits = find_all(norm_text, norm_surface)
    if len(hits) == 1:
        a = hits[0]
        b = a + len(norm_surface) - 1
        return {
            "rel_start": starts[a],
            "rel_end": ends[b],
            "mode": "WHITESPACE_NORMALIZED",
        }, None
    if len(hits) > 1:
        return None, f"ambiguous whitespace-normalized match: {len(hits)} occurrences"

    # 3. explicit PDF-ligature + whitespace normalization only
    norm_text, starts, ends = compose_ws_after_char_map(window_text)
    norm_surface = normalize_pdf_ligatures_and_ws_surface(surface)
    hits = find_all(norm_text, norm_surface)
    if len(hits) == 1:
        a = hits[0]
        b = a + len(norm_surface) - 1
        return {
            "rel_start": starts[a],
            "rel_end": ends[b],
            "mode": "PDF_LIGATURE_AND_WHITESPACE_NORMALIZED",
        }, None
    if len(hits) > 1:
        return None, f"ambiguous PDF-ligature-normalized match: {len(hits)} occurrences"

    return None, "not found under exact, whitespace-only, or PDF-ligature+whitespace normalization"


def candidate_windows(model_units: list[dict], all_units: list[dict], max_adjacent_expand: int):
    # First: exact model-provided window.
    seen = set()
    windows = []

    def add(units, mode, extra):
        ids = tuple(u["unit_id"] for u in units)
        if ids not in seen:
            seen.add(ids)
            windows.append((units, mode, extra))

    add(model_units, "MODEL_WINDOW", 0)

    first_idx = model_units[0]["unit_index"]
    last_idx = model_units[-1]["unit_index"]
    unit_by_index = {u["unit_index"]: u for u in all_units}

    # Deterministic bounded local expansion. Enumerate by total added units,
    # then left amount, then right amount.
    for total in range(1, max_adjacent_expand + 1):
        for left in range(0, total + 1):
            right = total - left
            a = first_idx - left
            b = last_idx + right
            if a < 1 or b > len(all_units):
                continue
            units = [unit_by_index[i] for i in range(a, b + 1)]
            add(units, f"LOCAL_ADJACENT_EXPANSION_L{left}_R{right}", total)

    return windows


def resolve_mention(surface: str, mention_ids: list[str], units: list[dict], unit_by_id: dict[str, dict], chunk_text: str, max_adjacent_expand: int):
    model_units, err = units_from_ids(
        mention_ids, unit_by_id, "mention_unit_ids", require_contiguous=True
    )
    if err:
        return None, err

    successful = []
    first_ambiguous = None

    for cand_units, window_mode, extra in candidate_windows(model_units, units, max_adjacent_expand):
        ws = cand_units[0]["start"]
        we = cand_units[-1]["end"]
        match, m_err = match_surface_in_window(surface, chunk_text[ws:we])
        if match is not None:
            successful.append({
                "start": ws + match["rel_start"],
                "end": ws + match["rel_end"],
                "match_mode": match["mode"],
                "window_mode": window_mode,
                "extra_units": extra,
                "resolved_unit_ids": [u["unit_id"] for u in cand_units],
            })
        elif "ambiguous" in (m_err or "") and first_ambiguous is None:
            first_ambiguous = m_err

        # Prefer the smallest successful expansion. Once we have at least one
        # success at a given expansion size, do not consider larger expansions.
        if successful:
            min_extra = min(x["extra_units"] for x in successful)
            if extra > min_extra:
                break

    if not successful:
        return None, first_ambiguous or "mention could not be grounded"

    min_extra = min(x["extra_units"] for x in successful)
    best = [x for x in successful if x["extra_units"] == min_extra]

    # If two different windows at the same minimal expansion yield different spans,
    # keep the validator conservative.
    spans = {(x["start"], x["end"]) for x in best}
    if len(spans) != 1:
        return None, f"ambiguous local recovery across {len(spans)} minimal candidate spans"

    best.sort(key=lambda x: x["window_mode"])
    result = best[0]
    result["surface_text_original"] = chunk_text[result["start"]:result["end"]]
    return result, None


def units_covering_span(units: list[dict], start: int, end: int) -> list[dict]:
    return [u for u in units if not (u["end"] <= start or u["start"] >= end)]


def resolve_assertion_evidence(
    evidence_ids: list[str],
    unit_by_id: dict[str, dict],
    units: list[dict],
    endpoint_spans: list[tuple[int, int]],
    chunk_text: str,
    max_endpoint_closure_extra_units: int,
    label: str,
):
    selected, err = units_from_ids(
        evidence_ids, unit_by_id, label, require_contiguous=False
    )
    if err:
        return None, err

    selected_indexes = {u["unit_index"] for u in selected}
    required_units = []
    for s, e in endpoint_spans:
        required_units.extend(units_covering_span(units, s, e))

    required_indexes = {u["unit_index"] for u in required_units}
    union_indexes = selected_indexes | required_indexes

    if not union_indexes:
        return None, f"{label} resolved to no units"

    a = min(union_indexes)
    b = max(union_indexes)
    bounding_indexes = set(range(a, b + 1))

    # "extra" means units added beyond model-cited evidence, including any bridge
    # needed to make a contiguous original-text bounding span.
    extra_indexes = bounding_indexes - selected_indexes
    if len(extra_indexes) > max_endpoint_closure_extra_units:
        return None, (
            f"{label} endpoint closure would add {len(extra_indexes)} units "
            f"(max {max_endpoint_closure_extra_units})"
        )

    resolved = [u for u in units if a <= u["unit_index"] <= b]
    es = resolved[0]["start"]
    ee = resolved[-1]["end"]

    for s, e in endpoint_spans:
        if not (es <= s and e <= ee):
            return None, f"{label} closure does not contain all endpoint spans"

    return {
        "start": es,
        "end": ee,
        "text": chunk_text[es:ee],
        "resolved_unit_ids": [u["unit_id"] for u in resolved],
        "extra_unit_count": len(extra_indexes),
        "mode": "MODEL_EVIDENCE" if not extra_indexes else "LOCAL_ENDPOINT_CLOSURE",
    }, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    raw_rows = read_jsonl(Path(cfg["paths"]["raw_extractions"]))
    chunks = read_jsonl(Path(cfg["paths"]["challenge_chunks"]))
    chunk_by_id = {c["chunk_id"]: c for c in chunks}

    out = Path(cfg["paths"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    max_adjacent = int(cfg["grounding"]["max_adjacent_mention_expansion_units"])
    max_closure = int(cfg["grounding"]["max_assertion_endpoint_closure_extra_units"])

    entities = []
    events = []
    entity_relations = []
    event_arguments = []
    rejections = []
    chunk_rows = []

    for raw in raw_rows:
        cid = raw["chunk_id"]
        chunk = chunk_by_id[cid]
        text = chunk["text"]
        abs0 = int(chunk["start_char"])
        units = make_units(text)
        unit_by_id = {u["unit_id"]: u for u in units}
        parsed = raw["parsed"]

        accepted_entities = {}
        accepted_events = {}

        proposed = (
            len(parsed.get("entities", []))
            + len(parsed.get("events", []))
            + len(parsed.get("entity_relations", []))
            + len(parsed.get("event_arguments", []))
        )
        rej_before = len(rejections)

        for e in parsed.get("entities", []):
            res, err = resolve_mention(
                e["surface_form"], e.get("mention_unit_ids", []),
                units, unit_by_id, text, max_adjacent
            )
            if err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "entity", "local_id": e["local_id"], "reason": err,
                })
                continue

            evidence_units, ev_err = units_from_ids(
                e.get("evidence_unit_ids", []), unit_by_id, "entity evidence_unit_ids", False
            )
            if ev_err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "entity", "local_id": e["local_id"], "reason": ev_err,
                })
                continue

            # Mention evidence closure can add the resolved mention units deterministically.
            ev_res, ev_err = resolve_assertion_evidence(
                e.get("evidence_unit_ids", []), unit_by_id, units,
                [(res["start"], res["end"])], text,
                max_endpoint_closure_extra_units=max_closure,
                label="entity evidence_unit_ids"
            )
            if ev_err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "entity", "local_id": e["local_id"], "reason": ev_err,
                })
                continue

            accepted_entities[e["local_id"]] = res
            entities.append({
                "report_id": chunk["report_id"],
                "chunk_id": cid,
                "local_id": e["local_id"],
                "surface_form": e["surface_form"],
                "surface_text_original": res["surface_text_original"],
                "semantic_type": e["semantic_type"],
                "mention_unit_ids_model": "|".join(e.get("mention_unit_ids", [])),
                "mention_unit_ids_resolved": "|".join(res["resolved_unit_ids"]),
                "mention_window_mode": res["window_mode"],
                "mention_window_extra_units": res["extra_units"],
                "mention_match_mode": res["match_mode"],
                "evidence_unit_ids_model": "|".join(e.get("evidence_unit_ids", [])),
                "evidence_unit_ids_resolved": "|".join(ev_res["resolved_unit_ids"]),
                "evidence_resolution_mode": ev_res["mode"],
                "evidence_extra_unit_count": ev_res["extra_unit_count"],
                "evidence_text_original": ev_res["text"],
                "chunk_start_char": res["start"],
                "chunk_end_char_exclusive": res["end"],
                "absolute_start_char": abs0 + res["start"],
                "absolute_end_char_exclusive": abs0 + res["end"],
                "confidence": e.get("confidence"),
            })

        for ev in parsed.get("events", []):
            res, err = resolve_mention(
                ev["trigger_surface"], ev.get("mention_unit_ids", []),
                units, unit_by_id, text, max_adjacent
            )
            if err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "event", "local_id": ev["local_id"], "reason": err,
                })
                continue

            ev_res, ev_err = resolve_assertion_evidence(
                ev.get("evidence_unit_ids", []), unit_by_id, units,
                [(res["start"], res["end"])], text,
                max_endpoint_closure_extra_units=max_closure,
                label="event evidence_unit_ids"
            )
            if ev_err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "event", "local_id": ev["local_id"], "reason": ev_err,
                })
                continue

            accepted_events[ev["local_id"]] = res
            events.append({
                "report_id": chunk["report_id"],
                "chunk_id": cid,
                "local_id": ev["local_id"],
                "trigger_surface": ev["trigger_surface"],
                "trigger_text_original": res["surface_text_original"],
                "event_type": ev["event_type"],
                "mention_unit_ids_model": "|".join(ev.get("mention_unit_ids", [])),
                "mention_unit_ids_resolved": "|".join(res["resolved_unit_ids"]),
                "mention_window_mode": res["window_mode"],
                "mention_window_extra_units": res["extra_units"],
                "mention_match_mode": res["match_mode"],
                "evidence_unit_ids_model": "|".join(ev.get("evidence_unit_ids", [])),
                "evidence_unit_ids_resolved": "|".join(ev_res["resolved_unit_ids"]),
                "evidence_resolution_mode": ev_res["mode"],
                "evidence_extra_unit_count": ev_res["extra_unit_count"],
                "evidence_text_original": ev_res["text"],
                "chunk_start_char": res["start"],
                "chunk_end_char_exclusive": res["end"],
                "absolute_start_char": abs0 + res["start"],
                "absolute_end_char_exclusive": abs0 + res["end"],
                "confidence": ev.get("confidence"),
            })

        for r in parsed.get("entity_relations", []):
            subj = accepted_entities.get(r["subject_entity_local_id"])
            obj = accepted_entities.get(r["object_entity_local_id"])
            if subj is None:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "entity_relation", "local_id": r["local_id"],
                    "reason": f"subject entity {r['subject_entity_local_id']!r} was not accepted",
                })
                continue
            if obj is None:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "entity_relation", "local_id": r["local_id"],
                    "reason": f"object entity {r['object_entity_local_id']!r} was not accepted",
                })
                continue

            ev_res, err = resolve_assertion_evidence(
                r.get("evidence_unit_ids", []), unit_by_id, units,
                [(subj["start"], subj["end"]), (obj["start"], obj["end"])],
                text, max_closure, "entity relation evidence_unit_ids"
            )
            if err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "entity_relation", "local_id": r["local_id"], "reason": err,
                })
                continue

            entity_relations.append({
                "report_id": chunk["report_id"],
                "chunk_id": cid,
                "local_id": r["local_id"],
                "subject_entity_local_id": r["subject_entity_local_id"],
                "subject_surface": subj["surface_text_original"],
                "relation_label": r["relation_label"],
                "object_entity_local_id": r["object_entity_local_id"],
                "object_surface": obj["surface_text_original"],
                "evidence_unit_ids_model": "|".join(r.get("evidence_unit_ids", [])),
                "evidence_unit_ids_resolved": "|".join(ev_res["resolved_unit_ids"]),
                "evidence_resolution_mode": ev_res["mode"],
                "evidence_extra_unit_count": ev_res["extra_unit_count"],
                "evidence_text_original": ev_res["text"],
                "evidence_absolute_start_char": abs0 + ev_res["start"],
                "evidence_absolute_end_char_exclusive": abs0 + ev_res["end"],
                "confidence": r.get("confidence"),
            })

        for a in parsed.get("event_arguments", []):
            ev = accepted_events.get(a["event_local_id"])
            ent = accepted_entities.get(a["argument_entity_local_id"])
            if ev is None:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "event_argument", "local_id": a["local_id"],
                    "reason": f"event {a['event_local_id']!r} was not accepted",
                })
                continue
            if ent is None:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "event_argument", "local_id": a["local_id"],
                    "reason": f"argument entity {a['argument_entity_local_id']!r} was not accepted",
                })
                continue

            ev_res, err = resolve_assertion_evidence(
                a.get("evidence_unit_ids", []), unit_by_id, units,
                [(ev["start"], ev["end"]), (ent["start"], ent["end"])],
                text, max_closure, "event argument evidence_unit_ids"
            )
            if err:
                rejections.append({
                    "report_id": chunk["report_id"], "chunk_id": cid,
                    "item_kind": "event_argument", "local_id": a["local_id"], "reason": err,
                })
                continue

            event_arguments.append({
                "report_id": chunk["report_id"],
                "chunk_id": cid,
                "local_id": a["local_id"],
                "event_local_id": a["event_local_id"],
                "event_trigger_surface": ev["surface_text_original"],
                "argument_entity_local_id": a["argument_entity_local_id"],
                "argument_surface": ent["surface_text_original"],
                "role_label": a["role_label"],
                "evidence_unit_ids_model": "|".join(a.get("evidence_unit_ids", [])),
                "evidence_unit_ids_resolved": "|".join(ev_res["resolved_unit_ids"]),
                "evidence_resolution_mode": ev_res["mode"],
                "evidence_extra_unit_count": ev_res["extra_unit_count"],
                "evidence_text_original": ev_res["text"],
                "evidence_absolute_start_char": abs0 + ev_res["start"],
                "evidence_absolute_end_char_exclusive": abs0 + ev_res["end"],
                "confidence": a.get("confidence"),
            })

        accepted_total = (
            sum(1 for x in entities if x["chunk_id"] == cid)
            + sum(1 for x in events if x["chunk_id"] == cid)
            + sum(1 for x in entity_relations if x["chunk_id"] == cid)
            + sum(1 for x in event_arguments if x["chunk_id"] == cid)
        )
        chunk_rejections = len(rejections) - rej_before

        if proposed == 0:
            status = "VALID_EMPTY"
        elif accepted_total == 0:
            status = "INVALID"
        elif chunk_rejections == 0:
            status = "VALID"
        else:
            status = "VALID_WITH_REJECTIONS"

        chunk_rows.append({
            "report_id": chunk["report_id"],
            "chunk_id": cid,
            "proposed_items": proposed,
            "accepted_items": accepted_total,
            "rejections": chunk_rejections,
            "status": status,
        })

    write_csv(out/"entity_mentions.csv", entities, list(entities[0].keys()) if entities else [
        "report_id","chunk_id","local_id","surface_form","surface_text_original","semantic_type"
    ])
    write_csv(out/"event_mentions.csv", events, list(events[0].keys()) if events else [
        "report_id","chunk_id","local_id","trigger_surface","trigger_text_original","event_type"
    ])
    write_csv(out/"entity_relations.csv", entity_relations, list(entity_relations[0].keys()) if entity_relations else [
        "report_id","chunk_id","local_id","subject_entity_local_id","subject_surface","relation_label",
        "object_entity_local_id","object_surface"
    ])
    write_csv(out/"event_arguments.csv", event_arguments, list(event_arguments[0].keys()) if event_arguments else [
        "report_id","chunk_id","local_id","event_local_id","event_trigger_surface",
        "argument_entity_local_id","argument_surface","role_label"
    ])
    write_csv(out/"item_rejections.csv", rejections, [
        "report_id","chunk_id","item_kind","local_id","reason"
    ])
    write_csv(out/"chunk_validation.csv", chunk_rows, [
        "report_id","chunk_id","proposed_items","accepted_items","rejections","status"
    ])

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "source_run": cfg["experiment"].get("source_run", "unspecified"),
        "azure_calls_made": 0,
        "chunks_revalidated": len(raw_rows),
        "chunk_status_counts": dict(Counter(r["status"] for r in chunk_rows)),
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
        "mention_window_modes": dict(Counter(
            r["mention_window_mode"] for r in entities + events
        )),
        "evidence_resolution_modes": dict(Counter(
            r["evidence_resolution_mode"]
            for r in entities + events + entity_relations + event_arguments
        )),
        "policy": {
            "exact_match_preferred": True,
            "whitespace_normalization_allowed": True,
            "pdf_presentation_ligatures_allowed": sorted(PDF_LIGATURE_MAP.keys()),
            "max_adjacent_mention_expansion_units": max_adjacent,
            "max_assertion_endpoint_closure_extra_units": max_closure,
            "fuzzy_matching": False,
            "spelling_repair": False,
            "token_insertion_deletion": False,
            "whole_chunk_search": False,
            "ambiguous_matches_rejected": True,
            "noncontiguous_model_mention_windows_rejected": True,
            "all_offsets_derived_from_immutable_chunk": True,
        },
        "valid_empty_note": (
            "Raw V5.2 items with proposed=0 remain VALID_EMPTY; offline grounding cannot recover semantic omissions."
        ),
    }

    (out/"summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("WEEK2_V5_2_GROUNDING_R1_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {out}")


if __name__ == "__main__":
    main()
