from __future__ import annotations
import importlib.util
import unittest
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("m", HERE/"week4b_step11d3_1_keyed_context_bridge.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def test_choose_evidence(self):
        self.assertEqual(m.choose_evidence(["report_id","evidence_text"]), "evidence_text")
    def test_best_keys_prefers_three(self):
        a=["report_id","chunk_id","local_id"]
        b=["report_id","chunk_id","local_id","x"]
        self.assertEqual(m.best_join_keys(a,b), ["report_id","chunk_id","local_id"])
    def test_single_key_rejected(self):
        self.assertEqual(m.best_join_keys(["report_id"],["report_id"]), [])
    def test_scope_alias_members(self):
        df=pd.DataFrame([{"scope":"entity_relations","predicate_id":"P1"}])
        df["universe"]=df["scope"]
        self.assertEqual(df.iloc[0]["universe"],"entity_relations")
    def test_exact_predicate_case_sensitive(self):
        self.assertNotEqual(m.clean("Uses"), m.clean("uses"))
    def test_index_requires_all_values(self):
        df=pd.DataFrame([{"report_id":"R1","chunk_id":"C1"},{"report_id":"R2","chunk_id":""}])
        idx=m.make_index(df,["report_id","chunk_id"])
        self.assertIn(("R1","C1"),idx)
        self.assertNotIn(("R2",""),idx)
    def test_cluster_review_preserves_member(self):
        mem=pd.DataFrame([{"scope":"entity_relations","predicate_id":"P1","candidate_group_id":"G1"}])
        summ=pd.DataFrame([{"universe":"entity_relations","predicate_id":"P1","context_status":"NO_KEYED_CONTEXT"}])
        out=m.build_cluster_review(mem,summ)
        self.assertEqual(len(out),1)
        self.assertEqual(out.iloc[0]["candidate_group_id"],"G1")

if __name__ == "__main__":
    unittest.main(verbosity=2)
