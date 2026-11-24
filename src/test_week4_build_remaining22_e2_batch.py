import unittest
from pathlib import Path
import importlib.util

HERE = Path(__file__).resolve().parent
BUILDER = HERE / 'week4_build_remaining22_e2_batch.py'

spec = importlib.util.spec_from_file_location('week4_e2_builder', BUILDER)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def base(who):
    return {
        'protocol_id': m.PROTOCOL,
        'gold_set_id': 'g',
        'guideline_version': 'v',
        'candidate_universe_version': 'c',
        'annotator_id': who,
        'report_id': 'r',
        'document_sha256': 'd',
        'entity_candidate_universe_sha256': 'e',
        'relation_candidate_universe_sha256': None,
        'mentions': [
            {
                'candidate_id': 'G02-MC0001',
                'start_char': 0,
                'end_char_exclusive': 2,
                'surface': 'aa',
                'proposal_source': 'GLINER',
                'decision': 'PRESENT',
                'notes': ''
            }
        ],
        'new_mention_proposals': [],
        'relations': [],
        'entity_review_complete': True,
        'relation_review_complete': False,
        'report_complete': False,
        'annotator_notes': ''
    }


class T(unittest.TestCase):
    def test_union_exact_span(self):
        a = base('A')
        b = base('B')
        a['new_mention_proposals'] = [
            {'proposal_local_id': 'x', 'start_char': 10, 'end_char_exclusive': 12, 'surface': 'bb', 'notes': ''}
        ]
        b['new_mention_proposals'] = [
            {'proposal_local_id': 'y', 'start_char': 10, 'end_char_exclusive': 12, 'surface': 'bb', 'notes': ''},
            {'proposal_local_id': 'z', 'start_char': 20, 'end_char_exclusive': 22, 'surface': 'cc', 'notes': ''}
        ]
        outs, adds, met = m.build_one(a, b, 'G02')
        self.assertEqual(len(adds), 2)
        self.assertEqual(adds[0]['candidate_id'], 'G02-MC0002')
        self.assertEqual(outs['A']['mentions'][-1]['proposal_source'], 'HUMAN_ADDED')
        self.assertEqual(outs['A']['new_mention_proposals'], [])
        self.assertFalse(outs['A']['entity_review_complete'])

    def test_existing_span_skipped(self):
        a = base('A')
        b = base('B')
        a['new_mention_proposals'] = [
            {'proposal_local_id': 'x', 'start_char': 0, 'end_char_exclusive': 2, 'surface': 'aa', 'notes': ''}
        ]
        _, adds, met = m.build_one(a, b, 'G02')
        self.assertEqual(adds, [])
        self.assertEqual(met['proposals_already_present_in_E1_universe_skipped'], 1)

    def test_surface_conflict_same_span_fails(self):
        a = base('A')
        b = base('B')
        a['new_mention_proposals'] = [
            {'proposal_local_id': 'x', 'start_char': 5, 'end_char_exclusive': 7, 'surface': 'aa', 'notes': ''}
        ]
        b['new_mention_proposals'] = [
            {'proposal_local_id': 'y', 'start_char': 5, 'end_char_exclusive': 7, 'surface': 'bb', 'notes': ''}
        ]
        with self.assertRaises(ValueError):
            m.build_one(a, b, 'G02')


if __name__ == '__main__':
    unittest.main(verbosity=2)
