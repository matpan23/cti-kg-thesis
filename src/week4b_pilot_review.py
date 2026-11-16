"""Week 4b STEP 11B-QA: offline integrity checks and review shortlist.

Does not call Azure or change existing clustering outputs.
From project root:
  python src/week4b_pilot_review.py --check-only
  python src/week4b_pilot_review.py
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

SOURCES = Path('outputs/week4/week4b/week4b-clustering-candidates-v1/pilot')
DEST = Path('outputs/week4/week4b/week4b-clustering-review-v1')
UNIVERSES = ('entity_relations', 'event_arguments')
EXPECTED = 800
EXPECTED_STAGE = 'week4b_clustering_candidates_v1'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def root_dir() -> Path:
    for guess in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (guess / SOURCES).is_dir():
            return guess.resolve()
    raise ValueError('Pilot STEP11B non trovato. Esegui dalla root del progetto.')


def check_universe(root: Path, universe: str):
    directory = root / SOURCES / universe
    manifest_file = directory / 'manifest.json'
    if not manifest_file.is_file():
        raise ValueError(f'{universe}: manifest assente')
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    config = manifest.get('config', {})
    if config.get('stage') != EXPECTED_STAGE or config.get('universe') != universe or config.get('mode') != 'pilot':
        raise ValueError(f'{universe}: manifest del pilot incompatibile')
    hashes = manifest.get('output_sha256', {})
    required = {'candidate_assignments.csv', 'candidate_review_queue.csv', 'statistics.json'}
    if set(hashes) != required:
        raise ValueError(f'{universe}: i 3 hash richiesti non sono presenti')
    for name in required:
        f = directory / name
        if not f.is_file() or sha256(f) != hashes[name]:
            raise ValueError(f'{universe}: SHA256 errato per {name}; non proseguire')
    ass = csv_rows(directory / 'candidate_assignments.csv')
    groups = csv_rows(directory / 'candidate_review_queue.csv')
    stats = json.loads((directory / 'statistics.json').read_text(encoding='utf-8'))
    if len(ass) != EXPECTED or stats.get('selected_rows') != EXPECTED:
        raise ValueError(f'{universe}: attese 800 righe nel pilot')
    if len(groups) != stats.get('candidate_groups_for_review'):
        raise ValueError(f'{universe}: numero dei gruppi incoerente')
    gids = [g.get('candidate_group_id', '') for g in groups]
    if len(gids) != len(set(gids)) or any(not x for x in gids):
        raise ValueError(f'{universe}: gruppi duplicati/vuoti')
    group_set = set(gids)
    counts = Counter()
    kinds = {}
    for row in ass:
        gid = row.get('candidate_group_id', '')
        if gid:
            if gid not in group_set:
                raise ValueError(f'{universe}: assegnazione a gruppo inesistente {gid}')
            counts[gid] += 1
            kinds.setdefault(gid, set()).add(row.get('assertion_kind', ''))
    for group in groups:
        gid = group['candidate_group_id']
        if counts[gid] != int(group['members']) or kinds.get(gid) != {group['assertion_kind']}:
            raise ValueError(f'{universe}: conteggio/tipo incoerente per {gid}')
        if group.get('review_status') != 'PENDING':
            raise ValueError(f'{universe}: il file sorgente non e piu allo stato PENDING')
    noise = sum(not r.get('candidate_group_id', '') for r in ass)
    if (noise != stats.get('noise_or_unassigned_rows') or
        sum(counts.values()) != stats.get('rows_in_candidate_groups')):
        raise ValueError(f'{universe}: rumore o assegnazioni non coerenti')
    result = {
        'universe': universe,
        'rows': len(ass),
        'candidate_groups': len(groups),
        'assigned': len(ass) - noise,
        'unassigned': noise,
        'unassigned_percent': round(100 * noise / len(ass), 2),
        'hdbscan_subclusters': stats.get('hdbscan_clusters'),
        'source_hashes': hashes,
    }
    return result, groups


def md_text(s: object, limit: int = 230) -> str:
    return str(s or '').replace('|', r'\|').replace('\r', ' ').replace('\n', ' ').strip()[:limit]


def render_report(results: list[dict], shortlists: list[dict], top: int) -> str:
    lines = [
        '# Week 4b — STEP 11B: pilot, controllo e shortlist di revisione',
        '',
        '**Stato:** controlli tecnici superati. I gruppi restano CANDIDATI, non sono canonicalizzati.',
        '',
        '## Risultati osservati',
        '',
        '| Universo | Righe | Gruppi candidati | Assegnati | Non assegnati | % non assegnati |',
        '|---|---:|---:|---:|---:|---:|',
    ]
    for r in results:
        lines.append(f"| {r['universe']} | {r['rows']} | {r['candidate_groups']} | {r['assigned']} | {r['unassigned']} | {r['unassigned_percent']}% |")
    lines += [
        '',
        '## Shortlist: gruppi piu numerosi (non valutati semanticamente)',
        '',
        f'Selezione deterministica dei primi {top} gruppi per universo, ordinati per dimensione decrescente.',
        'Una similarita numerica elevata NON dimostra equivalenza semantica.',
        '',
        '| Universo | Gruppo | Tipo | N. elementi | Coseno minimo con centroide | Testo rappresentativo | Outlier esemplificativi |',
        '|---|---|---|---:|---:|---|---|',
    ]
    for r in shortlists:
        lines.append('| ' + ' | '.join([
            md_text(r['universe']), md_text(r['candidate_group_id']), md_text(r['assertion_kind']),
            str(r['members']), md_text(r['member_cosine_min'], 20),
            md_text(r['sample_representative'], 120), md_text(r['sample_outliers'], 180)
        ]) + ' |')
    lines += [
        '',
        '## Checklist per la revisione umana',
        '',
        '- Verificare se rappresentante e outlier esprimono davvero lo stesso predicato nel contesto.',
        '- Distinguere direzione e ruoli argomentali (es. usa vs e usato da).',
        '- Non confondere vicinanza tematica con sinonimia; controllare negazioni e relazioni opposte.',
        '- I record non assegnati rimangono nel corpus: NON eliminarli.',
        '- Non generare ancora nomi canonici, non fondere i nodi del Knowledge Graph.',
        '- Sottoporre anche gruppi piccoli e punti non assegnati a valutazione a campione prima del full.',
        '',
        '## Tracciabilita',
        '',
        'Questo report e derivato dai file `candidate_assignments.csv`, `candidate_review_queue.csv` e',
        '`statistics.json` del pilot. La pipeline non modifica gli output originali.',
        'Le metriche sono descrittive, non precision/recall o Gold Standard.',
        '',
    ]
    return '\n'.join(lines)


def build(root: Path, top: int):
    results = []
    shortlists = []
    for u in UNIVERSES:
        result, groups = check_universe(root, u)
        results.append(result)
        ranked = sorted(groups, key=lambda g: (-int(g['members']), g['candidate_group_id']))
        for g in ranked[:top]:
            shortlists.append({'universe': u, **g})
        print(f"QA PASS {u}: {result['candidate_groups']} gruppi, {result['unassigned']}/{result['rows']} non assegnati ({result['unassigned_percent']}%)", flush=True)
    return results, shortlists


def publish(root: Path, results: list[dict], shortlists: list[dict], top: int):
    out = root / DEST
    text = render_report(results, shortlists, top)
    fields = [
        'universe', 'candidate_group_id', 'assertion_kind', 'members',
        'hdbscan_subclusters', 'member_cosine_min', 'member_cosine_median',
        'sample_representative', 'sample_outliers', 'review_status', 'review_notes'
    ]
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(shortlists)
    candidate_files = {
        'pilot_review_summary.md': text.encode('utf-8'),
        'pilot_review_shortlist.csv': ('\ufeff' + stream.getvalue()).encode('utf-8'),
        'pilot_review_metrics.json': (json.dumps({'status': 'PENDING_HUMAN_REVIEW', 'top_per_universe': top,
           'universes': results}, ensure_ascii=False, indent=2) + '\n').encode('utf-8'),
    }
    out.mkdir(parents=True, exist_ok=True)
    for filename, data in candidate_files.items():
        target = out / filename
        if target.exists():
            if target.read_bytes() != data:
                raise ValueError(f'Output esistente diverso: {target}; non sovrascrivo. Salvalo altrove se serve.')
        else:
            target.write_bytes(data)
    print(f'REVIEW REPORT PASS: {out}', flush=True)
    print('NOTA: i gruppi sono ipotesi, la revisione semantica resta PENDING.', flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true', help='validate; no output')
    parser.add_argument('--top', type=int, default=10, help='top groups per universe, default 10')
    args = parser.parse_args(argv)
    if not (1 <= args.top <= 100):
        parser.error('--top deve essere tra 1 e 100')
    root = root_dir()
    results, shortlist = build(root, args.top)
    if args.check_only:
        print('CHECK-ONLY PASS: fonti integre; nessun file scritto, zero chiamate Azure.')
    else:
        publish(root, results, shortlist, args.top)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        print(f'ERRORE STEP11B-QA: {exc}', file=sys.stderr)
        sys.exit(2)
