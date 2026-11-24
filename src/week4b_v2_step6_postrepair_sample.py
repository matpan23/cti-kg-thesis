from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import zipfile
from pathlib import Path
from typing import Any

from week4b_v2_step6 import (
    BLIND_FIELDS,
    PRIVATE_FIELDS,
    s,
    read_csv,
    write_csv,
    load_json,
    validate_and_prepare,
    load_definition_embeddings,
    fused_norm_pair_candidates,
    nonfused_similarity_candidates,
    cosine_lookup,
    make_pair,
    flip_pair,
    annotation_instructions,
    percentile,
)

PATCH_VERSION = "week4b-v2-postrepair-sample-v2-all-fresh-20261118"
PROTOCOL_VERSION = "week4b-v2-postrepair-independent-eval"
DEFAULT_CONFIG = Path("configs/week4b_v2_postrepair_eval.json")


def unordered_norm_pair(a: str, b: str) -> tuple[str, str]:
    return tuple(sorted((s(a), s(b))))


def load_excluded_pairs(path: Path) -> set[tuple[str, str]]:
    rows = read_csv(path)
    if not rows:
        raise SystemExit("Original Step 6 private key is empty.")
    req = {"norm_key_a", "norm_key_b"}
    missing = req - set(rows[0])
    if missing:
        raise SystemExit(f"Original private key missing columns: {sorted(missing)}")
    out = {
        unordered_norm_pair(r["norm_key_a"], r["norm_key_b"])
        for r in rows
    }
    if len(out) != len(rows):
        raise SystemExit(
            "Original Step 6 private key contains duplicate unordered norm-key pairs."
        )
    return out


