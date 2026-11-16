import importlib.util
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).with_name('week4b_step12_assertion_alignment.py')
spec = importlib.util.spec_from_file_location('step12audit', MODULE_PATH)
m=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=m
spec.loader.exec_module(m)

class TestStep12(unittest.TestCase):
    def test_overlap(self):
        self.assertEqual(m.overlap(0,5,4,10),1)
        self.assertEqual(m.overlap(0,5,5,10),0)
        self.assertEqual(m.overlap(10,20,0,9),0)
    def test_normalization(self):
        self.assertEqual(m.norm('  Royal\n DNS '),'royal dns')
        self.assertEqual(m.norm('deﬁnes'),'defines')
    def test_csv_roundtrip(self):
        rows=[{'a':'x,y','b':'l\nm'}]
        self.assertEqual(m.parse_csv(m.csv_bytes(rows)),rows)
    def test_hash(self):
        self.assertEqual(m.sha256(b'abc'),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    def test_report_non_score(self):
        s={'status':'PASS_DIAGNOSTIC_NOT_PRF1','gold_presence_candidates':491,'gold_presence_present':166,'gold_semantic_assertions':169,'model_assertions':74,'model_entity_relations':17,'model_event_arguments':57,'gold_exact_span_verified':169,'model_exact_span_verified':74,'model_labels_found_in_same_report_gold_normalized':0,'models_with_any_gold_evidence_overlap':31,'entity_relations_with_any_gold_evidence_overlap':13,'event_arguments_with_any_gold_evidence_overlap':18,'gold_assertions_with_any_model_span_overlap':36,'gold_assertions_with_any_entity_relation_span_overlap':26,'entity_relations_with_structural_candidates':3,'structural_candidate_pairs_gold_model':7,'by_report':[]}
        report=m.render_report(s)
        self.assertIn('Non sono calcolate',report)
        self.assertIn('NON metriche',report)

if __name__=='__main__':unittest.main()
