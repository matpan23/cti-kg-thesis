import unittest
import importlib.util
import tempfile
import csv
from pathlib import Path

SCRIPT=Path(__file__).with_name('week4b_step11i_transition_audit.py')
spec=importlib.util.spec_from_file_location('step11i',SCRIPT)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def row(mid, group, original):
 return {'embedding_request_id':mid,'universe':'entity_relations','embedding_text':mid,'origin_group_id':original,'candidate_group_id':group,'is_noise':'NO' if group else 'YES'}

class TestStep11I(unittest.TestCase):
 def test_outcome_same(self): self.assertEqual(m.outcome(row('a','C','O'),row('b','C','O')),'SAME_GROUP')
 def test_outcome_different(self): self.assertEqual(m.outcome(row('a','C','O'),row('b','D','O')),'DIFFERENT_GROUPS')
 def test_outcome_member_noise(self): self.assertEqual(m.outcome(row('a','','O'),row('b','D','O')),'MEMBER_NOISE')
 def test_outcome_representative_noise(self): self.assertEqual(m.outcome(row('a','C','O'),row('b','','O')),'REPRESENTATIVE_NOISE')
 def test_outcome_both_noise(self): self.assertEqual(m.outcome(row('a','','O'),row('b','','O')),'BOTH_NOISE')
 def test_pairs_original_same(self):
  counts,_=m.count_pair_categories({'C':[row('a','C','O'),row('b','C','O')]})
  self.assertEqual(counts['BASELINE_SAME_GROUP'],1)
 def test_pairs_from_distinct_groups(self):
  counts,novel=m.count_pair_categories({'C':[row('a','C','O1'),row('b','C','O2')]})
  self.assertEqual(counts['BASELINE_DIFFERENT_GROUPS'],1);self.assertEqual(len(novel),1)
 def test_pairs_with_noise(self):
  counts,novel=m.count_pair_categories({'C':[row('a','C','O1'),row('b','C','')]})
  self.assertEqual(counts['BASELINE_GROUP_AND_NOISE'],1);self.assertEqual(len(novel),1)
 def test_pairs_both_noise(self):
  counts,novel=m.count_pair_categories({'C':[row('a','C',''),row('b','C','')]})
  self.assertEqual(counts['BASELINE_BOTH_NOISE'],1);self.assertEqual(len(novel),1)
 def test_combinatorial_counts(self):
  rows=[row('a','C','O1'),row('b','C','O1'),row('c','C','O2'),row('d','C','')]
  counts,_=m.count_pair_categories({'C':rows});self.assertEqual(sum(counts.values()),6)
  self.assertEqual(counts['BASELINE_SAME_GROUP'],1)
  self.assertEqual(counts['BASELINE_DIFFERENT_GROUPS'],2)
  self.assertEqual(counts['BASELINE_GROUP_AND_NOISE'],3)
 def test_missing_file(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):m.read_csv(Path(d)/'missing.csv',m.ASSIGN_COLUMNS)
 def test_csv_export(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'test.csv'
   m.export_csv(p,[{'a':'x','b':1}])
   with p.open(encoding='utf-8-sig',newline='') as fh:
    self.assertEqual(len(list(csv.DictReader(fh))),1)

if __name__=='__main__':unittest.main()
