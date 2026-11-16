"""Test offline STEP 11D.1. Avvio dalla root: python src/test_week4b_step11d1_provenance_mapping.py"""
from __future__ import annotations
import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH=Path(__file__).with_name('week4b_step11d1_provenance_mapping.py')
spec=importlib.util.spec_from_file_location('provenance_step11d1',MODULE_PATH)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def write(path,headers,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=headers)
        w.writeheader();w.writerows(rows)

class MappingTests(unittest.TestCase):
    def test_parse_json_list(self):
        self.assertEqual(m.parse_ids('["P-01", "P-02"]'),{'P-01','P-02'})
    def test_parse_semicolon_list(self):
        self.assertEqual(m.parse_ids('P-01; P-02|P-03'),{'P-01','P-02','P-03'})
    def test_no_join_without_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); p=root/'outputs/week2/relation_assertions.csv'
            write(p,['evidence_text','assertion_id'],[{'evidence_text':'Original sentence','assertion_id':'AS-1'}])
            row=m.inspect_source(p,root,['evidence_text','assertion_id'],{'entity_relations':{'ERQ-001'},'event_arguments':set()}, {'P-01':{'entity_relations'}},100)
            self.assertEqual(row['status'],'EVIDENCE_NO_DIRECT_ID')
            self.assertEqual(row['matched_rows_with_evidence'],0)
    def test_exact_match_with_evidence_is_candidate_not_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'outputs/relations.csv'
            write(p,['predicate_id','universe','evidence_text'],[{'predicate_id':'P-01','universe':'entity_relations','evidence_text':'APT28 used software'}])
            row=m.inspect_source(p,root,['predicate_id','universe','evidence_text'],{'entity_relations':set(),'event_arguments':set()}, {'P-01':{'entity_relations'}},100)
            self.assertEqual(row['status'],'EXACT_ID_EVIDENCE_CANDIDATE')
            self.assertEqual(row['matched_rows_with_evidence'],1)
    def test_no_text_similarity_lookup(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'outputs/relations.csv'
            write(p,['predicate_id','evidence_text'],[{'predicate_id':'P-DIFFERENT','evidence_text':'APT28 used software'}])
            row=m.inspect_source(p,root,['predicate_id','evidence_text'],{'entity_relations':set(),'event_arguments':set()}, {'P-01':{'entity_relations'}},100)
            self.assertEqual(row['status'],'NO_EXACT_ID_OVERLAP')
    def test_ambiguous_scopeless_predicate_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'outputs/relations.csv'
            write(p,['predicate_id','evidence_text'],[{'predicate_id':'P-01','evidence_text':'Original source'}])
            row=m.inspect_source(p,root,['predicate_id','evidence_text'],{'entity_relations':set(),'event_arguments':set()}, {'P-01':{'entity_relations','event_arguments'}},100)
            self.assertEqual(row['status'],'ID_OVERLAP_AMBIGUOUS_UNIVERSE')
    def test_index_538_members(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            members=[]
            for u,prefix,n in [('entity_relations','ERQ',231),('event_arguments','EAQ',307)]:
                requests=[]
                for i in range(n):
                    rid=f'{prefix}-{i:05d}'
                    members.append({'universe':u,'embedding_request_id':rid,'candidate_group_id':f'{u}-G1'})
                    requests.append({'embedding_request_id':rid,'predicate_ids':json.dumps([f'{u}-P-{i}'])})
                write(root/m.REQUESTS/f'embedding_requests_{u}_v1.csv',['embedding_request_id','predicate_ids'],requests)
            write(root/m.MEMBERS,['universe','embedding_request_id','candidate_group_id'],members)
            items,ids,refs=m.build_index(root)
            self.assertEqual(len(items),538)
            self.assertEqual(len(refs),538)
            self.assertEqual(len(ids['entity_relations']),231)
    def test_empty_evidence_is_not_positive(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'outputs/relations.csv'
            write(p,['embedding_request_id','evidence_text'],[{'embedding_request_id':'ERQ-001','evidence_text':''}])
            row=m.inspect_source(p,root,['embedding_request_id','evidence_text'],{'entity_relations':{'ERQ-001'},'event_arguments':set()}, {},100)
            self.assertEqual(row['status'],'EXACT_ID_WITHOUT_EVIDENCE')

if __name__=='__main__':
    unittest.main(verbosity=2)
