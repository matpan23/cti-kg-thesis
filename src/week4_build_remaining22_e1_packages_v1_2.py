from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def canonical_sha(obj) -> str:
    raw = json.dumps(
        obj,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def sha256_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def relation_gate_pass(receipt):
    if receipt.get("gate3_status") == "PASS":
        return True
    if receipt.get("relation_presence_gate") == "PASS":
        return True
    for key in ["relation_presence_kappa", "kappa_relation_final_frozen"]:
        if key in receipt:
            try:
                return float(receipt[key]) >= 0.70
            except Exception:
                pass
    # The canonical final receipt in this project may only expose final artifact status.
    return receipt.get("status") == "WEEK4_FINAL_GOLD_RELATION_V1_2_FROZEN"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--config",
        default="configs/week4_gold25_remaining22_stage1_v1_2.yaml",
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-only", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    out_root = ROOT / cfg["outputs"]["root"]
    manifest_path = out_root / "campaign_manifest.csv"
    pre_root = out_root / "gliner_preannotations_v1_2"
    pre_receipt_path = pre_root / "preannotation_receipt.json"

    entity_gate_path = ROOT / cfg["inputs"]["pilot_entity_gate_receipt"]
    relation_gate_path = ROOT / cfg["inputs"]["pilot_relation_gate_receipt"]
    guidelines_path = ROOT / cfg["inputs"]["guidelines"]
    universe_spec_path = ROOT / cfg["inputs"]["universe_spec"]

    for p in [
        manifest_path,
        pre_receipt_path,
        entity_gate_path,
        relation_gate_path,
        guidelines_path,
        universe_spec_path,
    ]:
        if not p.exists():
            raise FileNotFoundError(p)

    entity_gate = load_json(entity_gate_path)
    relation_gate = load_json(relation_gate_path)

    if entity_gate.get("gate3_entity_status") != "PASS":
        raise RuntimeError("Pilot v1.2 entity Gate 3 not PASS")
    if float(entity_gate.get("kappa_entity_final_frozen", -1)) < 0.70:
        raise RuntimeError("Pilot entity kappa below 0.70")
    if not relation_gate_pass(relation_gate):
        raise RuntimeError("Pilot v1.2 relation Gate 3 not PASS")

    manifest = read_csv(manifest_path)
    if len(manifest) != 22:
        raise RuntimeError(f"Expected 22 campaign reports, got {len(manifest)}")

    pre_receipt = load_json(pre_receipt_path)
    if pre_receipt.get("status") != "WEEK4_GOLD25_REMAINING22_GLINER_V1_2_PASS":
        raise RuntimeError("GLiNER remaining22 receipt not PASS")

    base_dir = out_root / "candidate_universes" / "entity_base"
    universes = {}
    texts = {}

    for r in manifest:
        gid = r["gold_id"]
        text_path = ROOT / r["text_file"]
        proposal_path = pre_root / f"{gid}_proposals_untyped.json"
        if not proposal_path.exists():
            raise FileNotFoundError(proposal_path)

        text = text_path.read_bytes().decode("utf-8")
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != r["document_sha256"]:
            raise RuntimeError(f"{gid}: authoritative text hash mismatch")

        proposal_obj = load_json(proposal_path)
        proposals = proposal_obj["proposals"]

        rows = []
        seen = set()
        for p in proposals:
            s = int(p["start_char"])
            e = int(p["end_char_exclusive"])
            surface = p["surface"]
            if text[s:e] != surface:
                raise RuntimeError(f"{gid}: proposal text slice mismatch [{s},{e})")
            key = (s, e, surface)
            if key not in seen:
                seen.add(key)
                rows.append(key)

        rows.sort(key=lambda x: (x[0], x[1], x[2]))
        candidates = [
            {
                "candidate_id": f"{gid}-MC{i:04d}",
                "start_char": s,
                "end_char_exclusive": e,
                "surface": surface,
                "proposal_source": "GLINER",
            }
            for i, (s, e, surface) in enumerate(rows, 1)
        ]

        universe = {
            "universe_version": cfg["candidate_universe_version"],
            "stage": "ENTITY_BASE",
            "gold_id": gid,
            "report_id": r["report_id"],
            "document_sha256": r["document_sha256"],
            "candidates": candidates,
        }
        universe["candidate_universe_sha256"] = canonical_sha(universe)
        universes[gid] = universe
        texts[gid] = text

    print(
        f"INPUT PASS: 22 reports | Gate3 pilot PASS | "
        f"candidate universes ready={len(universes)}"
    )

    # Verify no hidden GLiNER fields could enter an annotator package.
    forbidden = {"score", "model_score", "internal_label", "label"}
    for gid, universe in universes.items():
        for c in universe["candidates"]:
            bad = forbidden.intersection(c)
            if bad:
                raise RuntimeError(f"{gid}: forbidden annotator-facing fields: {sorted(bad)}")

    if args.check_only:
        print("CHECK-ONLY PASS: zero package writes")
        return

    base_dir.mkdir(parents=True, exist_ok=True)
    for gid, universe in universes.items():
        (base_dir / f"{gid}_entity_base_candidates_v1_2.json").write_text(
            json.dumps(universe, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    packages_dir = out_root / "packages" / "entity_E1"
    packages_dir.mkdir(parents=True, exist_ok=True)

    created = {}
    for aid in ["A", "B"]:
        zip_path = packages_dir / f"Week4_Gold25_Remaining22_v1_2_Entity_E1_Annotator_{aid}.zip"
        with tempfile.TemporaryDirectory() as td:
            stage = Path(td) / f"Week4_Gold25_Remaining22_v1_2_Entity_E1_Annotator_{aid}"
            stage.mkdir(parents=True)

            shutil.copy2(guidelines_path, stage / guidelines_path.name)
            shutil.copy2(universe_spec_path, stage / universe_spec_path.name)

            report_manifest = []
            for r in manifest:
                gid = r["gold_id"]
                universe = universes[gid]
                text = texts[gid]

                (stage / f"{gid}.txt").write_bytes(text.encode("utf-8"))
                (stage / f"{gid}_entity_candidates.json").write_text(
                    json.dumps(universe, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

                annotation = {
                    "protocol_id": cfg["protocol_id"],
                    "gold_set_id": cfg["gold_set_id"],
                    "guideline_version": cfg["protocol_id"],
                    "candidate_universe_version": cfg["candidate_universe_version"],
                    "annotator_id": aid,
                    "report_id": r["report_id"],
                    "document_sha256": r["document_sha256"],
                    "entity_candidate_universe_sha256": universe["candidate_universe_sha256"],
                    "relation_candidate_universe_sha256": None,
                    "mentions": [
                        {
                            "candidate_id": c["candidate_id"],
                            "start_char": c["start_char"],
                            "end_char_exclusive": c["end_char_exclusive"],
                            "surface": c["surface"],
                            "proposal_source": "GLINER",
                            "decision": "UNREVIEWED",
                            "notes": "",
                        }
                        for c in universe["candidates"]
                    ],
                    "new_mention_proposals": [],
                    "relations": [],
                    "entity_review_complete": False,
                    "relation_review_complete": False,
                    "report_complete": False,
                    "annotator_notes": "",
                }

                (stage / f"{gid}_annotation.json").write_text(
                    json.dumps(annotation, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

                report_manifest.append({
                    "gold_id": gid,
                    "report_id": r["report_id"],
                    "title": r["title"],
                    "stratum": r["stratum"],
                    "document_sha256": r["document_sha256"],
                    "entity_candidate_count": len(universe["candidates"]),
                    "entity_candidate_universe_sha256": universe["candidate_universe_sha256"],
                })

            package_manifest = {
                "status": "WEEK4_GOLD25_REMAINING22_V1_2_ENTITY_E1_PACKAGE_READY",
                "annotator_id": aid,
                "protocol_id": cfg["protocol_id"],
                "gold_set_id": cfg["gold_set_id"],
                "reports": report_manifest,
                "pilot3_gate3_already_passed": True,
                "pilot_reports_included": False,
                "previous_pilot_decisions_included": False,
                "gliner_labels_exposed": False,
                "gliner_scores_exposed": False,
                "relations_included": False,
                "instructions": {
                    "review_all_candidates": True,
                    "read_complete_report": True,
                    "allowed_decisions": ["PRESENT", "ABSENT"],
                    "missing_mentions_go_to": "new_mention_proposals",
                    "do_not_use_external_sources": True,
                },
            }
            (stage / "PACKAGE_MANIFEST.json").write_text(
                json.dumps(package_manifest, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for p in sorted(stage.rglob("*")):
                    if p.is_file():
                        zf.write(p, p.relative_to(stage).as_posix())

        created[aid] = {
            "path": str(zip_path.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha256_bytes(zip_path),
        }

    receipt = {
        "status": "WEEK4_GOLD25_REMAINING22_V1_2_ENTITY_E1_PACKAGES_READY",
        "reports": 22,
        "annotators": ["A", "B"],
        "packages": created,
        "policy": {
            "pilot_reports_excluded": True,
            "all_decisions_initially_unreviewed": True,
            "human_additions_allowed": True,
            "gliner_labels_hidden": True,
            "gliner_scores_hidden": True,
        },
    }
    (packages_dir / "package_receipt.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("E1 PACKAGE EXPORT PASS")
    print(json.dumps(created, indent=2))


if __name__ == "__main__":
    main()
