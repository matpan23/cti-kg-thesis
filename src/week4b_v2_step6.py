from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import random
import statistics
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np


PATCH_VERSION = "week4b-v2-step6-v1-20261117"
PROTOCOL_VERSION = "week4b-v2-step6"
DEFAULT_CONFIG = Path("configs/week4b_v2_step6.json")


BLIND_FIELDS = [
    "pair_id",
    "predicate_a",
    "evidence_a",
    "predicate_b",
    "evidence_b",
    "label",
    "notes",
]

PRIVATE_FIELDS = [
    "pair_id",
    "system_pair_type",
    "selection_method",
    "predicate_a",
    "norm_key_a",
    "canonical_id_a",
    "canonical_name_a",
    "direction_a",
    "assertion_id_a",
    "predicate_b",
    "norm_key_b",
    "canonical_id_b",
    "canonical_name_b",
    "direction_b",
    "assertion_id_b",
    "definition_cosine_similarity",
]


def s(v: Any) -> str:
    return str(v or "").strip()


def as_int(v: Any, label: str) -> int:
    try:
        return int(str(v).strip())
    except Exception as exc:
        raise SystemExit(f"Invalid integer for {label}: {v!r}") from exc


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"JSON not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence_for_count_row(row: dict[str, str]) -> tuple[str, str]:
    """Return the first deterministic non-empty source example for a raw predicate."""
    for i in range(1, 4):
        text = s(row.get(f"example_{i}_evidence_text"))
        if text:
            return s(row.get(f"example_{i}_assertion_id")), text
    return "", ""


def normalized_embedding_matrix(arr: np.ndarray) -> np.ndarray:
    arr = np.asarray(arr, dtype=np.float32)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    if np.any(norms == 0):
        raise SystemExit("Zero-norm definition embedding found.")
    return arr / norms


def load_definition_embeddings(
    definitions: list[dict[str, str]],
    definitions_path: Path,
    npz_path: Path,
    manifest_path: Path,
) -> np.ndarray:
    if not npz_path.exists():
        raise SystemExit(f"Embedding checkpoint not found: {npz_path}")
    if not manifest_path.exists():
        raise SystemExit(f"Embedding manifest not found: {manifest_path}")

    manifest = load_json(manifest_path)
    n_rows = int(manifest.get("n_rows", -1))
    if n_rows != len(definitions):
        raise SystemExit(
            f"Embedding manifest row count mismatch: {n_rows} != {len(definitions)}"
        )

    manifest_sha = s(manifest.get("input_sha256"))
    actual_sha = sha256_file(definitions_path)
    if manifest_sha and manifest_sha != actual_sha:
        raise SystemExit(
            "definitions_validated.csv does not match the Step 4 embedding checkpoint "
            f"(manifest SHA={manifest_sha}, current SHA={actual_sha}). "
            "Do not mix definition files/checkpoints."
        )

    arr = np.load(npz_path)["embeddings"]
    if arr.ndim != 2 or arr.shape[0] != len(definitions):
        raise SystemExit(
            f"Definition embedding shape mismatch: {arr.shape} for {len(definitions)} definitions."
        )
    return normalized_embedding_matrix(arr)


