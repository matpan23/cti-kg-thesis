from __future__ import annotations

import hashlib
import json
from itertools import combinations
from pathlib import Path

import week4_build_iaa_candidate_universe_v1_1 as v11

UNIVERSE_VERSION = "week4-iaa-candidate-universe-v1.2"
RELATION_STAGE_ID = "week4-relation-r1-v1.2"
ALGORITHM_ID = "sentence_units_v1_1_with_gold_span_guard_v1_2"
UPSTREAM_EXPECTED_SHA256 = "4d84bcf2ceca7068eb8a5ef1c473d74417f96d776158872592bfa533b91d09b2"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_upstream_builder() -> str:
    source = Path(v11.__file__).resolve()
    actual = file_sha256(source)
    if actual != UPSTREAM_EXPECTED_SHA256:
        raise RuntimeError(
            "The upstream v1.1 relation-universe builder differs from the frozen pilot source: "
            f"actual={actual} expected={UPSTREAM_EXPECTED_SHA256}"
        )
    return actual


def _accepted_mentions(mention_obj):
    if isinstance(mention_obj, dict) and "mentions" in mention_obj:
        rows = mention_obj["mentions"]
    elif isinstance(mention_obj, list):
        rows = mention_obj
    else:
        raise ValueError("Unsupported mention inventory format")
    return [dict(r) for r in rows if r.get("decision") in {"PRESENT", "ACCEPT"}]


def sentence_units_with_gold_span_guard(text: str, gold_id: str, mentions: list[dict]):
    """Replicate the frozen pilot R1 v1.2 evidence-unit construction.

    Start from the unchanged v1.1 sentence segmentation. If an already-frozen accepted
    mention crosses a v1.1 unit boundary, merge exactly the adjacent units necessary to
    contain that mention. Re-number evidence units after all deterministic merges.
    """
    units = v11.sentence_units(text, gold_id)
    merge_events = []

    ordered_mentions = sorted(
        mentions,
        key=lambda m: (
            int(m["start_char"]),
            int(m["end_char_exclusive"]),
            m["candidate_id"],
        ),
    )

    for m in ordered_mentions:
        s, e = int(m["start_char"]), int(m["end_char_exclusive"])
        containing = [
            i for i, u in enumerate(units)
            if u["start_char"] <= s and e <= u["end_char_exclusive"]
        ]
        if len(containing) == 1:
            continue
        if len(containing) > 1:
            raise ValueError(f"{gold_id}: mention {m['candidate_id']} belongs to multiple evidence units")

        overlapping = [
            i for i, u in enumerate(units)
            if max(s, u["start_char"]) < min(e, u["end_char_exclusive"])
        ]
        if not overlapping:
            raise ValueError(f"{gold_id}: mention {m['candidate_id']} does not overlap any evidence unit")

        lo, hi = min(overlapping), max(overlapping)
        if overlapping != list(range(lo, hi + 1)):
            raise ValueError(f"{gold_id}: mention {m['candidate_id']} crosses non-contiguous evidence units")

        first, last = units[lo], units[hi]
        if not (first["start_char"] <= s and e <= last["end_char_exclusive"]):
            raise ValueError(f"{gold_id}: span guard cannot cover mention {m['candidate_id']}")

        merged_start = first["start_char"]
        merged_end = last["end_char_exclusive"]
        merged = {
            "evidence_unit_id": "",
            "start_char": merged_start,
            "end_char_exclusive": merged_end,
            "text": text[merged_start:merged_end],
        }
        merge_events.append({
            "candidate_id": m["candidate_id"],
            "surface": m["surface"],
            "merged_base_unit_count": hi - lo + 1,
            "start_char": merged_start,
            "end_char_exclusive": merged_end,
        })
        units = units[:lo] + [merged] + units[hi + 1:]

    for idx, u in enumerate(units, 1):
        u["evidence_unit_id"] = f"{gold_id}-EU{idx:04d}"
        if text[u["start_char"]:u["end_char_exclusive"]] != u["text"]:
            raise ValueError(f"{gold_id}: evidence unit slice mismatch after span guard")

    return units, merge_events


