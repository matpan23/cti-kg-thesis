from __future__ import annotations
import importlib.util,sys,unittest
from pathlib import Path
P=Path(__file__).with_name("week4b_v2_step3_qa.py");s=importlib.util.spec_from_file_location("m",P);m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m)
class T(unittest.TestCase):
 def setUp(self):
  self.rows=[{"rank":"1","norm_key":"derive from","definition":"wrong","subject_role":"source","object_role":"derived","auto_vague_flag":"True"},{"rank":"2","norm_key":"from","definition":"origin","subject_role":"entity","object_role":"source","auto_vague_flag":"True"},{"rank":"3","norm_key":"use","definition":"Employs a tool.","subject_role":"actor","object_role":"tool","auto_vague_flag":"False"}]
  self.d={"derive from":{"review_source":"AUTO_VAGUE12","decision":"REPAIR","reason":"direction","definition":"Indicates that the subject is derived from the object.","subject_role":"derived entity","object_role":"source entity"},"from":{"review_source":"AUTO_VAGUE12","decision":"BLOCK_SELF_CANONICAL","reason":"underspecified"}}
 def test_version(self): self.assertEqual(m.PATCH_VERSION,"week4b-v2-step3-qa-v1-20261117")
 def test_repair(self):
  v,a=m.apply_qa(self.rows,self.d);r=next(x for x in v if x["norm_key"]=="derive from");self.assertEqual(r["original_definition"],"wrong");self.assertEqual(r["qa_status"],"REPAIR");self.assertTrue(r["eligible_for_step4_merge"])
 def test_block(self):
  v,_=m.apply_qa(self.rows,self.d);r=next(x for x in v if x["norm_key"]=="from");self.assertFalse(r["eligible_for_step4_merge"]);self.assertEqual(r["qa_status"],"BLOCK_SELF_CANONICAL")
 def test_unreviewed(self):
  v,_=m.apply_qa(self.rows,self.d);r=next(x for x in v if x["norm_key"]=="use");self.assertEqual(r["qa_status"],"PASS_UNREVIEWED");self.assertTrue(r["eligible_for_step4_merge"])
 def test_metrics(self):
  v,a=m.apply_qa(self.rows,self.d);mt=m.build_metrics(v,a,{"patch_version":"x","prompt_version":"p","prompt_sha256":"s"});self.assertEqual(mt["qa_reviewed_keys"],2);self.assertEqual(mt["self_canonical_only"],1);self.assertEqual(mt["eligible_for_step4_merge"],2)
if __name__=="__main__":unittest.main(verbosity=2)
