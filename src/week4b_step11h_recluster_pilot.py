"""STEP 11H — ricalibrazione offline sullo STESSO pilot (800 righe/universo).

Richiede src/week4b_clustering_candidates.py (STEP 11B) e i suoi input congelati.
Nessuna chiamata Azure, nessun merge, nessuna canonicalizzazione.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from sklearn.preprocessing import normalize

import week4b_clustering_candidates as base

VERSION = 'step11h_v1'
CONFIG = Path('configs/week4b_step11h_recluster_v1.yaml')
REVIEW = Path('outputs/week4/week4b/week4b-semantic-review-v1/review_members.csv')
JUDGEMENTS = Path('outputs/week4/week4b/week4b-llm-assisted-review-v2/llm_member_assessments.csv')
ORIGINAL = Path('outputs/week4/week4b/week4b-clustering-candidates-v1/pilot')
OUT = Path('outputs/week4/week4b/week4b-recluster-pilot-v1')
UNIVERSES = ('entity_relations', 'event_arguments')
CATEGORIES = ('DIFFERENT', 'EQUIVALENT_NONIDENTICAL', 'INVERSE', 'UNCERTAIN')
ASSIGN_FIELDS = ['configuration', 'universe', 'embedding_request_id', 'source_embedding_index',
                 'embedding_text', 'candidate_group_id', 'origin_group_id', 'is_noise']
COMP_FIELDS = ['configuration', 'universe', 'sampled', 'candidate_groups', 'assigned', 'noise',
               'noise_share', 'singleton_groups', 'pairs_grouped', 'largest_group',
               'sentinel_different_cogrouped', 'sentinel_different_total',
               'sentinel_equivalent_nonidentical_cogrouped', 'sentinel_equivalent_nonidentical_total',
               'sentinel_inverse_cogrouped', 'sentinel_uncertain_cogrouped',
               'interpretation']
AUDIT_FIELDS = ['configuration', 'universe', 'candidate_group_id_original', 'embedding_request_id',
                'embedding_text', 'representative', 'judgement', 'representative_embedding_request_id',
                'same_candidate_group', 'both_grouped', 'note']


def read_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f'CSV senza intestazione: {path}')
        rows = list(reader)
        if any(None in r for r in rows):
            raise ValueError(f'Colonne irregolari: {path}')
        return rows


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def simple_text(s: str) -> str:
    return ' '.join(str(s).split())


def safe_cell(value: object) -> str:
    v = str(value)
    return "'" + v if v.startswith(('=', '+', '-', '@')) else v


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows({k: safe_cell(r.get(k, '')) for k in fields} for r in rows)


def load_config(path: Path) -> dict:
    o = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(o, dict) or o.get('version') != VERSION or o.get('pilot_size') != 800 or o.get('seed') != base.SEED:
        raise ValueError('Config: versione, seed o pilot_size non validi')
    variants = o.get('variants', [])
    if not isinstance(variants, list) or len(variants) < 2:
        raise ValueError('Attese almeno due varianti HDBSCAN')
    names = set()
    for p in variants:
        n = p.get('name', '')
        if not n or n in names or not n.replace('_','').isalnum():
            raise ValueError('Nomi varianti non validi/duplicati')
        names.add(n)
        m, s, dim, cosine = (int(p['min_cluster_size']), int(p['min_samples']),
                             int(p['pca_dims']), float(p['min_cosine_centroids']))
        if not (3 <= m <= 50 and 2 <= s <= m and 2 <= dim <= 128 and .90 <= cosine <= .999):
            raise ValueError('Parametri HDBSCAN fuori limite')
    thresholds = o.get('post_split_member_cosines')
    if (not isinstance(thresholds, list) or len(thresholds) < 2 or
        sorted(set(float(x) for x in thresholds)) != [float(x) for x in thresholds] or
        any(not .5 <= float(x) <= .9 for x in thresholds)):
        raise ValueError('Soglie post split non valide')
    return o


def validate_judgements(root: Path) -> tuple[dict, list[dict]]:
    review = read_csv(root / REVIEW)
    judgement_rows = read_csv(root / JUDGEMENTS)
    if len(review) != 538 or len(judgement_rows) != 261:
        raise ValueError('Attesi 538 review_members e 261 giudizi LLM')
    members = {}
    for r in review:
        k = (r['universe'], r['embedding_request_id'])
        if k in members:
            raise ValueError('ID duplicato nei membri')
        members[k] = r
    seen = set()
    group_reps = {}
    for r in judgement_rows:
        k = (r['universe'], r['embedding_request_id'])
        if k in seen or k not in members:
            raise ValueError('Giudizio duplicato o membro sconosciuto')
        seen.add(k)
        origin = members[k]
        if (r['candidate_group_id'] != origin['candidate_group_id'] or
            simple_text(r['embedding_text']) != simple_text(origin['embedding_text']) or
            simple_text(r['group_representative']) != simple_text(origin['group_representative']) or
            r.get('provenance_certified') != 'NO' or r.get('evaluation_scope') != 'PREDICATE_ONLY'):
            raise ValueError('Giudizio LLM/record del pilot non allineato')
        if r['judgement'] not in ('EQUIVALENT', 'DIFFERENT', 'INVERSE', 'UNCERTAIN'):
            raise ValueError('Giudizio LLM non previsto')
        if simple_text(r['embedding_text']) == simple_text(r['group_representative']):
            g = (r['universe'],r['candidate_group_id'])
            if g in group_reps or r['judgement'] != 'EQUIVALENT':
                raise ValueError('Self-match non unico o non EQUIVALENT')
            group_reps[g] = r['embedding_request_id']
    if len(group_reps) != 15:
        raise ValueError(f'Attesi 15 rappresentanti, trovati {len(group_reps)}')
    return group_reps, judgement_rows


def inspect_original(root: Path, universe: str, metadata: list[dict], chosen: np.ndarray) -> list[dict]:
    path = root / ORIGINAL / universe / 'candidate_assignments.csv'
    original = read_csv(path)
    if len(original) != len(chosen):
        raise ValueError(f'Numero righe pilot originale inatteso: {universe}')
    for r, idx in zip(original, chosen):
        meta = metadata[int(idx)]
        if (r['source_embedding_index'] != str(int(idx)) or
            r['embedding_request_id'] != meta['embedding_request_id']):
            raise ValueError(f'Pilot originale non allineato ai metadati STEP10: {universe} / {idx}')
    return original


def build_assignments(universe: str, config_name: str, sampled: list[dict], chosen: np.ndarray,
                      group_ids: list[str], original_ids: list[str]) -> list[dict]:
    if not (len(sampled) == len(chosen) == len(group_ids) == len(original_ids)):
        raise ValueError('Lunghezze di assegnazione incoerenti')
    return [{
        'configuration': config_name, 'universe': universe,
        'embedding_request_id': m['embedding_request_id'],
        'source_embedding_index': str(int(i)),
        'embedding_text': m['embedding_text'], 'candidate_group_id': g,
        'origin_group_id': orig, 'is_noise': 'NO' if g else 'YES'
    } for m, i, g, orig in zip(sampled, chosen, group_ids, original_ids)]


def post_split(ids: list[str], vectors: np.ndarray, threshold: float) -> list[str]:
    """Non unisce mai membri di gruppi distinti; complete-linkage su 1 - coseno."""
    out = [''] * len(ids)
    by = defaultdict(list)
    for i, g in enumerate(ids):
        if g:
            by[g].append(i)
    for group, positions in sorted(by.items()):
        if len(positions) == 1:
            out[positions[0]] = f'{group}_S001'
            continue
        x = normalize(np.asarray(vectors[positions], dtype=np.float64), norm='l2')
        sim = np.clip(x @ x.T, -1, 1)
        dist = np.maximum(0, 1 - sim)
        np.fill_diagonal(dist, 0.0)
        clusters = fcluster(linkage(squareform(dist, checks=True), method='complete'),
                            t=1 - threshold, criterion='distance')
        rename = {}
        for j, label in enumerate(clusters):
            value = int(label)
            if value not in rename:
                rename[value] = len(rename) + 1
            out[positions[j]] = f'{group}_S{rename[value]:03d}'
        for newgroup in set(out[i] for i in positions):
            loc = [j for j, p in enumerate(positions) if out[p] == newgroup]
            if len(loc) > 1 and float(np.min(sim[np.ix_(loc,loc)])) + 1e-8 < threshold:
                raise ValueError('Violata coesione complete-linkage')
    return out


def evaluate(universe: str, config_name: str, rows: list[dict], group_reps: dict,
             judgement_rows: list[dict]) -> tuple[dict,list[dict]]:
    lookup = {r['embedding_request_id']: r['candidate_group_id'] for r in rows}
    if len(lookup) != len(rows):
        raise ValueError('ID duplicati negli assignment')
    grouped = defaultdict(list)
    for r in rows:
        if r['candidate_group_id']:
            grouped[r['candidate_group_id']].append(r['embedding_request_id'])
    grouped_pairs = sum(len(v)*(len(v)-1)//2 for v in grouped.values())
    stats = {'configuration':config_name, 'universe':universe, 'sampled':len(rows),
             'candidate_groups':len(grouped), 'assigned':sum(len(v) for v in grouped.values()),
             'noise':len(rows)-sum(len(v) for v in grouped.values()),
             'noise_share':round((len(rows)-sum(len(v) for v in grouped.values()))/len(rows),6),
             'singleton_groups':sum(len(v)==1 for v in grouped.values()),
             'pairs_grouped':grouped_pairs, 'largest_group':max((len(v) for v in grouped.values()),default=0),
             'interpretation':'Sentinelle LLM solo diagnostiche, NON gold/F1/precision'}
    cnt = Counter()
    audit = []
    for r in judgement_rows:
        if r['universe'] != universe or simple_text(r['embedding_text']) == simple_text(r['group_representative']):
            continue
        gkey = (universe, r['candidate_group_id'])
        representative_id = group_reps[gkey]
        id_ = r['embedding_request_id']
        c1 = lookup.get(id_, '')
        c2 = lookup.get(representative_id, '')
        both = bool(c1 and c2)
        same = bool(both and c1 == c2)
        lab = r['judgement'] if r['judgement'] != 'EQUIVALENT' else 'EQUIVALENT_NONIDENTICAL'
        cnt[(lab,'total')] += 1
        cnt[(lab,'same')] += int(same)
        audit.append({
            'configuration':config_name, 'universe':universe,
            'candidate_group_id_original':r['candidate_group_id'],
            'embedding_request_id':id_, 'embedding_text':r['embedding_text'],
            'representative':r['group_representative'], 'judgement':r['judgement'],
            'representative_embedding_request_id':representative_id,
            'same_candidate_group':'YES' if same else 'NO', 'both_grouped':'YES' if both else 'NO',
            'note':'Diagnostica rispetto al giudice v2 predicate-only; non verità di riferimento'
        })
    stats.update({
        'sentinel_different_cogrouped':cnt[('DIFFERENT','same')],
        'sentinel_different_total':cnt[('DIFFERENT','total')],
        'sentinel_equivalent_nonidentical_cogrouped':cnt[('EQUIVALENT_NONIDENTICAL','same')],
        'sentinel_equivalent_nonidentical_total':cnt[('EQUIVALENT_NONIDENTICAL','total')],
        'sentinel_inverse_cogrouped':cnt[('INVERSE','same')],
        'sentinel_uncertain_cogrouped':cnt[('UNCERTAIN','same')],
    })
    return stats, audit


def check_existing(out: Path, inputs: dict, config: dict) -> bool:
    if not out.exists():
        return False
    p = out / 'manifest.json'
    if not p.exists():
        raise ValueError('La directory output esiste senza manifest: nessuna sovrascrittura.')
    m = json.loads(p.read_text(encoding='utf-8'))
    if m.get('inputs') != inputs or m.get('config') != config:
        raise ValueError('Manifest/config/input cambiati: nessuna sovrascrittura.')
    for name, checksum in m['outputs'].items():
        if not (out/name).is_file() or digest(out/name) != checksum:
            raise ValueError('Output precedente alterato, nessuna sovrascrittura: '+name)
    print('ALREADY PASS: output STEP 11H verificati, nessuna nuova elaborazione')
    return True


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only',action='store_true')
    mode.add_argument('--analyze',action='store_true')
    args = parser.parse_args()

    root = base.project_root()
    config = load_config(root / CONFIG)
    group_reps, assessments = validate_judgements(root)
    print(f'INPUT PASS: {len(assessments)} giudizi LLM v2 e {len(group_reps)} rappresentanti su 15 gruppi')
    matrix_paths = {}
    meta = {}
    hashes = {
        str(CONFIG):digest(root/CONFIG), str(REVIEW):digest(root/REVIEW),
        str(JUDGEMENTS):digest(root/JUDGEMENTS),
        'src/week4b_clustering_candidates.py':digest(root/'src/week4b_clustering_candidates.py'),
    }
    original_by_u = {}
    selected_by_u = {}
    for u in UNIVERSES:
        mat, rows, original_hashes = base.validate_source(root, u, load_records=True)
        chosen = base.select_indices(len(rows),'pilot',800,u)
        origin = inspect_original(root,u,rows,chosen)
        matrix_paths[u] = mat
        meta[u] = rows
        original_by_u[u] = origin
        selected_by_u[u] = chosen
        hashes[f'pilot_{u}'] = digest(root/ORIGINAL/u/'candidate_assignments.csv')
        print(f'CHECK {u}: 800/800 pilot verificati; hash STEP10 PASS')
    if args.check_only:
        print('CHECK-ONLY PASS: nessun output scritto; zero Azure; nessun merge.')
        return
    outdir = root/OUT
    if check_existing(outdir,hashes,config):
        return

    collected, comparisons, audits = [],[],[]
    for u in UNIVERSES:
        rows = meta[u]
        idx = selected_by_u[u]
        original = original_by_u[u]
        selected = [rows[int(i)] for i in idx]
        original_ids = [r.get('candidate_group_id','') for r in original]
        with np.load(matrix_paths[u],allow_pickle=False) as f:
            if 'embeddings' not in f:
                raise ValueError('Array embeddings non presente')
            full = f['embeddings']
            if full.shape != (base.EXPECTED[u],base.DIMENSIONS):
                raise ValueError(f'{u}: dimensioni matrice STEP10 errate')
            vectors = full[idx].copy()
        if not np.isfinite(vectors).all():
            raise ValueError('Vettori non finiti')
        data = [('baseline_step11b',original_ids)]
        for t in config['post_split_member_cosines']:
            print(f'SPLIT {u}: threshold={float(t):.2f}',flush=True)
            split_ids = post_split(original_ids,vectors,float(t))
            data.append((f'baseline_split_{float(t):.2f}',split_ids))
        for variant in config['variants']:
            print(f'HDBSCAN {u}: variante={variant["name"]}',flush=True)
            ar, cr, stats = base.compute_candidates(
                vectors, selected, idx,
                min_cluster_size=int(variant['min_cluster_size']),
                min_samples=int(variant['min_samples']),
                pca_dims=int(variant['pca_dims']),
                min_cosine=float(variant['min_cosine_centroids']),seed=base.SEED)
            if len(ar) != len(selected):
                raise ValueError('Output HDBSCAN non completo')
            if any(a['embedding_request_id'] != b['embedding_request_id'] for a,b in zip(ar,selected)):
                raise ValueError('Disallineamento degli ID dopo HDBSCAN')
            data.append((variant['name'],[r['candidate_group_id'] for r in ar]))
        for name,ids in data:
            ass = build_assignments(u,name,selected,idx,ids,original_ids)
            stats,audit = evaluate(u,name,ass,group_reps,assessments)
            collected.extend(ass)
            comparisons.append(stats)
            audits.extend(audit)
            print(f'  RESULT {name}: {stats["candidate_groups"]} gruppi, '
                  f'noise={stats["noise"]}/800, pair={stats["pairs_grouped"]}, '
                  f'DIFF-co-grouped={stats["sentinel_different_cogrouped"]}/{stats["sentinel_different_total"]}',flush=True)
        del vectors

    # Verifica coverage per ciascuna configurazione e universo.
    configs = ['baseline_step11b'] + [f'baseline_split_{float(t):.2f}' for t in config['post_split_member_cosines']] + [v['name'] for v in config['variants']]
    for u in UNIVERSES:
        for c in configs:
            if sum(r['configuration']==c and r['universe']==u for r in collected) != 800:
                raise ValueError('Output incompleto')
    outdir.mkdir(parents=True,exist_ok=False)
    write_csv(outdir/'configuration_comparison.csv',comparisons,COMP_FIELDS)
    write_csv(outdir/'sentinel_pair_audit.csv',audits,AUDIT_FIELDS)
    write_csv(outdir/'pilot_assignments_by_configuration.csv',collected,ASSIGN_FIELDS)
    lines = [
        '# Week 4b — STEP 11H: pilot offline ricalibrato',
        '', '**Stato:** esperimento comparativo non supervisionato; nessun Gold, merge, Azure o nuova generazione di embedding.',
        '', '## Metodo',
        '- Stesso campione deterministico di STEP 11B: 800 richieste embedding per universo, 1.600 in totale.',
        '- Baseline originale + post-split completo-linkage su gruppi esistenti + nuove configurazioni HDBSCAN/PCA.',
        '- Sentinelle LLM della Week 4b v2: diagnostiche, NON metriche di accuracy/F1 e NON fonte per scegliere da sole il modello.',
        '- Ogni esperimento mantiene entity_relations ed event_arguments separati.',
        '', '## Confronto per universo', '',
        '| Universo | Configurazione | Gruppi | Rumore | Coppie nei gruppi | DIFFERENT con rappresentante ancora uniti | EQUIVALENT non identici uniti |',
        '|---|---|---:|---:|---:|---:|---:|',
    ]
    for r in comparisons:
        lines.append(f'| {r["universe"]} | {r["configuration"]} | {r["candidate_groups"]} | {r["noise"]}/800 | {r["pairs_grouped"]} | {r["sentinel_different_cogrouped"]}/{r["sentinel_different_total"]} | {r["sentinel_equivalent_nonidentical_cogrouped"]}/{r["sentinel_equivalent_nonidentical_total"]} |')
    lines += [
        '', '## Come interpretare',
        '- Molto rumore/singleton può indicare under-merge, non necessariamente buona qualità.',
        '- Le 261 decisioni LLM sono tutte sui 15 gruppi prioritari: sono un campione selezionato, non rappresentativo.',
        '- La conservazione delle coppie EQUIVALENT non è prova di accuratezza; 12 coppie non banali sono tuttora da verificare.',
        '- Non determinare una soglia finale usando solo accordo con il giudice LLM: rischio di circolarità.',
        '- Il risultato è sul pilot, non sul corpus intero; nessun compression ratio finale.',
        '', '## Prossima decisione',
        '- Ispezionare qualitativamente gruppi piccoli, hard negatives e la diversa copertura dei due universi.',
        '- Confrontare stabilità, rumore e qualità delle coppie: selezionare una strategia in modo esplicito, poi eventuale validazione held-out.',
        '- Non lanciare `src/week4b_clustering_candidates.py --full` e non modificare il layer 1.',
    ]
    (outdir/'step11h_results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    outputfiles = ['configuration_comparison.csv','sentinel_pair_audit.csv','pilot_assignments_by_configuration.csv','step11h_results.md']
    manifest = {'version':VERSION,'created_utc':datetime.now(timezone.utc).isoformat(),
                'inputs':hashes,'config':config,'outputs':{name:digest(outdir/name) for name in outputfiles},
                'notes':'label-only diagnostic, not certified provenance or gold; original data immutable'}
    (outdir/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'ANALYZE PASS: {len(comparisons)} righe confronto | {len(audits)} sentinelle per configurazione')
    print(f'OUTPUT: {outdir}')
    print('STOP: no full, no merge, no canonicalizzazione automatica.')


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,IndexError,MemoryError) as exc:
        print(f'ERRORE STEP 11H: {exc}',file=sys.stderr)
        raise SystemExit(2) from exc
