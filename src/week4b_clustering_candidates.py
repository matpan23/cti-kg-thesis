"""Week 4b STEP 11B: HDBSCAN + conservative complete-linkage proposal clusters.

Offline, provisional grouping ONLY. No canonical names, no merges in evidence graph,
no calls to LLM/Azure. Input source and gold set are never modified.

Commands from project root:
    python src/week4b_clustering_candidates.py --check-only
    python src/week4b_clustering_candidates.py --pilot
    python src/week4b_clustering_candidates.py --full   # ONLY after reviewing pilot

Python >= 3.10, numpy >= 1.26, scikit-learn >= 1.4.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.cluster import AgglomerativeClustering, HDBSCAN
from sklearn.decomposition import PCA
from sklearn.preprocessing import normalize

INPUT = Path('outputs/week4/week4b/week4b-embedding-input-v1')
STEP10 = Path('outputs/week4/week4b/week4b-embedding-full-v1')
OUT = Path('outputs/week4/week4b/week4b-clustering-candidates-v1')
EXPECTED = {'entity_relations': 12689, 'event_arguments': 20355}
DIMENSIONS = 3072
SEED = 20261108
VERSION = 'week4b_clustering_candidates_v1'
CSV_FIELDS = [
    'universe', 'source_embedding_index', 'embedding_request_id', 'assertion_kind',
    'embedding_text', 'hdbscan_cluster_id', 'candidate_group_id',
    'hdbscan_membership_probability', 'review_required',
]
SUMMARY_FIELDS = [
    'universe', 'candidate_group_id', 'assertion_kind', 'members',
    'hdbscan_subclusters', 'centroid_cosine_min', 'centroid_cosine_median',
    'member_cosine_min', 'member_cosine_median', 'sample_representative',
    'sample_outliers', 'review_required', 'review_status', 'review_notes'
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(2 ** 20), b''):
            h.update(block)
    return h.hexdigest()


def project_root() -> Path:
    for root in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (root / STEP10).is_dir():
            return root.resolve()
    raise ValueError('Directory STEP 10 non trovata. Esegui dalla root cti-kg-thesis-starter.')


def source_paths(root: Path, u: str):
    return (
        root / STEP10 / f'embeddings_{u}_v1.npz',
        root / STEP10 / f'embedding_metadata_{u}_v1.csv',
        root / STEP10 / f'manifest_{u}_v1.json',
        root / INPUT / f'embedding_requests_{u}_v1.csv',
    )


def validate_source(root: Path, u: str, load_records: bool):
    mat, meta, mani, inp = source_paths(root, u)
    for f in (mat, meta, mani, inp):
        if not f.is_file():
            raise ValueError(f'Input mancante: {f}')
    manifest = json.loads(mani.read_text(encoding='utf-8'))
    cfg = manifest.get('config', {})
    expected = EXPECTED[u]
    if (manifest.get('stage') != 'week4b_embedding_full_v1' or
        manifest.get('total_vectors') != expected or
        manifest.get('shape') != [expected, DIMENSIONS] or
        cfg.get('universe') != u or
        cfg.get('total_rows') != expected or
        cfg.get('dimensions') != DIMENSIONS or
        cfg.get('embedding_source_column') != 'embedding_text'):
        raise ValueError(f'{u}: manifest STEP10 incompatibile')
    hashes = {}
    for label, path, digest in (
        ('matrix', mat, manifest.get('matrix_sha256')),
        ('metadata', meta, manifest.get('metadata_sha256')),
        ('input', inp, manifest.get('input_frozen_csv_sha256')),
    ):
        got = sha256_file(path)
        if not digest or got != digest:
            raise ValueError(f'{u}: SHA256 {label} errato. NON procedere.')
        hashes[label] = got
    rows = [] if load_records else None
    count = 0
    ids = set()
    with meta.open('r', encoding='utf-8-sig', newline='') as f:
        rdr = csv.DictReader(f)
        required = {'embedding_index', 'embedding_request_id', 'embedding_text', 'assertion_kind'}
        if not required.issubset(rdr.fieldnames or []):
            raise ValueError(f'{u}: campi mancanti nel CSV metadati')
        for i, row in enumerate(rdr):
            if None in row or row['embedding_index'] != str(i):
                raise ValueError(f'{u}: metadati non sequenziali alla riga {i+2}')
            rid = row['embedding_request_id']
            if not rid or rid in ids or not (row['embedding_text'] or '').strip():
                raise ValueError(f'{u}: ID duplicato/vuoto o testo vuoto alla riga {i+2}')
            ids.add(rid)
            count += 1
            if rows is not None:
                rows.append(row)
    if count != expected:
        raise ValueError(f'{u}: attese {expected}, trovate {count} righe')
    print(f'CHECK {u}: {count:,} righe | SHA256 matrice/metadati/input OK', flush=True)
    return mat, rows, hashes


def select_indices(n: int, mode: str, pilot_size: int, u: str) -> np.ndarray:
    if mode == 'full':
        return np.arange(n, dtype=np.int64)
    rng = np.random.default_rng(SEED + (0 if u == 'entity_relations' else 1))
    return np.sort(rng.choice(n, size=min(pilot_size, n), replace=False)).astype(np.int64)


def reduce_features(normalized: np.ndarray, dimensions: int, seed: int) -> tuple[np.ndarray, dict]:
    n, d = normalized.shape
    k = min(dimensions, n - 1, d - 1)
    if k < 2:
        raise ValueError('Sono necessari almeno 3 vettori per il clustering')
    # Randomized PCA in float32, fixed seed, does NOT materialize NxN pairwise distances.
    model = PCA(n_components=k, svd_solver='randomized', random_state=seed,
                iterated_power=3)
    reduced = model.fit_transform(normalized).astype(np.float32, copy=False)
    reduced = normalize(reduced, norm='l2', copy=False)
    return reduced, {
        'pca_dimensions': k,
        'pca_explained_variance_ratio_sum': float(np.sum(model.explained_variance_ratio_)),
    }


def safe_csv(value: str, limit: int = 420) -> str:
    value = ' '.join(str(value).split())[:limit]
    return "'" + value if value.startswith(('=', '+', '-', '@')) else value


def compute_candidates(embedding: np.ndarray, rows: list[dict], original_idx: np.ndarray,
                       *, min_cluster_size: int = 5, min_samples: int = 4,
                       pca_dims: int = 24, min_cosine: float = 0.97, seed: int = SEED):
    """Returns row assignments, summary groups, counts. Arrays/memory per universe only.

    HDBSCAN is fit separately for each assertion_kind to prevent cross-kind grouping.
    Complete-linkage agglomeration is applied only to HDBSCAN centroids, never noise.
    Outputs are hypotheses requiring human review; no canonicalization occurs.
    """
    n = len(rows)
    if embedding.shape[0] != n or embedding.ndim != 2:
        raise ValueError('Matrice e metadati disallineati')
    if not np.isfinite(embedding).all() or np.any(np.linalg.norm(embedding, axis=1) < 1e-8):
        raise ValueError('Vettori non validi')
    vectors = normalize(embedding.astype(np.float32, copy=False), norm='l2', copy=True)
    reduced, pca_stats = reduce_features(vectors, pca_dims, seed)
    kinds = defaultdict(list)
    for i, row in enumerate(rows):
        kinds[row['assertion_kind']].append(i)
    assignments = np.full(n, -1, dtype=np.int32)
    probs = np.zeros(n, dtype=np.float32)
    proposed_ids: list[str] = [''] * n
    cluster_summaries = []
    review_pairs = []
    local_clusters = 0
    group_counter = 0
    for kind, member_indices in sorted(kinds.items()):
        loc = np.asarray(member_indices, dtype=np.int64)
        if len(loc) < min_cluster_size:
            continue
        alg = HDBSCAN(min_cluster_size=min_cluster_size,
                      min_samples=min_samples, cluster_selection_method='leaf',
                      algorithm='ball_tree', metric='euclidean',
                      leaf_size=80, n_jobs=1)
        labels = alg.fit_predict(reduced[loc])
        local_probs = getattr(alg, 'probabilities_', np.ones(len(loc), dtype=np.float32))
        by_label = defaultdict(list)
        for local_i, label in enumerate(labels):
            if label >= 0:
                pos = int(loc[local_i])
                by_label[int(label)].append(pos)
                probs[pos] = float(local_probs[local_i])
        if not by_label:
            continue
        hdb_to_pts = {}
        for label in sorted(by_label):
            local_clusters += 1
            hdbid = local_clusters
            group = np.array(sorted(by_label[label]), dtype=np.int64)
            assignments[group] = hdbid
            hdb_to_pts[hdbid] = group
        hdbids = sorted(hdb_to_pts)
        centroid = np.stack([normalize(vectors[hdb_to_pts[h]].mean(axis=0).reshape(1,-1))[0]
                             for h in hdbids])
        # Dynamic threshold derived from an observed subsample of centroid nearest similarities,
        # clamped conservatively. This does not impose a semantic ontology.
        if len(hdbids) < 2:
            groups = [hdbids]
            cosine_threshold = min_cosine
        else:
            sample = centroid[:min(len(centroid), 256)]
            sample_sims = sample @ centroid.T
            for j in range(len(sample)):
                sample_sims[j, j] = -1.0
            nearest = sample_sims.max(axis=1)
            suggested = float(np.quantile(nearest, 0.90))
            cosine_threshold = float(np.clip(max(min_cosine, suggested), min_cosine, 0.995))
            ag = AgglomerativeClustering(n_clusters=None, metric='cosine',
                    linkage='complete', distance_threshold=1.0 - cosine_threshold)
            agg_labels = ag.fit_predict(centroid)
            coalesced = defaultdict(list)
            for i, label in enumerate(agg_labels):
                coalesced[int(label)].append(hdbids[i])
            groups = list(coalesced.values())
            groups.sort(key=lambda g: min(int(original_idx[hdb_to_pts[h][0]]) for h in g))
        for subcluster_ids in groups:
            group_counter += 1
            gid = f'P{group_counter:06d}'
            all_pos = np.sort(np.concatenate([hdb_to_pts[h] for h in subcluster_ids]))
            for pos in all_pos:
                proposed_ids[int(pos)] = gid
            # Review diagnostics: clusters may be bad even if overall cosine is high.
            cen = normalize(vectors[all_pos].mean(axis=0).reshape(1, -1))[0]
            member_cos = vectors[all_pos] @ cen
            medoid_idx = int(all_pos[int(np.argmax(member_cos))])
            farthest = all_pos[np.argsort(member_cos)[:min(3, len(all_pos))]]
            cs = [centroid[hdbids.index(h)] for h in subcluster_ids]
            if len(cs) > 1:
                sims = np.asarray(cs) @ np.asarray(cs).T
                tri = sims[np.triu_indices(len(cs), 1)]
                min_csim = float(np.min(tri))
                med_csim = float(np.median(tri))
            else:
                min_csim = 1.0
                med_csim = 1.0
            record = {
                'candidate_group_id': gid,
                'assertion_kind': kind,
                'members': len(all_pos),
                'hdbscan_subclusters': len(subcluster_ids),
                'centroid_cosine_min': round(min_csim, 6),
                'centroid_cosine_median': round(med_csim, 6),
                'member_cosine_min': round(float(np.min(member_cos)), 6),
                'member_cosine_median': round(float(np.median(member_cos)), 6),
                'sample_representative': safe_csv(rows[medoid_idx]['embedding_text']),
                'sample_outliers': ' || '.join(safe_csv(rows[int(i)]['embedding_text']) for i in farthest),
                'review_required': 'YES',
                'review_status': 'PENDING',
                'review_notes': '',
            }
            cluster_summaries.append(record)
        review_pairs.append({'kind': kind, 'hdbscan_clusters': len(hdbids),
                             'agglo_candidate_groups': len(groups),
                             'agglomerative_cosine_threshold': round(cosine_threshold, 6)})
    assigned = int(sum(x != '' for x in proposed_ids))
    stats = {
        'selected_rows': n,
        'dimensions': embedding.shape[1],
        'assertion_kind_counts': dict(Counter(r['assertion_kind'] for r in rows)),
        'pca': pca_stats,
        'hdbscan_clusters': local_clusters,
        'candidate_groups_for_review': group_counter,
        'rows_in_candidate_groups': assigned,
        'noise_or_unassigned_rows': n - assigned,
        'noise_share': round((n - assigned) / n, 6),
        'per_assertion_kind': review_pairs,
        'warning': 'Clustering PROVVISORIO. Nessun predicato canonico assegnato. Necessaria revisione umana.',
    }
    assignment_rows = []
    for i, r in enumerate(rows):
        assignment_rows.append({
            'source_embedding_index': int(original_idx[i]),
            'embedding_request_id': r['embedding_request_id'],
            'assertion_kind': r['assertion_kind'],
            'embedding_text': safe_csv(r['embedding_text'], 2000),
            'hdbscan_cluster_id': int(assignments[i]),
            'candidate_group_id': proposed_ids[i],
            'hdbscan_membership_probability': round(float(probs[i]), 6),
            'review_required': 'YES' if proposed_ids[i] else 'NOISE',
        })
    cluster_summaries.sort(key=lambda z: (-z['members'], z['candidate_group_id']))
    return assignment_rows, cluster_summaries, stats


def atomic_csv(path: Path, fields: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.writing')
    with temp.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow(row)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def atomic_json(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.writing')
    with temp.open('w', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def verify_previous_output(outdir: Path, expected_config: dict):
    manifest_path = outdir / 'manifest.json'
    if not manifest_path.exists():
        raise ValueError(f'Output {outdir} esistente ma senza manifest. Non sovrascrivo.')
    obj = json.loads(manifest_path.read_text(encoding='utf-8'))
    if obj.get('config') != expected_config:
        raise ValueError(f'Output {outdir}: configurazione diversa. Non sovrascrivo.')
    for filename, digest in obj.get('output_sha256', {}).items():
        fp = outdir / filename
        if not fp.exists() or sha256_file(fp) != digest:
            raise ValueError(f'Output {outdir}: SHA256 non corrisponde per {filename}')
    if len(obj.get('output_sha256', {})) != 3:
        raise ValueError('Manifest senza i 3 output attesi')
    print(f'ALREADY PASS {outdir}: output gia verificato; nessuna elaborazione ripetuta', flush=True)


def run_universe(root: Path, u: str, mat: Path, rows: list[dict], hashes: dict, args):
    mode = 'full' if args.full else 'pilot'
    idx = select_indices(len(rows), mode, args.pilot_size, u)
    cfg = {
        'stage': VERSION,
        'universe': u,
        'mode': mode,
        'seed': SEED,
        'pilot_size': args.pilot_size if mode == 'pilot' else None,
        'selected_rows': int(len(idx)),
        'input_sha256': hashes,
        'sklearn_version': sklearn_version,
        'min_cluster_size': args.min_cluster_size,
        'min_samples': args.min_samples,
        'pca_dims': args.pca_dims,
        'minimum_agglomerative_cosine': args.min_cosine,
        'hdbscan_cluster_selection_method': 'leaf',
        'hdbscan_algorithm': 'ball_tree',
        'agglomerative_linkage': 'complete',
        'note': 'proposte, non predicati canonici',
    }
    outdir = root / OUT / mode / u
    if outdir.exists():
        verify_previous_output(outdir, cfg)
        return
    with np.load(mat, allow_pickle=False) as npz:
        if 'embeddings' not in npz.files:
            raise ValueError(f'{mat.name}: array embeddings non trovato')
        all_vectors = npz['embeddings']
    if all_vectors.shape != (EXPECTED[u], DIMENSIONS) or all_vectors.dtype != np.float32:
        raise ValueError(f'{u}: shape o dtype inatteso')
    chosen = all_vectors[idx]
    del all_vectors
    selected_rows = [rows[int(i)] for i in idx]
    print(f'CLUSTER {u} [{mode}]: {len(idx):,} vettori, PCA={args.pca_dims}, HDBSCAN...', flush=True)
    assign, summaries, stats = compute_candidates(
        chosen, selected_rows, idx, min_cluster_size=args.min_cluster_size,
        min_samples=args.min_samples, pca_dims=args.pca_dims,
        min_cosine=args.min_cosine, seed=SEED,
    )
    outdir.mkdir(parents=True, exist_ok=False)
    assignments_path = outdir / 'candidate_assignments.csv'
    clusters_path = outdir / 'candidate_review_queue.csv'
    stats_path = outdir / 'statistics.json'
    for rec in assign:
        rec['universe'] = u
    for rec in summaries:
        rec['universe'] = u
    atomic_csv(assignments_path, CSV_FIELDS, assign)
    atomic_csv(clusters_path, SUMMARY_FIELDS, summaries)
    atomic_json(stats_path, stats)
    output_hashes = {p.name: sha256_file(p) for p in (assignments_path, clusters_path, stats_path)}
    atomic_json(outdir / 'manifest.json', {
        'config': cfg,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'output_sha256': output_hashes,
        'interpretation': 'solo candidati, revisione umana obbligatoria, nessuna canonicalizzazione',
    })
    print(f"PASS {u}: {stats['hdbscan_clusters']} sottocluster HDBSCAN, "
          f"{stats['candidate_groups_for_review']} gruppi candidati, "
          f"{stats['noise_or_unassigned_rows']} rumore/non assegnati", flush=True)
    print(f'OUTPUT: {outdir}', flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Week 4b STEP 11B: proposte HDBSCAN + Agglomerativo')
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true', help='solo convalida, non scrive output')
    mode.add_argument('--pilot', action='store_true', help='campione deterministico, no Azure')
    mode.add_argument('--full', action='store_true', help='corpus intero, SOLO dopo revisione pilot')
    ap.add_argument('--universe', choices=['entity_relations', 'event_arguments', 'both'], default='both')
    ap.add_argument('--pilot-size', type=int, default=800)
    ap.add_argument('--pca-dims', type=int, default=24)
    ap.add_argument('--min-cluster-size', type=int, default=5)
    ap.add_argument('--min-samples', type=int, default=4)
    ap.add_argument('--min-cosine', type=float, default=0.97,
                    help='pavimento di similitudine coseno per merge SOLO tra centroidi')
    a = ap.parse_args(argv)
    if not (50 <= a.pilot_size <= 5000 and 2 <= a.pca_dims <= 128 and
            3 <= a.min_cluster_size <= 100 and
            2 <= a.min_samples <= a.min_cluster_size and
            0.90 <= a.min_cosine <= 0.999):
        ap.error('Parametri fuori dai limiti consentiti; controlla --help')
    root = project_root()
    universe_list = list(EXPECTED) if a.universe == 'both' else [a.universe]
    print(f'=== WEEK 4B STEP 11B | {"CHECK" if a.check_only else "FULL" if a.full else "PILOT"} ===', flush=True)
    for u in universe_list:
        mat, rows, hashes = validate_source(root, u, load_records=not a.check_only)
        if not a.check_only:
            run_universe(root, u, mat, rows, hashes, a)
    print(('CHECK-ONLY PASS: nessun output scritto.' if a.check_only else
           'STEP 11B PASS: candidati generati/verificati; NON sono predicati canonici.'), flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, MemoryError) as error:
        print(f'ERRORE STEP 11B: {error}', file=sys.stderr)
        sys.exit(2)
