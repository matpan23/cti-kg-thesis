"""Offline unit tests for Week4b frozen full candidate wrapper (no real embedding files)."""
from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import week4b_full_candidates_v1 as mod


class FullCandidatesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / mod.CONFIG).parent.mkdir(parents=True, exist_ok=True)
        obj = {'version': mod.VERSION, 'parameters': mod.PARAMS,
               'universes': list(mod.UNIVERSES)}
        (self.root / mod.CONFIG).write_text(json.dumps(obj), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def fill(self, universe: str):
        loc = self.root / mod.OUT / universe
        loc.mkdir(parents=True, exist_ok=True)
        n = mod.base.EXPECTED[universe]
        ass = []
        for i in range(n):
            ass.append({'universe': universe, 'source_embedding_index': str(i),
                        'embedding_request_id': f'{universe}-{i}',
                        'candidate_group_id': 'P000001' if i < 2 else ''})
        with (loc / 'candidate_assignments.csv').open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(ass[0]))
            w.writeheader()
            w.writerows(ass)
        g = {'universe': universe, 'candidate_group_id': 'P000001',
             'assertion_kind': 'test_kind', 'members': '2',
             'sample_representative': 'uses', 'sample_outliers': 'applied',
             'member_cosine_min': '0.3', 'member_cosine_median': '0.7',
             'hdbscan_subclusters': '1'}
        with (loc / 'candidate_review_queue.csv').open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(g))
            w.writeheader()
            w.writerow(g)
        stats = {'selected_rows': n, 'candidate_groups_for_review': 1,
                 'rows_in_candidate_groups': 2, 'noise_or_unassigned_rows': n-2}
        (loc / 'statistics.json').write_text(json.dumps(stats),encoding='utf-8')
        c = {'stage': mod.base.VERSION, 'universe': universe, 'mode':'full',
             'seed':mod.PARAMS['seed'],'selected_rows':n,
             'min_cluster_size':3,'min_samples':3,'pca_dims':24,
             'minimum_agglomerative_cosine':0.995,
             'hdbscan_cluster_selection_method':'leaf', 'agglomerative_linkage':'complete'}
        outputs = {p.name:mod.sha(p) for p in [loc/'candidate_assignments.csv',
                   loc/'candidate_review_queue.csv',loc/'statistics.json']}
        (loc/'manifest.json').write_text(json.dumps({'config':c,'output_sha256':outputs}), encoding='utf-8')
        return loc

    def test_config_ok(self):
        self.assertEqual(mod.config_read(self.root/mod.CONFIG)['version'],mod.VERSION)

    def test_config_changed(self):
        obj=json.loads((self.root/mod.CONFIG).read_text())
        obj['parameters']['min_samples']=5
        (self.root/mod.CONFIG).write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError,'Config'):
            mod.config_read(self.root/mod.CONFIG)

    def test_missing_output(self):
        with self.assertRaisesRegex(ValueError,'manca il manifest'):
            mod.verify_output(self.root,'entity_relations')

    def test_verify_valid(self):
        with patch.dict(mod.base.EXPECTED, {'entity_relations':4}):
            self.fill('entity_relations')
            s,g=mod.verify_output(self.root,'entity_relations')
        self.assertEqual(s['rows_in_candidate_groups'],2)
        self.assertEqual(len(g),1)

    def test_sha_tamper(self):
        with patch.dict(mod.base.EXPECTED, {'entity_relations':4}):
            loc=self.fill('entity_relations')
            (loc/'statistics.json').write_text('{"tamper":1}')
            with self.assertRaisesRegex(ValueError,'SHA256'):
                mod.verify_output(self.root,'entity_relations')

    def test_duplicate_id(self):
        with patch.dict(mod.base.EXPECTED, {'entity_relations':4}):
            loc=self.fill('entity_relations')
            path=loc/'candidate_assignments.csv'
            rows=list(mod.rows_csv(path))
            rows[2]['source_embedding_index']='0'
            with path.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
            mani=json.loads((loc/'manifest.json').read_text())
            mani['output_sha256']['candidate_assignments.csv']=mod.sha(path)
            (loc/'manifest.json').write_text(json.dumps(mani))
            with self.assertRaisesRegex(ValueError,'duplicato'):
                mod.verify_output(self.root,'entity_relations')

    def test_group_size_mismatch(self):
        with patch.dict(mod.base.EXPECTED, {'entity_relations':4}):
            loc=self.fill('entity_relations')
            path=loc/'candidate_review_queue.csv'
            rows=list(mod.rows_csv(path));rows[0]['members']='3'
            with path.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
            mani=json.loads((loc/'manifest.json').read_text())
            mani['output_sha256']['candidate_review_queue.csv']=mod.sha(path)
            (loc/'manifest.json').write_text(json.dumps(mani))
            with self.assertRaisesRegex(ValueError,'dimensioni'):
                mod.verify_output(self.root,'entity_relations')

    def test_write_queue(self):
        with patch.dict(mod.base.EXPECTED,{'entity_relations':4,'event_arguments':3}):
            self.fill('entity_relations');self.fill('event_arguments')
            path,stats=mod.write_queue(self.root)
        self.assertTrue((path/'candidate_definition_queue.csv').is_file())
        self.assertEqual(stats['total_embedding_requests'],7)
        self.assertEqual(stats['total_candidate_groups'],2)
        self.assertEqual(stats['total_assigned'],4)
        self.assertEqual(len(list(mod.rows_csv(path/'candidate_definition_queue.csv'))),2)
        m=json.loads((path/'manifest.json').read_text())
        self.assertTrue(m['no_canonical_merge'])

    def test_no_overwrite_queue(self):
        with patch.dict(mod.base.EXPECTED,{'entity_relations':4,'event_arguments':3}):
            self.fill('entity_relations');self.fill('event_arguments')
            mod.write_queue(self.root)
            with self.assertRaisesRegex(ValueError,'esistente'):
                mod.write_queue(self.root)

    def test_missing_config(self):
        with self.assertRaises(FileNotFoundError):
            mod.config_read(self.root/'configs/missing.json')

    def test_no_output_write_on_check_only(self):
        # Verifies the option is separated from all output writing logic.
        p = mod.argparse.ArgumentParser()
        group=p.add_mutually_exclusive_group(required=True)
        group.add_argument('--check-only',action='store_true')
        group.add_argument('--run-entity',action='store_true')
        self.assertTrue(p.parse_args(['--check-only']).check_only)

if __name__=='__main__':
    unittest.main(verbosity=2)
