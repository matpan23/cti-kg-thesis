"""Week 4b, STEP 11A: offline preflight for predicate-embedding clustering.

Run from project root (cti-kg-thesis-starter):
  python src/week4b_clustering_preflight.py --check-only
  python src/week4b_clustering_preflight.py

No API calls, no modifications to source, gold set, input or Step 10 artifacts.

Use sample nearest-neighbor pairs as examples to review, NOT as a ground truth.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
except ImportError as exc:
    raise SystemExit("Installa le dipendenze: python -m pip install -r requirements-week4b-clustering.txt") from exc

STEP10 = Path("outputs/week4/week4b/week4b-embedding-full-v1")
INPUT = Path("outputs/week4/week4b/week4b-embedding-input-v1")
OUTPUT = Path("outputs/week4/week4b/week4b-clustering-preflight-v1")
UNIVERSES = {"entity_relations": 12689, "event_arguments": 20355}
DIMENSIONS = 3072
SEED = 20261108


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def root_dir() -> Path:
    for root in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (root / STEP10).is_dir():
            return root.resolve()
    raise ValueError("Esegui dalla root cti-kg-thesis-starter; directory STEP 10 non trovata")


def paths(root: Path, universe: str) -> tuple[Path, Path, Path, Path]:
    return (
        root / STEP10 / f"embeddings_{universe}_v1.npz",
        root / STEP10 / f"embedding_metadata_{universe}_v1.csv",
        root / STEP10 / f"manifest_{universe}_v1.json",
        root / INPUT / f"embedding_requests_{universe}_v1.csv",
    )


def load_metadata(path: Path, expected: int, check_only: bool = False):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"embedding_index", "embedding_request_id", "embedding_text", "assertion_kind"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Colonne metadati mancanti: {sorted(required.difference(reader.fieldnames or []))}")
        records = [] if not check_only else None
        ids = set()
        for i, row in enumerate(reader):
            if None in row:
                raise ValueError(f"{path.name}: colonna imprevista alla riga {i + 2}")
            if row["embedding_index"] != str(i):
                raise ValueError(f"{path.name}: indice non sequenziale alla riga {i + 2}")
            request_id = row["embedding_request_id"]
            if not request_id or request_id in ids or not (row["embedding_text"] or "").strip():
                raise ValueError(f"{path.name}: ID duplicato/vuoto o testo vuoto alla riga {i + 2}")
            ids.add(request_id)
            if records is not None:
                records.append(row)
        if len(ids) != expected:
            raise ValueError(f"{path.name}: {len(ids)} righe, attese {expected}")
    return records


def check_universe(root: Path, universe: str, expected: int, check_only: bool):
    matrix_path, meta_path, manifest_path, csv_path = paths(root, universe)
    for p in (matrix_path, meta_path, manifest_path, csv_path):
        if not p.is_file():
            raise ValueError(f"File richiesto mancante: {p}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cfg = manifest.get("config", {})
    if (manifest.get("stage") != "week4b_embedding_full_v1"
            or manifest.get("total_vectors") != expected
            or manifest.get("shape") != [expected, DIMENSIONS]
            or cfg.get("universe") != universe
            or cfg.get("total_rows") != expected
            or cfg.get("dimensions") != DIMENSIONS
            or cfg.get("embedding_source_column") != "embedding_text"):
        raise ValueError(f"Manifest incompatibile per {universe}")
    for label, fp, hash_value in (
        ("matrice", matrix_path, manifest.get("matrix_sha256")),
        ("metadati", meta_path, manifest.get("metadata_sha256")),
        ("input", csv_path, manifest.get("input_frozen_csv_sha256")),
    ):
        actual = file_sha256(fp)
        if actual != hash_value:
            raise ValueError(f"SHA256 {label} non corrispondente per {universe}")
    records = load_metadata(meta_path, expected, check_only=check_only)
    print(f"CHECK {universe}: {expected:,} righe | SHA256 matrici/metadati/input OK")
    return matrix_path, records, manifest


def safe_spreadsheet(s: str) -> str:
    # Keep CSV samples legible but guard against formula execution if opened in Excel.
    s = " ".join(s.split())[:360]
    return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s


def analyze_universe(matrix_path: Path, records: list[dict], universe: str,
                     sample_anchors: int, sample_pool: int) -> tuple[dict, list[dict]]:
    with np.load(matrix_path, allow_pickle=False) as archive:
        if "embeddings" not in archive.files:
            raise ValueError(f"Campo 'embeddings' mancante in {matrix_path.name}")
        matrix = archive["embeddings"]
    n = len(records)
    if matrix.shape != (n, DIMENSIONS) or matrix.dtype != np.float32:
        raise ValueError(f"Shape/dtype non validi: {matrix.shape} / {matrix.dtype}")
    if not np.isfinite(matrix).all():
        raise ValueError(f"NaN/inf in {matrix_path.name}")
    norms = np.linalg.norm(matrix, axis=1)
    if np.any(norms < 1e-8):
        raise ValueError(f"Uno o piu' vettori nulli in {matrix_path.name}")

    kinds = Counter(r["assertion_kind"] for r in records)
    strings = Counter(r["embedding_text"].strip().casefold() for r in records)
    counts = Counter(strings.values())
    rng = np.random.default_rng(SEED + (0 if universe == "entity_relations" else 1))
    indices = rng.choice(n, size=min(sample_pool, n), replace=False)
    anchor_ids = indices[:min(sample_anchors, len(indices))]
    # Only a sample of pairs; we do NOT compute full N x N cosine matrix.
    pool = matrix[indices] / norms[indices, None]
    anchors = matrix[anchor_ids] / norms[anchor_ids, None]
    similarities = anchors @ pool.T
    index_lookup = {int(gidx): j for j, gidx in enumerate(indices)}
    top_pairs = []
    best_scores = []
    for ai, orig in enumerate(anchor_ids):
        sims = similarities[ai]
        sims[index_lookup[int(orig)]] = -np.inf
        max_candidates = min(3, len(indices) - 1)
        if max_candidates <= 0:
            continue
        top = np.argpartition(-sims, kth=max_candidates - 1)[:max_candidates]
        top = top[np.argsort(-sims[top])]
        best_scores.append(float(sims[top[0]]))
        for rank, ci in enumerate(top, start=1):
            other = int(indices[ci])
            top_pairs.append({
                "universe": universe,
                "anchor_embedding_index": int(orig),
                "anchor_request_id": records[int(orig)]["embedding_request_id"],
                "anchor_assertion_kind": records[int(orig)]["assertion_kind"],
                "anchor_embedding_text": safe_spreadsheet(records[int(orig)]["embedding_text"]),
                "candidate_rank": rank,
                "candidate_embedding_index": other,
                "candidate_request_id": records[other]["embedding_request_id"],
                "candidate_assertion_kind": records[other]["assertion_kind"],
                "candidate_embedding_text": safe_spreadsheet(records[other]["embedding_text"]),
                "sample_cosine_similarity": round(float(sims[ci]), 7),
                "review_note": "CAMPIONE: similarita' non prova equivalenza semantica",
            })
    stats = {
        "universe": universe,
        "vectors": n,
        "dimensions": DIMENSIONS,
        "dtype": str(matrix.dtype),
        "l2_norm_min": round(float(norms.min()), 8),
        "l2_norm_median": round(float(np.median(norms)), 8),
        "l2_norm_max": round(float(norms.max()), 8),
        "distinct_embedding_text_casefold": len(strings),
        "duplicate_text_rows_beyond_first": sum(v - 1 for v in strings.values()),
        "assertion_kind_counts": dict(kinds),
        "sample_seed": SEED,
        "sample_pool": len(indices),
        "sample_anchor_count": len(anchor_ids),
        "sample_best_cosine_min": round(min(best_scores), 7) if best_scores else None,
        "sample_best_cosine_median": round(float(np.median(best_scores)), 7) if best_scores else None,
        "sample_best_cosine_max": round(max(best_scores), 7) if best_scores else None,
        "warning": "Le similarita' sono solo diagnostiche e non costituiscono cluster o ground truth."
    }
    return stats, top_pairs


def atomic_write_json(path: Path, obj: dict) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(temp, path)


def atomic_write_csv(path: Path, rows: list[dict]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    fieldnames = [
        "universe", "anchor_embedding_index", "anchor_request_id", "anchor_assertion_kind",
        "anchor_embedding_text", "candidate_rank", "candidate_embedding_index",
        "candidate_request_id", "candidate_assertion_kind", "candidate_embedding_text",
        "sample_cosine_similarity", "review_note",
    ]
    with temp.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)


def main():
    p = argparse.ArgumentParser(description="Week 4b STEP 11A — preflight clustering offline")
    p.add_argument("--check-only", action="store_true", help="Verifica hash, manifest e metadati; NON scrive output")
    p.add_argument("--sample-anchors", type=int, default=64, help="Anchor random per universo (default 64)")
    p.add_argument("--sample-pool", type=int, default=512, help="Candidati random per universo (default 512)")
    args = p.parse_args()
    if not (1 <= args.sample_anchors <= args.sample_pool <= 2048):
        p.error("Richiesto 1 <= sample-anchors <= sample-pool <= 2048")
    root = root_dir()
    checked = []
    print("=== WEEK 4B — STEP 11A: CLUSTERING PREFLIGHT ===", flush=True)
    for universe, expected in UNIVERSES.items():
        checked.append((universe, *check_universe(root, universe, expected, args.check_only)))
    if args.check_only:
        print("CHECK-ONLY PASS: 2 universi validati, nessun output scritto, 0 chiamate Azure.", flush=True)
        return
    out = root / OUTPUT
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for universe, matrix_path, records, manifest in checked:
        stats, pairs = analyze_universe(matrix_path, records, universe, args.sample_anchors, args.sample_pool)
        stats["input_manifest_sha256"] = file_sha256(paths(root, universe)[2])
        atomic_write_json(out / f"preflight_stats_{universe}_v1.json", stats)
        atomic_write_csv(out / f"nearest_sample_{universe}_v1.csv", pairs)
        results[universe] = stats
        print(f"PASS {universe}: {stats['vectors']:,} x {DIMENSIONS}, {len(pairs)} vicini campionari; "+
              f"{stats['distinct_embedding_text_casefold']:,} testi distinti (casefold)", flush=True)
    atomic_write_json(out / "preflight_manifest_v1.json", {
        "stage": "week4b_clustering_preflight_v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_step": "week4b_embedding_full_v1",
        "uses_azure": False,
        "clustering_completed": False,
        "universes": results,
    })
    print(f"STEP 11A PASS: risultati in {out}. NON sono ancora cluster canonici.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as ex:
        print(f"ERRORE: {ex}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Interrotto. Nessun input modificato.", file=sys.stderr)
        sys.exit(130)
