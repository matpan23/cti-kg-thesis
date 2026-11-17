from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

PATCH_VERSION = "week5-baselines-v2-v1-20261117"
PROTOCOL_VERSION = "week5-baselines-v2"

REL_FIELDS = [
    "assertion_id",
    "report_id",
    "assertion_kind",
    "subject_surface",
    "predicate",
    "object_surface",
    "subject_start_char",
    "subject_end_char_exclusive",
    "object_start_char",
    "object_end_char_exclusive",
    "evidence_start_char",
    "evidence_end_char_exclusive",
    "evidence_text",
    "assertion_status",
    "baseline_system",
    "source_chunk_index",
]

ENT_FIELDS = [
    "mention_id",
    "report_id",
    "surface",
    "start_char",
    "end_char_exclusive",
    "baseline_system",
    "source_chunk_index",
]

@dataclass(frozen=True)
class Chunk:
    index: int
    start: int
    end: int
    text: str


def s(v: Any) -> str:
    return str(v or "").strip()


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def split_text_chars(text: str, chunk_size: int = 4000, chunk_overlap: int = 200) -> list[Chunk]:
    """Mirror Neo4j FixedSizeSplitter approximate=True semantics closely.

    Units are characters. Start/end are absolute offsets in the original report.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be > 0")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >=0 and < chunk_size")
    if not text:
        return []

    def adjust_start(pos: int) -> int:
        if pos <= 0 or pos >= len(text):
            return pos
        start = pos
        while start > 0 and not text[start].isspace() and not text[start - 1].isspace():
            start -= 1
        return start

    def adjust_end(start: int, approximate_end: int) -> int:
        end = approximate_end
        if end < len(text):
            while end > start and not text[end].isspace() and not text[end - 1].isspace():
                end -= 1
            if end == start:
                end = approximate_end
        return end

    chunks: list[Chunk] = []
    step = chunk_size - chunk_overlap
    approximate_start = 0
    skip_adjust_chunk_start = False
    end = 0
    idx = 0

    while end < len(text):
        start = approximate_start if skip_adjust_chunk_start else adjust_start(approximate_start)
        approximate_end = min(start + chunk_size, len(text))
        end = adjust_end(start, approximate_end)
        skip_adjust_chunk_start = end == approximate_end and end < len(text)
        chunks.append(Chunk(idx, start, end, text[start:end]))
        idx += 1

        next_start = start + step
        if next_start <= approximate_start:
            next_start = approximate_start + step
        approximate_start = next_start

    return chunks


def load_manifest(path: Path) -> list[dict[str, str]]:
    rows = read_csv(path)
    if not rows:
        raise ValueError("Manifest is empty.")
    required = {"report_id", "path"}
    missing = required - set(rows[0])
    if missing:
        raise ValueError(f"Manifest missing columns: {sorted(missing)}")
    seen = set()
    out = []
    for r in rows:
        rid = s(r["report_id"])
        p = Path(s(r["path"]))
        if not rid:
            raise ValueError("Manifest contains empty report_id.")
        if rid in seen:
            raise ValueError(f"Duplicate report_id: {rid}")
        if not p.is_file():
            raise FileNotFoundError(f"{rid}: {p}")
        seen.add(rid)
        out.append({"report_id": rid, "path": str(p)})
    return out


def report_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8-sig")


def lexical_norm(text: str) -> str:
    return " ".join(s(text).split()).casefold()


def locate_unique_surface(full_text: str, surface: str, start: int, end: int) -> tuple[int | None, int | None, str]:
    """Unique exact/whitespace-tolerant localization strictly inside evidence span."""
    surface = s(surface)
    if not surface or start < 0 or end > len(full_text) or start >= end:
        return None, None, "UNAVAILABLE"
    evidence = full_text[start:end]

    # Exact first: accept only one occurrence inside evidence.
    locs = [m.start() for m in re.finditer(re.escape(surface), evidence)]
    if len(locs) == 1:
        a = start + locs[0]
        return a, a + len(surface), "UNIQUE_EXACT_IN_EVIDENCE"

    # Case-insensitive exact.
    locs = [m.start() for m in re.finditer(re.escape(surface), evidence, flags=re.IGNORECASE)]
    if len(locs) == 1:
        a = start + locs[0]
        return a, a + len(surface), "UNIQUE_CASEFOLD_IN_EVIDENCE"

    return None, None, "AMBIGUOUS_OR_MISSING"


def stable_id(prefix: str, *parts: str) -> str:
    h = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{h}"


def relation_to_neutral(
    *,
    report_id: str,
    full_text: str,
    chunk: Chunk,
    subject: str,
    predicate: str,
    object_: str,
    system: str,
    relation_key: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    ss, se, smode = locate_unique_surface(full_text, subject, chunk.start, chunk.end)
    os_, oe, omode = locate_unique_surface(full_text, object_, chunk.start, chunk.end)

    rid = stable_id("BR", system, report_id, relation_key, subject, predicate, object_, str(chunk.index))
    row = {
        "assertion_id": rid,
        "report_id": report_id,
        "assertion_kind": "ENTITY_RELATION",
        "subject_surface": subject,
        "predicate": predicate,
        "object_surface": object_,
        "subject_start_char": "" if ss is None else ss,
        "subject_end_char_exclusive": "" if se is None else se,
        "object_start_char": "" if os_ is None else os_,
        "object_end_char_exclusive": "" if oe is None else oe,
        "evidence_start_char": chunk.start,
        "evidence_end_char_exclusive": chunk.end,
        "evidence_text": chunk.text,
        "assertion_status": "ASSERTED",
        "baseline_system": system,
        "source_chunk_index": chunk.index,
    }
    failures = []
    if ss is None or os_ is None:
        failures.append({
            "assertion_id": rid,
            "report_id": report_id,
            "subject_surface": subject,
            "object_surface": object_,
            "subject_localization": smode,
            "object_localization": omode,
            "source_chunk_index": chunk.index,
        })
    return row, failures


def entities_from_relations(rel_rows: list[dict[str, Any]], system: str) -> list[dict[str, Any]]:
    seen: dict[tuple[str, int, int, str], dict[str, Any]] = {}
    for r in rel_rows:
        for role in ("subject", "object"):
            st = r.get(f"{role}_start_char")
            en = r.get(f"{role}_end_char_exclusive")
            surf = s(r.get(f"{role}_surface"))
            if st == "" or en == "" or not surf:
                continue
            st, en = int(st), int(en)
            key = (r["report_id"], st, en, surf)
            if key not in seen:
                seen[key] = {
                    "mention_id": stable_id("BE", system, r["report_id"], str(st), str(en), surf),
                    "report_id": r["report_id"],
                    "surface": surf,
                    "start_char": st,
                    "end_char_exclusive": en,
                    "baseline_system": system,
                    "source_chunk_index": r["source_chunk_index"],
                }
    return sorted(seen.values(), key=lambda x: (x["report_id"], int(x["start_char"]), int(x["end_char_exclusive"]), x["surface"]))


def dedupe_relations(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = {}
    for r in rows:
        key = (
            r["report_id"],
            r["source_chunk_index"],
            lexical_norm(r["subject_surface"]),
            lexical_norm(r["predicate"]),
            lexical_norm(r["object_surface"]),
        )
        seen.setdefault(key, r)
    return sorted(
        seen.values(),
        key=lambda r: (r["report_id"], int(r["source_chunk_index"]), r["subject_surface"], r["predicate"], r["object_surface"]),
    )


def required_env(names: Iterable[str]) -> list[str]:
    return [n for n in names if not s(os.getenv(n))]


def package_versions(names: Iterable[str]) -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version
    out = {}
    for name in names:
        try:
            out[name] = version(name)
        except PackageNotFoundError:
            out[name] = "NOT_INSTALLED"
    return out
