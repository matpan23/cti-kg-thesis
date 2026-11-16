"""Week 4b STEP 6–9: full candidate clustering runner + definition queue.

Runs the ALREADY INSTALLED week4b_clustering_candidates.py with frozen
STEP11H leaf3/pca24 configuration, one universe at a time. Generates
provisional clusters only. No Azure/API, no Gold or Neo4j modifications.

From project root:
    python src/week4b_full_candidates_v1.py --check-only
    python src/week4b_full_candidates_v1.py --run-entity
    python src/week4b_full_candidates_v1.py --run-event
    python src/week4b_full_candidates_v1.py --prepare-definitions
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import week4b_clustering_candidates as base

VERSION = 'week4b_full_candidates_leaf3_pca24_v1'
OUT = Path('outputs/week4/week4b/week4b-clustering-candidates-v1/full')
QUEUE = Path('outputs/week4/week4b/week4b-canonicalization-workspace-v1')
CONFIG = Path('configs/week4b_full_candidates_v1.json')
UNIVERSES = ('entity_relations', 'event_arguments')
PARAMS = {'min_cluster_size': 3, 'min_samples': 3, 'pca_dims': 24,
          'min_cosine_centroids': 0.995, 'seed': 20261108}
FIELDS = [
    'universe', 'candidate_group_id', 'assertion_kind', 'members',
    'sample_representative', 'sample_outliers', 'member_cosine_min',
    'member_cosine_median', 'hdbscan_subclusters', 'definition_status',
    'canonical_name_proposal', 'definition_proposal', 'semantic_split_required',
    'notes',
]


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def root() -> Path:
    p = Path.cwd().resolve()
    if not (p / 'src/week4b_clustering_candidates.py').is_file():
        raise ValueError('Esegui dalla root del progetto: manca src/week4b_clustering_candidates.py')
    return p


def config_read(p: Path) -> dict:
    obj = json.loads(p.read_text(encoding='utf-8'))
    if obj.get('version') != VERSION or obj.get('parameters') != PARAMS or obj.get('universes') != list(UNIVERSES):
        raise ValueError('Config modificata/incompatibile: non eseguire il full.')
    return obj


def rows_csv(p: Path):
    with p.open('r', encoding='utf-8-sig', newline='') as f:
        r = csv.DictReader(f)
        if not r.fieldnames:
            raise ValueError(f'CSV privo di intestazione: {p}')
        for row in r:
            if None in row:
                raise ValueError(f'CSV con righe malformate: {p}')
            yield row


def verify_output(root_dir: Path, universe: str, *, read_assignment: bool = True) -> tuple[dict, list[dict]]:
    """Verify hashes, exact candidate config, raw row coverage and group sizes."""
    directory = root_dir / OUT / universe
    p = directory / 'manifest.json'
    if not p.is_file():
        raise ValueError(f'{universe}: manca il manifest full ({p}). Esegui --run-{ "entity" if universe == "entity_relations" else "event" }.')
    mani = json.loads(p.read_text(encoding='utf-8'))
    c = mani.get('config', {})
    for k, val in {
        'stage': base.VERSION, 'universe': universe, 'mode': 'full',
        'seed': PARAMS['seed'], 'selected_rows': base.EXPECTED[universe],
        'min_cluster_size': PARAMS['min_cluster_size'],
        'min_samples': PARAMS['min_samples'], 'pca_dims': PARAMS['pca_dims'],
        'minimum_agglomerative_cosine': PARAMS['min_cosine_centroids'],
        'hdbscan_cluster_selection_method': 'leaf',
        'agglomerative_linkage': 'complete',
    }.items():
        if c.get(k) != val:
            raise ValueError(f'{universe}: manifest non conforme, campo {k}: {c.get(k)!r} != {val!r}')
    hashes = mani.get('output_sha256', {})
    required = {'candidate_assignments.csv', 'candidate_review_queue.csv', 'statistics.json'}
    if set(hashes) != required:
        raise ValueError(f'{universe}: output hash incompleti')
    for fname, digest in hashes.items():
        fp = directory / fname
        if not fp.is_file() or sha(fp) != digest:
            raise ValueError(f'{universe}: SHA256 invalido per {fname}; STOP')
    stats = json.loads((directory / 'statistics.json').read_text(encoding='utf-8'))
    if stats.get('selected_rows') != base.EXPECTED[universe]:
        raise ValueError(f'{universe}: numero righe statistics errato')
    groups = list(rows_csv(directory / 'candidate_review_queue.csv'))
    group_ids = set()
    sizes = {}
    for g in groups:
        if g.get('universe') != universe or not g.get('candidate_group_id'):
            raise ValueError(f'{universe}: gruppo senza identificazione corretta')
        gid = g['candidate_group_id']
        if gid in group_ids:
            raise ValueError(f'{universe}: gruppo duplicato {gid}')
        group_ids.add(gid)
        sizes[gid] = int(g['members'])
    if len(groups) != stats.get('candidate_groups_for_review'):
        raise ValueError(f'{universe}: numero gruppi non corrispondente')
    if read_assignment:
        counts = Counter()
        seen = set()
        n = 0
        for a in rows_csv(directory / 'candidate_assignments.csv'):
            if a.get('universe') != universe:
                raise ValueError(f'{universe}: universo incongruente nelle assegnazioni')
            idx = a.get('source_embedding_index')
            mid = a.get('embedding_request_id')
            if not mid or not idx or not idx.isdigit():
                raise ValueError(f'{universe}: riga di assegnazione malformata')
            index = int(idx)
            if index < 0 or index >= base.EXPECTED[universe] or index in seen:
                raise ValueError(f'{universe}: indice non valido/duplicato {index}')
            seen.add(index)
            gid = a.get('candidate_group_id', '')
            if gid:
                if gid not in group_ids:
                    raise ValueError(f'{universe}: gruppo sconosciuto in assegnazione {gid}')
                counts[gid] += 1
            n += 1
        if n != base.EXPECTED[universe] or len(seen) != n:
            raise ValueError(f'{universe}: assegnazioni incomplete ({n})')
        if dict(counts) != sizes:
            raise ValueError(f'{universe}: dimensioni gruppi/assegnazioni discordanti')
        if sum(counts.values()) != stats.get('rows_in_candidate_groups'):
            raise ValueError(f'{universe}: conteggio degli assegnati discordante')
    return stats, groups


def write_queue(root_dir: Path) -> tuple[Path, dict]:
    """Atomic, no-overwrite preparation for STEP 9; no LLM calls."""
    results = {}
    combined = []
    hashes = {}
    for u in UNIVERSES:
        stats, groups = verify_output(root_dir, u)
        results[u] = stats
        path = root_dir / OUT / u / 'manifest.json'
        hashes[u] = sha(path)
        for g in groups:
            combined.append({
                'universe': u,
                'candidate_group_id': g['candidate_group_id'],
                'assertion_kind': g['assertion_kind'],
                'members': g['members'],
                'sample_representative': g['sample_representative'],
                'sample_outliers': g['sample_outliers'],
                'member_cosine_min': g['member_cosine_min'],
                'member_cosine_median': g['member_cosine_median'],
                'hdbscan_subclusters': g['hdbscan_subclusters'],
                'definition_status': 'PENDING',
                'canonical_name_proposal': '',
                'definition_proposal': '',
                'semantic_split_required': '',
                'notes': '',
            })
    combined.sort(key=lambda r: (r['universe'], -int(r['members']), r['candidate_group_id']))
    target = root_dir / QUEUE
    if target.exists():
        raise ValueError(f'Workspace {target} esistente. Non sovrascrivo file con eventuali annotazioni. Esamina e conserva il workspace.')
    target.mkdir(parents=True, exist_ok=False)
    out = target / 'candidate_definition_queue.csv'
    with out.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(combined)
    total = sum(base.EXPECTED.values())
    assigned = sum(int(s['rows_in_candidate_groups']) for s in results.values())
    counts = len(combined)
    statistics = {
        'universe_statistics': {u:{'total':base.EXPECTED[u],
                   'groups':int(results[u]['candidate_groups_for_review']),
                   'assigned':int(results[u]['rows_in_candidate_groups']),
                   'noise':int(results[u]['noise_or_unassigned_rows'])} for u in UNIVERSES},
        'total_embedding_requests': total,
        'total_candidate_groups': counts,
        'total_assigned': assigned,
        'total_noise': total - assigned,
        'candidate_assignment_coverage': round(assigned/total, 6),
        'notes': ['Gruppi non canonici, naming da verificare',
                  'Non calcolare il compression ratio canonico usando il numero dei candidati',
                  'No provenance certificata su tutti i raw predicates',
                  'Il Gold Standard della Week4a rimane separato'],
    }
    summary = target/'step06_09_full_candidates_summary.json'
    summary.write_text(json.dumps(statistics, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    manifest = {
        'version': VERSION, 'config_sha256': sha(root_dir/CONFIG),
        'source_full_manifest_sha256': hashes,
        'outputs_sha256': {out.name: sha(out), summary.name: sha(summary)},
        'status': 'STEP6/7/8 candidate discovery complete; STEP9 definition queue PREPARED ONLY',
        'no_canonical_merge': True,
    }
    (target/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n', encoding='utf-8')
    return target, statistics


def main(argv=None):
    parser = argparse.ArgumentParser(description='Week 4b: full candidate clustering at frozen leaf3/PCA24')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true')
    mode.add_argument('--run-entity', action='store_true')
    mode.add_argument('--run-event', action='store_true')
    mode.add_argument('--prepare-definitions', action='store_true')
    args = parser.parse_args(argv)
    r = root()
    config_read(r/CONFIG)
    if args.check_only:
        for u in UNIVERSES:
            base.validate_source(r, u, load_records=False)
        print('PREFLIGHT PASS: 33.044 vettori registrati; file STEP10 SHA validati, nessun Azure, nessuna scrittura.')
        return
    if args.run_entity or args.run_event:
        u = 'entity_relations' if args.run_entity else 'event_arguments'
        print(f'FULL CANDIDATE {u}: leaf3 / min_samples3 / PCA24 / complete-linkage centroidi 0.995',flush=True)
        base.main(['--full','--universe',u,
                   '--min-cluster-size',str(PARAMS['min_cluster_size']),
                   '--min-samples',str(PARAMS['min_samples']),
                   '--pca-dims',str(PARAMS['pca_dims']),
                   '--min-cosine',str(PARAMS['min_cosine_centroids'])])
        stats, groups = verify_output(r,u)
        print(f'VALIDATION PASS {u}: {len(groups)} gruppi candidati; '
              f"assegnati={stats['rows_in_candidate_groups']}; noise={stats['noise_or_unassigned_rows']}")
        print('STOP: solo candidati, nessun predicato canonico approvato.')
        return
    target, stats = write_queue(r)
    print('QUEUE PASS: output completo verificato, definizioni ancora da produrre.')
    print(f"GRUPPI CANDIDATI: {stats['total_candidate_groups']} | copertura candidata: {stats['candidate_assignment_coverage']:.1%} | noise: {stats['total_noise']}")
    print(f'OUTPUT: {target}')
    print('STOP: prima del mapping raw→canonical serve STEP9 LLM naming/definition + controllo over-merge.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, MemoryError) as error:
        print(f'ERRORE: {error}',file=sys.stderr)
        sys.exit(2)