def validate_and_prepare(
    definitions: list[dict[str, str]],
    mapping: list[dict[str, str]],
    counts: list[dict[str, str]],
    expected: dict[str, int],
) -> dict[str, Any]:
    required_defs = {
        "rank", "norm_key", "definition", "subject_role", "object_role"
    }
    required_map = {
        "predicate_raw", "norm_key", "canonical_id", "canonical_name",
        "direction", "n_assertions", "scope"
    }
    required_counts = {
        "predicate_raw", "n_assertions",
        "example_1_assertion_id", "example_1_evidence_text"
    }
    for name, rows, required in [
        ("definitions_validated", definitions, required_defs),
        ("raw_to_canonical_v2_validated", mapping, required_map),
        ("predicate_counts", counts, required_counts),
    ]:
        if not rows:
            raise SystemExit(f"{name} is empty.")
        missing = required - set(rows[0])
        if missing:
            raise SystemExit(f"{name} missing columns: {sorted(missing)}")

    definitions.sort(key=lambda r: int(r["rank"]))
    ranks = [as_int(r["rank"], "rank") for r in definitions]
    if ranks != list(range(1, len(definitions) + 1)):
        raise SystemExit("Definitions ranks are not contiguous 1..N.")

    if len(definitions) != expected["head_norm_keys"]:
        raise SystemExit(
            f"Definitions rows {len(definitions)} != expected {expected['head_norm_keys']}"
        )

    def_keys = [s(r["norm_key"]) for r in definitions]
    if len(set(def_keys)) != len(def_keys):
        raise SystemExit("Duplicate norm_key in definitions_validated.csv.")

    counts_by_raw = {s(r["predicate_raw"]): r for r in counts}
    if len(counts_by_raw) != len(counts):
        raise SystemExit("Duplicate predicate_raw in predicate_counts.csv.")

    mapping_by_raw = {s(r["predicate_raw"]): r for r in mapping}
    if len(mapping_by_raw) != len(mapping):
        raise SystemExit("Duplicate predicate_raw in validated mapping.")

    if set(mapping_by_raw) != set(counts_by_raw):
        missing_counts = sorted(set(mapping_by_raw) - set(counts_by_raw))
        missing_map = sorted(set(counts_by_raw) - set(mapping_by_raw))
        raise SystemExit(
            "predicate_counts/mapping raw universe mismatch: "
            f"missing_counts={missing_counts[:5]} missing_mapping={missing_map[:5]}"
        )

    for raw, mr in mapping_by_raw.items():
        cr = counts_by_raw[raw]
        ma = as_int(mr["n_assertions"], f"{raw}.mapping.n_assertions")
        ca = as_int(cr["n_assertions"], f"{raw}.counts.n_assertions")
        if ma != ca:
            raise SystemExit(
                f"Assertion count mismatch for {raw!r}: mapping={ma}, counts={ca}"
            )

    head = [r for r in mapping if s(r["scope"]).upper() == "HEAD"]
    head_norms = sorted({s(r["norm_key"]) for r in head})
    if len(head_norms) != expected["head_norm_keys"]:
        raise SystemExit(
            f"Validated mapping has {len(head_norms)} HEAD norm keys; "
            f"expected {expected['head_norm_keys']}"
        )
    if set(head_norms) != set(def_keys):
        raise SystemExit("HEAD norm-key universe differs from definitions_validated.csv.")

    norm_meta: dict[str, dict[str, str]] = {}
    raws_by_norm: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in head:
        nk = s(row["norm_key"])
        raws_by_norm[nk].append(row)
        meta = (
            s(row["canonical_id"]),
            s(row["canonical_name"]),
        )
        if nk in norm_meta:
            old = (norm_meta[nk]["canonical_id"], norm_meta[nk]["canonical_name"])
            if old != meta:
                raise SystemExit(
                    f"Norm key {nk!r} maps to multiple validated canonicals: {old} vs {meta}"
                )
        else:
            norm_meta[nk] = {
                "canonical_id": meta[0],
                "canonical_name": meta[1],
            }

    # Representative raw predicate per norm key:
    # most frequent raw string with source evidence, then lexical tie-break.
    representative: dict[str, dict[str, str]] = {}
    missing_evidence: list[str] = []
    for nk in head_norms:
        rows = sorted(
            raws_by_norm[nk],
            key=lambda r: (-as_int(r["n_assertions"], f"{nk}.n_assertions"), s(r["predicate_raw"]).lower()),
        )
        chosen = None
        for r in rows:
            raw = s(r["predicate_raw"])
            aid, ev = evidence_for_count_row(counts_by_raw[raw])
            if ev:
                chosen = dict(r)
                chosen["_assertion_id"] = aid
                chosen["_evidence_text"] = ev
                break
        if chosen is None:
            missing_evidence.append(nk)
        else:
            representative[nk] = chosen

    if missing_evidence:
        raise SystemExit(
            "No source evidence available for representative raw predicates of head keys: "
            + ", ".join(missing_evidence[:10])
        )

    return {
        "definitions": definitions,
        "head": head,
        "head_norms": head_norms,
        "norm_meta": norm_meta,
        "representative": representative,
        "counts_by_raw": counts_by_raw,
    }


def fused_norm_pair_candidates(norm_meta: dict[str, dict[str, str]]) -> list[tuple[str, str, str]]:
    by_canonical: dict[str, list[str]] = defaultdict(list)
    for nk, meta in norm_meta.items():
        by_canonical[meta["canonical_id"]].append(nk)

    out: list[tuple[str, str, str]] = []
    for cid, keys in sorted(by_canonical.items()):
        keys = sorted(keys)
        for a, b in itertools.combinations(keys, 2):
            out.append((cid, a, b))
    return out


