from __future__ import annotations
import importlib.util,sys,unittest,tempfile,csv
from pathlib import Path

def load(name,file):
 p=Path(__file__).with_name(file);spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
s=load('ds','week4b_v2_step7_deterministic_sample.py');f=load('df','week4b_v2_step7_deterministic_finalize.py')
class T(unittest.TestCase):
 def test_wilson(self):
  lo,hi=f.wilson(170,200);self.assertLess(lo,.85);self.assertGreater(hi,.85)
 def test_reservoir_count(self):
  groups={('use','direct'):['uses','used','has used'],('target','direct'):['targets','targeted']}
  counts={x:{'example_1_evidence_text':'ev','example_1_assertion_id':'a'} for vals in groups.values() for x in vals}
  out,pool,g=s.reservoir_sample_pairs(groups,counts,3,42);self.assertEqual(pool,4);self.assertEqual(len(out),3);self.assertEqual(g,2)
 def test_evidence(self):
  aid,ev=s.evidence_for({'example_1_evidence_text':'','example_2_evidence_text':'hello','example_2_assertion_id':'x'});self.assertEqual((aid,ev),('x','hello'))
 def test_patch(self):self.assertEqual(s.PATCH_VERSION,'week4b-v2-step7-separate-precision-v1-20261117')
if __name__=='__main__':unittest.main(verbosity=2)
