from __future__ import annotations
import importlib.util,sys,unittest
from pathlib import Path
def load(name,fn):
 p=Path(__file__).with_name(fn);sp=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(sp);assert sp and sp.loader;sys.modules[sp.name]=m;sp.loader.exec_module(m);return m
a=load('step7_agreement','week4b_v2_step7_agreement.py');f=load('step7_finalize','week4b_v2_step7_finalize.py')
class T(unittest.TestCase):
 def test_version(self): self.assertEqual(a.PATCH_VERSION,'week4b-v2-step7-v1-20261117');self.assertEqual(f.PATCH_VERSION,'week4b-v2-step7-v1-20261117')
 def test_kappa_perfect(self): self.assertAlmostEqual(a.cohens_kappa(['SAME','DIFFERENT'],['SAME','DIFFERENT'])['kappa'],1.0)
 def test_kappa_zero(self):
  r=a.cohens_kappa(['SAME','SAME','DIFFERENT','DIFFERENT'],['SAME','DIFFERENT','SAME','DIFFERENT']);self.assertAlmostEqual(r['observed_agreement'],0.5);self.assertAlmostEqual(r['expected_agreement'],0.5);self.assertAlmostEqual(r['kappa'],0.0)
 def test_wilson(self):
  lo,hi=f.wilson_interval(170,200);self.assertLess(lo,0.85);self.assertGreater(hi,0.85);self.assertGreaterEqual(lo,0);self.assertLessEqual(hi,1)
 def test_metric(self):
  key={};lab={}
  for i in range(200): key[f'F{i}']={'system_pair_type':'FUSED'};lab[f'F{i}']='SAME' if i<170 else 'DIFFERENT'
  for i in range(100): key[f'N{i}']={'system_pair_type':'NEAR_NONFUSED'};lab[f'N{i}']='SAME' if i<10 else 'DIFFERENT'
  m=f.metric(lab,key);self.assertAlmostEqual(m['fusion_precision']['estimate'],0.85);self.assertTrue(m['fusion_precision']['passes_threshold']);self.assertAlmostEqual(m['missed_fusion_rate']['estimate'],0.10)
 def test_labels(self): self.assertEqual(a.ALLOWED_LABELS,{'SAME','DIFFERENT'})
if __name__=='__main__':unittest.main(verbosity=2)
