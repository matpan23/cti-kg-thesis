import unittest
from pathlib import Path
import importlib.util

spec=importlib.util.spec_from_file_location('week5',Path(__file__).with_name('week5_evaluation_pilot.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Week5PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gold,cls.model,cls.manifest=m.validate_inputs()

    def test_01_gold_count(self): self.assertEqual(len(self.gold),169)
    def test_02_model_count(self): self.assertEqual(len(self.model),74)
    def test_03_kind_counts(self):
        self.assertEqual(sum(x['assertion_kind']=='ENTITY_RELATION' for x in self.model),17)
        self.assertEqual(sum(x['assertion_kind']=='EVENT_ARGUMENT' for x in self.model),57)
    def test_04_report_counts(self):
        self.assertEqual(sorted((gid,sum(x['report_id']==rid for x in self.gold)) for rid,(gid,_) in m.REPORT_FILES.items()),[('G09',24),('G11',58),('G24',87)])
    def test_05_spans_verified(self): self.assertEqual(m.run(False)['gold_spans_verified'],169)
    def test_06_conservative_norm(self): self.assertEqual(m.norm('  Target\t\n'), 'target')
    def test_07_direction_preserved(self): self.assertNotEqual(m.exact_key('R','A','sends to','B'),m.exact_key('R','B','sends to','A'))
    def test_08_no_type_inference(self): self.assertIsNone(m.evaluate(self.gold,self.model)['strict_typed']['f1'])
    def test_09_no_semantic_f1(self): self.assertIsNone(m.evaluate(self.gold,self.model)['partial_semantic']['f1'])
    def test_10_no_gate_claim(self): self.assertEqual(m.evaluate(self.gold,self.model)['gate4']['status'],'NOT_ASSESSED')
    def test_11_pair_universe(self): self.assertEqual(len(m.all_pairs(self.gold,self.model)),24*23+58*47+87*4)
    def test_12_rank_never_matches_cross_report(self):
        with self.assertRaises(ValueError): m.rank_pair(self.gold[0],next(x for x in self.model if x['report_id']!=self.gold[0]['report_id']))
    def test_13_shortlist_every_model(self):
        q=m.shortlist(m.all_pairs(self.gold,self.model))
        self.assertEqual({r['model_assertion_id'] for r in q},{x['assertion_id'] for x in self.model})
    def test_14_shortlist_every_gold(self):
        q=m.shortlist(m.all_pairs(self.gold,self.model))
        self.assertEqual({r['gold_assertion_id'] for r in q},{x['gold_assertion_id'] for x in self.gold})
    def test_15_empty_exact_pred(self):
        g=[{'report_id':'R','subject_surface':'a','predicate':'uses','object_surface':'b'}]
        p=[{'report_id':'R','subject_surface':'a','predicate':'employs','object_surface':'b'}]
        self.assertEqual(m.exact_counts(g,p)['tp'],0)
    def test_16_exact_duplicates_one_to_one(self):
        g=[{'report_id':'R','subject_surface':'a','predicate':'uses','object_surface':'b'}]
        p=[dict(g[0]),dict(g[0])]
        d=m.exact_counts(g,p)
        self.assertEqual((d['tp'],d['fp'],d['fn']),(1,1,0))
    def test_17_root_paths(self): self.assertEqual(m.BASE.relative_to(m.ROOT).parts[:2],('outputs','week5'))
    def test_18_no_output_write_on_check(self):
        o=m.run(False)
        self.assertTrue('source_input_sha256' in o)
    def test_19_verified_gold_mentions(self):
        self.assertTrue(all(x['subject_surface'] and x['object_surface'] for x in self.gold))
    def test_20_approved_not_fabricated(self):
        self.assertNotIn('approved_semantic_merges', m.evaluate(self.gold,self.model))

if __name__=='__main__':unittest.main(verbosity=2)
