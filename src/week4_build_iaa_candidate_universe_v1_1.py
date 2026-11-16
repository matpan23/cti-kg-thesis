from __future__ import annotations

import argparse
import hashlib
import json
import re
from itertools import combinations
from pathlib import Path


ABBREVIATIONS = {
    "e.g.", "i.e.", "fig.", "no.", "mr.", "mrs.", "ms.", "dr.", "prof.",
    "inc.", "ltd.", "co.", "corp.", "vs.", "u.s.", "u.k.", "etc."
}


def canonical_sha256(obj) -> str:
    raw = json.dumps(
        obj,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def previous_token(text: str, dot_index: int) -> str:
    left = text[: dot_index + 1]
    m = re.search(r"([A-Za-z](?:[A-Za-z.]*)\.)$", left)
    return m.group(1).casefold() if m else ""


def is_abbreviation(text: str, i: int) -> bool:
    tok = previous_token(text, i)
    if tok in ABBREVIATIONS:
        return True
    # Single-letter initials such as "A. Smith"
    if re.search(r"\b[A-Za-z]\.$", text[: i + 1]):
        return True
    # Multi-initial abbreviations such as U.S. or U.K.
    if re.search(r"(?:\b[A-Za-z]\.){2,}$", text[: i + 1]):
        return True
    return False


def sentence_units(text: str, gold_id: str):
    units = []
    start = 0
    i = 0
    n = len(text)

    def emit(end):
        nonlocal start
        if end <= start:
            return
        # Keep exact offsets but discard whitespace-only units.
        raw = text[start:end]
        if raw.strip():
            units.append((start, end, raw))
        start = end

    while i < n:
        # Hard paragraph boundary.
        if text[i] == "\n":
            j = i
            while j < n and text[j] == "\n":
                j += 1
            if j - i >= 2:
                emit(j)
                i = j
                continue

        ch = text[i]
        if ch in ".?!":
            if ch == "." and is_abbreviation(text, i):
                i += 1
                continue

            j = i + 1
            while j < n and text[j] in "\"')]}”’":
                j += 1

            if j == n or text[j].isspace():
                k = j
                while k < n and text[k].isspace():
                    # Do not absorb a blank-line boundary into a sentence.
                    if text[k] == "\n" and k + 1 < n and text[k + 1] == "\n":
                        break
                    k += 1
                emit(j)
                start = j
                i = j
                continue
        i += 1

    emit(n)

    out = []
    for idx, (s, e, raw) in enumerate(units, 1):
        out.append({
            "evidence_unit_id": f"{gold_id}-EU{idx:04d}",
            "start_char": s,
            "end_char_exclusive": e,
            "text": raw,
        })
    return out


def proposal_list(data):
    if isinstance(data, dict) and "proposals" in data:
        return data["proposals"]
    if isinstance(data, list):
        return data
    raise ValueError("Unsupported proposal JSON format")


def build_entity_base(gold_id: str, report_id: str, text_path: Path, proposals_path: Path, out_path: Path):
    text = text_path.read_text(encoding="utf-8")
    proposals = proposal_list(json.loads(proposals_path.read_text(encoding="utf-8")))

    seen = set()
    rows = []
    for p in proposals:
        s = int(p["start_char"])
        e = int(p["end_char_exclusive"])
        surface = p["surface"]
        if text[s:e] != surface:
            raise ValueError(f"{gold_id}: proposal slice mismatch at [{s},{e})")
        key = (s, e, surface)
        if key in seen:
            continue
        seen.add(key)
        rows.append(key)

    rows.sort(key=lambda x: (x[0], x[1], x[2]))
    candidates = []
    for idx, (s, e, surface) in enumerate(rows, 1):
        candidates.append({
            "candidate_id": f"{gold_id}-MC{idx:04d}",
            "start_char": s,
            "end_char_exclusive": e,
            "surface": surface,
            "proposal_source": "GLINER",
        })

    obj = {
        "universe_version": "week4-iaa-candidate-universe-v1.1",
        "stage": "ENTITY_BASE",
        "gold_id": gold_id,
        "report_id": report_id,
        "document_sha256": text_sha256(text),
        "candidates": candidates,
    }
    obj["candidate_universe_sha256"] = canonical_sha256(obj)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    return obj


def extract_new_proposals(annotation_path: Path):
    data = json.loads(annotation_path.read_text(encoding="utf-8"))
    return data.get("new_mention_proposals", [])


def build_entity_supplement(
    gold_id: str,
    text_path: Path,
    base_path: Path,
    annotation_a: Path,
    annotation_b: Path,
    out_path: Path,
):
    text = text_path.read_text(encoding="utf-8")
    base = json.loads(base_path.read_text(encoding="utf-8"))
    candidates = list(base["candidates"])
    seen = {(c["start_char"], c["end_char_exclusive"], c["surface"]) for c in candidates}

    pending = []
    for src in [annotation_a, annotation_b]:
        for p in extract_new_proposals(src):
            s = int(p["start_char"])
            e = int(p["end_char_exclusive"])
            surface = p["surface"]
            if text[s:e] != surface:
                raise ValueError(f"{gold_id}: human proposal slice mismatch at [{s},{e})")
            key = (s, e, surface)
            if key not in seen:
                pending.append(key)
                seen.add(key)

    pending.sort(key=lambda x: (x[0], x[1], x[2]))
    next_idx = len(candidates) + 1
    for s, e, surface in pending:
        candidates.append({
            "candidate_id": f"{gold_id}-MC{next_idx:04d}",
            "start_char": s,
            "end_char_exclusive": e,
            "surface": surface,
            "proposal_source": "HUMAN_ADDED",
        })
        next_idx += 1

    candidates.sort(key=lambda c: (c["start_char"], c["end_char_exclusive"], c["surface"], c["candidate_id"]))

    obj = {
        "universe_version": "week4-iaa-candidate-universe-v1.1",
        "stage": "ENTITY_FINAL",
        "gold_id": gold_id,
        "report_id": base["report_id"],
        "document_sha256": text_sha256(text),
        "candidates": candidates,
    }
    obj["candidate_universe_sha256"] = canonical_sha256(obj)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    return obj


def accepted_mentions(data):
    if isinstance(data, dict) and "mentions" in data:
        rows = data["mentions"]
    elif isinstance(data, list):
        rows = data
    else:
        raise ValueError("Unsupported mention inventory format")
    return [r for r in rows if r.get("decision") in {"PRESENT", "ACCEPT"}]


def build_relation_universe(
    gold_id: str,
    report_id: str,
    text_path: Path,
    mention_inventory_path: Path,
    out_path: Path,
):
    text = text_path.read_text(encoding="utf-8")
    mentions = accepted_mentions(json.loads(mention_inventory_path.read_text(encoding="utf-8")))
    units = sentence_units(text, gold_id)

    for m in mentions:
        s, e = int(m["start_char"]), int(m["end_char_exclusive"])
        if text[s:e] != m["surface"]:
            raise ValueError(f"{gold_id}: accepted mention slice mismatch for {m.get('candidate_id')}")
        containing = [u for u in units if u["start_char"] <= s and e <= u["end_char_exclusive"]]
        if len(containing) != 1:
            raise ValueError(
                f"{gold_id}: mention {m.get('candidate_id')} belongs to {len(containing)} evidence units"
            )
        m["_evidence_unit_id"] = containing[0]["evidence_unit_id"]

    by_unit = {}
    for m in mentions:
        by_unit.setdefault(m["_evidence_unit_id"], []).append(m)

    relation_candidates = []
    for u in units:
        ms = sorted(
            by_unit.get(u["evidence_unit_id"], []),
            key=lambda m: (m["start_char"], m["end_char_exclusive"], m["candidate_id"])
        )
        for a, b in combinations(ms, 2):
            # Exclude overlapping/nested mention spans.
            if max(a["start_char"], b["start_char"]) < min(a["end_char_exclusive"], b["end_char_exclusive"]):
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

    obj = {
        "universe_version": "week4-iaa-candidate-universe-v1.1",
        "stage": "RELATION",
        "gold_id": gold_id,
        "report_id": report_id,
        "document_sha256": text_sha256(text),
        "evidence_units": units,
        "candidates": relation_candidates,
    }
    obj["candidate_universe_sha256"] = canonical_sha256(obj)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    return obj


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("entity-base")
    p.add_argument("--gold-id", required=True)
    p.add_argument("--report-id", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--proposals", required=True)
    p.add_argument("--out", required=True)

    p = sub.add_parser("entity-supplement")
    p.add_argument("--gold-id", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--annotator-a", required=True)
    p.add_argument("--annotator-b", required=True)
    p.add_argument("--out", required=True)

    p = sub.add_parser("relation-universe")
    p.add_argument("--gold-id", required=True)
    p.add_argument("--report-id", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--mention-inventory", required=True)
    p.add_argument("--out", required=True)

    args = ap.parse_args()

    if args.cmd == "entity-base":
        obj = build_entity_base(
            args.gold_id, args.report_id, Path(args.text), Path(args.proposals), Path(args.out)
        )
    elif args.cmd == "entity-supplement":
        obj = build_entity_supplement(
            args.gold_id, Path(args.text), Path(args.base),
            Path(args.annotator_a), Path(args.annotator_b), Path(args.out)
        )
    else:
        obj = build_relation_universe(
            args.gold_id, args.report_id, Path(args.text),
            Path(args.mention_inventory), Path(args.out)
        )

    print(json.dumps({
        "status": "WEEK4_IAA_CANDIDATE_UNIVERSE_V1_1_OK",
        "command": args.cmd,
        "gold_id": args.gold_id,
        "candidate_count": len(obj["candidates"]),
        "candidate_universe_sha256": obj["candidate_universe_sha256"],
    }, indent=2))


if __name__ == "__main__":
    main()
