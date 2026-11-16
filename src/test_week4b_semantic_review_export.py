"""Run from root: python tests/test_week4b_semantic_review_export.py"""
from __future__ import annotations
import csv
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / 'src' / 'week4b_semantic_review_export.py'
spec = importlib.util.spec_from_file_location('semantic_review', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for universe in mod.UNIVERSES:
            d = self.root / mod.INPUT_REL / universe
            d.mkdir(parents=True)
            assignments = [
                {'candidate_group_id': 'P000001' if i < 5 else '',
                 'embedding_text': f'predicate {i}', 'assertion_kind': 'ENTITY_RELATION',
                 'embedding_request_id': f'{universe}_{i}', 'source_embedding_index': str(i),
                 'hdbscan_membership_probability': '0.8'} for i in range(8)
            ]
            groups = [{'candidate_group_id': 'P000001', 'assertion_kind': 'ENTITY_RELATION',
                       'members': '5', 'sample_representative': 'predicate 0',
                       'sample_outliers': 'predicate 4', 'member_cosine_min': '0.45',
                       'member_cosine_median': '0.77', 'review_status': 'PENDING'}]
            write_csv(d / 'candidate_assignments.csv', list(assignments[0]), assignments)
            write_csv(d / 'candidate_review_queue.csv', list(groups[0]), groups)
            (d / 'statistics.json').write_text(json.dumps({
                'selected_rows': 8, 'candidate_groups_for_review': 1,
                'noise_or_unassigned_rows': 3, 'rows_in_candidate_groups': 5,
            }), encoding='utf-8')
            hashes = {f: mod.sha256(d / f) for f in mod.SOURCE_FILES}
            (d / 'manifest.json').write_text(json.dumps({
                'config': {'stage': 'week4b_clustering_candidates_v1',
                           'mode': 'pilot', 'universe': universe},
                'output_sha256': hashes,
            }), encoding='utf-8')

    def test_sources_integrity(self):
        for u in mod.UNIVERSES:
            ass, groups, stats, hashes = mod.verify_universe(self.root / mod.INPUT_REL, u)
            self.assertEqual((len(ass), len(groups)), (8, 1))

    def test_export_counts(self):
        data = {u: mod.verify_universe(self.root / mod.INPUT_REL, u) for u in mod.UNIVERSES}
        groups, members, noise, priority = mod.generate_records(data)
        self.assertEqual((len(groups), len(members), len(noise)), (2, 10, 6))
        self.assertEqual(groups[0]['risk_priority'], 'HIGH')
        self.assertTrue(all(r['equivalent_to_representative'] == '' for r in members))

    def test_exports_and_resume_safe(self):
        data = {u: mod.verify_universe(self.root / mod.INPUT_REL, u) for u in mod.UNIVERSES}
        mod.publish(self.root, data)
        reviewfile = self.root / mod.OUTPUT_REL / 'review_members.csv'
        reviewfile.write_text(reviewfile.read_text(encoding='utf-8'), encoding='utf-8')
        before = mod.sha256(reviewfile)
        mod.publish(self.root, data)
        self.assertEqual(before, mod.sha256(reviewfile))
        mod.validate_annotations(self.root)

    def test_changed_source_rejected(self):
        p = self.root / mod.INPUT_REL / 'entity_relations' / 'candidate_assignments.csv'
        p.write_bytes(p.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            mod.verify_universe(self.root / mod.INPUT_REL, 'entity_relations')

    def test_annotation_invalid_rejected(self):
        data = {u: mod.verify_universe(self.root / mod.INPUT_REL, u) for u in mod.UNIVERSES}
        mod.publish(self.root, data)
        p = self.root / mod.OUTPUT_REL / 'review_groups.csv'
        rows = mod.read_csv(p)
        rows[0]['group_decision'] = 'WRONG'
        write_csv(p, list(rows[0]), rows)
        with self.assertRaises(ValueError):
            mod.validate_annotations(self.root)


if __name__ == '__main__':
    unittest.main(verbosity=2)
