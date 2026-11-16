"""STEP 11G — Calibrazione OFFLINE della coesione interna dei gruppi prioritari.

Non ricalcola gli embedding, non modifica le assegnazioni HDBSCAN originali,
non esegue merge, non usa Azure. Richiede i checkpoint esistenti sul PC.

python src/week4b_step11g_offline_calibration.py --check-only
python src/week4b_step11g_offline_calibration.py --analyze
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
import yaml

REVIEW = Path('outputs/week4/week4b/week4b-semantic-review-v1/review_members.csv')
JUDGEMENTS = Path('outputs/week4/week4b/week4b-llm-assisted-review-v2/llm_member_assessments.csv')
DEFINITIONS = Path('outputs/week4/week4b/week4b-llm-assisted-review-v2/llm_cluster_definitions.csv')
STEP10 = Path('outputs/week4/week4b/week4b-embedding-full-v1')
INPUT = Path('outputs/week4/week4b/week4b-embedding-input-v1')
OUTPUT = Path('outputs/week4/week4b/week4b-cluster-calibration-v1')
CONFIG = Path('configs/week4b_step11g_offline_calibration_v1.yaml')
EXPECTED_ALL = {'entity_relations': 12689, 'event_arguments': 20355}
VALID = {'EQUIVALENT', 'DIFFERENT', 'INVERSE', 'UNCERTAIN'}


def root_dir() -> Path:
    for root in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if all((root / p).is_file() for p in (REVIEW, JUDGEMENTS, DEFINITIONS)):
            return root.resolve()
    raise ValueError('Root o file review/LLM mancanti. Esegui dalla root del progetto.')


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding='utf-8-sig', newline='') as f:
        rd = csv.DictReader(f)
        if not rd.fieldnames:
            raise ValueError(f'CSV senza intestazione: {path}')
        rows = list(rd)
        if any(None in r for r in rows):
            raise ValueError(f'CSV con numero colonne irregolare: {path}')
        return rows


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def clean(t: str) -> str:
    return ' '.join(str(t).split())


def csv_safe(t: object) -> str:
    s = str(t)
    if s.startswith(('=', '+', '-', '@')):
        return "'" + s
    return s


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        wr = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
        wr.writeheader()
        for r in rows:
            wr.writerow({k: csv_safe(r.get(k, '')) for k in columns})


def source_paths(u: str) -> tuple[Path, Path, Path, Path]:
    return (STEP10 / f'embeddings_{u}_v1.npz',
            STEP10 / f'embedding_metadata_{u}_v1.csv',
            STEP10 / f'manifest_{u}_v1.json',
            INPUT / f'embedding_requests_{u}_v1.csv')


def load_configuration(path: Path) -> dict:
    with path.open(encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict) or cfg.get('version') != 'step11g_v1':
        raise ValueError('Config non valida o versione incompatibile')
    values = cfg.get('member_cosine_thresholds')
    if not isinstance(values, list) or not (2 <= len(values) <= 10):
        raise ValueError('Sono necessarie 2–10 soglie')
    tt = [float(v) for v in values]
    if any(not 0.0 < v < 1.0 for v in tt) or tt != sorted(set(tt)):
        raise ValueError('Soglie non ordinate, duplicate o fuori intervallo (0,1)')
    return {'version': cfg['version'], 'seed': int(cfg.get('seed', 20261110)),
            'member_cosine_thresholds': tt,
            'scope': cfg.get('scope', 'priority15'),
            'method': cfg.get('method', 'cosine_complete_linkage')}


def key(r: dict) -> tuple[str, str]:
    return (r['universe'], r['embedding_request_id'])


def verify_tables(review: list[dict], assessments: list[dict], definitions: list[dict]):
    nkeys = set()
    members = {}
    for r in review:
        required = ('universe', 'candidate_group_id', 'embedding_request_id',
                    'embedding_text', 'source_embedding_index', 'group_representative')
        if any(not r.get(c) for c in required):
            raise ValueError(f'Membro incompleto: {r}')
        k = key(r)
        if k in nkeys:
            raise ValueError('Duplicazione review_members: ' + str(k))
        nkeys.add(k)
        members[k] = r
    if len(review) != 538:
        raise ValueError(f'Sono attesi 538 membri pilot; trovati {len(review)}')
    if len({(x['universe'], x['candidate_group_id']) for x in review}) != 49:
        raise ValueError('Attesi 49 gruppi distinti nel pilot')

    judged = {}
    for r in assessments:
        k = key(r)
        if k in judged or k not in members:
            raise ValueError('Giudizio duplicato o senza membro: ' + str(k))
        original = members[k]
        if (original['candidate_group_id'] != r.get('candidate_group_id') or
            clean(original['embedding_text']) != clean(r.get('embedding_text', '')) or
            clean(original['group_representative']) != clean(r.get('group_representative', ''))):
            raise ValueError('Mismatch fra review e assessment: ' + str(k))
        if r.get('judgement') not in VALID or r.get('provenance_certified') != 'NO' or r.get('evaluation_scope') != 'PREDICATE_ONLY':
            raise ValueError('Decisione non valida o provenance impropriamente certificata: ' + str(k))
        judged[k] = r
    if len(judged) != 261:
        raise ValueError(f'Attese 261 valutazioni prioritarie; trovate {len(judged)}')
    groups = defaultdict(list)
    for r in assessments:
        groups[(r['universe'], r['candidate_group_id'])].append(r)
    if len(groups) != 15:
        raise ValueError(f'Attesi 15 gruppi prioritari, trovati {len(groups)}')
    defined = set()
    for d in definitions:
        k = (d['universe'], d['candidate_group_id'])
        if k in defined or k not in groups:
            raise ValueError('Definizione duplicata o senza gruppo: ' + str(k))
        if d.get('cluster_flag') != 'SPLIT_REQUIRED' or d.get('provenance_certified') != 'NO':
            raise ValueError('Definizione con flag inatteso: ' + str(k))
        if int(d['members']) != len(groups[k]):
            raise ValueError('Dimensione gruppo non coerente: ' + str(k))
        defined.add(k)
    if len(defined) != 15:
        raise ValueError('Attese 15 definizioni')
    for gk, m in groups.items():
        reps = [r for r in m if clean(r['embedding_text']) == clean(r['group_representative'])]
        if len(reps) != 1:
            raise ValueError('Manca o è ambiguo il self-match nel gruppo ' + str(gk))
        if reps[0]['judgement'] != 'EQUIVALENT':
            raise ValueError('Il self-match non è EQUIVALENT: ' + str(gk))
    return members, judged, groups


def check_step10(root: Path, universe: str, *, strict_expected: bool = True) -> tuple[Path, list[dict], dict]:
    matrix, metap, manifestp, inputp = source_paths(universe)
    for rel in (matrix, metap, manifestp, inputp):
        if not (root / rel).is_file():
            raise ValueError(f'File STEP 10 mancante: {rel}')
    mf = json.loads((root / manifestp).read_text(encoding='utf-8'))
    expected_count = EXPECTED_ALL[universe] if strict_expected else int(mf['total_vectors'])
    dimensions = int(mf['shape'][1])
    if (mf.get('stage') != 'week4b_embedding_full_v1' or mf.get('total_vectors') != expected_count or
        mf.get('shape') != [expected_count, dimensions] or
        mf.get('config', {}).get('universe') != universe or
        mf.get('config', {}).get('embedding_source_column') != 'embedding_text'):
        raise ValueError('Manifest STEP10 incompatibile: ' + universe)
    # Verifica hash congelati su OGNI input prima di usarli.
    for p, field in ((matrix, 'matrix_sha256'), (metap, 'metadata_sha256'),
                     (inputp, 'input_frozen_csv_sha256')):
        if digest(root / p) != mf.get(field):
            raise ValueError(f'SHA256 non corrispondente: {p}')
    meta = read_csv(root / metap)
    if len(meta) != expected_count:
        raise ValueError(f'Metadati incompleti: {universe}')
    for pos, r in enumerate(meta):
        if r.get('embedding_index') != str(pos):
            raise ValueError('Metadati non sequenziali: ' + universe)
    return root / matrix, meta, mf


def verify_member_metadata(members: dict, metadata: dict[str, list[dict]]):
    for (u, rid), m in members.items():
        idx = int(m['source_embedding_index'])
        if idx < 0 or idx >= len(metadata[u]):
            raise ValueError('source_embedding_index fuori limite: ' + rid)
        original = metadata[u][idx]
        if original['embedding_request_id'] != rid:
            raise ValueError('ID embedding mismatch: ' + rid)
        if clean(original['embedding_text']) != clean(m['embedding_text']):
            raise ValueError('embedding_text differente dal manifest STEP10: ' + rid)


def strict_subclusters(vectors: np.ndarray, threshold: float) -> tuple[list[int], np.ndarray]:
    """Complete linkage su distanza 1-cosine; labels deterministici per ordine input.

    Per ogni sottogruppo con due membri, tutte le coppie hanno coseno >= soglia
    (a tolleranza numerica), a differenza di un taglio sul centroide.
    """
    n = len(vectors)
    if n < 1:
        return [], np.empty((0, 0), dtype=np.float64)
    x = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(x, axis=1)
    if not np.isfinite(x).all() or np.any(norms < 1e-12):
        raise ValueError('Embedding non finiti o degeneri')
    x = x / norms[:, None]
    sim = np.clip(x @ x.T, -1.0, 1.0)
    if n == 1:
        return [1], sim
    dist = np.maximum(0.0, 1.0 - sim)
    np.fill_diagonal(dist, 0.0)
    z = linkage(squareform(dist, checks=True), method='complete', optimal_ordering=False)
    raw = fcluster(z, t=max(0.0, 1.0 - threshold), criterion='distance')
    # relabel by earliest member index for reproducibility across scipy versions
    rename = {}
    labels = []
    for value in raw:
        label = int(value)
        if label not in rename:
            rename[label] = len(rename) + 1
        labels.append(rename[label])
    # Strong internal invariant: cluster diameter <= 1-threshold.
    by = defaultdict(list)
    for i, lab in enumerate(labels):
        by[lab].append(i)
    for indices in by.values():
        if len(indices) > 1:
            sub = sim[np.ix_(indices, indices)]
            if float(np.min(sub)) + 1e-8 < threshold:
                raise ValueError('Complete-linkage invariant violated')
    return labels, sim


def analyze_groups(groups: dict, members: dict, emb_by_scope: dict[str, np.ndarray], thresholds: list[float]):
    group_stats = []
    assignments = []
    sweep = []
    review_queue = []
    for gk, ar in sorted(groups.items()):
        u, gid = gk
        ar = sorted(ar, key=lambda x: x['embedding_request_id'])
        ix = [int(members[key(r)]['source_embedding_index']) for r in ar]
        vec = emb_by_scope[u][ix]
        reps = [i for i, r in enumerate(ar) if clean(r['embedding_text']) == clean(r['group_representative'])]
        if len(reps) != 1:
            raise ValueError('Representante non univoco in ' + str(gk))
        ri = reps[0]
        _, sims = strict_subclusters(vec, 0.01)
        off_diag = sims[np.triu_indices(len(ar), 1)]
        group_stats.append({
            'universe': u, 'candidate_group_id': gid, 'members': len(ar),
            'representative_request_id': ar[ri]['embedding_request_id'],
            'representative_text': ar[ri]['group_representative'],
            'original_pairwise_cosine_min': round(float(np.min(off_diag)), 6),
            'original_pairwise_cosine_median': round(float(np.median(off_diag)), 6),
            'original_pairwise_cosine_max': round(float(np.max(off_diag)), 6),
            'llm_different': sum(r['judgement'] == 'DIFFERENT' for r in ar),
            'llm_nonidentical_equivalent': sum(r['judgement'] == 'EQUIVALENT' and i != ri for i, r in enumerate(ar)),
            'llm_inverse': sum(r['judgement'] == 'INVERSE' for r in ar),
            'llm_uncertain': sum(r['judgement'] == 'UNCERTAIN' for r in ar),
            'provenance_certified': 'NO',
        })
        for i, a in enumerate(ar):
            if i != ri and a['judgement'] in ('EQUIVALENT', 'INVERSE', 'UNCERTAIN'):
                review_queue.append({
                    'universe': u, 'candidate_group_id': gid,
                    'embedding_request_id': a['embedding_request_id'],
                    'representative': a['group_representative'],
                    'embedding_text': a['embedding_text'],
                    'llm_judgement': a['judgement'],
                    'cosine_to_representative': round(float(sims[i, ri]), 6),
                    'reason': a.get('reason', ''),
                    'review_status': 'NEEDS_MANUAL_REVIEW',
                    'provenance_certified': 'NO',
                })
        for t in thresholds:
            labs, _ = strict_subclusters(vec, t)
            sizes = Counter(labs)
            rep_lab = labs[ri]
            differ_together = sum(a['judgement'] == 'DIFFERENT' and labs[i] == rep_lab for i, a in enumerate(ar))
            equiv_nonid_together = sum(a['judgement'] == 'EQUIVALENT' and i != ri and labs[i] == rep_lab for i, a in enumerate(ar))
            original_pairs = len(ar) * (len(ar) - 1) // 2
            retained_pairs = sum(v * (v - 1) // 2 for v in sizes.values())
            sweep.append({
                'universe': u, 'candidate_group_id': gid,
                'member_cosine_threshold': t, 'original_members': len(ar),
                'subclusters': len(sizes), 'singletons': sum(v == 1 for v in sizes.values()),
                'original_member_pairs': original_pairs,
                'retained_member_pairs': retained_pairs,
                'llm_different_to_rep_still_together': differ_together,
                'llm_nonidentical_equivalent_to_rep_still_together': equiv_nonid_together,
                'note': 'diagnostica, NO precision/recall, non Gold',
            })
            for i, a in enumerate(ar):
                assignments.append({
                    'universe': u, 'candidate_group_id': gid,
                    'embedding_request_id': a['embedding_request_id'],
                    'embedding_text': a['embedding_text'],
                    'source_embedding_index': ix[i],
                    'member_cosine_threshold': t,
                    'proposed_subcluster_id': f'{u}-{gid}-T{int(round(t*1000)):04d}-S{labs[i]:03d}',
                    'is_singleton': 'YES' if sizes[labs[i]] == 1 else 'NO',
                    'original_representative': a['group_representative'],
                    'llm_judgement_to_original_representative': a['judgement'],
                    'provenance_certified': 'NO',
                    'canonical_merge_authorized': 'NO',
                })
    return group_stats, sweep, assignments, review_queue


def summarise_thresholds(sweep: list[dict], thresholds: list[float]) -> list[dict]:
    result = []
    for t in thresholds:
        rows = [r for r in sweep if abs(r['member_cosine_threshold'] - t) < 1e-12]
        if len(rows) != 15:
            raise ValueError('Sweep incompleto su 15 gruppi')
        orig = sum(r['original_member_pairs'] for r in rows)
        kept = sum(r['retained_member_pairs'] for r in rows)
        result.append({
            'member_cosine_threshold': t,
            'priority_groups_original': 15,
            'subgroups_proposed': sum(r['subclusters'] for r in rows),
            'singleton_subgroups': sum(r['singletons'] for r in rows),
            'original_pairs': orig, 'retained_pairs': kept,
            'pair_retention_share': round(kept / orig, 6) if orig else 0,
            'llm_different_to_rep_still_together': sum(r['llm_different_to_rep_still_together'] for r in rows),
            'llm_nonidentical_equivalent_to_rep_still_together': sum(r['llm_nonidentical_equivalent_to_rep_still_together'] for r in rows),
            'interpretation': 'proxy diagnostici basati su giudizi LLM, NON accuratezza o precisione',
        })
    return result


def report_text(cfg, summary, group_stats, review_queue) -> str:
    lines = [
        '# Week 4b — STEP 11G: calibrazione offline dei gruppi prioritari', '',
        '**Esplorazione diagnostica, non ground truth.** Nessun nuovo embedding, Azure o merge.', '',
        '## Input', '',
        '- 538 membri nel pilot HDBSCAN; 49 gruppi originali.',
        '- 261 valutazioni LLM v2; 15 gruppi prioritari (tutti marcati SPLIT_REQUIRED).',
        '- Matrici originali STEP10, validate tramite SHA-256 e metadati di riga.',
        '', '## Confronto fra soglie di similarità membro-membro (complete linkage)', '',
        '| Soglia | Sottogruppi | Singleton | Coppie conservate | DIFFERENT con rappresentante rimaste unite | EQUIVALENT non identiche rimaste unite |',
        '|---:|---:|---:|---:|---:|---:|',
    ]
    for r in summary:
        lines.append(f"| {r['member_cosine_threshold']:.2f} | {r['subgroups_proposed']} | "
                     f"{r['singleton_subgroups']} | {r['retained_pairs']}/{r['original_pairs']} | "
                     f"{r['llm_different_to_rep_still_together']} | "
                     f"{r['llm_nonidentical_equivalent_to_rep_still_together']} |")
    lines.extend([
        '', '## Interpretazione obbligatoria', '',
        '- Il clustering iniziale usa un threshold 0.97 **tra centroidi**, che NON garantisce similarità membro-membro 0.97.',
        '- Questo step è un **post-split** sperimentale di soli 15 gruppi, non una riesecuzione di HDBSCAN né un benchmark sul corpus.',
        '- I giudizi LLM v2 sono usati esclusivamente come sentinelle diagnostiche; non costituiscono ground truth.',
        '- `llm_different_to_rep_still_together` non è un false-merge rate misurato su gold.',
        '- I 12 EQUIVALENT non-identici richiedono ancora revisione semantica; conservarli non implica correttezza.',
        '- Più singleton non significa automaticamente migliore: può aumentare il rischio di under-merge.',
        '- I gruppi NON sono predicati canonici, e non si calcola il compression ratio finale.',
        '', '## Decisione successiva', '',
        'Confrontare le soglie, ispezionare gli esempi in `manual_review_queue.csv` e',
        'discutere la scelta di una configurazione **solo dopo un controllo qualitativo**.',
        'Il passo successivo sarà un pilot HDBSCAN/agglomerativo ricalibrato, mantenendo',
        'separati entity_relations ed event_arguments, senza toccare il Layer 1.',
        '', '## Tracciabilità', '',
        f"- Metodo: `{cfg['method']}`.",
        f"- Seed documentato: `{cfg['seed']}` (nessuna componente randomizzata in questo post-split).",
        f"- Gruppi analizzati: {len(group_stats)}.",
        f"- Casi non identici EQUIVALENT/INVERSE/UNCERTAIN per revisione: {len(review_queue)}.",
    ])
    return '\n'.join(lines) + '\n'


def analyze(root: Path, cfg, members, groups, metadata, paths):
    out = root / OUTPUT
    inpaths = [root / REVIEW, root / JUDGEMENTS, root / DEFINITIONS, root / CONFIG]
    inpaths.extend(root / p for u in EXPECTED_ALL for p in source_paths(u))
    expected_sha = {str(p.relative_to(root)): digest(p) for p in inpaths}
    if out.exists():
        mf = out / 'manifest.json'
        if not mf.is_file():
            raise ValueError('Output 11G già presente ma senza manifest; non sovrascrivo.')
        old = json.loads(mf.read_text(encoding='utf-8'))
        if old.get('input_sha256') != expected_sha or old.get('configuration') != cfg:
            raise ValueError('Output 11G esistente con input/config diversi; non sovrascrivo.')
        for name, d in old['output_sha256'].items():
            if not (out / name).is_file() or digest(out / name) != d:
                raise ValueError('Output 11G modificati; non sovrascrivo: ' + name)
        print('ALREADY PASS: analisi 11G esistente con SHA256 coerenti; nessuna rielaborazione.')
        return

    vectors = {}
    for u in EXPECTED_ALL:
        mat = paths[u]
        print(f'LOAD {u}: matrice STEP10 validata... ', flush=True)
        with np.load(mat, allow_pickle=False) as npz:
            if npz.files != ['embeddings']:
                raise ValueError('NPZ inatteso, richiede una sola matrice embeddings: ' + u)
            e = npz['embeddings']
        if e.shape != (EXPECTED_ALL[u], 3072) or e.dtype != np.float32:
            raise ValueError('Forma/dtype embedding incompatibili con STEP10: ' + u)
        vectors[u] = e

    group_stats, sweep, assignments, review_queue = analyze_groups(groups, members, vectors, cfg['member_cosine_thresholds'])
    summary = summarise_thresholds(sweep, cfg['member_cosine_thresholds'])
    parent = out.parent
    parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix='.step11g-writing-', dir=parent))
    try:
        tab = [
            ('group_diagnostics.csv', group_stats, ['universe','candidate_group_id','members','representative_request_id','representative_text','original_pairwise_cosine_min','original_pairwise_cosine_median','original_pairwise_cosine_max','llm_different','llm_nonidentical_equivalent','llm_inverse','llm_uncertain','provenance_certified']),
            ('threshold_sweep_by_group.csv', sweep, ['universe','candidate_group_id','member_cosine_threshold','original_members','subclusters','singletons','original_member_pairs','retained_member_pairs','llm_different_to_rep_still_together','llm_nonidentical_equivalent_to_rep_still_together','note']),
            ('threshold_comparison.csv', summary, ['member_cosine_threshold','priority_groups_original','subgroups_proposed','singleton_subgroups','original_pairs','retained_pairs','pair_retention_share','llm_different_to_rep_still_together','llm_nonidentical_equivalent_to_rep_still_together','interpretation']),
            ('candidate_post_split_assignments.csv', assignments, ['universe','candidate_group_id','embedding_request_id','embedding_text','source_embedding_index','member_cosine_threshold','proposed_subcluster_id','is_singleton','original_representative','llm_judgement_to_original_representative','provenance_certified','canonical_merge_authorized']),
            ('manual_review_queue.csv', review_queue, ['universe','candidate_group_id','embedding_request_id','representative','embedding_text','llm_judgement','cosine_to_representative','reason','review_status','provenance_certified']),
        ]
        for name, data, columns in tab:
            write_csv(temp / name, data, columns)
        (temp / 'step11g_results.md').write_text(report_text(cfg, summary, group_stats, review_queue), encoding='utf-8')
        output_hashes = {p.name: digest(p) for p in temp.iterdir() if p.is_file()}
        manifest = {
            'version': 'step11g_v1', 'created_utc': datetime.now(timezone.utc).isoformat(),
            'configuration': cfg, 'input_sha256': expected_sha,
            'output_sha256': output_hashes, 'provenance_certified': False,
            'canonical_merge_authorized': False,
            'observations': {'priority_groups': 15, 'members': 261,
                             'comparisons': len(summary), 'review_queue': len(review_queue)},
        }
        (temp / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+'\n',encoding='utf-8')
        os.replace(temp, out)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    print(f'ANALYZE PASS: {len(group_stats)} gruppi | {len(assignments)} assegnazioni-soglia | {len(review_queue)} casi da ispezionare')
    for r in summary:
        print(f"  member-cosine={r['member_cosine_threshold']:.2f} | sottogruppi={r['subgroups_proposed']} | singleton={r['singleton_subgroups']} | coppie conservate={r['retained_pairs']}/{r['original_pairs']} | DIFFERENT-to-rep insieme={r['llm_different_to_rep_still_together']}")
    print('OUTPUT:', out)
    print('STOP: solo diagnostica offline sui 15 gruppi; no clustering full, no canonicalizzazione.')


def main():
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true')
    mode.add_argument('--analyze', action='store_true')
    args = p.parse_args()
    root = root_dir()
    cfg = load_configuration(root / CONFIG)
    if cfg['scope'] != 'priority15' or cfg['method'] != 'cosine_complete_linkage':
        raise ValueError('Questo step accetta esclusivamente priority15 / cosine_complete_linkage')
    review = read_csv(root / REVIEW)
    assessments = read_csv(root / JUDGEMENTS)
    definitions = read_csv(root / DEFINITIONS)
    members, judged, groups = verify_tables(review, assessments, definitions)
    print(f'INPUT PASS: pilot={len(review)} membri/49 gruppi | LLM v2={len(assessments)} membri/{len(groups)} gruppi | flags=15 SPLIT_REQUIRED')
    print('GIUDIZI:', dict(Counter(r['judgement'] for r in assessments)))
    print('EQUIVALENT non-identici:', sum(r['judgement']=='EQUIVALENT' and clean(r['embedding_text'])!=clean(r['group_representative']) for r in assessments))
    metadata = {}
    mats = {}
    for u in EXPECTED_ALL:
        mat, md, mf = check_step10(root, u)
        mats[u] = mat
        metadata[u] = md
        print(f'CHECK {u}: {len(md):,} metadati | SHA256 matrice/metadati/input PASS')
    verify_member_metadata(members, metadata)
    print('LINK PASS: 538/538 membri verificati tramite indice + embedding_request_id + embedding_text')
    if args.check_only:
        print('CHECK-ONLY PASS: nessun file scritto, zero Azure')
    else:
        analyze(root, cfg, members, groups, metadata, mats)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, MemoryError) as exc:
        raise SystemExit(f'ERRORE STEP11G: {exc}') from exc
