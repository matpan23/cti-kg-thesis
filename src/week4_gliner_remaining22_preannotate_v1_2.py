from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from week4_gliner_pilot_preannotate_v1 import windows, normalize_entity

ROOT = Path(__file__).resolve().parents[1]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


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
    setup_receipt_path = out_root / "setup_receipt.json"
    ref_cfg_path = ROOT / cfg["inputs"]["gliner_reference_config"]

    for p in [manifest_path, setup_receipt_path, ref_cfg_path]:
        if not p.exists():
            raise FileNotFoundError(p)

    setup = json.loads(setup_receipt_path.read_text(encoding="utf-8"))
    if setup.get("status") != "WEEK4_GOLD25_REMAINING22_V1_2_SETUP_PASS":
        raise RuntimeError("Remaining22 setup receipt not PASS")

    manifest = read_csv(manifest_path)
    if len(manifest) != 22:
        raise RuntimeError(f"Expected 22 campaign reports, got {len(manifest)}")

    ref_cfg = yaml.safe_load(ref_cfg_path.read_text(encoding="utf-8"))
    model_name = ref_cfg["model"]["pretrained_name"]
    threshold = float(ref_cfg["model"]["threshold"])
    max_chars = int(ref_cfg["model"]["max_chars_per_window"])
    overlap = int(ref_cfg["model"]["overlap_chars"])
    labels = list(ref_cfg["internal_recall_labels"])

    for r in manifest:
        p = ROOT / r["text_file"]
        if not p.exists():
            raise FileNotFoundError(p)
        text = p.read_bytes().decode("utf-8")
        if sha256_text(text) != r["document_sha256"]:
            raise RuntimeError(f"{r['gold_id']}: text SHA mismatch")

    print(
        f"INPUT PASS: remaining22=22 | reference_model={model_name} | "
        f"threshold={threshold} | labels={len(labels)}"
    )
    print("POLICY PASS: labels+scores hidden from annotator-facing proposals")

    if args.check_only:
        print("CHECK-ONLY PASS: zero model calls, zero writes")
        return

    try:
        from gliner import GLiNER
    except Exception as e:
        raise RuntimeError(
            "GLiNER is not installed. Activate the same .venv used in Week 4 and install/use the existing GLiNER dependency."
        ) from e

    print(f"Loading GLiNER model: {model_name}")
    model = GLiNER.from_pretrained(model_name)

    pre_root = out_root / "gliner_preannotations_v1_2"
    pre_root.mkdir(parents=True, exist_ok=True)
    summaries = []

    for report in manifest:
        gold_id = report["gold_id"]
        report_id = report["report_id"]
        text_path = ROOT / report["text_file"]
        text = text_path.read_bytes().decode("utf-8")

        raw_candidates = []
        window_count = 0
        for widx, wstart, wend, wtext in windows(text, max_chars, overlap):
            window_count += 1
            entities = model.predict_entities(wtext, labels, threshold=threshold)
            for ent in entities:
                lstart, lend, _surface, score, internal_label = normalize_entity(ent)
                abs_start = wstart + lstart
                abs_end = wstart + lend
                if not (0 <= abs_start < abs_end <= len(text)):
                    continue
                raw_candidates.append({
                    "start_char": abs_start,
                    "end_char_exclusive": abs_end,
                    "surface": text[abs_start:abs_end],
                    "score": score,
                    "internal_label": internal_label,
                    "window_index": widx,
                })

        exact = {}
        for c in raw_candidates:
            key = (c["start_char"], c["end_char_exclusive"], c["surface"])
            prev = exact.get(key)
            if prev is None or c["score"] > prev["score"]:
                exact[key] = c

        dedup = sorted(
            exact.values(),
            key=lambda x: (x["start_char"], x["end_char_exclusive"], -x["score"]),
        )

        public = []
        internal = []
        for i, c in enumerate(dedup, 1):
            pid = f"{gold_id}-P{i:04d}"
            public.append({
                "proposal_id": pid,
                "report_id": report_id,
                "start_char": c["start_char"],
                "end_char_exclusive": c["end_char_exclusive"],
                "surface": c["surface"],
                "proposal_source": "GLINER",
            })
            internal.append({
                "proposal_id": pid,
                "report_id": report_id,
                **c,
            })

        public_obj = {
            "status": "GLINER_PROPOSALS_UNTYPED_V1_2",
            "experiment_id": cfg["experiment_id"],
            "gold_set_id": cfg["gold_set_id"],
            "guideline_version": cfg["protocol_id"],
            "gold_id": gold_id,
            "report_id": report_id,
            "document_sha256": report["document_sha256"],
            "proposal_policy": "proposal_only_human_review_required",
            "semantic_type_labels_exposed_to_annotator": False,
            "model_scores_exposed_to_annotator": False,
            "proposals": public,
        }
        internal_obj = {
            "status": "GLINER_INTERNAL_AUDIT_V1_2",
            "experiment_id": cfg["experiment_id"],
            "model_name": model_name,
            "threshold": threshold,
            "max_chars_per_window": max_chars,
            "overlap_chars": overlap,
            "internal_recall_labels": labels,
            "gold_id": gold_id,
            "report_id": report_id,
            "document_sha256": report["document_sha256"],
            "raw_candidates_before_exact_dedup": len(raw_candidates),
            "exact_dedup_candidates": len(dedup),
            "candidates": internal,
        }

        public_path = pre_root / f"{gold_id}_proposals_untyped.json"
        internal_path = pre_root / f"{gold_id}_internal_audit.json"
        public_path.write_text(json.dumps(public_obj, indent=2, ensure_ascii=False), encoding="utf-8")
        internal_path.write_text(json.dumps(internal_obj, indent=2, ensure_ascii=False), encoding="utf-8")

        summaries.append({
            "gold_id": gold_id,
            "report_id": report_id,
            "document_chars": len(text),
            "windows": window_count,
            "raw_candidates": len(raw_candidates),
            "untyped_proposals": len(public),
            "public_file": str(public_path.relative_to(ROOT)).replace("\\", "/"),
            "public_sha256": sha256_bytes(public_path),
            "internal_audit_file": str(internal_path.relative_to(ROOT)).replace("\\", "/"),
            "internal_audit_sha256": sha256_bytes(internal_path),
        })
        print(
            f"{gold_id}: chars={len(text)} windows={window_count} "
            f"raw={len(raw_candidates)} proposals={len(public)}"
        )

    receipt = {
        "status": "WEEK4_GOLD25_REMAINING22_GLINER_V1_2_PASS",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_id": cfg["experiment_id"],
        "gold_set_id": cfg["gold_set_id"],
        "protocol_id": cfg["protocol_id"],
        "model": {
            "pretrained_name": model_name,
            "threshold": threshold,
            "max_chars_per_window": max_chars,
            "overlap_chars": overlap,
            "reference_config": cfg["inputs"]["gliner_reference_config"],
            "reference_config_sha256": sha256_bytes(ref_cfg_path),
        },
        "policy": {
            "gliner_is_gold_truth": False,
            "human_review_required": True,
            "internal_semantic_labels_exported_to_annotators": False,
            "model_scores_exported_to_annotators": False,
            "automatic_acceptance": False,
            "relation_preannotation": False,
        },
        "reports": summaries,
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    receipt_path = pre_root / "preannotation_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"PREANNOTATION PASS: {pre_root}")


if __name__ == "__main__":
    main()
