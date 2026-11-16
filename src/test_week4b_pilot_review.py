"""Tests of the STEP11B offline review utility (no Azure, no real user files)."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
import csv

SRC = Path(__file__).resolve().parents[1] / 'src' / 'week4b_pilot_review.py'
spec = importlib.util.spec_from_file_location('week4b_pilot_review', SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class ReviewTests(unittest.TestCase):
    def test_md_escaping(self):
        self.assertEqual(mod.md_text('uses|deploys'), 'uses\\|deploys')

    def test_expected_count_and_hash_validation(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / mod.SOURCES / 'entity_relations'
            folder.mkdir(parents=True)
            with (folder/'candidate_assignments.csv').open('w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=['candidate_group_id', 'assertion_kind'])
                w.writeheader()
                w.writerows([{'candidate_group_id': 'P000001', 'assertion_kind':'relation'} for _ in range(800)])
            with (folder/'candidate_review_queue.csv').open('w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=['candidate_group_id','assertion_kind','members','review_status'])
                w.writeheader()
                w.writerow({'candidate_group_id':'P000001','assertion_kind':'relation','members':'800','review_status':'PENDING'})
            (folder/'statistics.json').write_text(json.dumps({'selected_rows':800,'candidate_groups_for_review':1,
               'noise_or_unassigned_rows':0,'rows_in_candidate_groups':800,'hdbscan_clusters':1}), encoding='utf-8')
            hashes = {n:mod.sha256(folder/n) for n in ('candidate_assignments.csv','candidate_review_queue.csv','statistics.json')}
            (folder/'manifest.json').write_text(json.dumps({'config':{'stage':mod.EXPECTED_STAGE,
                'universe':'entity_relations','mode':'pilot'},'output_sha256':hashes}), encoding='utf-8')
            r, gs = mod.check_universe(root, 'entity_relations')
            self.assertEqual(r['assigned'], 800)
            self.assertEqual(len(gs), 1)
            (folder/'statistics.json').write_text('tampered', encoding='utf-8')
            with self.assertRaises(ValueError):
                mod.check_universe(root, 'entity_relations')

    def test_report_does_not_assert_canonicalization(self):
        result = mod.render_report([{'universe':'entity_relations','rows':800,'candidate_groups':0,
            'assigned':0,'unassigned':800,'unassigned_percent':100.0}], [], 5)
        self.assertIn('CANDIDATI', result)
        self.assertIn('non sono canonicalizzati', result)


if __name__ == '__main__':
    unittest.main()
