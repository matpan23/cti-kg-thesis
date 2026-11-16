"""Offline synthetic unit tests; NO user data, NO Azure. Run from project root:
    python -m unittest discover -s tests -p 'test_week4b_clustering_candidates.py' -v
"""
from __future__ import annotations
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parent.parent / 'src' / 'week4b_clustering_candidates.py'
spec = importlib.util.spec_from_file_location('week4b_clustering_candidates', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class Tests(unittest.TestCase):
    def test_selection_deterministic(self):
        a = mod.select_indices(100, 'pilot', 50, 'entity_relations')
        b = mod.select_indices(100, 'pilot', 50, 'entity_relations')
        self.assertEqual(len(a), 50)
        np.testing.assert_array_equal(a, b)
        np.testing.assert_array_equal(mod.select_indices(100, 'full', 50, 'entity_relations'), np.arange(100))

    def test_pca_cosine_no_input_mutation(self):
        rng = np.random.default_rng(30)
        x = rng.normal(size=(64, 40)).astype('float32')
        original = x.copy()
        red, stats = mod.reduce_features(x, 8, mod.SEED)
        self.assertEqual(red.shape, (64, 8))
        self.assertTrue(np.isfinite(red).all())
        np.testing.assert_allclose(np.linalg.norm(red, axis=1), 1.0, atol=1e-5)
        np.testing.assert_array_equal(x, original)
        self.assertGreater(stats['pca_explained_variance_ratio_sum'], 0)

    def test_proposal_is_only_candidate_and_separates_kinds(self):
        rng = np.random.default_rng(42)
        centers = np.eye(3, 40, dtype=np.float32)
        xs = []
        rows = []
        for kind in ('relation', 'event'):
            for group in range(3):
                for i in range(20):
                    xs.append(centers[group] + 0.008*rng.normal(size=40))
                    rows.append({'embedding_request_id': f'{kind}-{group}-{i}',
                                 'embedding_text': f'{kind} clause {group}-{i}',
                                 'assertion_kind': kind})
        vectors = np.asarray(xs, dtype='float32')
        a, s, stats = mod.compute_candidates(vectors, rows, np.arange(len(rows)),
                                             min_cluster_size=5, min_samples=4,
                                             pca_dims=8, min_cosine=.97)
        self.assertEqual(len(a), len(rows))
        self.assertEqual(stats['selected_rows'], len(rows))
        self.assertTrue(all(r['review_status'] == 'PENDING' for r in s))
        by_id = {c['candidate_group_id']: c['assertion_kind'] for c in s}
        for item in a:
            if item['candidate_group_id']:
                self.assertEqual(by_id[item['candidate_group_id']], item['assertion_kind'])
        self.assertNotIn('canonical_predicate', a[0])

    def test_validated_previous_output(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t)
            config = {'stage': 'test'}
            files = {}
            for name in ('candidate_assignments.csv', 'candidate_review_queue.csv', 'statistics.json'):
                fp = out / name
                fp.write_text(name, encoding='utf-8')
                files[name] = mod.sha256_file(fp)
            (out/'manifest.json').write_text(json.dumps({'config': config, 'output_sha256': files}), encoding='utf-8')
            mod.verify_previous_output(out, config)
            (out/'statistics.json').write_text('tampered', encoding='utf-8')
            with self.assertRaises(ValueError):
                mod.verify_previous_output(out, config)

    def test_spreadsheet_formula_guard(self):
        self.assertEqual(mod.safe_csv('=1+1'), "'=1+1")
        self.assertEqual(mod.safe_csv('uses'), 'uses')

if __name__ == '__main__':
    unittest.main()
