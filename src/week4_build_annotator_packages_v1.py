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


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def verify_annotation_template(path: Path, annotator_id: str, report_id: str):
    data = json.loads(path.read_text(encoding="utf-8"))
    problems = []

    if data.get("annotator_id") != annotator_id:
        problems.append(
            f"{path}: annotator_id={data.get('annotator_id')} expected={annotator_id}"
        )
    if data.get("report_id") != report_id:
        problems.append(
            f"{path}: report_id={data.get('report_id')} expected={report_id}"
        )
    if data.get("mentions") != []:
        problems.append(f"{path}: mentions is not empty")
    if data.get("relations") != []:
        problems.append(f"{path}: relations is not empty")
    if data.get("report_complete") is not False:
        problems.append(f"{path}: report_complete is not false")

    return problems


def verify_public_proposals(path: Path, report_id: str):
    data = json.loads(path.read_text(encoding="utf-8"))
    problems = []

    if data.get("report_id") != report_id:
        problems.append(
            f"{path}: report_id={data.get('report_id')} expected={report_id}"
        )

    if data.get("semantic_type_labels_exposed_to_annotator") is not False:
        problems.append(
            f"{path}: semantic type labels are not explicitly hidden"
        )

    for i, proposal in enumerate(data.get("proposals", []), 1):
        if "internal_label" in proposal or "label" in proposal:
            problems.append(
                f"{path}: proposal #{i} exposes an internal semantic label"
            )

    return problems


INSTRUCTIONS = """# Istruzioni operative — Pilot Week 4

Questo pacchetto contiene **3 report** del pilot e deve essere annotato
indipendentemente seguendo esclusivamente:

`WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1.md`

## Per ogni report

Troverai tre file:

- `Gxx.txt` — testo autorevole del report;
- `Gxx_proposals_untyped.json` — proposte GLiNER senza tipo semantico;
- `Gxx_annotation.json` — file di annotazione da compilare.

Le proposte GLiNER sono solo suggerimenti:

- possono essere accettate;
- possono essere rifiutate;
- possono mancare entity mention che devi aggiungere manualmente.

GLiNER **non decide il gold standard**.

## Regole di indipendenza

Non guardare e non chiedere le annotazioni dell'altro annotatore prima
di aver completato il tuo primo passaggio.

Non usare STIX, ATT&CK, Malpedia o altre fonti esterne per aggiungere
conoscenza non presente nel report.

## Consegna

Alla fine restituisci i tre file:

- `G09_annotation.json`
- `G11_annotation.json`
- `G24_annotation.json`

impostando `report_complete` a `true` solo quando il report è stato
completamente revisionato.

Non modificare i file `.txt` né i file `*_proposals_untyped.json`.
"""


