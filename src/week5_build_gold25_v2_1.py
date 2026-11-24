"""Week 5 — build the Gold25 evaluation inputs (eval_spec v2.1).

Sources (all frozen Week 4 artifacts, read-only):
  * pilot G09/G11/G24: outputs/week5/pilot3-evaluation-v1/inputs/ (entity inventory,
    semantic relation gold 169 assertions, report texts)
  * remaining 22: gold25_remaining22_v1_2/final/L*/entity_inventory_final.csv,
    R1/L*/final_presence_gold/gold/*_FINAL_PRESENCE_GOLD.csv,
    R1/L*/{A,B}/Gxx_relation_annotation.json, R1/L*/arbitration/*.json, input/*.txt

Gold relation unit (spec v2.1 §2.2): one PRESENT relation candidate (entity pair in an
evidence unit). Each unit carries one or more alternative assertions:
  * arbitrated PRESENT            -> arbitrator final_assertions (source FINAL)
  * agreed PRESENT (A and B)      -> all assertions of A (source A) + all of B (source B)
  * pilot                         -> frozen semantic gold assertions (source PILOT_FINAL)
Three variants are written: A_OR_B (official), A_ONLY, B_ONLY (sensitivity; for agreed
units they keep only one annotator's assertions; FINAL/PILOT_FINAL units are unchanged).

No Gold–prediction information is used. Stdlib only.
"""
from __future__ import annotations
import csv, glob, hashlib, json, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
W4 = ROOT / "outputs/week4/week4a/annotations/gold25_remaining22_v1_2"
PILOT = ROOT / "outputs/week5/pilot3-evaluation-v1/inputs"
OUT = ROOT / "outputs/week5/gold25-v2_1/inputs"

def rcsv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def wcsv(p, rows, fields):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", quoting=csv.QUOTE_ALL)
        w.writeheader()
        # NUL characters (PDF artefacts) cannot be written to CSV; evidence_text is
        # informational only (scoring uses offsets), so NUL is shown as U+2400.
        w.writerows([{k: (v.replace("\x00", "\u2400") if isinstance(v, str) else v) for k, v in r.items()} for r in rows])