def build_relation_universe_r1_v1_2(
    gold_id: str,
    report_id: str,
    text_path: Path,
    mention_inventory_path: Path,
    entity_candidate_universe_sha256: str,
    out_path: Path,
):
    upstream_sha = verify_upstream_builder()
    text = text_path.read_text(encoding="utf-8")
    mention_obj = json.loads(mention_inventory_path.read_text(encoding="utf-8-sig"))
    mentions = _accepted_mentions(mention_obj)

    if mention_obj.get("gold_id") not in {None, gold_id}:
        raise ValueError(f"{gold_id}: mention inventory gold_id mismatch")
    if mention_obj.get("report_id") not in {None, report_id}:
        raise ValueError(f"{gold_id}: mention inventory report_id mismatch")
    if mention_obj.get("document_sha256") not in {None, v11.text_sha256(text)}:
        raise ValueError(f"{gold_id}: mention inventory document SHA mismatch")

    units, merge_events = sentence_units_with_gold_span_guard(text, gold_id, mentions)

    for m in mentions:
        s, e = int(m["start_char"]), int(m["end_char_exclusive"])
        if text[s:e] != m["surface"]:
            raise ValueError(f"{gold_id}: accepted mention slice mismatch for {m.get('candidate_id')}")
        containing = [
            u for u in units
            if u["start_char"] <= s and e <= u["end_char_exclusive"]
        ]
        if len(containing) != 1:
            raise ValueError(
                f"{gold_id}: mention {m.get('candidate_id')} belongs to {len(containing)} evidence units"
            )
        m["_evidence_unit_id"] = containing[0]["evidence_unit_id"]

    by_unit = {}
    for m in mentions:
        by_unit.setdefault(m["_evidence_unit_id"], []).append(m)

    relation_candidates = []
    overlap_pair_exclusions = 0
    for u in units:
        ms = sorted(
            by_unit.get(u["evidence_unit_id"], []),
            key=lambda m: (m["start_char"], m["end_char_exclusive"], m["candidate_id"]),
        )
        for a, b in combinations(ms, 2):
            if max(a["start_char"], b["start_char"]) < min(a["end_char_exclusive"], b["end_char_exclusive"]):
                overlap_pair_exclusions += 1
                continue
            e1, e2 = sorted([a["candidate_id"], b["candidate_id"]])
            relation_candidates.append({
                "relation_candidate_id": None,
                "evidence_unit_id": u["evidence_unit_id"],
                "endpoint_1_candidate_id": e1,
                "endpoint_2_candidate_id": e2,
                "evidence_unit_start_char": u["start_char"],
                "evidence_unit_end_char_exclusive": u["end_char_exclusive"],
                "evidence_unit_text": u["text"],
            })

    relation_candidates.sort(
        key=lambda r: (
            r["evidence_unit_start_char"],
            r["endpoint_1_candidate_id"],
            r["endpoint_2_candidate_id"],
        )
    )
    for idx, r in enumerate(relation_candidates, 1):
        r["relation_candidate_id"] = f"{gold_id}-RC{idx:04d}"

    final_entity_sha = mention_obj.get("final_gold_entity_inventory_sha256")
    if not final_entity_sha:
        raise ValueError(f"{gold_id}: mention inventory missing final_gold_entity_inventory_sha256")

    obj = {
        "universe_version": UNIVERSE_VERSION,
        "relation_stage_id": RELATION_STAGE_ID,
        "relation_universe_algorithm": ALGORITHM_ID,
        "algorithm_source_sha256": upstream_sha,
        "stage": "RELATION_R1",
        "gold_id": gold_id,
        "report_id": report_id,
        "document_sha256": v11.text_sha256(text),
        "final_gold_entity_inventory_sha256": final_entity_sha,
        "entity_candidate_universe_sha256": entity_candidate_universe_sha256,
        "accepted_mention_count": len(mentions),
        "evidence_units": units,
        "candidates": relation_candidates,
    }
    obj["relation_candidate_universe_sha256"] = v11.canonical_sha256(obj)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")

    stats = {
        "gold_id": gold_id,
        "accepted_mentions": len(mentions),
        "evidence_units": len(units),
        "evidence_units_with_accepted_mentions": len(by_unit),
        "relation_candidates": len(relation_candidates),
        "overlap_pair_exclusions": overlap_pair_exclusions,
        "evidence_unit_merge_events": merge_events,
        "relation_candidate_universe_sha256": obj["relation_candidate_universe_sha256"],
    }
    return obj, stats