def nonfused_similarity_candidates(
    definitions: list[dict[str, str]],
    norm_meta: dict[str, dict[str, str]],
    embeddings: np.ndarray,
) -> list[tuple[float, str, str]]:
    if embeddings.shape[0] != len(definitions):
        raise SystemExit("Embedding/definition row mismatch.")

    keys = [s(r["norm_key"]) for r in definitions]
    sim = embeddings @ embeddings.T
    out: list[tuple[float, str, str]] = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = keys[i], keys[j]
            if norm_meta[a]["canonical_id"] == norm_meta[b]["canonical_id"]:
                continue
            out.append((float(sim[i, j]), a, b))

    out.sort(key=lambda x: (-x[0], x[1], x[2]))
    return out


def cosine_lookup(
    definitions: list[dict[str, str]],
    embeddings: np.ndarray,
) -> dict[tuple[str, str], float]:
    keys = [s(r["norm_key"]) for r in definitions]
    idx = {k: i for i, k in enumerate(keys)}
    result: dict[tuple[str, str], float] = {}
    # Lazy lookup is sufficient, but returning index data keeps pair assembly simple.
    result[("__INDEX__", "__INDEX__")] = 0.0
    result["_idx"] = idx  # type: ignore[index]
    result["_emb"] = embeddings  # type: ignore[index]
    return result


def pair_similarity(helper: dict, a: str, b: str) -> float:
    idx = helper["_idx"]
    emb = helper["_emb"]
    return float(np.dot(emb[idx[a]], emb[idx[b]]))


def make_pair(
    pair_type: str,
    method: str,
    norm_a: str,
    norm_b: str,
    prepared: dict[str, Any],
    similarity_helper: dict,
) -> dict[str, Any]:
    rep_a = prepared["representative"][norm_a]
    rep_b = prepared["representative"][norm_b]
    meta_a = prepared["norm_meta"][norm_a]
    meta_b = prepared["norm_meta"][norm_b]

    return {
        "system_pair_type": pair_type,
        "selection_method": method,
        "predicate_a": s(rep_a["predicate_raw"]),
        "norm_key_a": norm_a,
        "canonical_id_a": meta_a["canonical_id"],
        "canonical_name_a": meta_a["canonical_name"],
        "direction_a": s(rep_a.get("direction")),
        "assertion_id_a": s(rep_a["_assertion_id"]),
        "evidence_a": s(rep_a["_evidence_text"]),
        "predicate_b": s(rep_b["predicate_raw"]),
        "norm_key_b": norm_b,
        "canonical_id_b": meta_b["canonical_id"],
        "canonical_name_b": meta_b["canonical_name"],
        "direction_b": s(rep_b.get("direction")),
        "assertion_id_b": s(rep_b["_assertion_id"]),
        "evidence_b": s(rep_b["_evidence_text"]),
        "definition_cosine_similarity": pair_similarity(similarity_helper, norm_a, norm_b),
    }


def flip_pair(pair: dict[str, Any]) -> None:
    suffixes = [
        "predicate", "norm_key", "canonical_id", "canonical_name",
        "direction", "assertion_id", "evidence"
    ]
    for prefix in suffixes:
        ka, kb = f"{prefix}_a", f"{prefix}_b"
        pair[ka], pair[kb] = pair[kb], pair[ka]


def annotation_instructions() -> str:
    return """WEEK4B V2 — BLIND PREDICATE PAIR ANNOTATION

For each pair, answer only SAME or DIFFERENT.

Question:
Do the two predicates express the same relation, with the same subject/object
roles and the same direction, regardless of tense, modality, and uncertainty?

Use the source sentence shown for each predicate as context.

SAME:
The two predicates express the same semantic relation with compatible argument
roles and direction.

DIFFERENT:
Their semantic relation differs, one is broader/narrower rather than equivalent,
their subject/object roles differ, or their direction differs.

Do not try to infer how the system classified the pair.
Do not use information from any hidden/private key.

Fill:
- label: SAME or DIFFERENT
- notes: optional short explanation
"""


def create_annotator_zip(zip_path: Path, blind_csv_path: Path) -> None:
    instructions = annotation_instructions()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(blind_csv_path, arcname="annotation_pairs.csv")
        z.writestr("ANNOTATION_INSTRUCTIONS.txt", instructions)


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    arr = np.asarray(values, dtype=np.float64)
    return float(np.quantile(arr, q))


