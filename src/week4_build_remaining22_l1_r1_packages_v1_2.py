from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from week4_build_iaa_candidate_universe_v1_1 import canonical_sha256  # noqa: E402
from week4_build_relation_universe_r1_v1_2 import (  # noqa: E402
    ALGORITHM_ID,
    UPSTREAM_EXPECTED_SHA256,
    build_relation_universe_r1_v1_2,
)

DEFAULT_REPORTS = ["G02", "G05", "G08", "G18", "G22", "G23"]
PROTOCOL_ID = "week4-schemafree-annotation-v1.2"
GOLD_SET_ID = "week4-gold25-v1"
GUIDELINE_VERSION = "week4-relation-annotation-r1-v1.2"
ANNOTATION_UNIVERSE_VERSION = "week4-iaa-candidate-universe-v1.2"
RELATION_STAGE_ID = "week4-relation-r1-v1.2"
ENTITY_FREEZE_MARKER = "WEEK4A_REMAINING22_L1_ENTITY_FROZEN"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def die(message: str):
    raise RuntimeError(message)


def ensure_exact_report_set(found, expected, label):
    found = list(found)
    if set(found) != set(expected) or len(found) != len(expected):
        die(f"{label}: report set mismatch | found={sorted(found)} expected={sorted(expected)}")


def load_inputs(base: Path, reports: list[str]):
    manifest_path = base / "campaign_manifest.csv"
    final_dir = base / "final" / "L1"
    freeze_path = final_dir / "freeze_receipt.json"
    inventory_path = final_dir / "entity_inventory_final.csv"
    accepted_dir = final_dir / "accepted_mentions"

    for p in [manifest_path, freeze_path, inventory_path, accepted_dir]:
        if not p.exists():
            raise FileNotFoundError(p)

    freeze = read_json(freeze_path)
    if freeze.get("marker") != ENTITY_FREEZE_MARKER:
        die(f"unexpected entity freeze marker: {freeze.get('marker')!r}")
    if freeze.get("gate_pass") is not True:
        die("L1 entity gate is not PASS")
    if float(freeze.get("pre_arbitration_pooled_cohen_kappa", -1)) < 0.70:
        die("L1 entity kappa below 0.70")

    frozen_reports = freeze.get("reports", [])
    ensure_exact_report_set(frozen_reports, reports, "freeze_receipt")

    final_entity_sha = str(freeze.get("final_entity_inventory_canonical_sha256") or "").strip()
    if len(final_entity_sha) != 64:
        die("invalid final entity inventory canonical SHA")

    manifest_rows = read_csv(manifest_path)
    manifest = {r["gold_id"]: r for r in manifest_rows if r.get("gold_id") in reports}
    ensure_exact_report_set(manifest, reports, "campaign_manifest")

    inventory_rows = [r for r in read_csv(inventory_path) if r.get("gold_id") in reports]
    ensure_exact_report_set({r["gold_id"] for r in inventory_rows}, reports, "entity_inventory_final.csv")
    if len(inventory_rows) != int(freeze.get("n_candidates", -1)):
        die(
            f"entity inventory row count mismatch: {len(inventory_rows)} != "
            f"{freeze.get('n_candidates')}"
        )

    inv_by_report: dict[str, list[dict]] = {gid: [] for gid in reports}
    for row in inventory_rows:
        inv_by_report[row["gold_id"]].append(row)

    report_inputs = {}
    accepted_total = 0
    for gid in reports:
        mr = manifest[gid]
        text_path = ROOT / mr["text_file"]
        mention_path = accepted_dir / f"{gid}_gold_present_mentions.json"
        for p in [text_path, mention_path]:
            if not p.exists():
                raise FileNotFoundError(p)

        text = text_path.read_bytes().decode("utf-8")
        actual_doc_sha = text_sha256(text)
        if actual_doc_sha != mr["document_sha256"]:
            die(f"{gid}: authoritative text SHA mismatch")

        mention_obj = read_json(mention_path)
        if mention_obj.get("gold_id") != gid:
            die(f"{gid}: accepted-mention gold_id mismatch")
        if mention_obj.get("report_id") != mr["report_id"]:
            die(f"{gid}: accepted-mention report_id mismatch")
        if mention_obj.get("document_sha256") != actual_doc_sha:
            die(f"{gid}: accepted-mention document SHA mismatch")
        if mention_obj.get("final_gold_entity_inventory_sha256") != final_entity_sha:
            die(f"{gid}: final entity inventory SHA mismatch")

        mentions = mention_obj.get("mentions") or []
        if int(mention_obj.get("accepted_mention_count", -1)) != len(mentions):
            die(f"{gid}: accepted_mention_count mismatch")

        ids = set()
        for m in mentions:
            cid = m.get("candidate_id")
            if not cid or cid in ids:
                die(f"{gid}: duplicate/missing accepted mention candidate_id {cid!r}")
            ids.add(cid)
            if m.get("decision") != "PRESENT":
                die(f"{gid}/{cid}: accepted inventory contains non-PRESENT mention")
            s, e = int(m["start_char"]), int(m["end_char_exclusive"])
            if text[s:e] != m["surface"]:
                die(f"{gid}/{cid}: accepted mention does not slice authoritative text")

        final_rows = inv_by_report[gid]
        present_ids = {r["candidate_id"] for r in final_rows if r["gold_decision"] == "PRESENT"}
        if ids != present_ids:
            missing = sorted(present_ids - ids)[:10]
            extra = sorted(ids - present_ids)[:10]
            die(f"{gid}: accepted mentions differ from frozen final inventory | missing={missing} extra={extra}")

        ehashes = {r["entity_candidate_universe_sha256"] for r in final_rows}
        if len(ehashes) != 1:
            die(f"{gid}: expected one entity candidate universe SHA, got {len(ehashes)}")
        entity_candidate_sha = next(iter(ehashes))

        if {r["report_id"] for r in final_rows} != {mr["report_id"]}:
            die(f"{gid}: final inventory report_id mismatch")
        if {r["document_sha256"] for r in final_rows} != {actual_doc_sha}:
            die(f"{gid}: final inventory document SHA mismatch")

        accepted_total += len(mentions)
        report_inputs[gid] = {
            "manifest": mr,
            "text_path": text_path,
            "text": text,
            "mention_path": mention_path,
            "mention_obj": mention_obj,
            "entity_candidate_universe_sha256": entity_candidate_sha,
        }

    if accepted_total != int(freeze.get("gold_present", -1)):
        die(f"accepted mention total mismatch: {accepted_total} != {freeze.get('gold_present')}")

    return freeze, inventory_path, report_inputs