def create_zip(path: Path, csv_path: Path) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(csv_path, arcname="annotation_pairs.csv")
        z.writestr("ANNOTATION_INSTRUCTIONS.txt", annotation_instructions())


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Fresh blind post-repair semantic evaluation sample."
    )
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    cfg = load_json(args.config)
    p = cfg["paths"]

    definitions_path = Path(p["definitions"])
    mapping_path = Path(p["repaired_mapping"])
    counts_path = Path(p["predicate_counts"])
    embeddings_path = Path(p["embeddings"])
    manifest_path = Path(p["embedding_manifest"])
    old_key_path = Path(p["original_step6_private_key"])
    out = Path(p["output_dir"])

    definitions = read_csv(definitions_path)
    mapping = read_csv(mapping_path)
    counts = read_csv(counts_path)

    prepared = validate_and_prepare(
        definitions, mapping, counts, cfg["expected"]
    )
    embeddings = load_definition_embeddings(
        prepared["definitions"],
        definitions_path,
        embeddings_path,
        manifest_path,
    )

    excluded = load_excluded_pairs(old_key_path)

    fused_all = fused_norm_pair_candidates(prepared["norm_meta"])
    nonfused_all = nonfused_similarity_candidates(
        prepared["definitions"], prepared["norm_meta"], embeddings
    )

    fused_fresh = [
        x for x in fused_all
        if unordered_norm_pair(x[1], x[2]) not in excluded
    ]
    nonfused_fresh = [
        x for x in nonfused_all
        if unordered_norm_pair(x[1], x[2]) not in excluded
    ]

    nn = int(cfg["sample"]["near_nonfused_pairs"])
    seed = int(cfg["sample"]["seed"])
    expected_fresh = int(cfg["sample"].get("expected_fresh_fused_pairs", 0) or 0)
    nf = len(fused_fresh)

    print(
        "PASS INPUTS | "
        f"head_norm_keys={len(prepared['head_norms'])} | "
        f"postrepair_fused_candidates={len(fused_all)} | "
        f"fresh_fused_candidates={len(fused_fresh)} | "
        f"fresh_nonfused_candidates={len(nonfused_fresh)} | "
        f"excluded_old_pairs={len(excluded)}"
    )

    if expected_fresh and len(fused_fresh) != expected_fresh:
        raise SystemExit(
            f"Fresh fused universe changed: expected {expected_fresh}, found {len(fused_fresh)}. "
            "Do not silently change the frozen post-repair holdout universe."
        )
    if nf <= 0:
        raise SystemExit("No fresh post-repair fused pairs remain for independent evaluation.")
    if len(nonfused_fresh) < nn:
        raise SystemExit(
            f"Not enough fresh post-repair non-fused pairs: {len(nonfused_fresh)} < {nn}."
        )

    if args.check_only:
        print(
            "PASS CHECK_ONLY | independent post-repair evaluation uses ALL "
            f"{nf} fresh fused pairs + {nn} fresh near-nonfused pairs; old overlap=0."
        )
        return 0

    rng = random.Random(seed)
    # Census, not a sample: use every independent fused pair left after repair.
    selected_fused = sorted(fused_fresh)
    selected_nonfused = nonfused_fresh[:nn]

    helper = cosine_lookup(prepared["definitions"], embeddings)
    pairs: list[dict[str, Any]] = []

    for cid, a, b in selected_fused:
        pairs.append(
            make_pair(
                "FUSED",
                "postrepair_uniform_random_same_canonical_distinct_norm_keys_excluding_original_step6",
                a, b, prepared, helper,
            )
        )

    for sim, a, b in selected_nonfused:
        pairs.append(
            make_pair(
                "NEAR_NONFUSED",
                "postrepair_top_cosine_different_canonical_excluding_original_step6",
                a, b, prepared, helper,
            )
        )

    rng.shuffle(pairs)
    flipped = 0
    for pair in pairs:
        if rng.random() < 0.5:
            flip_pair(pair)
            flipped += 1

    blind_rows = []
    private_rows = []
    selected_norm_pairs: set[tuple[str, str]] = set()

    for i, pair in enumerate(pairs, 1):
        pid = f"P{i:04d}"
        pair["pair_id"] = pid
        nkpair = unordered_norm_pair(pair["norm_key_a"], pair["norm_key_b"])
        if nkpair in excluded:
            raise SystemExit(f"LEAKAGE: old Step 6 pair selected at {pid}: {nkpair}")
        if nkpair in selected_norm_pairs:
            raise SystemExit(f"Duplicate selected norm-key pair: {nkpair}")
        selected_norm_pairs.add(nkpair)

        blind_rows.append({
            "pair_id": pid,
            "predicate_a": pair["predicate_a"],
            "evidence_a": pair["evidence_a"],
            "predicate_b": pair["predicate_b"],
            "evidence_b": pair["evidence_b"],
            "label": "",
            "notes": "",
        })
        private_rows.append({
            field: pair.get(field, "")
            for field in PRIVATE_FIELDS
        })

    if len(blind_rows) != nf + nn:
        raise SystemExit("Post-repair sample size mismatch.")

    out.mkdir(parents=True, exist_ok=True)
    blind = out/"blind"
    private = out/"private"
    blind.mkdir(exist_ok=True)
    private.mkdir(exist_ok=True)

    master = blind/f"postrepair_blind_{len(blind_rows)}.csv"
    a_csv = blind/"annotator_A.csv"
    b_csv = blind/"annotator_B.csv"
    key = private/"postrepair_system_key_PRIVATE.csv"

    write_csv(master, blind_rows, BLIND_FIELDS)
    write_csv(a_csv, blind_rows, BLIND_FIELDS)
    write_csv(b_csv, blind_rows, BLIND_FIELDS)
    (blind/"ANNOTATION_INSTRUCTIONS.txt").write_text(
        annotation_instructions(), encoding="utf-8"
    )
    write_csv(key, private_rows, PRIVATE_FIELDS)
    create_zip(out/"annotator_A_postrepair_package.zip", a_csv)
    create_zip(out/"annotator_B_postrepair_package.zip", b_csv)

    fs = [
        float(r["definition_cosine_similarity"])
        for r in private_rows if r["system_pair_type"] == "FUSED"
    ]
    ns = [
        float(r["definition_cosine_similarity"])
        for r in private_rows if r["system_pair_type"] == "NEAR_NONFUSED"
    ]

    metrics = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "repair_iteration": 1,
        "repair_iteration_limit": 1,
        "seed": seed,
        "sample": {
            "total_pairs": len(blind_rows),
            "fused_pairs": nf,
            "fused_pair_policy": "census_all_fresh_fused_pairs",
            "near_nonfused_pairs": nn,
            "orientation_flips": flipped,
        },
        "independence": {
            "original_step6_pairs_excluded": len(excluded),
            "selected_pair_overlap_with_original_step6": 0,
            "exclusion_unit": "unordered pair of norm_key values",
            "reason": "Original Step 6 labels were used as hard constraints in targeted repair.",
            "interpretation": "The fused subset is a census of all independently evaluable post-repair fused pairs within the frozen 400-key head.",
        },
        "candidate_pools": {
            "postrepair_same_canonical_distinct_norm_pairs_all": len(fused_all),
            "postrepair_same_canonical_distinct_norm_pairs_fresh": len(fused_fresh),
            "postrepair_different_canonical_pairs_fresh": len(nonfused_fresh),
        },
        "definition_similarity": {
            "fused": {
                "min": min(fs),
                "median": statistics.median(fs),
                "max": max(fs),
            },
            "near_nonfused": {
                "min": min(ns),
                "p25": percentile(ns, 0.25),
                "median": statistics.median(ns),
                "p75": percentile(ns, 0.75),
                "max": max(ns),
            },
        },
        "inputs": {
            "repaired_mapping": str(mapping_path),
            "original_step6_private_key": str(old_key_path),
        },
    }
    (out/"metrics_postrepair_sample.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2)+"\n",
        encoding="utf-8",
    )

    print(
        f"PASS POSTREPAIR SAMPLE | pairs={len(blind_rows)} | "
        f"fused={nf} | near_nonfused={nn} | old_overlap=0 | flips={flipped}"
    )
    print(f"RESULTS: {out.resolve()}")
    print(
        "SEND ONLY: annotator_A_postrepair_package.zip / "
        "annotator_B_postrepair_package.zip"
    )
    print(f"PRIVATE: {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
