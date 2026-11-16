#!/usr/bin/env python3
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

import week4b_stratified_review as mod

ROOT=Path(__file__).resolve().parents[1]

class StratifiedReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed=mod.csv_rows(ROOT/mod.OUTREL/mod.SEED_NAME)

    def fake_mapping(self):
        result=[];index=0
        for s in self.seed:
            for j in range(int(s['member_count'])):
                index+=1
                result.append({'universe':s['universe'],'proposed_canonical_id_NOT_APPROVED':s['proposal_id_NOT_APPROVED'],
                               'proposal_status':'PROPOSED_UNVALIDATED','predicate_id':f'PID-{index:05d}',
                               'candidate_group_id':s['candidate_group_id'],'embedding_request_id':f'REQ-{index:05d}',
                               'predicate_raw':f'label {index}',
                               'human_merge_approved':'NO','canonical_predicate_id':'','canonical_predicate_name':''})
        return result

    def test_seed_size_and_unique(self):
        self.assertEqual(len(self.seed),24)
        self.assertEqual(len({(x['universe'],x['proposal_id_NOT_APPROVED']) for x in self.seed}),24)

    def test_seed_sha(self):
        self.assertEqual(mod.sha256(ROOT/mod.OUTREL/mod.SEED_NAME),mod.SEED_SHA)

    def test_strata(self):
        selected=mod.validate_selection(self.seed,self.fake_mapping())
        self.assertEqual(len(selected),24)
        self.assertEqual(sum(map(lambda item:len(item[1]),selected)),76)

    def test_unapproved_only(self):
        mapping=self.fake_mapping();mapping[0]['canonical_predicate_id']='CAN-1'
        with self.assertRaises(mod.AuditError):mod.validate_selection(self.seed,mapping)

    def test_wrong_member_count(self):
        mapping=self.fake_mapping();mapping.pop()
        with self.assertRaises(mod.AuditError):mod.validate_selection(self.seed,mapping)

    def test_wrong_group(self):
        mapping=self.fake_mapping();mapping[0]['candidate_group_id']='WRONG'
        with self.assertRaises(mod.AuditError):mod.validate_selection(self.seed,mapping)

    def test_duplicate_ids(self):
        mapping=self.fake_mapping();mapping[1]['predicate_id']=mapping[0]['predicate_id']
        with self.assertRaises(mod.AuditError):mod.validate_selection(self.seed,mapping)

    def test_no_auto_approval(self):
        selected=mod.validate_selection(self.seed,self.fake_mapping())
        required={(m['universe'],m['embedding_request_id']) for _,members in selected for m in members}
        evidence={key:[{'assertion_id':'A','report_id':'R','chunk_id':'C','evidence_text':'sample evidence',
                        'subject_surface':'s','object_surface':'o','start_char':0,'end_char_exclusive':15}] for key in required}
        contexts,coverage,decisions=mod.build_outputs(selected,evidence)
        self.assertEqual(len(decisions),24)
        self.assertEqual(len(contexts),76)
        self.assertTrue(all(x['review_decision']=='PENDING' and x['human_signoff']=='NO' for x in decisions))
        self.assertEqual(len({c['predicate_id'] for c in coverage}),76)

    def test_csv_bom_roundtrip(self):
        rows=[{'name':'A,B','note':'one\ntwo'},{'name':'C','note':'japanese ターゲット'}]
        data=mod.csv_bytes(rows)
        self.assertTrue(data.startswith(b'\xef\xbb\xbf'))
        output=list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
        self.assertEqual(rows,output)

    def test_write_once(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'x.txt'
            mod.write_once(p,b'old')
            with self.assertRaises(mod.AuditError):mod.write_once(p,b'new')
            self.assertEqual(p.read_bytes(),b'old')

    def test_brief_contains_all_groups(self):
        selected=mod.validate_selection(self.seed,self.fake_mapping())
        evidence={}
        for item,members in selected:
            for m in members:
                evidence[(m['universe'],m['embedding_request_id'])]=[{'assertion_id':'A','report_id':'R','chunk_id':'C',
                    'report_title':'example','evidence_text':'test content','subject_surface':'s','object_surface':'o',
                    'start_char':0,'end_char_exclusive':12}]
        contexts,_,_=mod.build_outputs(selected,evidence)
        md=mod.brief_text(selected,contexts)
        self.assertEqual(md.count('**Decisione umana:** `PENDING`'),24)

if __name__=='__main__':unittest.main(verbosity=2)
