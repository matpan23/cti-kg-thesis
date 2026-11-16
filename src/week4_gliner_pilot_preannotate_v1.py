from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def windows(text: str, max_chars: int, overlap: int):
    if max_chars <= 0:
        raise ValueError("max_chars must be > 0")
    if overlap < 0 or overlap >= max_chars:
        raise ValueError("overlap must be >=0 and < max_chars")

    n = len(text)
    start = 0
    idx = 0

    while start < n:
        hard_end = min(n, start + max_chars)
        end = hard_end

        # Prefer a natural boundary near the end of the window.
        if hard_end < n:
            search_floor = max(start + max_chars // 2, start + 1)
            candidates = [
                text.rfind("\n\n", search_floor, hard_end),
                text.rfind("\n", search_floor, hard_end),
                text.rfind(". ", search_floor, hard_end),
                text.rfind("! ", search_floor, hard_end),
                text.rfind("? ", search_floor, hard_end),
            ]
            best = max(candidates)
            if best > start:
                end = best + (2 if text[best:best+2] in {". ", "! ", "? "} else 1)

        if end <= start:
            end = hard_end

        yield idx, start, end, text[start:end]

        if end >= n:
            break

        next_start = max(0, end - overlap)
        if next_start <= start:
            next_start = end
        start = next_start
        idx += 1


def normalize_entity(ent: dict):
    # GLiNER versions can expose start/end as ints while surface may be under text.
    start = int(ent["start"])
    end = int(ent["end"])
    surface = str(ent.get("text", ""))
    score = float(ent.get("score", 0.0))
    label = str(ent.get("label", ""))
    return start, end, surface, score, label


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    manifest_path = ROOT / cfg["inputs"]["pilot_manifest"]
    out_root = ROOT / cfg["outputs"]["root"]
    out_root.mkdir(parents=True, exist_ok=True)

    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)

    try:
        import gliner
        from gliner import GLiNER
    except Exception as e:
        raise RuntimeError(
            "GLiNER is not installed in the active virtual environment. "
            "Install it first with: pip install gliner"
        ) from e

    model_name = cfg["model"]["pretrained_name"]
    threshold = float(cfg["model"]["threshold"])
    max_chars = int(cfg["model"]["max_chars_per_window"])
    overlap = int(cfg["model"]["overlap_chars"])
    labels = list(cfg["internal_recall_labels"])

    print(f"Loading GLiNER model: {model_name}")
    model = GLiNER.from_pretrained(model_name)

    manifest = read_csv(manifest_path)
    summaries = []

    for report in manifest:
        gold_id = report["gold_id"]
        report_id = report["report_id"]
        text_path = ROOT / report["pilot_text_file"]

        if not text_path.exists():
            raise FileNotFoundError(text_path)

        text = text_path.read_bytes().decode("utf-8")
        actual_sha = sha256_text(text)
        expected_sha = report["document_sha256"]

        if actual_sha != expected_sha:
            raise RuntimeError(
                f"{gold_id} text hash mismatch: actual={actual_sha} expected={expected_sha}"
            )

        raw_candidates = []
        window_count = 0

        for widx, wstart, wend, wtext in windows(text, max_chars, overlap):
            window_count += 1
            entities = model.predict_entities(
                wtext,
                labels,
                threshold=threshold,
            )

            for ent in entities:
                lstart, lend, surface, score, internal_label = normalize_entity(ent)
                abs_start = wstart + lstart
                abs_end = wstart + lend

                if not (0 <= abs_start < abs_end <= len(text)):
                    continue

                true_surface = text[abs_start:abs_end]

                # Surface is always re-sliced from the authoritative report text.
                raw_candidates.append({
                    "start_char": abs_start,
                    "end_char_exclusive": abs_end,
                    "surface": true_surface,
                    "score": score,
                    "internal_label": internal_label,
                    "window_index": widx,
                })

        # Deduplicate exact spans across overlapping inference windows.
        exact = {}
        for c in raw_candidates:
            key = (c["start_char"], c["end_char_exclusive"], c["surface"])
            prev = exact.get(key)
            if prev is None or c["score"] > prev["score"]:
                exact[key] = c

        # Remove exact duplicate spans only. Do not perform semantic merging.
        dedup = sorted(
            exact.values(),
            key=lambda x: (x["start_char"], x["end_char_exclusive"], -x["score"])
        )

        # Annotator-facing proposals intentionally omit GLiNER type labels.
        public = []
        for i, c in enumerate(dedup, 1):
            public.append({
                "proposal_id": f"{gold_id}-P{i:04d}",
                "report_id": report_id,
                "start_char": c["start_char"],
                "end_char_exclusive": c["end_char_exclusive"],
                "surface": c["surface"],
                "proposal_source": "GLINER",
                "model_score": round(c["score"], 6),
            })

        # Internal audit keeps labels for reproducibility but is NOT an
        # annotator input.
        internal = []
        for i, c in enumerate(dedup, 1):
            internal.append({
                "proposal_id": f"{gold_id}-P{i:04d}",
                "report_id": report_id,
                **c,
            })

        public_path = out_root / f"{gold_id}_proposals_untyped.json"
        internal_path = out_root / f"{gold_id}_internal_audit.json"

        public_path.write_text(
            json.dumps({
                "status": "GLINER_PROPOSALS_UNTYPED",
                "experiment_id": cfg["experiment_id"],
                "pilot_id": cfg["pilot_id"],
                "gold_set_id": cfg["gold_set_id"],
                "guideline_version": cfg["guideline_version"],
                "gold_id": gold_id,
                "report_id": report_id,
                "document_sha256": expected_sha,
                "proposal_policy": "proposal_only_human_review_required",
                "semantic_type_labels_exposed_to_annotator": False,
                "proposals": public,
            }, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        internal_path.write_text(
            json.dumps({
                "status": "GLINER_INTERNAL_AUDIT",
                "experiment_id": cfg["experiment_id"],
                "model_name": model_name,
                "threshold": threshold,
                "max_chars_per_window": max_chars,
                "overlap_chars": overlap,
                "internal_recall_labels": labels,
                "gold_id": gold_id,
                "report_id": report_id,
                "document_sha256": expected_sha,
                "raw_candidates_before_exact_dedup": len(raw_candidates),
                "exact_dedup_candidates": len(dedup),
                "candidates": internal,
            }, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        summaries.append({
            "gold_id": gold_id,
            "report_id": report_id,
            "document_chars": len(text),
            "windows": window_count,
            "raw_candidates": len(raw_candidates),
            "untyped_proposals": len(public),
            "public_file": str(public_path.relative_to(ROOT)).replace("\\", "/"),
            "internal_audit_file": str(internal_path.relative_to(ROOT)).replace("\\", "/"),
        })

        print(
            f"{gold_id}: chars={len(text)} windows={window_count} "
            f"raw={len(raw_candidates)} proposals={len(public)}"
        )

    receipt = {
        "status": "WEEK4_GLINER_PILOT3_PREANNOTATION_OK",
        "experiment_id": cfg["experiment_id"],
        "pilot_id": cfg["pilot_id"],
        "gold_set_id": cfg["gold_set_id"],
        "guideline_version": cfg["guideline_version"],
        "model": {
            "pretrained_name": model_name,
            "threshold": threshold,
            "max_chars_per_window": max_chars,
            "overlap_chars": overlap,
        },
        "policy": {
            "gliner_is_gold_truth": False,
            "human_review_required": True,
            "internal_semantic_labels_exported_to_annotators": False,
            "automatic_acceptance": False,
            "relation_preannotation": False,
        },
        "reports": summaries,
        "azure_calls_made": 0,
        "graph_writes_made": 0,
    }

    receipt_path = out_root / "preannotation_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("WEEK4_GLINER_PILOT3_PREANNOTATION_OK")
    print(json.dumps(receipt, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
