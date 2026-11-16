from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

REPORTS = {
    "G09": {
        "report_id": "CM:ca7fb7c0312305d20e41bff716082169ff5f5a01",
        "text": "outputs/week4/annotations/pilot_v1/input/G09__CM_ca7fb7c0312305d20e41bff716082169ff5f5a01.txt",
    },
    "G11": {
        "report_id": "AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c",
        "text": "outputs/week4/annotations/pilot_v1/input/G11__AN_3de01836586fa9b94c0ab55e84ad715b2af4aa3c.txt",
    },
    "G24": {
        "report_id": "AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6",
        "text": "outputs/week4/annotations/pilot_v1/input/G24__AN_d3549e1f2aad3cadcae13a201f5291cc3d2eaec6.txt",
    },
}

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())

def annotation_template(annotator_id: str, universe: dict) -> dict:
    return {
        "protocol_id": "week4-schemafree-annotation-v1.1",
        "gold_set_id": "week4-gold25-v1",
        "guideline_version": "week4-schemafree-annotation-v1.1",
        "candidate_universe_version": "week4-iaa-candidate-universe-v1.1",
        "annotator_id": annotator_id,
        "report_id": universe["report_id"],
        "document_sha256": universe["document_sha256"],
        "entity_candidate_universe_sha256": universe["candidate_universe_sha256"],
        "relation_candidate_universe_sha256": None,
        "mentions": [
            {
                "candidate_id": c["candidate_id"],
                "start_char": c["start_char"],
                "end_char_exclusive": c["end_char_exclusive"],
                "surface": c["surface"],
                "proposal_source": c["proposal_source"],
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

def build_package(annotator_id: str, out_dir: Path) -> Path:
    zip_name = f"Week4_Pilot_v1_1_Entity_E1_Annotator_{annotator_id}.zip"
    zip_path = out_dir / zip_name

    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / f"Week4_Pilot_v1_1_Entity_E1_Annotator_{annotator_id}"
        stage.mkdir(parents=True)

        docs = [
            ROOT/"docs"/"WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_1.md",
            ROOT/"docs"/"WEEK4_IAA_CANDIDATE_UNIVERSE_V1_1.md",
            ROOT/"docs"/"ISTRUZIONI_ANNOTATORE_V1_1.md",
        ]
        for p in docs:
            if not p.exists():
                raise FileNotFoundError(p)
            shutil.copy2(p, stage/p.name)

        manifest = {
            "status": "WEEK4_PILOT_V1_1_ENTITY_E1_PACKAGE_READY",
            "protocol_id": "week4-schemafree-annotation-v1.1",
            "candidate_universe_version": "week4-iaa-candidate-universe-v1.1",
            "annotator_id": annotator_id,
            "stage": "ENTITY_E1",
            "reports": [],
            "policy": {
                "same_candidate_universe_for_A_and_B": True,
                "gliner_type_labels_exposed": False,
                "gliner_scores_exposed": False,
                "other_annotator_decisions_exposed": False,
                "relations_annotated_in_this_stage": False,
            },
        }

        for gold_id, info in REPORTS.items():
            text_path = ROOT / info["text"]
            uni_path = ROOT / "outputs/week4/annotations/pilot_v1_1/candidate_universes/entity_base" / f"{gold_id}_entity_base_candidates.json"
            if not text_path.exists():
                raise FileNotFoundError(text_path)
            if not uni_path.exists():
                raise FileNotFoundError(uni_path)

            text = text_path.read_text(encoding="utf-8")
            uni = json.loads(uni_path.read_text(encoding="utf-8"))

            if uni["gold_id"] != gold_id:
                raise ValueError(f"{gold_id}: wrong universe gold_id")
            if uni["report_id"] != info["report_id"]:
                raise ValueError(f"{gold_id}: wrong universe report_id")
            if sha256_bytes(text.encode("utf-8")) != uni["document_sha256"]:
                raise ValueError(f"{gold_id}: document SHA mismatch")

            # Verify candidates slice authoritative text exactly and contain no model score/label.
            for c in uni["candidates"]:
                if text[c["start_char"]:c["end_char_exclusive"]] != c["surface"]:
                    raise ValueError(f"{gold_id}: candidate slice mismatch {c['candidate_id']}")
                forbidden = {"model_score", "score", "label", "internal_label"}
                if forbidden.intersection(c):
                    raise ValueError(f"{gold_id}: hidden GLiNER metadata leaked into public universe")

            text_dst = stage / f"{gold_id}.txt"
            uni_dst = stage / f"{gold_id}_entity_candidates.json"
            ann_dst = stage / f"{gold_id}_annotation.json"

            text_dst.write_text(text, encoding="utf-8")
            shutil.copy2(uni_path, uni_dst)
            ann_dst.write_text(
                json.dumps(annotation_template(annotator_id, uni), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

            manifest["reports"].append({
                "gold_id": gold_id,
                "report_id": info["report_id"],
                "document_sha256": uni["document_sha256"],
                "entity_candidate_universe_sha256": uni["candidate_universe_sha256"],
                "candidate_count": len(uni["candidates"]),
                "files": {
                    "text": text_dst.name,
                    "candidate_universe": uni_dst.name,
                    "annotation": ann_dst.name,
                },
            })

        (stage/"PACKAGE_MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(stage).as_posix())

    return zip_path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--output-dir",
        default="outputs/week4/annotations/pilot_v1_1/packages/entity_E1",
    )
    args = ap.parse_args()

    out_dir = ROOT / args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    zip_a = build_package("A", out_dir)
    zip_b = build_package("B", out_dir)

    # Candidate universes must be identical across packages, while annotation files differ by annotator_id.
    receipt = {
        "status": "WEEK4_PILOT_V1_1_ENTITY_E1_PACKAGES_READY",
        "annotator_A_zip": str(zip_a.relative_to(ROOT)).replace("\\", "/"),
        "annotator_B_zip": str(zip_b.relative_to(ROOT)).replace("\\", "/"),
        "annotator_A_zip_sha256": sha256_file(zip_a),
        "annotator_B_zip_sha256": sha256_file(zip_b),
        "reports": ["G09", "G11", "G24"],
        "relations_included": False,
        "gliner_scores_exposed": False,
        "gliner_labels_exposed": False,
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }
    receipt_path = out_dir / "package_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    print("WEEK4_PILOT_V1_1_ENTITY_E1_PACKAGES_READY")
    print(json.dumps(receipt, indent=2))

if __name__ == "__main__":
    main()
