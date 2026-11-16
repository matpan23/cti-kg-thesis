"""Test con fixture sintetiche, niente Azure, niente dataset del progetto.
python src/test_week4b_step11g_offline_calibration.py
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

MODULE = Path(__file__).with_name('week4b_step11g_offline_calibration.py')
spec = importlib.util.spec_from_file_location('step11g', MODULE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def fake_rows():
    review = []
    ass = []
    defs = []
    for u, kind, count in [('entity_relations', 'ERQ', 231), ('event_arguments', 'EAQ', 307)]:
        group_count = 25 if u == 'entity_relations' else 24
        for j in range(count):
            gid = f'P{j % group_count + 1:06d}'
            rid = f'{kind}-{j:05d}'
            review.append({'universe': u, 'candidate_group_id': gid,
                'embedding_request_id': rid, 'source_embedding_index': str(j),
                'embedding_text': f'foo{j}', 'group_representative': f'foo{j-(j//group_count)*group_count}'})
    return review, ass, defs


class Step11GTests(unittest.TestCase):
    def test_complete_linkage_separates_opposites(self):
        v = np.array([[1.,0.],[0.99,0.1],[-1.,0.]])
        labs, sim = m.strict_subclusters(v, 0.90)
        self.assertEqual(labs[0], labs[1])
        self.assertNotEqual(labs[0], labs[2])

    def test_complete_linkage_strict_pairwise(self):
        v = np.array([[1.,0.],[0.8,0.6],[0.28,0.96]])
        labels, sim = m.strict_subclusters(v, .75)
        # A~B, B~C, but A not similar enough to C, so no 3-way chain.
        self.assertTrue(len(set(labels)) > 1)
        for label in set(labels):
            ix = [i for i, x in enumerate(labels) if x == label]
            for i in ix:
                for j in ix:
                    self.assertGreaterEqual(sim[i,j], .75 - 1e-8)

    def test_monotonicity(self):
        v = np.array([[1,0], [0.9,0.1], [0.1,0.9], [0,1]], dtype=float)
        low, _ = m.strict_subclusters(v, .4)
        high, _ = m.strict_subclusters(v, .95)
        self.assertGreaterEqual(len(set(high)), len(set(low)))

    def test_singleton(self):
        labels, sim = m.strict_subclusters(np.array([[1,1]],dtype=float), .9)
        self.assertEqual(labels, [1])
        self.assertEqual(sim.shape, (1,1))

    def test_invalid_embedding(self):
        with self.assertRaises(ValueError):
            m.strict_subclusters(np.array([[0,0],[1,0]],dtype=float),.8)

    def test_safe_csv_formula_guard(self):
        self.assertEqual(m.csv_safe('=SUM(1,2)'), "'=SUM(1,2)")
        self.assertEqual(m.csv_safe('normal'), 'normal')

    def test_check_duplicate(self):
        r, _, _ = fake_rows()
        with self.assertRaises(ValueError):
            m.verify_tables(r + [r[0]], [], [])

    def test_reject_forged_provenance(self):
        r, _, _ = fake_rows()
        fake = dict(r[0], judgement='EQUIVALENT', provenance_certified='YES', evaluation_scope='PREDICATE_ONLY')
        with self.assertRaises(ValueError):
            m.verify_tables(r, [fake], [])

    def test_sweep_aggregation(self):
        rows = [{'member_cosine_threshold': t,'original_member_pairs': 10,'retained_member_pairs': 6,
                 'subclusters': 2,'singletons': 1,
                 'llm_different_to_rep_still_together': 0,
                 'llm_nonidentical_equivalent_to_rep_still_together': 1}
                for t in [.7,.8] for _ in range(15)]
        summ = m.summarise_thresholds(rows,[.7,.8])
        self.assertEqual(summ[0]['original_pairs'],150)
        self.assertEqual(summ[0]['retained_pairs'],90)
        self.assertEqual(summ[0]['subgroups_proposed'],30)

    def test_invalid_thresholds_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)/'cfg.yaml'
            f.write_text('version: step11g_v1\nmember_cosine_thresholds: [0.9, 0.8]\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                m.load_configuration(f)

    def test_scope_never_crosses(self):
        group = {('entity_relations','P000001'): [
            {'universe':'entity_relations','candidate_group_id':'P000001','embedding_request_id':'ERQ-1',
             'embedding_text':'a', 'group_representative':'a', 'judgement':'EQUIVALENT', 'reason':''},
            {'universe':'entity_relations','candidate_group_id':'P000001','embedding_request_id':'ERQ-2',
             'embedding_text':'b', 'group_representative':'a', 'judgement':'DIFFERENT', 'reason':''}],
            ('event_arguments','P000001'): [
            {'universe':'event_arguments','candidate_group_id':'P000001','embedding_request_id':'EAQ-1',
             'embedding_text':'a', 'group_representative':'a', 'judgement':'EQUIVALENT', 'reason':''},
            {'universe':'event_arguments','candidate_group_id':'P000001','embedding_request_id':'EAQ-2',
             'embedding_text':'b', 'group_representative':'a', 'judgement':'DIFFERENT', 'reason':''}],
        }
        members = {(k,r['embedding_request_id']): {'source_embedding_index':str(i)}
                    for k in ['entity_relations','event_arguments'] for i,r in enumerate(group[(k,'P000001')])}
        vectors = {'entity_relations': np.array([[1.,0.],[0.,1.]]),
                   'event_arguments': np.array([[1.,0.],[1.,0.]])}
        g, s, a, q = m.analyze_groups(group,members,vectors,[.8])
        self.assertEqual(len(s),2)
        self.assertNotEqual(a[0]['proposed_subcluster_id'],a[-1]['proposed_subcluster_id'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
