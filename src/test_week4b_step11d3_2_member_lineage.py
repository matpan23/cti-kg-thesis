"""Test dello STEP 11D.3.2. Eseguire da root: python src/test_week4b_step11d3_2_member_lineage.py"""
from __future__ import annotations
import importlib.util
import csv
import tempfile
import unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location('m',Path(__file__).with_name('week4b_step11d3_2_member_lineage.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def member(self):
        return {'universe':'entity_relations','candidate_group_id':'P000001','embedding_request_id':'ERQ-00008','embedding_text':'owned by'}
    def request(self):
        return {'ERQ-00008':(7,{'embedding_request_id':'ERQ-00008','embedding_text':'owned by','predicate_ids':'ER-007;ER-009'})}
    def raw(self):
        return {'ER-007':{'predicate_id':'ER-007','predicate_raw':'owned by'},'ER-009':{'predicate_id':'ER-009','predicate_raw':'owns?'}}
    def test_list_semicolon(self):
        self.assertEqual(m.parse_raw_ids(' X ;Y;X'),['X','Y'])
    def test_list_json(self):
        self.assertEqual(m.parse_raw_ids('["X", "Y"]'),['X','Y'])
    def test_exact_join(self):
        result=m.reconstruct([self.member()],{'entity_relations':self.request()},{'entity_relations':self.raw()})
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['raw_predicate_ids'],'ER-007;ER-009')
        self.assertEqual(result[0]['provenance_certified'],'NO')
    def test_text_mismatch_stops(self):
        row=self.member();row['embedding_text']='different'
        with self.assertRaises(ValueError): m.reconstruct([row],{'entity_relations':self.request()},{'entity_relations':self.raw()})
    def test_unknown_request_stops(self):
        row=self.member();row['embedding_request_id']='ERQ-99999'
        with self.assertRaises(ValueError): m.reconstruct([row],{'entity_relations':self.request()},{'entity_relations':self.raw()})
    def test_duplicate_member_stops(self):
        with self.assertRaises(ValueError): m.reconstruct([self.member(),self.member()],{'entity_relations':self.request()},{'entity_relations':self.raw()})
    def test_unsupported_scope_stops(self):
        row=self.member();row['universe']='wrong'
        with self.assertRaises(ValueError): m.reconstruct([row],{'entity_relations':self.request()},{'entity_relations':self.raw()})
    def test_scope_alias(self):
        row=self.member(); row['scope']=row.pop('universe')
        self.assertEqual(len(m.reconstruct([row],{'entity_relations':self.request()},{'entity_relations':self.raw()})),1)
    def test_uploaded_538_schema(self):
        p=Path(__file__).parents[1]/'docs'/'week4b-step11c-review-members-snapshot-538.csv'
        h,rows=m.read_csv(p)
        self.assertEqual(len(rows),538)
        self.assertIn('embedding_request_id',h)
        self.assertNotIn('predicate_id',h)
        self.assertEqual(len({(r['universe'],r['candidate_group_id']) for r in rows}),49)

if __name__=='__main__': unittest.main(verbosity=2)
