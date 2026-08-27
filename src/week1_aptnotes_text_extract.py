from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import fitz  # PyMuPDF
import yaml


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def sanitize(value: str, max_len: int = 90) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', (value or '').strip())
    value = re.sub(r'\s+', ' ', value).strip(' .')
    return (value or 'unnamed')[:max_len]


def extract_pdf_text(pdf_path: Path) -> tuple[str, list[dict], int]:
    """Extract embedded PDF text only. No OCR is performed."""
    doc = fitz.open(pdf_path)
    parts: list[str] = []
    page_rows: list[dict] = []
    offset = 0
    separator = '\n\f\n'

    for page_no, page in enumerate(doc, start=1):
        page_text = page.get_text('text', sort=False) or ''
        if page_no > 1:
            parts.append(separator)
            offset += len(separator)

        start = offset
        parts.append(page_text)
        offset += len(page_text)
        end = offset

        page_rows.append({
            'page_number': page_no,
            'start_offset': start,
            'end_offset': end,
            'characters': len(page_text),
            'non_whitespace_characters': len(re.sub(r'\s', '', page_text)),
        })

    page_count = len(doc)
    doc.close()
    return ''.join(parts), page_rows, page_count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding='utf-8'))

    input_csv = Path(cfg['paths']['successful_reports_csv'])
    output_dir = Path(cfg['paths']['output_dir'])
    text_dir = Path(cfg['paths']['text_dir'])
    output_dir.mkdir(parents=True, exist_ok=True)
    text_dir.mkdir(parents=True, exist_ok=True)

    min_chars = int(cfg['quality']['minimum_text_characters'])
    min_non_ws = int(cfg['quality']['minimum_non_whitespace_characters'])

    entries = load_csv(input_csv)
    if not entries:
        raise SystemExit(f'No rows in {input_csv}')

    groups = defaultdict(list)
    for row in entries:
        expected = (row.get('expected_sha1') or '').strip().lower()
        if not expected:
            raise SystemExit('A successful report row is missing expected_sha1')
        groups[expected].append(row)

    duplicate_groups = []
    for sha1, rows in groups.items():
        if len(rows) > 1:
            duplicate_groups.append({
                'sha1': sha1,
                'entry_count': len(rows),
                'selection_ranks': ';'.join(str(r.get('selection_rank', '')) for r in rows),
                'titles': ' || '.join((r.get('Title') or '').replace('\n', ' ') for r in rows),
                'sources': ';'.join(sorted({(r.get('Source_canonical') or '').strip() for r in rows})),
            })

    unique_rows = []
    entry_rows = []
    page_rows_all = []
    extraction_counts = Counter()

    for expected_sha1, group_rows in sorted(
        groups.items(), key=lambda item: min(int(r['selection_rank']) for r in item[1])
    ):
        representative = sorted(group_rows, key=lambda r: int(r['selection_rank']))[0]
        local_path = Path((representative.get('local_path') or '').strip())

        base = {
            'document_sha1': expected_sha1,
            'representative_selection_rank': representative.get('selection_rank', ''),
            'representative_title': representative.get('Title', ''),
            'representative_source': representative.get('Source_canonical', ''),
            'source_file': local_path.as_posix(),
            'page_count': '', 'characters': '', 'non_whitespace_characters': '',
            'text_sha256': '', 'text_path': '', 'status': '', 'error': '',
        }

        if not local_path.exists():
            base['status'] = 'EXTRACTION_FAILED'
            base['error'] = 'Downloaded file missing on disk'
            unique_rows.append(base)
            extraction_counts[base['status']] += 1
            continue

        actual_sha1 = sha1_file(local_path)
        if actual_sha1 != expected_sha1:
            base['status'] = 'EXTRACTION_FAILED'
            base['error'] = f'SHA-1 preflight mismatch: {actual_sha1}'
            unique_rows.append(base)
            extraction_counts[base['status']] += 1
            continue

        if local_path.suffix.lower() != '.pdf':
            base['status'] = 'UNSUPPORTED_FORMAT'
            base['error'] = f"Expected PDF, got {local_path.suffix or 'no extension'}"
            unique_rows.append(base)
            extraction_counts[base['status']] += 1
            continue

        try:
            text, page_map, page_count = extract_pdf_text(local_path)
            text_bytes = text.encode('utf-8')
            text_sha256 = sha256_bytes(text_bytes)
            non_ws = len(re.sub(r'\s', '', text))

            year = (representative.get('Year') or 'unknown').strip() or 'unknown'
            rank = int(representative['selection_rank'])
            title_part = sanitize(Path(representative.get('Filename_metadata', '')).stem)
            out_year_dir = text_dir / sanitize(year)
            out_year_dir.mkdir(parents=True, exist_ok=True)
            text_path = out_year_dir / f'{rank:04d}__{expected_sha1[:12]}__{title_part}.txt'
            text_path.write_bytes(text_bytes)

            status = 'EXTRACTED_OK' if len(text) >= min_chars and non_ws >= min_non_ws else 'REVIEW_REQUIRED_LOW_TEXT'

            base.update({
                'page_count': page_count,
                'characters': len(text),
                'non_whitespace_characters': non_ws,
                'text_sha256': text_sha256,
                'text_path': text_path.as_posix(),
                'status': status,
            })
            unique_rows.append(base)
            extraction_counts[status] += 1

            for page in page_map:
                page_rows_all.append({'document_sha1': expected_sha1, 'text_path': text_path.as_posix(), **page})

        except Exception as exc:
            base['status'] = 'EXTRACTION_FAILED'
            base['error'] = f'{type(exc).__name__}: {exc}'
            unique_rows.append(base)
            extraction_counts[base['status']] += 1

    unique_by_sha1 = {r['document_sha1']: r for r in unique_rows}

    for row in sorted(entries, key=lambda r: int(r['selection_rank'])):
        sha1 = (row.get('expected_sha1') or '').strip().lower()
        doc = unique_by_sha1[sha1]
        entry_rows.append({
            'selection_rank': row.get('selection_rank', ''),
            'Title': row.get('Title', ''),
            'Source_raw': row.get('Source_raw', ''),
            'Source_canonical': row.get('Source_canonical', ''),
            'Date': row.get('Date', ''),
            'Year': row.get('Year', ''),
            'Filename_metadata': row.get('Filename_metadata', ''),
            'Box_link': row.get('Box_link', ''),
            'document_sha1': sha1,
            'source_file': doc['source_file'],
            'text_path': doc['text_path'],
            'text_sha256': doc['text_sha256'],
            'extraction_status': doc['status'],
            'is_exact_duplicate_entry': 'YES' if len(groups[sha1]) > 1 else 'NO',
            'duplicate_group_size': len(groups[sha1]),
        })

    unique_fields = [
        'document_sha1', 'representative_selection_rank', 'representative_title',
        'representative_source', 'source_file', 'page_count', 'characters',
        'non_whitespace_characters', 'text_sha256', 'text_path', 'status', 'error',
    ]
    write_csv(output_dir / 'aptnotes_unique_document_manifest.csv', unique_rows, unique_fields)

    entry_fields = [
        'selection_rank', 'Title', 'Source_raw', 'Source_canonical', 'Date', 'Year',
        'Filename_metadata', 'Box_link', 'document_sha1', 'source_file', 'text_path',
        'text_sha256', 'extraction_status', 'is_exact_duplicate_entry', 'duplicate_group_size',
    ]
    write_csv(output_dir / 'aptnotes_entry_text_manifest.csv', entry_rows, entry_fields)

    write_csv(
        output_dir / 'aptnotes_duplicate_sha1_groups.csv', duplicate_groups,
        ['sha1', 'entry_count', 'selection_ranks', 'titles', 'sources']
    )

    write_csv(
        output_dir / 'aptnotes_page_offsets.csv', page_rows_all,
        ['document_sha1', 'text_path', 'page_number', 'start_offset', 'end_offset', 'characters', 'non_whitespace_characters']
    )

    review_rows = [{**r, 'human_usable': '', 'notes': ''} for r in unique_rows if r['status'] != 'EXTRACTED_OK']
    write_csv(output_dir / 'manual_text_quality_review.csv', review_rows, unique_fields + ['human_usable', 'notes'])

    duplicate_extra_entries = sum(max(0, len(v) - 1) for v in groups.values())
    extracted_unique = sum(extraction_counts[s] for s in ['EXTRACTED_OK', 'REVIEW_REQUIRED_LOW_TEXT'])

    summary = {
        'experiment_id': cfg['experiment']['id'],
        'seed': cfg['experiment']['seed'],
        'input_successful_aptnotes_entries': len(entries),
        'unique_sha1_documents': len(groups),
        'exact_duplicate_sha1_groups': len(duplicate_groups),
        'exact_duplicate_extra_entries': duplicate_extra_entries,
        'unique_documents_text_extracted': extracted_unique,
        'status_counts': dict(extraction_counts),
        'quality_thresholds': {
            'minimum_text_characters': min_chars,
            'minimum_non_whitespace_characters': min_non_ws,
        },
        'pymupdf_version': fitz.VersionBind,
        'ocr_used': False,
        'text_representation': "PyMuPDF page.get_text('text') joined with page separator \\n\\f\\n",
        'important_note': (
            'This step extracts embedded PDF text only. Low-text documents are flagged for manual review; '
            'OCR is not run automatically. IoC/entity offsets later refer to the saved extracted-text snapshot, '
            'whose SHA-256 is recorded.'
        ),
    }

    (output_dir / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')

    print('WEEK1_APTNOTES_TEXT_EXTRACTION_OK')
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f'Outputs written to: {output_dir}')
    print('\nNEXT_ACTION: inspect summary.json and manual_text_quality_review.csv before combined deduplication.')


if __name__ == '__main__':
    main()
