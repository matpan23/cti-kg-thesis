from __future__ import annotations

import csv
import json
from pathlib import Path

OUT = Path("outputs/week2/extraction_v5_2_challenge")
RAW = OUT / "raw_chunk_extractions.jsonl"
REJ = OUT / "item_rejections.csv"

def read_jsonl(path: Path):
    with path.open("r", encoding="utf-8-sig") as f:
        return [json.loads(line) for line in f if line.strip()]

def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

raws = read_jsonl(RAW)
rejs = read_csv(REJ)

raw_by_chunk = {r["chunk_id"]: r for r in raws}

targets = [
    r for r in rejs
    if r["item_kind"] in {"entity", "event"}
    and (
        "not found by exact or whitespace-normalized matching" in r["reason"]
        or "mention_unit_ids is not contiguous" in r["reason"]
        or "ambiguous in mention window" in r["reason"]
    )
]

print("=" * 120)
print("V5.2 PRIMARY MENTION-GROUNDING DIAGNOSTIC")
print(f"cases={len(targets)}")
print("=" * 120)

shown = 0
for rej in targets:
    raw = raw_by_chunk.get(rej["chunk_id"])
    if not raw:
        continue

    parsed = raw["parsed"]
    seq = parsed["entities"] if rej["item_kind"] == "entity" else parsed["events"]
    item = next((x for x in seq if x["local_id"] == rej["local_id"]), None)
    if item is None:
        continue

    surface = item["surface_form"] if rej["item_kind"] == "entity" else item["trigger_surface"]
    unit_ids = item.get("mention_unit_ids", [])

    # Reconstruct the same line-based evidence units from the chunk text if present in raw.
    # raw does not necessarily store chunk text, so fetch it from the challenge input.
    shown += 1
    print(f"\nCASE {shown}")
    print(f"kind: {rej['item_kind']}")
    print(f"chunk_id: {rej['chunk_id']}")
    print(f"local_id: {rej['local_id']}")
    print(f"reason: {rej['reason']}")
    print(f"surface/trigger: {surface!r}")
    print(f"mention_unit_ids: {unit_ids}")
    print(f"evidence_unit_ids: {item.get('evidence_unit_ids', [])}")
    print(f"type: {item.get('semantic_type', item.get('event_type', ''))!r}")

    if shown >= 20:
        break

# Detailed unit text for the same first 20 cases
challenge_path = Path("outputs/week2/v5_challenge/challenge_chunks.jsonl")
chunks = {}
with challenge_path.open("r", encoding="utf-8-sig") as f:
    for line in f:
        if line.strip():
            c = json.loads(line)
            chunks[c["chunk_id"]] = c

def make_units(text: str):
    units = []
    start = 0
    idx = 1
    for part in text.splitlines(keepends=True):
        end = start + len(part)
        units.append({
            "unit_id": f"U{idx:03d}",
            "start": start,
            "end": end,
            "text": part.rstrip("\r\n"),
        })
        start = end
        idx += 1
    if start < len(text):
        units.append({
            "unit_id": f"U{idx:03d}",
            "start": start,
            "end": len(text),
            "text": text[start:],
        })
    return units

print("\n" + "=" * 120)
print("UNIT TEXT FOR FIRST 20 CASES")
print("=" * 120)

shown = 0
for rej in targets:
    raw = raw_by_chunk.get(rej["chunk_id"])
    chunk = chunks.get(rej["chunk_id"])
    if not raw or not chunk:
        continue

    parsed = raw["parsed"]
    seq = parsed["entities"] if rej["item_kind"] == "entity" else parsed["events"]
    item = next((x for x in seq if x["local_id"] == rej["local_id"]), None)
    if item is None:
        continue

    unit_ids = item.get("mention_unit_ids", [])
    units = {u["unit_id"]: u for u in make_units(chunk["text"])}

    shown += 1
    surface = item["surface_form"] if rej["item_kind"] == "entity" else item["trigger_surface"]
    print(f"\nCASE {shown} | {rej['item_kind']} {rej['local_id']} | {rej['chunk_id']}")
    print(f"SURFACE: {surface!r}")
    print(f"REASON: {rej['reason']}")
    for uid in unit_ids:
        u = units.get(uid)
        if u:
            print(f"{uid}: {u['text']!r}")
        else:
            print(f"{uid}: <UNKNOWN UNIT>")
    if shown >= 20:
        break

# VALID_EMPTY chunk context
empty = [r for r in raws if r.get("validation_status") == "VALID_EMPTY"]
print("\n" + "=" * 120)
print("VALID_EMPTY CHUNKS")
print("=" * 120)
for r in empty:
    c = chunks.get(r["chunk_id"])
    print(f"\n{r['chunk_id']}")
    if c:
        text = c["text"]
        print(text[:2500])
        if len(text) > 2500:
            print("... [TRUNCATED]")