def build_universes(report_inputs: dict, common_dir: Path):
    common_dir.mkdir(parents=True, exist_ok=True)
    universes = {}

    for gid in sorted(report_inputs):
        inp = report_inputs[gid]
        text_out = common_dir / f"{gid}.txt"
        mentions_out = common_dir / f"{gid}_gold_present_mentions.json"
        universe_out = common_dir / f"{gid}_relation_candidate_universe_r1.json"

        text_out.write_bytes(inp["text"].encode("utf-8"))
        shutil.copy2(inp["mention_path"], mentions_out)
        obj, stats = build_relation_universe_r1_v1_2(
            gid,
            inp["manifest"]["report_id"],
            text_out,
            mentions_out,
            inp["entity_candidate_universe_sha256"],
            universe_out,
        )

        if obj["document_sha256"] != inp["manifest"]["document_sha256"]:
            die(f"{gid}: relation universe document SHA mismatch")
        if obj.get("universe_version") != ANNOTATION_UNIVERSE_VERSION:
            die(f"{gid}: unexpected relation-universe version")
        if obj.get("relation_universe_algorithm") != ALGORITHM_ID:
            die(f"{gid}: unexpected relation-universe algorithm")

        universes[gid] = {"object": obj, "stats": stats}

    return universes

def annotation_template(aid: str, gid: str, inp: dict, universe: dict, final_entity_sha: str):
    mention_by_id = {m["candidate_id"]: m for m in inp["mention_obj"]["mentions"]}
    rels = []
    for r in universe["candidates"]:
        c1 = mention_by_id[r["endpoint_1_candidate_id"]]
        c2 = mention_by_id[r["endpoint_2_candidate_id"]]
        rels.append({
            "relation_candidate_id": r["relation_candidate_id"],
            "evidence_unit_id": r["evidence_unit_id"],
            "endpoint_1_candidate_id": r["endpoint_1_candidate_id"],
            "endpoint_1_surface": c1["surface"],
            "endpoint_1_start_char": int(c1["start_char"]),
            "endpoint_1_end_char_exclusive": int(c1["end_char_exclusive"]),
            "endpoint_2_candidate_id": r["endpoint_2_candidate_id"],
            "endpoint_2_surface": c2["surface"],
            "endpoint_2_start_char": int(c2["start_char"]),
            "endpoint_2_end_char_exclusive": int(c2["end_char_exclusive"]),
            "evidence_unit_start_char": r["evidence_unit_start_char"],
            "evidence_unit_end_char_exclusive": r["evidence_unit_end_char_exclusive"],
            "evidence_unit_text": r["evidence_unit_text"],
            "decision": "UNREVIEWED",
            "assertions": [],
            "notes": "",
        })

    return {
        "protocol_id": PROTOCOL_ID,
        "gold_set_id": GOLD_SET_ID,
        "guideline_version": GUIDELINE_VERSION,
        "candidate_universe_version": ANNOTATION_UNIVERSE_VERSION,
        "relation_stage_id": RELATION_STAGE_ID,
        "annotator_id": aid,
        "gold_id": gid,
        "report_id": inp["manifest"]["report_id"],
        "document_sha256": inp["manifest"]["document_sha256"],
        "final_gold_entity_inventory_sha256": final_entity_sha,
        "entity_candidate_universe_sha256": inp["entity_candidate_universe_sha256"],
        "relation_candidate_universe_sha256": universe["relation_candidate_universe_sha256"],
        "relations": rels,
        "relation_review_complete": False,
        "report_complete": False,
        "annotator_notes": "",
    }


