from __future__ import annotations
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

PATH = Path(__file__).with_name('week4b_step11f1_llm_calibrated.py')
spec = importlib.util.spec_from_file_location('step11f', PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def fake_group():
    return {'universe': 'entity_relations', 'candidate_group_id': 'P000001', 'representative': 'uses',
            'items': [{'embedding_request_id': 'ERQ-00001', 'predicate': 'uses'},
                      {'embedding_request_id': 'ERQ-00002', 'predicate': 'used by'}]}


def fake_answer():
    return {'canonical_name_proposal': 'uses', 'definition_proposal': 'Actor employs a tool',
            'cluster_flag': 'SPLIT_REQUIRED', 'rationale': 'different direction',
            'items': [{'embedding_request_id': 'ERQ-00001','judgement':'EQUIVALENT','reason':'identical','proposed_subgroup':''},
                      {'embedding_request_id': 'ERQ-00002','judgement':'INVERSE','reason':'reverse direction','proposed_subgroup':'reverse of uses'}]}


class Step11FTests(unittest.TestCase):
    def test_schema_valid(self):
        self.assertTrue(m.validate_answer(fake_answer(), fake_group()))
    def test_missing_member_rejected(self):
        a = fake_answer(); a['items'].pop()
        with self.assertRaises(ValueError): m.validate_answer(a, fake_group())
    def test_duplicate_member_rejected(self):
        a = fake_answer(); a['items'][1]['embedding_request_id']='ERQ-00001'
        with self.assertRaises(ValueError): m.validate_answer(a, fake_group())
    def test_unknown_member_rejected(self):
        a = fake_answer(); a['items'][1]['embedding_request_id']='ERQ-99999'
        with self.assertRaises(ValueError): m.validate_answer(a, fake_group())
    def test_invalid_judgement_rejected(self):
        a = fake_answer(); a['items'][1]['judgement']='SAME_AS'
        with self.assertRaises(ValueError): m.validate_answer(a, fake_group())
    def test_stable_hash_order_invariant_dict(self):
        self.assertEqual(m.stable_hash({'x':1,'y':2}), m.stable_hash({'y':2,'x':1}))
    def test_endpoint_resource(self):
        self.assertEqual(m.normalize_base_url('https://a.services.ai.azure.com'), 'https://a.services.ai.azure.com/openai/v1/')
    def test_endpoint_v1(self):
        self.assertEqual(m.normalize_base_url('https://a.openai.azure.com/openai/v1/'), 'https://a.openai.azure.com/openai/v1/')
    def test_endpoint_legacy_rejected(self):
        with self.assertRaises(ValueError):
            m.normalize_base_url('https://a.openai.azure.com/openai/deployments/x')
    def test_checkpoint_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'checkpoint.json'
            p.write_text(json.dumps({'input_sha256':'bad','deployment':'deploy','prompt_version':m.PROMPT_VERSION}),encoding='utf-8')
            with self.assertRaises(ValueError): m.read_checkpoint(p,'good','deploy')
    def test_checkpoint_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'checkpoint.json'
            a={'input_sha256':'abc','deployment':'gpt','prompt_version':m.PROMPT_VERSION,'answer':fake_answer()}
            m.atomic_save(p,a)
            self.assertEqual(m.read_checkpoint(p,'abc','gpt')['answer']['cluster_flag'],'SPLIT_REQUIRED')




class CalibrationRiskTests(unittest.TestCase):
    def sample(self, judgement, text, rep='owned by'):
        return dict(judgement=judgement, embedding_text=text, group_representative=rep)

    def test_self_match_not_evidence(self):
        self.assertEqual(m.classify_review_risk(self.sample('EQUIVALENT','owned by'))[0], 'SELF_MATCH_BASELINE')

    def test_nontrivial_equivalent_flag(self):
        self.assertEqual(m.classify_review_risk(self.sample('EQUIVALENT','has ownership stakes in'))[0], 'NONTRIVIAL_EQUIVALENCE_TO_VERIFY')

    def test_inverse_requires_check(self):
        self.assertEqual(m.classify_review_risk(self.sample('INVERSE','accessed network','network accessed'))[0], 'INVERSE_DIRECTION_TO_VERIFY')

    def test_uncertain_marked(self):
        self.assertEqual(m.classify_review_risk(self.sample('UNCERTAIN','main shareholders'))[0], 'CONTEXT_REQUIRED')

    def test_identity_inconsistency(self):
        self.assertEqual(m.classify_review_risk(self.sample('DIFFERENT','owned by'))[0], 'IDENTITY_INCONSISTENCY')

if __name__ == '__main__':
    unittest.main(verbosity=2)
