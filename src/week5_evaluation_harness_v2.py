"""Week 5 evaluation harness v2.

Implements docs/eval_spec.md.

Key properties:
- same-report, one-to-one matching;
- entity Exact and Partial span scores;
- entity-relation Exact / Partial / Strict / Pair Detection;
- EVENT_ARGUMENT excluded from relation denominator;
- endpoint localization from evidence is deterministic and conservative;
- official relation scores require the Week4b-v2 predicate map;
- NEGATED Gold matches exported separately;
- stdlib only.

The default paths run on the existing G09/G11/G24 pilot. That run is diagnostic,
NOT Gate 4. The same script can be pointed at the completed Gold later.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import re
import unicodedata
from typing import Iterable, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUTS = ROOT / "outputs" / "week5" / "pilot3-evaluation-v1" / "inputs"
DEFAULT_RESULTS = ROOT / "outputs" / "week5" / "pilot3-evaluation-v2" / "results"
DEFAULT_PRED_ENTITIES = ROOT / "outputs" / "week2" / "extraction_test20_v4" / "entity_mentions.csv"
DEFAULT_PRED_MAP_CANDIDATES = [
    ROOT / "outputs" / "week4" / "week4b" / "week4b-v2" / "raw_to_canonical_v2.csv",
    ROOT / "outputs" / "week4" / "week4b" / "raw_to_canonical_v2.csv",
]

STOPWORDS = {
    "a", "an", "the", "of", "to", "for", "from", "in", "on", "at", "by", "with",
    "and", "or", "as", "is", "are", "was", "were", "be", "been", "being", "has",
    "have", "had", "do", "does", "did", "can", "could", "may", "might", "must",
    "shall", "should", "will", "would", "this", "that", "these", "those",
}


@dataclass(frozen=True)
class Span:
    start: int
    end: int

    def valid_for(self, text: str) -> bool:
        return 0 <= self.start < self.end <= len(text)

    def overlap(self, other: "Span") -> int:
        return max(0, min(self.end, other.end) - max(self.start, other.start))

    def iou(self, other: "Span") -> float:
        ov = self.overlap(other)
        if ov <= 0:
            return 0.0
        union = max(self.end, other.end) - min(self.start, other.start)
        return ov / union if union else 0.0


@dataclass(frozen=True)
class PredicateInfo:
    raw: str
    normalized: str
    canonical: str
    direction: str

    @property
    def content_lemmas(self) -> frozenset[str]:
        # Step-1 normalized predicates are lemmatized; token overlap here is therefore
        # the frozen "shared content lemma" rule from eval_spec.md.
        toks = re.findall(r"[a-z0-9]+", self.normalized.casefold())
        return frozenset(t for t in toks if t not in STOPWORDS and len(t) > 1)


# ---------- generic IO ----------

def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fieldnames: Optional[list[str]] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else ["status"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        if rows:
            w.writerows(rows)


def as_int(row: dict, names: Iterable[str]) -> Optional[int]:
    for name in names:
        v = row.get(name, "")
        if v not in (None, ""):
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
    return None


def first_value(row: dict, names: Iterable[str], default: str = "") -> str:
    for name in names:
        v = row.get(name)
        if v not in (None, ""):
            return str(v)
    return default


def lexical_norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).casefold()
    s = " ".join(s.split())
    return s.strip(" \t\n\r.,;:()[]{}\"'")


def normalize_with_map(raw: str) -> tuple[str, list[int]]:
    """NFKC+casefold+whitespace-collapse while retaining raw-index mapping."""
    chars: list[str] = []
    idx: list[int] = []
    in_space = False
    for i, ch in enumerate(raw):
        normed = unicodedata.normalize("NFKC", ch).casefold()
        for c in normed:
            if c.isspace():
                if not in_space:
                    chars.append(" ")
                    idx.append(i)
                in_space = True
            else:
                chars.append(c)
                idx.append(i)
                in_space = False
    return "".join(chars), idx


def locate_unique_surface(text: str, surface: str, window: Span) -> tuple[Optional[Span], str]:
    if not window.valid_for(text):
        return None, "INVALID_EVIDENCE_SPAN"
    raw = text[window.start:window.end]
    needle = lexical_norm(surface)
    if not needle:
        return None, "EMPTY_SURFACE"

    norm_raw, mapping = normalize_with_map(raw)
    # Do not punctuation-strip the haystack; only collapse whitespace/case/NFKC.
    norm_surface, _ = normalize_with_map(surface)
    norm_surface = norm_surface.strip()
    if not norm_surface:
        return None, "EMPTY_SURFACE"

    starts: list[int] = []
    pos = 0
    while True:
        j = norm_raw.find(norm_surface, pos)
        if j < 0:
            break
        starts.append(j)
        pos = j + 1
    if len(starts) == 0:
        return None, "SURFACE_NOT_IN_EVIDENCE"
    if len(starts) > 1:
        return None, "AMBIGUOUS_SURFACE_IN_EVIDENCE"
    j = starts[0]
    k = j + len(norm_surface) - 1
    if j >= len(mapping) or k >= len(mapping):
        return None, "NORMALIZATION_MAPPING_ERROR"
    start = window.start + mapping[j]
    end = window.start + mapping[k] + 1
    return Span(start, end), "LOCALIZED_UNIQUE"


def prf(tp: int, pred_n: int, gold_n: int) -> dict:
    fp = pred_n - tp
    fn = gold_n - tp
    p = tp / pred_n if pred_n else (1.0 if gold_n == 0 else 0.0)
    r = tp / gold_n if gold_n else (1.0 if pred_n == 0 else 0.0)
    f1 = 0.0 if (p + r) == 0 else 2 * p * r / (p + r)
    return {
        "gold": gold_n,
        "predictions": pred_n,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(p, 6),
        "recall": round(r, 6),
        "f1": round(f1, 6),
    }


# ---------- report and Gold loading ----------

def load_report_texts(gold_entities: list[dict], reports_dir: Path) -> tuple[dict[str, str], dict[str, str]]:
    rid_to_gid: dict[str, str] = {}
    for r in gold_entities:
        rid = r["report_id"]
        gid = r.get("gold_id", rid)
        if rid in rid_to_gid and rid_to_gid[rid] != gid:
            raise ValueError(f"report_id mapped to multiple gold_id values: {rid}")
        rid_to_gid[rid] = gid
    texts: dict[str, str] = {}
    for rid, gid in rid_to_gid.items():
        p = reports_dir / f"{gid}.txt"
        if not p.is_file():
            raise FileNotFoundError(f"Report text missing: {p}")
        texts[rid] = p.read_text(encoding="utf-8-sig")
    return texts, rid_to_gid


def load_gold_entities(path: Path, texts: dict[str, str]) -> list[dict]:
    rows = read_csv(path)
    out: list[dict] = []
    for r in rows:
        if r.get("gold_decision", "PRESENT").upper() != "PRESENT":
            continue
        rid = r["report_id"]
        if rid not in texts:
            continue
        start = as_int(r, ["start_char", "absolute_start_char"])
        end = as_int(r, ["end_char_exclusive", "absolute_end_char_exclusive"])
        if start is None or end is None:
            raise ValueError(f"Gold entity missing offsets: {r}")
        sp = Span(start, end)
        if not sp.valid_for(texts[rid]):
            raise ValueError(f"Gold entity invalid span {rid}:{start}:{end}")
        out.append({
            "id": first_value(r, ["candidate_id", "gold_entity_id", "entity_id"], f"GOLD-{len(out)+1}"),
            "report_id": rid,
            "surface": first_value(r, ["surface", "surface_form", "surface_text_original"]),
            "span": sp,
        })
    return out


def gold_entity_index(path: Path) -> dict[tuple[str, str], dict]:
    rows = read_csv(path)
    idx = {}
    for r in rows:
        key = (r["report_id"], r["candidate_id"])
        idx[key] = r
    return idx


def load_gold_relations(rel_path: Path, entity_path: Path, texts: dict[str, str]) -> list[dict]:
    eidx = gold_entity_index(entity_path)
    rows = read_csv(rel_path)
    out: list[dict] = []
    for r in rows:
        rid = r["report_id"]
        if rid not in texts:
            continue
        s = eidx[(rid, r["subject_candidate_id"])]
        o = eidx[(rid, r["object_candidate_id"])]
        ss = Span(int(s["start_char"]), int(s["end_char_exclusive"]))
        os = Span(int(o["start_char"]), int(o["end_char_exclusive"]))
        out.append({
            "id": f"{r['relation_candidate_id']}::{r['assertion_index']}",
            "report_id": rid,
            "subject_surface": s["surface"],
            "object_surface": o["surface"],
            "subject_span": ss,
            "object_span": os,
            "predicate": r["predicate"],
            "assertion_status": r.get("assertion_status", ""),
            "evidence_start_char": int(r["evidence_start_char"]),
            "evidence_end_char_exclusive": int(r["evidence_end_char_exclusive"]),
            "evidence_text": r.get("evidence_text", ""),
        })
    return out


# ---------- prediction loading ----------

def load_pred_entities(path: Optional[Path], texts: dict[str, str]) -> tuple[list[dict], list[dict]]:
    if path is None or not path.is_file():
        return [], [{"status": "NOT_ASSESSED", "reason": "PREDICTED_ENTITY_FILE_NOT_AVAILABLE"}]
    rows = read_csv(path)
    out: list[dict] = []
    errors: list[dict] = []
    for i, r in enumerate(rows, 1):
        rid = r.get("report_id", "")
        if rid not in texts:
            continue
        # If a source explicitly exposes a reject/invalid status, do not score rejected rows as predictions.
        status = first_value(r, ["validation_status", "status", "decision"], "").upper()
        if status in {"REJECTED", "ABSENT", "INVALID", "DROP"}:
            continue
        pid = first_value(r, ["mention_id", "candidate_id", "entity_mention_id", "local_id", "id"], f"PRED-E-{i}")
        surf = first_value(r, ["surface", "surface_form", "surface_text_original", "text"])
        start = as_int(r, ["absolute_start_char", "start_char", "mention_start_char"])
        end = as_int(r, ["absolute_end_char_exclusive", "end_char_exclusive", "mention_end_char_exclusive"])
        valid = start is not None and end is not None and Span(start, end).valid_for(texts[rid])
        if valid and surf:
            valid = lexical_norm(texts[rid][start:end]) == lexical_norm(surf)
        item = {
            "id": pid,
            "report_id": rid,
            "surface": surf,
            "span": Span(start, end) if valid else None,
            "valid": bool(valid),
        }
        out.append(item)
        if not valid:
            errors.append({"prediction_id": pid, "report_id": rid, "error": "INVALID_OR_MISSING_OFFSET", "surface": surf})
    return out, errors


def load_pred_relations(path: Path, texts: dict[str, str]) -> tuple[list[dict], list[dict], int]:
    rows = read_csv(path)
    out: list[dict] = []
    errors: list[dict] = []
    excluded_event_args = 0
    for i, r in enumerate(rows, 1):
        kind = first_value(r, ["assertion_kind", "kind", "relation_kind"], "ENTITY_RELATION").upper()
        if kind == "EVENT_ARGUMENT":
            excluded_event_args += 1
            continue
        if kind and kind != "ENTITY_RELATION":
            continue
        rid = r.get("report_id", "")
        if rid not in texts:
            continue
        pid = first_value(r, ["assertion_id", "relation_id", "id"], f"PRED-R-{i}")
        evs = as_int(r, ["evidence_start_char", "start_char"])
        eve = as_int(r, ["evidence_end_char_exclusive", "end_char_exclusive"])
        evidence_span = Span(evs, eve) if evs is not None and eve is not None else None

        ss = as_int(r, ["subject_start_char", "subject_absolute_start_char"])
        se = as_int(r, ["subject_end_char_exclusive", "subject_absolute_end_char_exclusive"])
        os_ = as_int(r, ["object_start_char", "object_absolute_start_char"])
        oe = as_int(r, ["object_end_char_exclusive", "object_absolute_end_char_exclusive"])
        subj_surface = first_value(r, ["subject_surface", "subject"])
        obj_surface = first_value(r, ["object_surface", "object"])
        subj_span = Span(ss, se) if ss is not None and se is not None and Span(ss, se).valid_for(texts[rid]) else None
        obj_span = Span(os_, oe) if os_ is not None and oe is not None and Span(os_, oe).valid_for(texts[rid]) else None
        subj_mode = "EXPLICIT_OFFSET" if subj_span else ""
        obj_mode = "EXPLICIT_OFFSET" if obj_span else ""

        if (subj_span is None or obj_span is None) and evidence_span is not None:
            if subj_span is None:
                subj_span, subj_mode = locate_unique_surface(texts[rid], subj_surface, evidence_span)
            if obj_span is None:
                obj_span, obj_mode = locate_unique_surface(texts[rid], obj_surface, evidence_span)

        valid = subj_span is not None and obj_span is not None
        item = {
            "id": pid,
            "report_id": rid,
            "subject_surface": subj_surface,
            "object_surface": obj_surface,
            "subject_span": subj_span,
            "object_span": obj_span,
            "predicate": first_value(r, ["predicate", "relation_label", "relation"]),
            "assertion_status": first_value(r, ["assertion_status", "status"]),
            "evidence_start_char": evs,
            "evidence_end_char_exclusive": eve,
            "evidence_text": r.get("evidence_text", ""),
            "valid_endpoints": valid,
            "subject_localization": subj_mode,
            "object_localization": obj_mode,
        }
        out.append(item)
        if not valid:
            errors.append({
                "prediction_id": pid,
                "report_id": rid,
                "subject_surface": subj_surface,
                "object_surface": obj_surface,
                "subject_localization": subj_mode or "UNAVAILABLE",
                "object_localization": obj_mode or "UNAVAILABLE",
                "error": "ENDPOINT_LOCALIZATION_FAILED",
            })
    return out, errors, excluded_event_args


# ---------- predicate map ----------

def find_predicate_map(explicit: Optional[Path]) -> Optional[Path]:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    for p in DEFAULT_PRED_MAP_CANDIDATES:
        if p.is_file():
            return p
    hits = list((ROOT / "outputs" / "week4" / "week4b").glob("**/raw_to_canonical_v2.csv")) if (ROOT / "outputs" / "week4" / "week4b").exists() else []
    return hits[0] if len(hits) == 1 else None


def load_predicate_map(path: Optional[Path]) -> dict[str, PredicateInfo]:
    if path is None:
        return {}
    rows = read_csv(path)
    out: dict[str, PredicateInfo] = {}
    raw_names = ["raw_predicate", "predicate_raw", "raw", "source_predicate", "predicate"]
    norm_names = ["normalized_predicate", "predicate_normalized", "normalized", "norm_predicate"]
    can_names = ["canonical_predicate", "predicate_canonical", "canonical", "canonical_name"]
    dir_names = ["direction", "orientation", "canonical_direction"]
    for r in rows:
        raw = first_value(r, raw_names)
        if not raw:
            continue
        normalized = first_value(r, norm_names, lexical_norm(raw))
        canonical = first_value(r, can_names, normalized)
        direction = first_value(r, dir_names, "").upper()
        out[lexical_norm(raw)] = PredicateInfo(raw, normalized, canonical, direction)
    return out


def predicate_info(raw: str, pmap: dict[str, PredicateInfo]) -> Optional[PredicateInfo]:
    return pmap.get(lexical_norm(raw))


def predicate_compat(g: PredicateInfo, p: PredicateInfo) -> tuple[bool, str, int]:
    if lexical_norm(g.normalized) == lexical_norm(p.normalized):
        return True, "SAME_NORMALIZED", 3
    if g.canonical and p.canonical and lexical_norm(g.canonical) == lexical_norm(p.canonical):
        return True, "SAME_CANONICAL", 2
    shared = g.content_lemmas & p.content_lemmas
    if shared:
        return True, "SHARED_CONTENT_LEMMA:" + "|".join(sorted(shared)), 1
    return False, "PREDICATE_INCOMPATIBLE", 0


# ---------- matching helpers ----------

def greedy_match(candidates: list[dict], gold_n: int, pred_n: int, sort_key) -> list[dict]:
    used_g: set[int] = set()
    used_p: set[int] = set()
    out: list[dict] = []
    for c in sorted(candidates, key=sort_key):
        gi, pi = c["gi"], c["pi"]
        if gi in used_g or pi in used_p:
            continue
        used_g.add(gi)
        used_p.add(pi)
        out.append(c)
    return out


def entity_matches(gold: list[dict], pred: list[dict], mode: str) -> list[dict]:
    candidates = []
    for gi, g in enumerate(gold):
        for pi, p in enumerate(pred):
            if g["report_id"] != p["report_id"] or not p.get("valid") or p["span"] is None:
                continue
            ov = g["span"].overlap(p["span"])
            exact = g["span"] == p["span"]
            if (mode == "exact" and not exact) or (mode == "partial" and ov < 1):
                continue
            candidates.append({
                "gi": gi, "pi": pi,
                "gold_id": g["id"], "prediction_id": p["id"], "report_id": g["report_id"],
                "gold_surface": g["surface"], "prediction_surface": p["surface"],
                "gold_start": g["span"].start, "gold_end": g["span"].end,
                "prediction_start": p["span"].start, "prediction_end": p["span"].end,
                "overlap_chars": ov, "span_iou": round(g["span"].iou(p["span"]), 6),
            })
    if mode == "exact":
        key = lambda c: (c["report_id"], c["gold_id"], c["prediction_id"])
    else:
        key = lambda c: (-c["overlap_chars"], -c["span_iou"], c["gold_id"], c["prediction_id"])
    return greedy_match(candidates, len(gold), len(pred), key)


def orientation_scores(g: dict, p: dict) -> tuple[dict, dict]:
    gs, go, ps, po = g["subject_span"], g["object_span"], p["subject_span"], p["object_span"]
    direct = {
        "s_ov": gs.overlap(ps), "o_ov": go.overlap(po),
        "s_iou": gs.iou(ps), "o_iou": go.iou(po),
        "exact": gs == ps and go == po,
        "orientation": "DIRECT",
    }
    reverse = {
        "s_ov": gs.overlap(po), "o_ov": go.overlap(ps),
        "s_iou": gs.iou(po), "o_iou": go.iou(ps),
        "exact": gs == po and go == ps,
        "orientation": "REVERSED",
    }
    return direct, reverse


def relation_matches(gold: list[dict], pred: list[dict], pmap: dict[str, PredicateInfo], mode: str) -> tuple[list[dict], dict]:
    official_modes = {"exact", "partial", "strict"}
    if mode in official_modes and not pmap:
        return [], {"status": "NOT_ASSESSED", "reason": "WEEK4B_V2_PREDICATE_MAP_MISSING"}

    if mode in {"exact", "partial", "strict"}:
        missing_map = []
        for side, rows in (("gold", gold), ("prediction", pred)):
            for r in rows:
                info = predicate_info(r["predicate"], pmap)
                if info is None or not info.normalized or not info.canonical:
                    missing_map.append((side, r["id"], r["predicate"]))
        if missing_map:
            return [], {"status": "NOT_ASSESSED", "reason": "PREDICATE_MAP_INCOMPLETE", "missing": len(missing_map)}

    # Strict additionally requires direction coverage for every evaluated relation.
    if mode == "strict":
        missing = []
        for side, rows in (("gold", gold), ("prediction", pred)):
            for r in rows:
                info = predicate_info(r["predicate"], pmap)
                if info is None or info.direction not in {"FORWARD", "INVERSE"}:
                    missing.append((side, r["id"], r["predicate"]))
        if missing:
            return [], {"status": "NOT_ASSESSED", "reason": "CANONICAL_OR_DIRECTION_INCOMPLETE", "missing": len(missing)}

    candidates = []
    for gi, g in enumerate(gold):
        for pi, p in enumerate(pred):
            if g["report_id"] != p["report_id"] or not p.get("valid_endpoints"):
                continue
            direct, reverse = orientation_scores(g, p)
            chosen = direct
            pred_reason = "IGNORED"
            pred_strength = 0

            if mode == "pair":
                elig = [(x["s_ov"] + x["o_ov"], x) for x in (direct, reverse) if x["s_ov"] >= 1 and x["o_ov"] >= 1]
                if not elig:
                    continue
                chosen = sorted(elig, key=lambda z: (-z[0], -(z[1]["s_iou"] + z[1]["o_iou"]), z[1]["orientation"]))[0][1]
            elif mode == "exact":
                ginfo, pinfo = predicate_info(g["predicate"], pmap), predicate_info(p["predicate"], pmap)
                if ginfo is None or pinfo is None:
                    continue
                if lexical_norm(ginfo.normalized) != lexical_norm(pinfo.normalized):
                    continue
                exact_opts = [x for x in (direct, reverse) if x["exact"]]
                if not exact_opts:
                    continue
                chosen = sorted(exact_opts, key=lambda x: x["orientation"])[0]
                pred_reason, pred_strength = "SAME_NORMALIZED", 3
            elif mode == "partial":
                ginfo, pinfo = predicate_info(g["predicate"], pmap), predicate_info(p["predicate"], pmap)
                if ginfo is None or pinfo is None:
                    continue
                ok, pred_reason, pred_strength = predicate_compat(ginfo, pinfo)
                if not ok:
                    continue
                elig = [(x["s_ov"] + x["o_ov"], x) for x in (direct, reverse) if x["s_ov"] >= 1 and x["o_ov"] >= 1]
                if not elig:
                    continue
                chosen = sorted(elig, key=lambda z: (-z[0], -(z[1]["s_iou"] + z[1]["o_iou"]), z[1]["orientation"]))[0][1]
            elif mode == "strict":
                ginfo, pinfo = predicate_info(g["predicate"], pmap), predicate_info(p["predicate"], pmap)
                assert ginfo is not None and pinfo is not None
                if lexical_norm(ginfo.canonical) != lexical_norm(pinfo.canonical):
                    continue
                same_dir = ginfo.direction == pinfo.direction
                chosen = direct if same_dir else reverse
                if not chosen["exact"]:
                    continue
                pred_reason, pred_strength = "STRICT_CANONICAL_DIRECTION", 4
            else:
                raise ValueError(mode)

            candidates.append({
                "gi": gi, "pi": pi,
                "gold_id": g["id"], "prediction_id": p["id"], "report_id": g["report_id"],
                "gold_subject": g["subject_surface"], "gold_predicate": g["predicate"], "gold_object": g["object_surface"],
                "prediction_subject": p["subject_surface"], "prediction_predicate": p["predicate"], "prediction_object": p["object_surface"],
                "gold_status": g.get("assertion_status", ""),
                "orientation": chosen["orientation"],
                "subject_overlap": chosen["s_ov"], "object_overlap": chosen["o_ov"],
                "endpoint_overlap_total": chosen["s_ov"] + chosen["o_ov"],
                "endpoint_iou_sum": round(chosen["s_iou"] + chosen["o_iou"], 6),
                "predicate_match": pred_reason, "predicate_strength": pred_strength,
            })

    if mode in {"exact", "strict"}:
        key = lambda c: (c["report_id"], c["gold_id"], c["prediction_id"])
    elif mode == "partial":
        key = lambda c: (-c["endpoint_overlap_total"], -c["endpoint_iou_sum"], -c["predicate_strength"], c["gold_id"], c["prediction_id"])
    else:
        key = lambda c: (-c["endpoint_overlap_total"], -c["endpoint_iou_sum"], c["gold_id"], c["prediction_id"])
    matches = greedy_match(candidates, len(gold), len(pred), key)
    return matches, {"status": "ASSESSED"}


def unmatched_rows(gold: list[dict], pred: list[dict], matches: list[dict], kind: str) -> tuple[list[dict], list[dict]]:
    mg = {m["gold_id"] for m in matches}
    mp = {m["prediction_id"] for m in matches}
    fp = []
    fn = []
    for p in pred:
        if p["id"] not in mp:
            fp.append({"criterion": kind, "error_type": "FP", "report_id": p["report_id"], "id": p["id"], "surface_or_predicate": p.get("predicate", p.get("surface", ""))})
    for g in gold:
        if g["id"] not in mg:
            fn.append({"criterion": kind, "error_type": "FN", "report_id": g["report_id"], "id": g["id"], "surface_or_predicate": g.get("predicate", g.get("surface", ""))})
    return fp, fn


def metric_bundle(matches: list[dict], gold: list[dict], pred: list[dict], status: dict) -> dict:
    if status.get("status") != "ASSESSED":
        return {**status, "gold": len(gold), "predictions": len(pred), "tp": None, "fp": None, "fn": None, "precision": None, "recall": None, "f1": None}
    return {"status": "ASSESSED", **prf(len(matches), len(pred), len(gold))}


def per_report_metrics(gold_rel: list[dict], pred_rel: list[dict], pmap: dict[str, PredicateInfo], rid_to_gid: dict[str, str]) -> list[dict]:
    rows = []
    for rid in sorted(rid_to_gid, key=lambda x: rid_to_gid[x]):
        g = [x for x in gold_rel if x["report_id"] == rid]
        p = [x for x in pred_rel if x["report_id"] == rid]
        rec = {"report": rid_to_gid[rid], "report_id": rid, "gold_relations": len(g), "pred_relations": len(p)}
        for mode in ("pair", "exact", "partial", "strict"):
            ms, st = relation_matches(g, p, pmap, mode)
            met = metric_bundle(ms, g, p, st)
            rec[f"{mode}_tp"] = met.get("tp")
            rec[f"{mode}_precision"] = met.get("precision")
            rec[f"{mode}_recall"] = met.get("recall")
            rec[f"{mode}_f1"] = met.get("f1")
        rows.append(rec)
    return rows


def markdown_report(metrics: dict) -> str:
    def line(name: str, m: dict) -> str:
        if m.get("status") != "ASSESSED":
            return f"- **{name}: NOT_ASSESSED** — {m.get('reason', 'requirements missing')}."
        return f"- **{name}:** TP={m['tp']}, FP={m['fp']}, FN={m['fn']}, P={m['precision']:.4f}, R={m['recall']:.4f}, F1={m['f1']:.4f}."

    lines = [
        "# Week 5 — Evaluation harness v2", "",
        f"**Run status:** {metrics['run_status']}",
        f"**Gate 4:** {metrics['gate4']['status']} (required pooled Partial relation F1 >= {metrics['gate4']['threshold']}).", "",
        "## Scope", 
        f"- Gold entity mentions PRESENT: **{metrics['counts']['gold_entities']}**.",
        f"- Gold relation assertions: **{metrics['counts']['gold_relations']}**.",
        f"- Scored ENTITY_RELATION predictions: **{metrics['counts']['pred_relations']}**.",
        f"- EVENT_ARGUMENT excluded from relation denominator: **{metrics['counts']['excluded_event_arguments']}**.",
        f"- Relation predictions with unresolved endpoints: **{metrics['counts']['relation_endpoint_failures']}**.", "",
        "## Entity extraction", line("Entity Exact", metrics["entity_exact"]), line("Entity Partial", metrics["entity_partial"]), "",
        "## Relation extraction", line("Pair Detection", metrics["pair_detection"]), line("Relation Exact", metrics["relation_exact"]), line("Relation Partial", metrics["relation_partial"]), line("Relation Strict", metrics["relation_strict"]), "",
        "## Negation diagnostic",
        f"- Gold NEGATED assertions: **{metrics['negation']['gold_negated']}**.",
        f"- Partial matches aligned to NEGATED Gold: **{metrics['negation']['partial_matches_on_negated']}**.", "",
        "## Interpretation",
        "- G09/G11/G24 is a diagnostic pilot and never satisfies Gate 4.",
        "- Official relation Exact/Partial/Strict are intentionally unavailable until the Week4b-v2 predicate map is present.",
        "- Pair Detection remains usable before predicate canonicalization because it ignores the predicate.",
        "- Failed endpoint localization is never repaired semantically and remains an FP.", "",
    ]
    return "\n".join(lines)


def run(args: argparse.Namespace) -> dict:
    gold_entity_path = Path(args.gold_entities)
    gold_relation_path = Path(args.gold_relations)
    pred_relation_path = Path(args.pred_relations)
    reports_dir = Path(args.reports_dir)
    output_dir = Path(args.output_dir)
    pred_entity_path = Path(args.pred_entities) if args.pred_entities else None
    predicate_map_path = find_predicate_map(Path(args.predicate_map) if args.predicate_map else None)

    raw_gold_entities = read_csv(gold_entity_path)
    texts, rid_to_gid = load_report_texts(raw_gold_entities, reports_dir)
    gold_entities = load_gold_entities(gold_entity_path, texts)
    gold_relations = load_gold_relations(gold_relation_path, gold_entity_path, texts)
    pred_entities, pred_entity_errors = load_pred_entities(pred_entity_path, texts)
    pred_relations, endpoint_errors, excluded_events = load_pred_relations(pred_relation_path, texts)
    pmap = load_predicate_map(predicate_map_path)

    # Entity metrics are assessed only when a predicted-entity file is actually available.
    entity_available = pred_entity_path is not None and pred_entity_path.is_file()
    ex_e = entity_matches(gold_entities, pred_entities, "exact") if entity_available else []
    pa_e = entity_matches(gold_entities, pred_entities, "partial") if entity_available else []
    if entity_available:
        entity_exact = {"status": "ASSESSED", **prf(len(ex_e), len(pred_entities), len(gold_entities))}
        entity_partial = {"status": "ASSESSED", **prf(len(pa_e), len(pred_entities), len(gold_entities))}
    else:
        na = {"status": "NOT_ASSESSED", "reason": "PREDICTED_ENTITY_FILE_NOT_AVAILABLE", "gold": len(gold_entities), "predictions": None, "tp": None, "fp": None, "fn": None, "precision": None, "recall": None, "f1": None}
        entity_exact = dict(na)
        entity_partial = dict(na)

    pair_m, pair_st = relation_matches(gold_relations, pred_relations, pmap, "pair")
    exact_m, exact_st = relation_matches(gold_relations, pred_relations, pmap, "exact")
    partial_m, partial_st = relation_matches(gold_relations, pred_relations, pmap, "partial")
    strict_m, strict_st = relation_matches(gold_relations, pred_relations, pmap, "strict")

    pair_metric = metric_bundle(pair_m, gold_relations, pred_relations, {"status": "ASSESSED"})
    exact_metric = metric_bundle(exact_m, gold_relations, pred_relations, exact_st)
    partial_metric = metric_bundle(partial_m, gold_relations, pred_relations, partial_st)
    strict_metric = metric_bundle(strict_m, gold_relations, pred_relations, strict_st)

    is_pilot = args.scope.upper() == "PILOT3"
    gate_status = "NOT_ASSESSED_PILOT" if is_pilot else (
        "PASS" if partial_metric.get("status") == "ASSESSED" and partial_metric["f1"] >= args.gate_threshold else
        "FAIL" if partial_metric.get("status") == "ASSESSED" else "NOT_ASSESSED"
    )

    negated_ids = {g["id"] for g in gold_relations if g.get("assertion_status", "").upper() == "NEGATED"}
    neg_partial = [m for m in partial_m if m["gold_id"] in negated_ids]

    metrics = {
        "version": "week5-evaluation-harness-v2",
        "scope": args.scope,
        "system_name": args.system_name,
        "run_status": "DIAGNOSTIC_ONLY" if is_pilot else "FULL_GOLD",
        "predicate_map": str(predicate_map_path) if predicate_map_path else None,
        "counts": {
            "reports": len(texts),
            "gold_entities": len(gold_entities),
            "pred_entities": len(pred_entities) if entity_available else None,
            "gold_relations": len(gold_relations),
            "pred_relations": len(pred_relations),
            "excluded_event_arguments": excluded_events,
            "relation_endpoint_failures": len(endpoint_errors),
            "entity_offset_failures": len(pred_entity_errors) if entity_available else None,
        },
        "entity_exact": entity_exact,
        "entity_partial": entity_partial,
        "pair_detection": pair_metric,
        "relation_exact": exact_metric,
        "relation_partial": partial_metric,
        "relation_strict": strict_metric,
        "negation": {
            "gold_negated": len(negated_ids),
            "partial_matches_on_negated": len(neg_partial) if partial_metric.get("status") == "ASSESSED" else None,
        },
        "gate4": {"status": gate_status, "threshold": args.gate_threshold, "metric": "pooled_relation_partial_f1"},
    }

    if not args.check_only:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (output_dir / "evaluation_report.md").write_text(markdown_report(metrics), encoding="utf-8")
        write_csv(output_dir / "endpoint_localization_errors.csv", endpoint_errors)
        write_csv(output_dir / "entity_offset_errors.csv", pred_entity_errors)
        if entity_available:
            write_csv(output_dir / "entity_exact_matches.csv", ex_e)
            write_csv(output_dir / "entity_partial_matches.csv", pa_e)
            fp, fn = unmatched_rows(gold_entities, pred_entities, ex_e, "ENTITY_EXACT")
            write_csv(output_dir / "entity_exact_errors.csv", fp + fn)
            fp, fn = unmatched_rows(gold_entities, pred_entities, pa_e, "ENTITY_PARTIAL")
            write_csv(output_dir / "entity_partial_errors.csv", fp + fn)
        for name, matches, status in [
            ("pair_detection", pair_m, {"status": "ASSESSED"}),
            ("relation_exact", exact_m, exact_st),
            ("relation_partial", partial_m, partial_st),
            ("relation_strict", strict_m, strict_st),
        ]:
            write_csv(output_dir / f"{name}_matches.csv", matches)
            if status.get("status") == "ASSESSED":
                fp, fn = unmatched_rows(gold_relations, pred_relations, matches, name.upper())
                write_csv(output_dir / f"{name}_errors.csv", fp + fn)
        write_csv(output_dir / "negated_gold_prediction_matches.csv", neg_partial)
        write_csv(output_dir / "per_report_metrics.csv", per_report_metrics(gold_relations, pred_relations, pmap, rid_to_gid))

    return metrics


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Week5 evaluation harness v2")
    p.add_argument("--gold-entities", default=str(DEFAULT_INPUTS / "gold_entity_inventory_v1_2.csv"))
    p.add_argument("--gold-relations", default=str(DEFAULT_INPUTS / "gold_relation_assertions_v1_2.csv"))
    p.add_argument("--pred-relations", default=str(DEFAULT_INPUTS / "model_neo4j_pilot3.csv"))
    p.add_argument("--pred-entities", default=str(DEFAULT_PRED_ENTITIES) if DEFAULT_PRED_ENTITIES.is_file() else "")
    p.add_argument("--reports-dir", default=str(DEFAULT_INPUTS))
    p.add_argument("--predicate-map", default="", help="Week4b-v2 raw_to_canonical_v2.csv; auto-discovered when omitted")
    p.add_argument("--output-dir", default=str(DEFAULT_RESULTS))
    p.add_argument("--system-name", default="THESIS_PIPELINE")
    p.add_argument("--scope", choices=["PILOT3", "FULL_GOLD"], default="PILOT3")
    p.add_argument("--gate-threshold", type=float, default=0.75)
    p.add_argument("--check-only", action="store_true")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    try:
        metrics = run(args)
    except (FileNotFoundError, KeyError, ValueError, UnicodeDecodeError) as e:
        print(f"FAIL: {e}")
        raise SystemExit(2) from e
    print(f"PASS | scope={metrics['scope']} | reports={metrics['counts']['reports']} | Gold relations={metrics['counts']['gold_relations']} | predictions={metrics['counts']['pred_relations']}")
    print(f"PAIR DETECTION F1={metrics['pair_detection']['f1']}")
    print(f"RELATION PARTIAL={metrics['relation_partial'].get('f1')} | status={metrics['relation_partial']['status']} | Gate4={metrics['gate4']['status']}")
    if metrics['counts']['relation_endpoint_failures']:
        print(f"NOTE: {metrics['counts']['relation_endpoint_failures']} relation predictions have unresolved endpoints and remain FP.")
    if not args.check_only:
        print(f"RESULTS: {args.output_dir}")


if __name__ == "__main__":
    main()