def main() -> int:
    ap = argparse.ArgumentParser(description="Week4b v2 Step 6 blind 300-pair evaluation sample.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--definitions", type=Path)
    ap.add_argument("--mapping", type=Path)
    ap.add_argument("--predicate-counts", type=Path)
    ap.add_argument("--embeddings", type=Path)
    ap.add_argument("--embedding-manifest", type=Path)
    ap.add_argument("--output-dir", type=Path)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    cfg = load_json(args.config)
    paths = cfg["paths"]
    definitions_path = args.definitions or Path(paths["definitions"])
    mapping_path = args.mapping or Path(paths["mapping"])
    counts_path = args.predicate_counts or Path(paths["predicate_counts"])
    embeddings_path = args.embeddings or Path(paths["embeddings"])
    manifest_path = args.embedding_manifest or Path(paths["embedding_manifest"])
    output_dir = args.output_dir or Path(paths["output_dir"])

    definitions = read_csv(definitions_path)
    mapping = read_csv(mapping_path)
    counts = read_csv(counts_path)

    prepared = validate_and_prepare(definitions, mapping, counts, cfg["expected"])
    embeddings = load_definition_embeddings(
        prepared["definitions"],
        definitions_path,
        embeddings_path,
        manifest_path,
    )

    fused_candidates = fused_norm_pair_candidates(prepared["norm_meta"])
    nonfused_candidates = nonfused_similarity_candidates(
        prepared["definitions"],
        prepared["norm_meta"],
        embeddings,
    )

    requested_fused = int(cfg["sample"]["fused_pairs"])
    requested_nonfused = int(cfg["sample"]["near_nonfused_pairs"])
    seed = int(cfg["sample"]["seed"])

    if len(fused_candidates) < requested_fused:
        raise SystemExit(
            f"Not enough fused norm-key pairs: {len(fused_candidates)} < {requested_fused}"
        )
    if len(nonfused_candidates) < requested_nonfused:
        raise SystemExit(
            f"Not enough non-fused nearby candidates: {len(nonfused_candidates)} < {requested_nonfused}"
        )

    print(
        "PASS | "
        f"head_norm_keys={len(prepared['head_norms'])} | "
        f"head_raw_predicates={len(prepared['head'])} | "
        f"fused_candidates={len(fused_candidates)} | "
        f"nonfused_candidates={len(nonfused_candidates)} | "
        f"embeddings={embeddings.shape[0]}x{embeddings.shape[1]}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")
    print(
        "SAMPLE PLAN | "
        f"fused={requested_fused} random(seed={seed}) | "
        f"near_nonfused={requested_nonfused} highest cosine across different canonicals | "
        f"final_shuffle_seed={seed}"
    )

    if args.check_only:
        print("CHECK_ONLY: inputs, evidence, validated mappings, and embedding checkpoint are consistent; no sample written.")
        return 0

    rng = random.Random(seed)
    selected_fused = rng.sample(sorted(fused_candidates), requested_fused)
    selected_nonfused = nonfused_candidates[:requested_nonfused]

    helper = cosine_lookup(prepared["definitions"], embeddings)

    pairs: list[dict[str, Any]] = []
    for cid, a, b in selected_fused:
        pairs.append(
            make_pair(
                "FUSED",
                "uniform_random_over_same_canonical_distinct_norm_keys",
                a,
                b,
                prepared,
                helper,
            )
        )
    for sim, a, b in selected_nonfused:
        pairs.append(
            make_pair(
                "NEAR_NONFUSED",
                "top_cosine_different_validated_canonical_ids",
                a,
                b,
                prepared,
                helper,
            )
        )

    # Mix pair types, then independently randomize left/right orientation.
    rng.shuffle(pairs)
    flipped = 0
    for pair in pairs:
        if rng.random() < 0.5:
            flip_pair(pair)
            flipped += 1

    blind_rows: list[dict[str, Any]] = []
    private_rows: list[dict[str, Any]] = []

    seen_raw_pairs: set[tuple[str, str]] = set()
    for i, pair in enumerate(pairs, start=1):
        pid = f"P{i:04d}"
        pair["pair_id"] = pid
        raw_key = tuple(sorted([pair["predicate_a"], pair["predicate_b"]]))
        if raw_key in seen_raw_pairs:
            raise SystemExit(f"Duplicate raw predicate pair generated: {raw_key}")
        seen_raw_pairs.add(raw_key)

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

    if len(blind_rows) != requested_fused + requested_nonfused:
        raise SystemExit("Final blind pair count mismatch.")

    # Blinding check: no private/system metadata in annotator columns.
    forbidden = {
        "system_pair_type", "selection_method", "norm_key_a", "norm_key_b",
        "canonical_id_a", "canonical_id_b", "canonical_name_a", "canonical_name_b",
        "direction_a", "direction_b", "definition_cosine_similarity"
    }
    if forbidden & set(BLIND_FIELDS):
        raise SystemExit("Blind schema leaks private fields.")

    output_dir.mkdir(parents=True, exist_ok=True)
    blind_dir = output_dir / "blind"
    private_dir = output_dir / "private"
    blind_dir.mkdir(exist_ok=True)
    private_dir.mkdir(exist_ok=True)

    master_path = blind_dir / "step6_blind_300.csv"
    a_path = blind_dir / "annotator_A.csv"
    b_path = blind_dir / "annotator_B.csv"
    write_csv(master_path, blind_rows, BLIND_FIELDS)
    write_csv(a_path, blind_rows, BLIND_FIELDS)
    write_csv(b_path, blind_rows, BLIND_FIELDS)
    (blind_dir / "ANNOTATION_INSTRUCTIONS.txt").write_text(
        annotation_instructions(),
        encoding="utf-8",
    )

    key_path = private_dir / "step6_system_key_PRIVATE.csv"
    write_csv(key_path, private_rows, PRIVATE_FIELDS)

    create_annotator_zip(output_dir / "annotator_A_package.zip", a_path)
    create_annotator_zip(output_dir / "annotator_B_package.zip", b_path)

    nonfused_sims = [
        float(r["definition_cosine_similarity"])
        for r in private_rows
        if r["system_pair_type"] == "NEAR_NONFUSED"
    ]
    fused_sims = [
        float(r["definition_cosine_similarity"])
        for r in private_rows
        if r["system_pair_type"] == "FUSED"
    ]

    metrics = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "complete": True,
        "seed": seed,
        "sample": {
            "total_pairs": len(blind_rows),
            "fused_pairs": sum(r["system_pair_type"] == "FUSED" for r in private_rows),
            "near_nonfused_pairs": sum(r["system_pair_type"] == "NEAR_NONFUSED" for r in private_rows),
            "orientation_flips": flipped,
        },
        "candidate_pools": {
            "same_canonical_distinct_norm_key_pairs": len(fused_candidates),
            "different_canonical_definition_pairs": len(nonfused_candidates),
        },
        "selection": {
            "fused": "uniform random sample over pairs of distinct head norm_keys assigned to the same validated canonical_id",
            "near_nonfused": "top cosine-similarity pairs of head definitions assigned to different validated canonical_ids",
            "representative_raw": "highest-assertion raw predicate with available source evidence for each selected norm_key",
            "source_evidence": "first non-empty predicate_counts source example for the representative raw predicate",
            "final_order": "seeded shuffle",
            "pair_orientation": "seeded random left/right flip",
        },
        "definition_similarity": {
            "fused": {
                "min": min(fused_sims),
                "median": statistics.median(fused_sims),
                "max": max(fused_sims),
            },
            "near_nonfused": {
                "min": min(nonfused_sims),
                "p25": percentile(nonfused_sims, 0.25),
                "median": statistics.median(nonfused_sims),
                "p75": percentile(nonfused_sims, 0.75),
                "max": max(nonfused_sims),
            },
        },
        "blindness": {
            "annotator_fields": BLIND_FIELDS,
            "contains_system_pair_type": False,
            "contains_norm_keys": False,
            "contains_canonical_ids": False,
            "contains_similarity": False,
            "private_key_separate": True,
        },
        "inputs": {
            "definitions": str(definitions_path),
            "mapping": str(mapping_path),
            "predicate_counts": str(counts_path),
            "embeddings": str(embeddings_path),
            "embedding_manifest": str(manifest_path),
        },
    }
    (output_dir / "metrics_step6.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    run_config = {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "seed": seed,
        "fused_pairs": requested_fused,
        "near_nonfused_pairs": requested_nonfused,
        "output_dir": str(output_dir),
        "send_to_annotators_only": [
            str(output_dir / "annotator_A_package.zip"),
            str(output_dir / "annotator_B_package.zip"),
        ],
        "never_send_to_annotators": str(key_path),
    }
    (output_dir / "run_config.json").write_text(
        json.dumps(run_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        "RESULT | "
        f"pairs={len(blind_rows)} | fused={requested_fused} | "
        f"near_nonfused={requested_nonfused} | flips={flipped} | "
        f"unique_raw_pairs={len(seen_raw_pairs)}"
    )
    print(
        "NONFUSED SIMILARITY | "
        f"min={min(nonfused_sims):.6f} | median={statistics.median(nonfused_sims):.6f} | "
        f"max={max(nonfused_sims):.6f}"
    )
    print(f"RESULTS: {output_dir.resolve()}")
    print("SEND ONLY: annotator_A_package.zip / annotator_B_package.zip")
    print(f"PRIVATE: {key_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
