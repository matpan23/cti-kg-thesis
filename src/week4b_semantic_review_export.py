"""Week 4b STEP 11C: export for manual semantic review of pilot HDBSCAN groups.

Read-only on the STEP 11B pilot. No Azure calls; outputs only a NEW STEP 11C folder.
Run from the repository root:
  python src/week4b_semantic_review_export.py --check-only
  python src/week4b_semantic_review_export.py --export
  python src/week4b_semantic_review_export.py --validate-annotations
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

INPUT_REL = Path('outputs/week4/week4b/week4b-clustering-candidates-v1/pilot')
OUTPUT_REL = Path('outputs/week4/week4b/week4b-semantic-review-v1')
UNIVERSES = ('entity_relations', 'event_arguments')
SOURCE_FILES = ('candidate_assignments.csv', 'candidate_review_queue.csv', 'statistics.json')
GROUP_DECISIONS = {'', 'ACCEPT', 'SPLIT', 'REJECT', 'UNCERTAIN'}
MEMBER_DECISIONS = {'', 'SAME', 'DIFFERENT', 'UNCERTAIN'}
NOISE_DECISIONS = {'', 'STANDALONE', 'CHECK_FOR_MERGE', 'UNCERTAIN'}
GROUP_FIELDS = ['universe', 'candidate_group_id', 'assertion_kind', 'members', 'member_cosine_min',
                'member_cosine_median', 'risk_priority', 'sample_representative', 'sample_outliers',
                'group_decision', 'context_verified', 'reviewer', 'review_notes']
MEMBER_FIELDS = ['universe', 'candidate_group_id', 'embedding_request_id', 'source_embedding_index',
                 'assertion_kind', 'group_representative', 'embedding_text', 'hdbscan_membership_probability',
                 'equivalent_to_representative', 'subgroup_if_split', 'context_verified', 'reviewer', 'review_notes']
NOISE_FIELDS = ['universe', 'embedding_request_id', 'source_embedding_index', 'assertion_kind',
                'embedding_text', 'noise_decision', 'possible_group_id', 'context_verified',
                'reviewer', 'review_notes']
PRIORITY_FIELDS = ['priority_rank', 'universe', 'candidate_group_id', 'members',
                   'member_cosine_min', 'risk_priority', 'sample_representative',
                   'sample_outliers', 'reason_to_review']


def project_root() -> Path:
    for candidate in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (candidate / INPUT_REL).is_dir():
            return candidate.resolve()
    raise ValueError('Non trovo gli output STEP 11B pilot. Esegui dalla root cti-kg-thesis-starter.')


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def read_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        rdr = csv.DictReader(f)
        if not rdr.fieldnames:
            raise ValueError(f'{path}: intestazione CSV assente')
        return list(rdr)


def verify_universe(folder: Path, universe: str) -> tuple[list[dict], list[dict], dict, dict]:
    path = folder / universe
    manifest_path = path / 'manifest.json'
    if not manifest_path.is_file():
        raise ValueError(f'{universe}: manifest.json assente')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    config = manifest.get('config', {})
    if (config.get('stage') != 'week4b_clustering_candidates_v1' or
        config.get('mode') != 'pilot' or config.get('universe') != universe):
        raise ValueError(f'{universe}: manifest non appartenente al pilot STEP 11B')
    source_hashes = manifest.get('output_sha256', {})
    if set(source_hashes) != set(SOURCE_FILES):
        raise ValueError(f'{universe}: hash di origine mancanti')
    for name in SOURCE_FILES:
        p = path / name
        if not p.is_file() or sha256(p) != source_hashes[name]:
            raise ValueError(f'{universe}: SHA256 non valido: {name}')
    assignments = read_csv(path / 'candidate_assignments.csv')
    groups = read_csv(path / 'candidate_review_queue.csv')
    stats = json.loads((path / 'statistics.json').read_text(encoding='utf-8'))
    required_ass = {'candidate_group_id', 'embedding_text', 'assertion_kind', 'embedding_request_id',
                    'source_embedding_index', 'hdbscan_membership_probability'}
    required_grp = {'candidate_group_id', 'assertion_kind', 'members', 'sample_representative',
                    'sample_outliers', 'member_cosine_min', 'member_cosine_median', 'review_status'}
    if not assignments or not groups or not required_ass.issubset(assignments[0]) or not required_grp.issubset(groups[0]):
        raise ValueError(f'{universe}: intestazioni o file del pilot incompleti')
    ids = [r['candidate_group_id'] for r in groups]
    if len(ids) != len(set(ids)) or '' in ids:
        raise ValueError(f'{universe}: ID di gruppo duplicati/vuoti')
    counts = Counter(r['candidate_group_id'] for r in assignments if r['candidate_group_id'])
    for g in groups:
        if g['review_status'] != 'PENDING':
            raise ValueError(f'{universe}/{g["candidate_group_id"]}: gruppo già alterato rispetto al pilot')
        if counts[g['candidate_group_id']] != int(g['members']):
            raise ValueError(f'{universe}/{g["candidate_group_id"]}: conteggio membri errato')
    unassigned = sum(not r['candidate_group_id'] for r in assignments)
    if (set(counts) != set(ids) or len(assignments) != stats.get('selected_rows') or
        len(groups) != stats.get('candidate_groups_for_review') or
        unassigned != stats.get('noise_or_unassigned_rows')):
        raise ValueError(f'{universe}: statistiche e assegnazioni non coerenti')
    if any(r.get('assertion_kind') != next(g['assertion_kind'] for g in groups
                                         if g['candidate_group_id'] == r['candidate_group_id'])
           for r in assignments if r['candidate_group_id']):
        raise ValueError(f'{universe}: tipo incoerente nel gruppo')
    print(f'PASS {universe}: {len(groups)} gruppi, {sum(counts.values())} membri, '
          f'{unassigned} non assegnati | SHA256 OK', flush=True)
    return assignments, groups, stats, source_hashes


def risk_level(group: dict) -> str:
    score = float(group['member_cosine_min'])
    if score < 0.55:
        return 'HIGH'
    if score < 0.65:
        return 'MEDIUM'
    return 'LOW'


def safe_cell(value: object) -> str:
    """Guard CSV injection when source text opens in Excel."""
    s = str(value if value is not None else '')
    if s.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')) and not s.startswith("'"):
        return "'" + s
    return s


def csv_bytes(fields: list[str], rows: list[dict]) -> bytes:
    io_buf = io.StringIO(newline='')
    writer = csv.DictWriter(io_buf, fieldnames=fields, extrasaction='ignore')
    writer.writeheader()
    for row in rows:
        writer.writerow({field: safe_cell(row.get(field, '')) for field in fields})
    return ('\ufeff' + io_buf.getvalue()).encode('utf-8')


def generate_records(data: dict):
    group_out = []
    member_out = []
    noise_out = []
    for universe, (assignments, groups, _, _) in data.items():
        mapping = {g['candidate_group_id']: g for g in groups}
        for g in groups:
            group_out.append({
                'universe': universe, 'candidate_group_id': g['candidate_group_id'],
                'assertion_kind': g['assertion_kind'], 'members': g['members'],
                'member_cosine_min': g['member_cosine_min'],
                'member_cosine_median': g['member_cosine_median'],
                'risk_priority': risk_level(g),
                'sample_representative': g['sample_representative'],
                'sample_outliers': g['sample_outliers'],
                'group_decision': '', 'context_verified': '', 'reviewer': '', 'review_notes': '',
            })
        noise_candidates = []
        for r in assignments:
            gid = r['candidate_group_id']
            if gid:
                member_out.append({
                    'universe': universe, 'candidate_group_id': gid,
                    'embedding_request_id': r['embedding_request_id'],
                    'source_embedding_index': r['source_embedding_index'],
                    'assertion_kind': r['assertion_kind'],
                    'group_representative': mapping[gid]['sample_representative'],
                    'embedding_text': r['embedding_text'],
                    'hdbscan_membership_probability': r['hdbscan_membership_probability'],
                    'equivalent_to_representative': '', 'subgroup_if_split': '',
                    'context_verified': '', 'reviewer': '', 'review_notes': '',
                })
            else:
                noise_candidates.append(r)
        sample = random.Random(11108 + (0 if universe == 'entity_relations' else 1)).sample(
            noise_candidates, min(20, len(noise_candidates)))
        for r in sample:
            noise_out.append({
                'universe': universe, 'embedding_request_id': r['embedding_request_id'],
                'source_embedding_index': r['source_embedding_index'],
                'assertion_kind': r['assertion_kind'], 'embedding_text': r['embedding_text'],
                'noise_decision': '', 'possible_group_id': '', 'context_verified': '',
                'reviewer': '', 'review_notes': '',
            })
    group_out.sort(key=lambda g: (g['universe'], g['candidate_group_id']))
    member_out.sort(key=lambda r: (r['universe'], r['candidate_group_id'], int(r['source_embedding_index'])))
    noise_out.sort(key=lambda r: (r['universe'], int(r['source_embedding_index'])))
    ranking = sorted(group_out, key=lambda g: (
        {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}[g['risk_priority']],
        float(g['member_cosine_min']), -int(g['members']), g['universe'], g['candidate_group_id']))
    priority_out = []
    for i, g in enumerate(ranking[:15], 1):
        priority_out.append({
            'priority_rank': i, 'universe': g['universe'],
            'candidate_group_id': g['candidate_group_id'], 'members': g['members'],
            'member_cosine_min': g['member_cosine_min'],
            'risk_priority': g['risk_priority'],
            'sample_representative': g['sample_representative'],
            'sample_outliers': g['sample_outliers'],
            'reason_to_review': 'dispersione intra-gruppo elevata; controllare equivalenza e direzione',
        })
    return group_out, member_out, noise_out, priority_out


def make_report(data: dict, groups: list[dict], members: list[dict], noise: list[dict], priority: list[dict]):
    lines = [
        '# Week 4b — STEP 11C: schede per revisione semantica', '',
        '**Stato:** generazione schede, non ancora giudizio umano. Nessun cluster canonico approvato.', '',
        '| Universo | Gruppi candidati | Menzioni da rivedere | Noise campionato |',
        '|---|---:|---:|---:|',
    ]
    for universe in UNIVERSES:
        lines.append(f'| {universe} | {sum(g["universe"] == universe for g in groups)} | '
                     f'{sum(r["universe"] == universe for r in members)} | '
                     f'{sum(r["universe"] == universe for r in noise)} |')
    lines += ['', '## Priorità iniziali — solo euristica numerica', '',
              'Le priorità non sono valutazioni di equivalenza. Coseno minimo basso = maggiore dispersione.', '',
              '| # | Universo | Gruppo | Membri | Coseno minimo | Rappresentante |',
              '|---:|---|---|---:|---:|---|']
    for p in priority:
        representative = str(p['sample_representative']).replace('|', r'\|').replace('\n', ' ')[:90]
        lines.append(f'| {p["priority_rank"]} | {p["universe"]} | {p["candidate_group_id"]} | '
                     f'{p["members"]} | {p["member_cosine_min"]} | {representative} |')
    lines += ['', '## Metodo e limiti', '',
              '- Confrontare membro, rappresentante, soggetto/oggetto e frase sorgente. Il CSV attuale contiene etichette, **non** contesto testuale completo.',
              '- `SAME`: equivalenza semantica **e** stessa direzione; `DIFFERENT`: distinto; `UNCERTAIN`: contesto insufficiente.',
              '- `ACCEPT` solo se ogni membro del gruppo è equivalente; `SPLIT` se esistono sottoinsiemi distinti; `REJECT` se il gruppo è incoerente; `UNCERTAIN` se mancano prove.',
              '- Valutare anche esempi noise, non eliminarli: HDBSCAN può produrre falsi negativi.',
              '- Se il solo predicato non basta, lasciare `UNCERTAIN` e reperire il contesto dal livello immutabile della pipeline.',
              '- Non modificare input congelati, matrici, gold set o output del pilot; non assegnare ora nomi canonici.',
              '', '## Prossimo gate', '',
              'Revisionare prima i 15 gruppi prioritari in `review_priority_first.csv`, '
              'poi gruppi restanti e noise. Solo dopo scegliere se correggere clustering/feature '
              'o passare alla definizione con LLM, registrando cambi di versione.', '']
    return '\n'.join(lines)


def publish(root: Path, data: dict) -> None:
    groups, members, noise, priority = generate_records(data)
    outputs = {
        'review_groups.csv': csv_bytes(GROUP_FIELDS, groups),
        'review_members.csv': csv_bytes(MEMBER_FIELDS, members),
        'review_noise_sample.csv': csv_bytes(NOISE_FIELDS, noise),
        'review_priority_first.csv': csv_bytes(PRIORITY_FIELDS, priority),
        'review_overview.md': make_report(data, groups, members, noise, priority).encode('utf-8'),
    }
    outdir = root / OUTPUT_REL
    if outdir.exists():
        # Never overwrite annotations. Only confirm files exist; user can edit their copy.
        missing = [n for n in outputs if not (outdir / n).is_file()]
        if missing:
            raise ValueError(f'Output parziale {outdir}. Non sovrascrivo; mancano {missing}.')
        print(f'ALREADY EXISTS: {outdir}; non sovrascrivo le eventuali annotazioni.', flush=True)
        return
    outdir.mkdir(parents=True, exist_ok=False)
    for name, content in outputs.items():
        (outdir / name).write_bytes(content)
    manifest = {
        'stage': 'week4b_semantic_review_export_v1',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'source_manifest_sha256': {u: sha256(root / INPUT_REL / u / 'manifest.json') for u in UNIVERSES},
        'source_verified_output_hashes': {u: data[u][3] for u in UNIVERSES},
        'initial_export_sha256': {n: hashlib.sha256(c).hexdigest() for n, c in outputs.items()},
        'counts': {'groups': len(groups), 'members': len(members), 'noise_sample': len(noise)},
        'caution': 'editable CSV fields blank; no human decisions nor canonicalization; do not treat as gold standard',
    }
    (outdir / 'export_manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'EXPORT PASS: {len(groups)} gruppi, {len(members)} membri, '
          f'{len(noise)} noise campionati | {outdir}', flush=True)


def validate_annotations(root: Path) -> None:
    out = root / OUTPUT_REL
    manifest_file = out / 'export_manifest.json'
    if not manifest_file.is_file():
        raise ValueError('Nessun export STEP 11C: esegui --export')
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    for u in UNIVERSES:
        if sha256(root / INPUT_REL / u / 'manifest.json') != manifest['source_manifest_sha256'][u]:
            raise ValueError(f'{u}: manifest del pilot modificato; fermarsi')
    checks = [('review_groups.csv', 'group_decision', GROUP_DECISIONS),
              ('review_members.csv', 'equivalent_to_representative', MEMBER_DECISIONS),
              ('review_noise_sample.csv', 'noise_decision', NOISE_DECISIONS)]
    for filename, col, options in checks:
        rows = read_csv(out / filename)
        invalid = [(i + 2, r.get(col)) for i, r in enumerate(rows) if r.get(col, '') not in options]
        if invalid:
            raise ValueError(f'{filename}: decisioni non consentite {invalid[:4]}')
        filled = sum(bool(r.get(col, '')) for r in rows)
        print(f'ANNOTATIONS {filename}: {filled}/{len(rows)} decisioni compilate, valori validi', flush=True)
    print('VALIDATE PASS: formato annotazioni corretto. Non significa revisione semantica completata.', flush=True)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check-only', action='store_true')
    modes.add_argument('--export', action='store_true')
    modes.add_argument('--validate-annotations', action='store_true')
    args = parser.parse_args(argv)
    root = project_root()
    data = {u: verify_universe(root / INPUT_REL, u) for u in UNIVERSES}
    if args.export:
        publish(root, data)
    elif args.validate_annotations:
        validate_annotations(root)
    else:
        print('CHECK-ONLY PASS: integrità verificata; nessun file scritto; zero richieste Azure.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        print(f'ERRORE STEP 11C: {exc}', file=sys.stderr)
        sys.exit(2)