def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main() -> int:
    problems: list[str] = []
    # ---------- report manifest and texts ----------
    manifest = {r["gold_id"]: r for r in rcsv(W4 / "campaign_manifest.csv")}
    pilot_ents = rcsv(PILOT / "gold_entity_inventory_v1_2.csv")
    pilot_rid = {r["gold_id"]: r["report_id"] for r in pilot_ents}
    gid2rid = {g: r["report_id"] for g, r in manifest.items()} | pilot_rid
    if len(gid2rid) != 25:
        problems.append(f"expected 25 reports, got {len(gid2rid)}")
    rid2gid = {v: k for k, v in gid2rid.items()}
    texts = {}
    for gid in sorted(gid2rid):
        if gid in manifest:
            p = ROOT / manifest[gid]["text_file"]
            exp = manifest[gid]["text_sha256"]
        else:
            p = PILOT / f"{gid}.txt"
            exp = next(r["document_sha256"] for r in pilot_ents if r["gold_id"] == gid)
        t = p.read_text(encoding="utf-8-sig")
        if sha_text(t) != exp:
            problems.append(f"{gid}: text sha mismatch")
        texts[gid] = t
        (OUT / "reports").mkdir(parents=True, exist_ok=True)
        (OUT / "reports" / f"{gid}.txt").write_text(t, encoding="utf-8")

    # ---------- entities ----------
    ent_rows = []
    for f in sorted(glob.glob(str(W4 / "final/L*/entity_inventory_final.csv"))):
        ent_rows += rcsv(f)
    ent_rows += pilot_ents
    ents = []
    eidx = {}
    for r in ent_rows:
        gid = r["gold_id"]
        s, e = int(r["start_char"]), int(r["end_char_exclusive"])
        if texts[gid][s:e] != r["surface"]:
            problems.append(f"entity span/surface mismatch {r['candidate_id']}")
        row = {"gold_id": gid, "report_id": gid2rid[gid], "candidate_id": r["candidate_id"],
               "start_char": s, "end_char_exclusive": e, "surface": r["surface"],
               "gold_decision": r["gold_decision"]}
        ents.append(row)
        eidx[(gid, r["candidate_id"])] = row
    present_ents = [x for x in ents if x["gold_decision"] == "PRESENT"]

    # ---------- relations ----------
    units = {}          # (gid, rc_id) -> dict
    alts = defaultdict(list)  # (gid, rc_id) -> list of (source, assertion)

    def add_alt(key, source, a):
        alts[key].append((source, a))

    # pilot
    for r in rcsv(PILOT / "gold_relation_assertions_v1_2.csv"):
        gid = r["gold_id"]; key = (gid, r["relation_candidate_id"])
        units[key] = {"decision_source": "PILOT_SEMANTIC_GOLD"}
        add_alt(key, "PILOT_FINAL", {k: r[k] for k in ("subject_candidate_id", "predicate", "object_candidate_id",
                "assertion_status", "evidence_start_char", "evidence_end_char_exclusive", "evidence_text")})

    for lot_dir in sorted((W4 / "R1").glob("L*")):
        lot = lot_dir.name
        gold_csv = glob.glob(str(lot_dir / "final_presence_gold/gold/*_FINAL_PRESENCE_GOLD.csv"))
        if len(gold_csv) != 1:
            problems.append(f"{lot}: presence gold files = {len(gold_csv)}"); continue
        ab = {}
        for side in ("A", "B"):
            for f in glob.glob(str(lot_dir / side / "*_relation_annotation.json")):
                d = json.load(open(f, encoding="utf-8"))
                for rel in d["relations"]:
                    ab[(side, d["gold_id"], rel["relation_candidate_id"])] = rel
        arb = {}
        for f in glob.glob(str(lot_dir / "arbitration/*.json")):
            d = json.load(open(f, encoding="utf-8"))
            for it in d.get("items", []) or []:
                if it.get("final_decision") == "PRESENT" and it.get("final_assertions"):
                    rc = it["relation_candidate_id"]
                    gid = it.get("gold_id") or (it["report_id"] if it["report_id"] in gid2rid else rid2gid.get(it["report_id"]))
                    arb[(gid, rc)] = it["final_assertions"]
        for r in rcsv(gold_csv[0]):
            if r["final_decision"] != "PRESENT":
                continue
            gid = r.get("gold_id") or (r["report_id"] if r["report_id"] in gid2rid else rid2gid[r["report_id"]])
            key = (gid, r["relation_candidate_id"])
            units[key] = {"decision_source": r["decision_source"], "lot": lot}
            if r["decision_source"] == "USER_ARBITRATION":
                if key not in arb:
                    problems.append(f"{lot} {key}: arbitrated PRESENT without final_assertions"); continue
                for a in arb[key]:
                    add_alt(key, "FINAL", a)
            else:
                for side in ("A", "B"):
                    rel = ab.get((side, gid, r["relation_candidate_id"]))
                    if rel and rel.get("decision") == "PRESENT":
                        for a in rel.get("assertions", []):
                            add_alt(key, side, a)
                if not any(s in ("A", "B") for s, _ in alts[key]):
                    problems.append(f"{lot} {key}: agreed PRESENT without A/B assertions")

    # ---------- write variants ----------
    fields = ["gold_id", "report_id", "relation_candidate_id", "assertion_index", "alt_source",
              "subject_candidate_id", "predicate", "object_candidate_id", "assertion_status",
              "evidence_start_char", "evidence_end_char_exclusive", "evidence_text", "decision_source"]
    stats = {}
    for variant, keep in (("A_OR_B", {"A", "B", "FINAL", "PILOT_FINAL"}),
                          ("A_ONLY", {"A", "FINAL", "PILOT_FINAL"}),
                          ("B_ONLY", {"B", "FINAL", "PILOT_FINAL"})):
        rows = []; nunits = 0; dropped = 0
        for key in sorted(units):
            gid, rc = key
            chosen = [(s, a) for s, a in alts[key] if s in keep]
            if not chosen:
                dropped += 1; continue
            nunits += 1
            for i, (s, a) in enumerate(chosen, 1):
                for ep in ("subject_candidate_id", "object_candidate_id"):
                    if (gid, a[ep]) not in eidx:
                        problems.append(f"{variant} {key}: endpoint {a[ep]} not in entity inventory")
                    elif eidx[(gid, a[ep])]["gold_decision"] != "PRESENT":
                        problems.append(f"{variant} {key}: endpoint {a[ep]} is not a PRESENT gold entity")
                rows.append({"gold_id": gid, "report_id": gid2rid[gid], "relation_candidate_id": rc,
                             "assertion_index": i, "alt_source": s, **{k: a.get(k, "") for k in (
                             "subject_candidate_id", "predicate", "object_candidate_id", "assertion_status",
                             "evidence_start_char", "evidence_end_char_exclusive", "evidence_text")},
                             "decision_source": units[key]["decision_source"]})
        wcsv(OUT / f"gold_relation_alternatives_{variant}.csv", rows, fields)
        stats[variant] = {"units": nunits, "units_without_assertion_dropped": dropped, "alternative_rows": len(rows),
                          "alt_source_counts": dict(Counter(r["alt_source"] for r in rows))}

    wcsv(OUT / "gold_entities.csv", ents, ["gold_id", "report_id", "candidate_id", "start_char",
         "end_char_exclusive", "surface", "gold_decision"])
    per_report = Counter(k[0] for k in units)
    summary = {
        "version": "week5-gold25-v2_1",
        "reports": len(texts),
        "gold_entities_present": len(present_ents),
        "gold_relation_units": len(units),
        "relation_units_per_report": dict(sorted(per_report.items())),
        "decision_source_counts": dict(Counter(u["decision_source"] for u in units.values())),
        "variants": stats,
        "problems": problems,
        "input_sha256": {Path(p).relative_to(ROOT).as_posix(): sha_file(p) for p in sorted(
            glob.glob(str(W4 / "final/L*/entity_inventory_final.csv")) +
            glob.glob(str(W4 / "R1/L*/final_presence_gold/gold/*.csv")) +
            [str(PILOT / "gold_entity_inventory_v1_2.csv"), str(PILOT / "gold_relation_assertions_v1_2.csv")])},
        "output_sha256": {p.name: sha_file(p) for p in sorted(OUT.glob("*.csv"))},
    }
    (OUT.parent / "gold25_build_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("input_sha256", "output_sha256")}, indent=1)[:3000])
    return 1 if problems else 0

if __name__ == "__main__":
    sys.exit(main())
