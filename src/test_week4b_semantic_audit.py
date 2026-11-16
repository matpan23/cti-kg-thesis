import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from week4b_semantic_audit_check import validate

class AuditTests(unittest.TestCase):
 def setUp(self):
  self.members=[dict(universe='entity_relations',candidate_group_id='P000001',embedding_request_id='A',embedding_text='owned by'),dict(universe='entity_relations',candidate_group_id='P000001',embedding_request_id='B',embedding_text='chief executive officer at')]
  self.priority=[dict(universe='entity_relations',candidate_group_id='P000001')]*15
  self.group=[dict(universe='entity_relations',candidate_group_id='P000001',members='2',source_context_checked='NO',review_status='NOT_VALIDATED')]
  self.pairs=[dict(universe='entity_relations',group='P000001',id_a='A',text_a='owned by',id_b='B',text_b='chief executive officer at')]
 def test_valid(self): self.assertEqual(validate(self.members,self.priority,self.group,self.pairs)['members'],2)
 def test_wrong_group_size(self):
  self.group[0]['members']='3'
  with self.assertRaises(ValueError):validate(self.members,self.priority,self.group,self.pairs)
 def test_duplicate_ids(self):
  with self.assertRaises(ValueError):validate(self.members+self.members[:1],self.priority,self.group,self.pairs)
 def test_wrong_text(self):
  self.pairs[0]['text_b']='incorrect'
  with self.assertRaises(ValueError):validate(self.members,self.priority,self.group,self.pairs)
 def test_context_not_validated(self):
  self.group[0]['review_status']='VALIDATED'
  with self.assertRaises(ValueError):validate(self.members,self.priority,self.group,self.pairs)
if __name__=='__main__':unittest.main()