def r1_instructions(aid: str) -> str:
    return f"""WEEK 4A — L1 RELATION REVIEW R1 — ANNOTATOR {aid}

You are performing relation stage R1 under protocol week4-schemafree-annotation-v1.2.
The entity inventory is already frozen. Do NOT add, remove, rename, merge, or move entity mentions.

For EVERY relation candidate in every *_relation_annotation.json file:
1. Read only the supplied frozen evidence_unit_text and authoritative report text.
2. Set decision to PRESENT if that evidence unit explicitly states at least one semantic relation between the two endpoints.
3. Otherwise set decision to ABSENT. Mere co-occurrence is ABSENT.
4. If ABSENT, assertions must remain [].
5. If PRESENT, add one or more assertions with exactly:
   subject_candidate_id, predicate, object_candidate_id, assertion_status,
   evidence_start_char, evidence_end_char_exclusive, evidence_text, notes.
6. assertion_status must be ASSERTED, HEDGED, or NEGATED. NEGATED still means candidate PRESENT.
7. Use semantic direction, not surface word order.
8. Evidence must be an exact subspan of the same supplied evidence unit.
9. Do not use external knowledge, web search, STIX, ATT&CK, Malpedia, or another evidence unit.
10. When finished, every decision must be PRESENT or ABSENT, set relation_review_complete=true and report_complete=true.

Do NOT change candidate IDs, endpoint fields, evidence-unit fields, hashes, accepted mention files, or report text.
Annotators A and B work independently and must not see each other's decisions before IAA is computed.

The complete binding instructions are in WEEK4_RELATION_ANNOTATION_GUIDELINES_R1_V1_2.md.
Return all six *_relation_annotation.json files with the original filenames.
"""

