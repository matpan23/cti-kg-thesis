from __future__ import annotations
import importlib.util
import tempfile
import unittest
import csv
from pathlib import Path

spec=importlib.util.spec_from_file_location('step11e',Path(__file__).with_name('week4b_step11e_review.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def member(scope='entity_relations',id='ERQ-00001',pred='uses',group='G1'):
    return dict(universe=scope,candidate_group_id=group,embedding_request_id=id,
                embedding_text=pred,group_representative='uses',raw_predicate_ids='P1',
                raw_predicates_json='["uses"]',member_lineage_status='EXACT_EMBEDDING_REQUEST_TO_RAW_PREDICATE',
                context_status='NO_CONTEXT_FOR_MEMBER',provenance_certified='NO')

class Tests(unittest.TestCase):
    def test_valid_source(self):
        groups=m.validate_source([member(),member(id='ERQ-00002')],2,1)
        self.assertEqual(len(groups),1)
    def test_reject_unverified(self):
        row=member();row['member_lineage_status']='SIMILARITY_ONLY'
        with self.assertRaises(ValueError):m.validate_source([row],1,1)
    def test_reject_provenance_yes(self):
        row=member();row['provenance_certified']='YES'
        with self.assertRaises(ValueError):m.validate_source([row],1,1)
    def test_reject_duplicate(self):
        with self.assertRaises(ValueError):m.validate_source([member(),member()],2,1)
    def test_reject_invalid_json(self):
        row=member();row['raw_predicates_json']='not json'
        with self.assertRaises(ValueError):m.validate_source([row],1,1)
    def test_fingerprint_detects_modification(self):
        row=member();fp=m.fingerprint(row);row['embedding_text']='changed'
        self.assertNotEqual(fp,m.fingerprint(row))
    def test_make_templates(self):
        r=m.make_templates([member()],{('entity_relations','G1'):'1'})[0]
        self.assertEqual(r['priority_group'],'YES')
        self.assertEqual(r['meaning_decision'],'')
        self.assertEqual(len(r['record_fingerprint']),64)
    def test_priority(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'p.csv'
            with p.open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=['universe','candidate_group_id','priority_rank'])
                w.writeheader();w.writerow(dict(universe='entity_relations',candidate_group_id='G1',priority_rank=1))
            d=m.load_priority(p,{('entity_relations','G1'):[member()]},1)
            self.assertEqual(d[('entity_relations','G1')],'1')
    def test_group_view(self):
        gr={('entity_relations','G1'):[member()]}
        d=m.group_view(gr,{('entity_relations','G1'):'1'})
        self.assertEqual(d[0]['review_status'],'PENDING_HUMAN_REVIEW')

if __name__=='__main__':unittest.main(verbosity=2)
