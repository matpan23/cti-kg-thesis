"""Week 5 — grounding R2 pre-pass: occurrence splitting (deterministic, offline, no LLM, no Gold).

Problem observed on the dev set (test20 only): the model often cites ALL the lines where an
entity occurs (non-contiguous mention_unit_ids) or a window where the name occurs twice, i.e. it
describes an entity, not one mention. Grounding R1 rejects these mentions, and every relation
using them is rejected in cascade (474 of 638 rejected relations on test20 with prompt v6.1).

R2 rewrites the raw model output before the unchanged Grounding R1 runs:
 1. Mention windows: for each entity whose mention_unit_ids are non-contiguous, or whose window
    contains the surface more than once, or where the surface is not found in the cited window,
    candidate occurrence windows are generated from (a) each maximal contiguous run of the cited
    units, (b) each single cited unit, (c) each contiguous run of the entity's own
    evidence_unit_ids. A window is kept only if Grounding R1's matcher finds the surface
    exactly once in it. Distinct resulting spans become separate occurrences (local_id E3~1, ~2..).
 2. Assertions: a relation/event argument that referenced a split entity is re-pointed to the
    occurrence that minimises (units outside the assertion's evidence, total span in units, unit
    index). One assertion stays one assertion; nothing is added.
Everything else (surfaces, labels, confidence, evidence ids) is copied unchanged, and Grounding R1
then applies all its original checks. Stdlib + yaml only.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from week2_revalidate_v5_2_grounding_r1_generic import make_units, match_surface_in_window, read_jsonl  # noqa: E402

def runs(idxs):
    out, cur = [], []
    for i in sorted(set(idxs)):
        if cur and i == cur[-1] + 1: cur.append(i)
        else:
            if cur: out.append(cur)
            cur = [i]
    if cur: out.append(cur)
    return out

def occurrence_windows(surface, mention_ids, evidence_ids, units, text):
    by_id = {u["unit_id"]: u for u in units}
    def idx(ids): return [by_id[x]["unit_index"] for x in ids if x in by_id]
    m, ev = idx(mention_ids), idx(evidence_ids)
    cands = []
    for r in runs(m): cands.append(r)
    for i in m: cands.append([i])
    for r in runs(ev): cands.append(r)
    by_ix = {u["unit_index"]: u for u in units}
    found = {}
    for w in cands:
        ws, we = by_ix[w[0]]["start"], by_ix[w[-1]]["end"]
        hit, _ = match_surface_in_window(surface, text[ws:we])
        if hit:
            span = (ws + hit["rel_start"], ws + hit["rel_end"])
            # keep the smallest window per distinct span
            if span not in found or len(w) < len(found[span]): found[span] = w
    return sorted(found.values(), key=lambda w: w[0])

def needs_split(surface, mention_ids, units, text):
    by_id = {u["unit_id"]: u for u in units}
    ix = [by_id[x]["unit_index"] for x in mention_ids if x in by_id]
    if not ix or len(ix) != len(mention_ids): return True
    if ix != list(range(ix[0], ix[0] + len(ix))): return True
    ws, we = units[ix[0] - 1]["start"], units[ix[-1] - 1]["end"]
    hit, _ = match_surface_in_window(surface, text[ws:we])
    return hit is None

def choose(opts_a, opts_b, ev_ix):
    best = None
    for a in opts_a:
        for b in opts_b:
            allu = set(a) | set(b)
            outside = len(allu - ev_ix) if ev_ix else 0
            k = (outside, max(allu) - min(allu), min(allu))
            if best is None or k < best[0]: best = (k, a, b)
    return best[1], best[2]

def process(rec, chunk, stats):
    p = rec.get("parsed")
    if not p: return rec
    text = chunk["text"]; units = make_units(text)
    id_of = {u["unit_index"]: u["unit_id"] for u in units}
    by_id = {u["unit_id"]: u for u in units}
    ix = lambda ids: [by_id[x]["unit_index"] for x in ids if x in by_id]
    new_ents, occ = [], {}
    for e in p.get("entities", []):
        if not needs_split(e["surface_form"], e["mention_unit_ids"], units, text):
            new_ents.append(e); occ[e["local_id"]] = [(e["local_id"], ix(e["mention_unit_ids"]))]; continue
        wins = occurrence_windows(e["surface_form"], e["mention_unit_ids"], e.get("evidence_unit_ids", []), units, text)
        if not wins:
            new_ents.append(e); occ[e["local_id"]] = [(e["local_id"], ix(e["mention_unit_ids"]))]
            stats["entities_unrecoverable"] += 1; continue
        stats["entities_split"] += 1; stats["occurrences_created"] += len(wins)
        occ[e["local_id"]] = []
        for k, w in enumerate(wins, 1):
            lid = f"{e['local_id']}~{k}"
            ids = [id_of[i] for i in w]
            new_ents.append({**e, "local_id": lid, "mention_unit_ids": ids, "evidence_unit_ids": ids})
            occ[e["local_id"]].append((lid, w))
    ev_units = {v["local_id"]: ix(v["mention_unit_ids"]) for v in p.get("events", [])}
    def repoint(a_id, b_id, ev_ids, b_is_event=False):
        A = occ.get(a_id, [(a_id, [])])
        B = [(b_id, ev_units.get(b_id, []))] if b_is_event else occ.get(b_id, [(b_id, [])])
        A = [x for x in A if x[1]] or A; B = [x for x in B if x[1]] or B
        if not A[0][1] or not B[0][1]: return A[0][0], B[0][0]
        a, b = choose([x[1] for x in A], [x[1] for x in B], set(ix(ev_ids)))
        return next(x[0] for x in A if x[1] == a), next(x[0] for x in B if x[1] == b)
    rels = []
    for r in p.get("entity_relations", []):
        s, o = repoint(r["subject_entity_local_id"], r["object_entity_local_id"], r.get("evidence_unit_ids", []))
        if (s, o) != (r["subject_entity_local_id"], r["object_entity_local_id"]): stats["relations_repointed"] += 1
        rels.append({**r, "subject_entity_local_id": s, "object_entity_local_id": o})
    args = []
    for a in p.get("event_arguments", []):
        ent, _ = repoint(a["argument_entity_local_id"], a["event_local_id"], a.get("evidence_unit_ids", []), b_is_event=True)
        args.append({**a, "argument_entity_local_id": ent})
    rec = dict(rec); rec["parsed"] = {**p, "entities": new_ents, "entity_relations": rels, "event_arguments": args}
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True); ap.add_argument("--chunks", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    chunks = {c["chunk_id"]: c for c in read_jsonl(Path(a.chunks))}
    from collections import Counter
    stats = Counter()
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for rec in read_jsonl(Path(a.raw)):
            f.write(json.dumps(process(rec, chunks[rec["chunk_id"]], stats), ensure_ascii=False) + "\n")
    (out.parent / "r2_summary.json").write_text(json.dumps(dict(stats), indent=1), encoding="utf-8")
    print(json.dumps(dict(stats)))

if __name__ == "__main__":
    main()