def package_one(
    aid: str,
    report_inputs: dict,
    universes: dict,
    final_entity_sha: str,
    common_dir: Path,
    guideline_path: Path,
    out_zip: Path,
):
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / f"ANNOTATORE_{aid}_L1_R1"
        stage.mkdir(parents=True)
        shutil.copy2(guideline_path, stage / guideline_path.name)
        (stage / "R1_INSTRUCTIONS.txt").write_text(r1_instructions(aid), encoding="utf-8")

        report_manifest = []
        for gid in sorted(report_inputs):
            inp = report_inputs[gid]
            universe = universes[gid]["object"]
            for suffix in [
                f"{gid}.txt",
                f"{gid}_gold_present_mentions.json",
                f"{gid}_relation_candidate_universe_r1.json",
            ]:
                shutil.copy2(common_dir / suffix, stage / suffix)

            annotation = annotation_template(aid, gid, inp, universe, final_entity_sha)
            (stage / f"{gid}_relation_annotation.json").write_text(
                json.dumps(annotation, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            report_manifest.append({
                "gold_id": gid,
                "report_id": inp["manifest"]["report_id"],
                "document_sha256": inp["manifest"]["document_sha256"],
                "accepted_mention_count": int(inp["mention_obj"]["accepted_mention_count"]),
                "relation_candidate_count": len(universe["candidates"]),
                "entity_candidate_universe_sha256": inp["entity_candidate_universe_sha256"],
                "relation_candidate_universe_sha256": universe["relation_candidate_universe_sha256"],
            })

        package_manifest = {
            "status": "WEEK4A_REMAINING22_L1_R1_PACKAGE_READY",
            "annotator_id": aid,
            "protocol_id": PROTOCOL_ID,
            "gold_set_id": GOLD_SET_ID,
            "guideline_version": GUIDELINE_VERSION,
            "relation_stage_id": RELATION_STAGE_ID,
            "final_gold_entity_inventory_sha256": final_entity_sha,
            "reports": report_manifest,
            "relation_candidates_total": sum(r["relation_candidate_count"] for r in report_manifest),
            "policy": {
                "same_frozen_candidate_universe_for_A_and_B": True,
                "all_decisions_initially_UNREVIEWED": True,
                "external_sources_forbidden": True,
                "candidate_endpoints_must_not_change": True,
                "multiple_assertions_per_PRESENT_candidate_allowed": True,
            },
        }
        (stage / "PACKAGE_MANIFEST.json").write_text(
            json.dumps(package_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(stage).as_posix())


def build_all(base: Path, reports: list[str], output_root: Path, guideline_path: Path, write: bool):
    freeze, inventory_path, report_inputs = load_inputs(base, reports)

    if write:
        common_dir = output_root / "coordinator" / "common"
        if common_dir.exists():
            shutil.rmtree(common_dir)
        common_dir.mkdir(parents=True, exist_ok=True)
        universes = build_universes(report_inputs, common_dir)
    else:
        tmp = tempfile.TemporaryDirectory()
        common_dir = Path(tmp.name) / "common"
        universes = build_universes(report_inputs, common_dir)

    final_entity_sha = freeze["final_entity_inventory_canonical_sha256"]
    per_report = []
    for gid in reports:
        entry = universes[gid]
        u = entry["object"]
        st = entry["stats"]
        per_report.append({
            "gold_id": gid,
            "report_id": report_inputs[gid]["manifest"]["report_id"],
            "accepted_mentions": int(report_inputs[gid]["mention_obj"]["accepted_mention_count"]),
            "evidence_units": st["evidence_units"],
            "evidence_units_with_accepted_mentions": st["evidence_units_with_accepted_mentions"],
            "relation_candidates": st["relation_candidates"],
            "overlap_pair_exclusions": st["overlap_pair_exclusions"],
            "evidence_unit_merge_events": st["evidence_unit_merge_events"],
            "relation_candidate_universe_sha256": u["relation_candidate_universe_sha256"],
        })

    relation_total = sum(x["relation_candidates"] for x in per_report)
    aggregate = canonical_sha256({
        "relation_stage_id": RELATION_STAGE_ID,
        "final_gold_entity_inventory_sha256": final_entity_sha,
        "reports": [
            {
                "gold_id": x["gold_id"],
                "relation_candidate_universe_sha256": x["relation_candidate_universe_sha256"],
            }
            for x in per_report
        ],
    })

    if not write:
        print(f"CHECK PASS | reports={len(reports)} | accepted_mentions={sum(x['accepted_mentions'] for x in per_report)} | relation_candidates={relation_total}")
        for x in per_report:
            print(
                f"{x['gold_id']} | mentions={x['accepted_mentions']} | evidence_units={x['evidence_units']} | "
                f"R1={x['relation_candidates']} | sha={x['relation_candidate_universe_sha256']}"
            )
        print(f"aggregate_relation_freeze_sha256={aggregate}")
        return

    guideline_copy = output_root / "coordinator" / guideline_path.name
    guideline_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(guideline_path, guideline_copy)

    receipt = {
        "status": "WEEK4A_REMAINING22_L1_R1_UNIVERSE_FROZEN",
        "protocol_id": PROTOCOL_ID,
        "gold_set_id": GOLD_SET_ID,
        "guideline_version": GUIDELINE_VERSION,
        "relation_stage_id": RELATION_STAGE_ID,
        "relation_universe_algorithm": ALGORITHM_ID,
        "upstream_authoritative_builder_sha256": UPSTREAM_EXPECTED_SHA256,
        "candidate_universe_version": ANNOTATION_UNIVERSE_VERSION,
        "entity_freeze_marker": freeze["marker"],
        "final_gold_entity_inventory_sha256": final_entity_sha,
        "entity_inventory_file_sha256": file_sha256(inventory_path),
        "reports": per_report,
        "accepted_mentions_total": sum(x["accepted_mentions"] for x in per_report),
        "relation_candidates_total": relation_total,
        "aggregate_relation_freeze_sha256": aggregate,
    }
    receipt_path = output_root / "coordinator" / "freeze_receipt_relation_r1_l1_v1_2.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

    packages_dir = output_root / "packages"
    a_zip = packages_dir / "ANNOTATORE_A_L1_R1.zip"
    b_zip = packages_dir / "ANNOTATORE_B_L1_R1.zip"
    package_one("A", report_inputs, universes, final_entity_sha, common_dir, guideline_path, a_zip)
    package_one("B", report_inputs, universes, final_entity_sha, common_dir, guideline_path, b_zip)

    package_receipt = {
        "status": "WEEK4A_REMAINING22_L1_R1_PACKAGES_READY",
        "relation_universe_freeze_receipt": str(receipt_path.relative_to(ROOT)).replace("\\", "/"),
        "packages": {
            "A": {"path": str(a_zip.relative_to(ROOT)).replace("\\", "/"), "sha256": file_sha256(a_zip)},
            "B": {"path": str(b_zip.relative_to(ROOT)).replace("\\", "/"), "sha256": file_sha256(b_zip)},
        },
        "relation_candidates_total": relation_total,
        "aggregate_relation_freeze_sha256": aggregate,
    }
    (packages_dir / "package_receipt.json").write_text(
        json.dumps(package_receipt, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"PASS L1 R1 BUILD | reports={len(reports)} | accepted_mentions={receipt['accepted_mentions_total']} | relation_candidates={relation_total}")
    for x in per_report:
        print(
            f"{x['gold_id']} | mentions={x['accepted_mentions']} | evidence_units={x['evidence_units']} | "
            f"R1={x['relation_candidates']} | sha={x['relation_candidate_universe_sha256']}"
        )
    print(f"aggregate_relation_freeze_sha256={aggregate}")
    print(f"A_PACKAGE: {a_zip}")
    print(f"B_PACKAGE: {b_zip}")


def main():
    ap = argparse.ArgumentParser(description="Build frozen L1 R1 relation universes and A/B packages.")
    ap.add_argument(
        "--base",
        default="outputs/week4/week4a/annotations/gold25_remaining22_v1_2",
        help="Remaining22 annotation root relative to repository root",
    )
    ap.add_argument(
        "--output-root",
        default="outputs/week4/week4a/annotations/gold25_remaining22_v1_2/R1/L1",
        help="R1 L1 output root relative to repository root",
    )
    ap.add_argument(
        "--guideline",
        default="docs/WEEK4_RELATION_ANNOTATION_GUIDELINES_R1_V1_2.md",
    )
    ap.add_argument("--reports", nargs="+", default=DEFAULT_REPORTS)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    reports = list(args.reports)
    if len(reports) != len(set(reports)):
        die("duplicate --reports entries")

    base = ROOT / args.base
    output_root = ROOT / args.output_root
    guideline_path = ROOT / args.guideline
    if not guideline_path.exists():
        raise FileNotFoundError(guideline_path)

    build_all(base, reports, output_root, guideline_path, write=not args.check_only)


if __name__ == "__main__":
    main()
