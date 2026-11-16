#!/usr/bin/env python3
"""Freeze a *reviewed proposal* register for Week 4b; not semantic approval.

Stdlib only; reads existing checked artefacts, writes only under
outputs/week4/week4b/week4b-reviewed-freeze-v1; no Azure or Neo4j.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
BASE = Path('outputs/week4/week4b')
REVIEWED = BASE / 'week4b-reviewed-proposals-v1'
RAW_SOURCE = BASE / 'week4b-full-canonicalization-v1/raw_to_canonical_PROPOSED_NOT_APPROVED.csv'
FROZEN = BASE / 'week4b-reviewed-freeze-v1'
VERSION = 'week4b-reviewed-freeze-v1'
STATUS = 'FROZEN_REVIEWED_PROPOSALS_NOT_SEMANTIC_APPROVED'

FILES = (
    ('reviewed/inputs/full_llm_metrics_FROZEN.json', REVIEWED / 'inputs/full_llm_metrics_FROZEN.json'),
    ('reviewed/inputs/priority_review_decisions_SIGNED.csv', REVIEWED / 'inputs/priority_review_decisions_SIGNED.csv'),
    ('reviewed/inputs/proposals_inventory_FROZEN.csv', REVIEWED / 'inputs/proposals_inventory_FROZEN.csv'),
    ('reviewed/inputs/stratified_review_decisions_SIGNED.csv', REVIEWED / 'inputs/stratified_review_decisions_SIGNED.csv'),
    ('reviewed/manifest_sha256_v1.json', REVIEWED / 'manifest_sha256_v1.json'),
    ('reviewed/raw_to_canonical_REVIEWED_PROPOSAL_v1.csv', REVIEWED / 'raw_to_canonical_REVIEWED_PROPOSAL_v1.csv'),
    ('reviewed/review_consolidation_metrics_v1.json', REVIEWED / 'review_consolidation_metrics_v1.json'),
    ('reviewed/review_consolidation_report_v1.md', REVIEWED / 'review_consolidation_report_v1.md'),
    ('reviewed/reviewed_proposal_register_v1.csv', REVIEWED / 'reviewed_proposal_register_v1.csv'),
    ('source/raw_to_canonical_PROPOSED_NOT_APPROVED.csv', RAW_SOURCE),
)

class FreezeError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    dig = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            dig.update(chunk)
    return dig.hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def get_source_checks(root: Path) -> dict[str, str]:
    """Validate hashes and semantic non-approval, with no writes."""
    manifest_path = root / REVIEWED / 'manifest_sha256_v1.json'
    if not manifest_path.is_file():
        raise FreezeError(f'Cannot find {manifest_path}')
    manifest = load_json(manifest_path)
    expected = {}
    for name, dig in manifest['input_sha256'].items():
        expected[f'reviewed/inputs/{name}'] = dig
    for name, dig in manifest['output_sha256'].items():
        expected[f'reviewed/{name}'] = dig
    expected['source/raw_to_canonical_PROPOSED_NOT_APPROVED.csv'] = manifest['mapping_source_sha256']
    hashes = {}
    for archive_name, source_relative in FILES:
        src = root / source_relative
        if not src.is_file():
            raise FreezeError(f'Missing source: {src}')
        actual = sha256(src)
        if archive_name in expected and actual != expected[archive_name]:
            raise FreezeError(f'Original SHA256 differs for {source_relative}; refusing freeze')
        hashes[archive_name] = actual
    metrics = load_json(root / REVIEWED / 'review_consolidation_metrics_v1.json')
    if (metrics.get('status') != 'REVIEWED_LLM_PROPOSALS_NOT_SEMANTIC_APPROVED'
            or metrics.get('raw_predicates') != 33046
            or metrics.get('revised_llm_proposed_units_after_signed_review') != 29654
            or metrics.get('signed_decisions_total') != 35
            or metrics.get('approved_semantic_merges') != 0
            or metrics.get('approved_semantic_compression_ratio') is not None
            or metrics.get('signed_decision_counts') != {
                'CANDIDATE_FOR_MERGE': 9,
                'HOLD_TYPED_REVIEW': 6,
                'REJECT_AS_PROPOSED': 20,
            }):
        raise FreezeError('Reviewed metrics do not match the verified proposal-only result')
    freeze_mapping = root / REVIEWED / 'raw_to_canonical_REVIEWED_PROPOSAL_v1.csv'
    with freeze_mapping.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        ids = set()
        total = 0
        units = set()
        for r in reader:
            total += 1
            ids.add(r['predicate_id'])
            units.add(r['effective_unit_id_AFTER_SIGNED_REVIEW_NOT_APPROVED'])
            if (r['human_merge_approved'] != 'NO'
                    or r['canonical_predicate_id'].strip()
                    or r['canonical_predicate_name'].strip()):
                raise FreezeError('Approved canonical IDs or merge claims detected: refusing freeze')
    if (total, len(ids), len(units)) != (33046, 33046, 29654):
        raise FreezeError(f'Mapping row/key/unit mismatch: {total}, {len(ids)}, {len(units)}')
    # Signed decisions are decisions *about* LLM proposals, not proof of approved merges.
    with (root / REVIEWED / 'reviewed_proposal_register_v1.csv').open('r', encoding='utf-8-sig', newline='') as f:
        decisions = list(csv.DictReader(f))
    types = Counter(x['review_decision'] for x in decisions)
    if (len(decisions) != 35 or types != Counter({'REJECT_AS_PROPOSED':20, 'HOLD_TYPED_REVIEW':6, 'CANDIDATE_FOR_MERGE':9})
            or any(x['human_signoff'] != 'YES' for x in decisions)):
        raise FreezeError('Human review decisions invalid')
    return hashes


def receipt_and_report(source_hashes: dict[str, str], frozen_at: str):
    receipt = {
        'freeze_version': VERSION,
        'status': STATUS,
        'frozen_at_utc': frozen_at,
        'artifact_scope': 'complete immutable snapshot of Week4b reviewed LLM proposal mapping and its source',
        'all_1843_clusters_processed': True,
        'raw_predicates': 33046,
        'source_llm_proposed_units': 29522,
        'reviewed_proposed_units': 29654,
        'compression_ratio_reviewed_proposals': round(33046 / 29654, 8),
        'signed_lexical_baseline_units': 33043,
        'human_decisions_signed': 35,
        'human_rejected_as_proposed': 20,
        'human_hold': 6,
        'human_candidate_for_merge_not_approved': 9,
        'rejected_or_held_proposal_reductions_removed': 132,
        'semantic_merges_approved': 0,
        'semantic_compression_ratio_approved': None,
        'semantic_precision_recall_f1': None,
        'read_only_freeze_input_verification': True,
        'source_files_sha256': dict(sorted(source_hashes.items())),
        'limitations': [
            'The 29654 result is an LLM proposal after applying human vetoes, not a semantically approved canonical register.',
            '35 of 1814 merge proposals have signed human decisions; 1779 are not signed here.',
            '9 signed CANDIDATE_FOR_MERGE decisions are candidates, never semantic approvals.',
            'Some signed reviews lack evidence assertion IDs or rationale; the freeze does not add these.',
            'Sampled evidence is not exhaustive verification of every assertion.',
            'Gold Week4a validates extraction, not pairwise predicate semantic equivalence.',
            'No changes to Neo4j, Azure, frozen Week3/Week4a artifacts or the original source files.',
        ],
    }
    report = f'''# Week 4b â€” Freeze del registro delle proposte revisionate

**Versione:** `{VERSION}`
**Stato:** `{STATUS}`
**Timestamp UTC:** `{frozen_at}`

## Oggetto del freeze

Questo freeze conserva **le proposte LLM e il mapping revisionato**, non dichiara completata
una validazione semantica globale e non pubblica predicati canonici approvati.

| Indicatore | Valore |
|---|---:|
| Predicati raw | 33.046 |
| Cluster LLM completati | 1.843/1.843 |
| Proposte di fusione nell'inventario | 1.814 |
| UnitÃ  LLM proposte prima della revisione | 29.522 |
| UnitÃ  LLM proposte dopo la revisione | **29.654** |
| Compression ratio delle proposte revisionate | **1,11438592Ã—** |
| Decisioni firmate | 35 (20 reject, 6 hold, 9 candidate) |
| Riduzioni LLM escluse dai blocchi firmati | 132 |
| UnitÃ  baseline lessicale firmata | 33.043 |
| Fusioni semantiche approvate | **0** |
| Compression ratio semantico approvato | **Non disponibile** |
| F1 equivalenza canonica | **Non disponibile** |

## TracciabilitÃ 

La cartella `reviewed/` contiene i risultati originali, le decisioni firmate, i
report e il manifest dell'esperimento; `source/` contiene il mapping LLM precedente
alla revisione. `freeze_receipt.json` registra SHA-256 di ciascun file conservato;
`freeze_manifest_sha256.csv` registra anche hash e dimensioni delle copie interne.
Il programma `src/week4b_freeze_reviewed_proposals.py --verify` controlla
questi hash e verifica che le copie congelate corrispondano alle sorgenti originali,
quando ancora presenti nel progetto.

## Limiti dichiarati

- Le 35 revisioni coprono solo parte delle 1.814 proposte. Non rappresentano una
  validazione esaustiva nÃ© una stima statistica della precisione globale.
- `CANDIDATE_FOR_MERGE` non autorizza fusioni; `REJECT_AS_PROPOSED` e
  `HOLD_TYPED_REVIEW` impediscono l'adozione automatica della fusione globale.
- Gli eventuali sottogruppi indicati negli appunti umani sono raccomandazioni non
  applicate automaticamente al mapping.
- Alcune firme non hanno motivazioni o assertion ID completi: non sono stati
  aggiunti dati mancanti.
- Il Gold Week 4a e il Gate 2 Week 3 restano congelamenti separati; questa
  ricevuta non ne sostituisce gli audit.
- Il Knowledge Graph originale non Ã¨ stato scritto o modificato.

**Uso nella tesi:** chiamare il dato **compression ratio delle proposte
canoniche revisionate**; non chiamarlo compression ratio semantico validato.
'''
    return receipt, report


def json_bytes(data: dict) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def archive_manifest(root: Path, receipt: dict) -> bytes:
    # Only 10 copied files; do not include self-referential manifest or receipt hashes.
    lines = ['relative_path,bytes,sha256']
    for name, _ in FILES:
        p = root / name
        lines.append(f'{name},{p.stat().st_size},{sha256(p)}')
        if sha256(p) != receipt['source_files_sha256'][name]:
            raise FreezeError(f'Snapshot hash error: {name}')
    return ('\n'.join(lines) + '\n').encode('utf-8')


def freeze(root: Path):
    source_hashes = get_source_checks(root)
    target = root / FROZEN
    if target.exists():
        verify(root)
        return 'ALREADY_FROZEN_VERIFIED'
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.week4b-freeze-tmp-', dir=target.parent) as tmp:
        stage = Path(tmp)
        for name, src in FILES:
            dst = stage / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / src, dst)
        now = datetime.now(timezone.utc).isoformat(timespec='seconds')
        receipt, report = receipt_and_report(source_hashes, now)
        (stage / 'freeze_report.md').write_text(report, encoding='utf-8', newline='\n')
        (stage / 'freeze_manifest_sha256.csv').write_bytes(archive_manifest(stage, receipt))
        receipt['freeze_report_sha256'] = sha256(stage / 'freeze_report.md')
        receipt['freeze_manifest_sha256'] = sha256(stage / 'freeze_manifest_sha256.csv')
        (stage / 'freeze_receipt.json').write_bytes(json_bytes(receipt))
        stage.rename(target)
    verify(root)
    return 'FROZEN'


def verify(root: Path):
    folder = root / FROZEN
    for name in ('freeze_receipt.json', 'freeze_report.md', 'freeze_manifest_sha256.csv'):
        if not (folder / name).is_file():
            raise FreezeError(f'Missing freeze file: {folder/name}')
    receipt = load_json(folder / 'freeze_receipt.json')
    if receipt.get('freeze_version') != VERSION or receipt.get('status') != STATUS:
        raise FreezeError('Freeze receipt version or status mismatch')
    if (receipt.get('freeze_report_sha256') != sha256(folder / 'freeze_report.md')
            or receipt.get('freeze_manifest_sha256') != sha256(folder / 'freeze_manifest_sha256.csv')):
        raise FreezeError('Freeze report or manifest SHA mismatch')
    expected = receipt.get('source_files_sha256', {})
    if len(expected) != len(FILES):
        raise FreezeError('Freeze receipt missing tracked sources')
    with (folder / 'freeze_manifest_sha256.csv').open('r', encoding='utf-8', newline='') as f:
        manifest_rows = list(csv.DictReader(f))
    names = {name for name, _ in FILES}
    if len(manifest_rows) != len(FILES) or {r['relative_path'] for r in manifest_rows} != names:
        raise FreezeError('Freeze archive manifest incomplete')
    for r in manifest_rows:
        name = r['relative_path']
        file = folder / name
        if not file.is_file() or int(r['bytes']) != file.stat().st_size:
            raise FreezeError(f'Freeze missing file or incorrect size: {name}')
        actual = sha256(file)
        if actual != r['sha256'] or actual != expected[name]:
            raise FreezeError(f'Freeze SHA mismatch: {name}')
    # Check source files as well, so local validation is tied to original data.
    if expected != get_source_checks(root):
        raise FreezeError('Freeze and live source digests differ')
    return receipt


def main():
    parser = argparse.ArgumentParser(description='Freeze verified Week4b reviewed LLM proposal snapshot; no semantic approval.')
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check-only', action='store_true')
    modes.add_argument('--freeze', action='store_true')
    modes.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    try:
        if args.check_only:
            digests = get_source_checks(PROJECT)
            print(f'FREEZE INPUT PASS: {len(digests)} original files; 33046 raw; 29654 proposed units; 35 signed decisions; 0 approved merges')
            print('CHECK-ONLY PASS: zero writes; zero Azure/Neo4j')
        elif args.freeze:
            outcome = freeze(PROJECT)
            print(f'{outcome}: {PROJECT / FROZEN}')
            print('Freeze of reviewed LLM proposals, NOT approved semantic canonicalization; no Azure/Neo4j')
        else:
            receipt = verify(PROJECT)
            print(f'FREEZE VERIFY PASS: {receipt["raw_predicates"]} raw, {receipt["reviewed_proposed_units"]} proposed units; all hashes match')
            print('Semantic merges approved: 0; this is a proposal snapshot')
    except (FreezeError, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f'FAIL: {exc}\n')


if __name__ == '__main__':
    main()