def build_one(cfg, annotator_id: str, zip_name: str, manifest_by_gold: dict):
    package_dir = ROOT / cfg["outputs"]["package_dir"]
    package_dir.mkdir(parents=True, exist_ok=True)

    guideline_path = ROOT / cfg["inputs"]["guidelines"]
    gliner_dir = ROOT / cfg["inputs"]["gliner_dir"]
    ann_dir = ROOT / (
        cfg["inputs"]["annotator_a_dir"]
        if annotator_id == "A"
        else cfg["inputs"]["annotator_b_dir"]
    )

    problems = []
    package_manifest = {
        "status": "WEEK4_PILOT_ANNOTATOR_PACKAGE_READY",
        "experiment_id": cfg["experiment_id"],
        "pilot_id": cfg["pilot_id"],
        "gold_set_id": cfg["gold_set_id"],
        "guideline_version": cfg["guideline_version"],
        "annotator_id": annotator_id,
        "reports": [],
        "policy": {
            "independent_first_pass": True,
            "gliner_proposals_are_gold_truth": False,
            "semantic_type_labels_exposed": False,
            "internal_gliner_audit_included": False,
            "other_annotator_files_included": False,
        },
    }

    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / f"Week4_Pilot_Annotator_{annotator_id}"
        stage.mkdir(parents=True)

        shutil.copy2(
            guideline_path,
            stage / "WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1.md",
        )
        (stage / "ISTRUZIONI_ANNOTATORE.md").write_text(
            INSTRUCTIONS,
            encoding="utf-8",
        )

        for gold_id in cfg["pilot_gold_ids"]:
            if gold_id not in manifest_by_gold:
                problems.append(f"{gold_id}: missing from pilot manifest")
                continue

            row = manifest_by_gold[gold_id]
            report_id = row["report_id"]

            src_text = ROOT / row["pilot_text_file"]
            proposal = gliner_dir / f"{gold_id}_proposals_untyped.json"
            annotation = ann_dir / f"{gold_id}.json"

            for p in [src_text, proposal, annotation]:
                if not p.exists():
                    problems.append(f"Missing input: {p}")

            if any(not p.exists() for p in [src_text, proposal, annotation]):
                continue

            actual_text_sha = sha256_file(src_text)
            expected_text_sha = row["document_sha256"]
            if actual_text_sha != expected_text_sha:
                problems.append(
                    f"{gold_id}: pilot text sha mismatch "
                    f"actual={actual_text_sha} expected={expected_text_sha}"
                )

            problems.extend(
                verify_public_proposals(proposal, report_id)
            )
            problems.extend(
                verify_annotation_template(annotation, annotator_id, report_id)
            )

            text_dst = stage / f"{gold_id}.txt"
            prop_dst = stage / f"{gold_id}_proposals_untyped.json"
            ann_dst = stage / f"{gold_id}_annotation.json"

            shutil.copy2(src_text, text_dst)
            shutil.copy2(proposal, prop_dst)
            shutil.copy2(annotation, ann_dst)

            package_manifest["reports"].append({
                "gold_id": gold_id,
                "report_id": report_id,
                "title": row["title"],
                "vendor": row["vendor"],
                "stratum": row["stratum"],
                "document_sha256": expected_text_sha,
                "files": {
                    "text": text_dst.name,
                    "gliner_proposals": prop_dst.name,
                    "annotation_output": ann_dst.name,
                },
            })

        if problems:
            print(f"WEEK4_ANNOTATOR_{annotator_id}_PACKAGE_FAIL")
            for problem in problems:
                print("PROBLEM:", problem)
            raise SystemExit(1)

        manifest_path = stage / "PACKAGE_MANIFEST.json"
        manifest_path.write_text(
            json.dumps(package_manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        zip_path = package_dir / zip_name
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(stage).as_posix())

    return zip_path, package_manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = ROOT / args.config
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    manifest_path = ROOT / cfg["inputs"]["pilot_manifest"]
    guideline_path = ROOT / cfg["inputs"]["guidelines"]

    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    if not guideline_path.exists():
        raise FileNotFoundError(guideline_path)

    rows = read_csv(manifest_path)
    manifest_by_gold = {r["gold_id"]: r for r in rows}

    zip_a, manifest_a = build_one(
        cfg,
        "A",
        cfg["outputs"]["annotator_a_zip"],
        manifest_by_gold,
    )
    zip_b, manifest_b = build_one(
        cfg,
        "B",
        cfg["outputs"]["annotator_b_zip"],
        manifest_by_gold,
    )

    if sha256_file(zip_a) == sha256_file(zip_b):
        raise RuntimeError(
            "Annotator A and B archives unexpectedly have identical SHA256."
        )

    receipt = {
        "status": "WEEK4_PILOT_ANNOTATOR_PACKAGES_READY",
        "experiment_id": cfg["experiment_id"],
        "pilot_id": cfg["pilot_id"],
        "annotator_A": {
            "zip": str(zip_a.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha256_file(zip_a),
        },
        "annotator_B": {
            "zip": str(zip_b.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha256_file(zip_b),
        },
        "reports_per_package": len(cfg["pilot_gold_ids"]),
        "internal_gliner_audit_included": False,
        "cross_annotator_files_included": False,
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    receipt_path = ROOT / cfg["outputs"]["package_dir"] / "package_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK4_PILOT_ANNOTATOR_PACKAGES_READY")
    print(json.dumps(receipt, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
