#!/usr/bin/env python3
"""Unit tests + real-CSV reconciliation (without requiring Neo4j or the private evidence file)."""
import csv
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

path=Path(__file__).with_name('week4b_priority_evidence_review.py')
spec=importlib.util.spec_from_file_location('priority',path)
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.seed=[dict(universe='entity_relations',candidate_group_id='P000001',proposal_id_NOT_APPROVED='PROP-A',proposed_name_NOT_APPROVED='alias',member_count='2',review_priority='CRITICAL',candidate_reduction='1',reason_for_review='test')]
        self.mapping=[]
        for i in (1,2):
            self.mapping.append(dict(universe='entity_relations',candidate_group_id='P000001',
                proposed_canonical_id_NOT_APPROVED='PROP-A',proposed_canonical_name_NOT_APPROVED='alias',
                predicate_id='ER-'+str(i),predicate_raw='alias-'+str(i),embedding_request_id='ERQ-'+str(i),
                proposal_status='PROPOSED_UNVALIDATED',human_merge_approved='NO',
                canonical_predicate_id='',canonical_predicate_name=''))
        self.bridge=[dict(predicate_id='ER-'+str(i),predicate_raw='alias-'+str(i),embedding_request_id='ERQ-'+str(i),match_status='EXACT_LABEL_MATCH',distinct_reports_for_label='1',occurrences_in_neo4j=str(87850//2)) for i in (1,2)]
        self.samples={('entity_relations','ERQ-'+str(i)):[dict(assertion_id='a'+str(i),report_id='r'+str(i),chunk_id='c'+str(i),
            evidence_text='Alias '+str(i),subject_surface='S',object_surface='O',start_char=0,end_char_exclusive=7,report_title='Test')] for i in (1,2)}

    def test_valid_priorities(self):
        self.assertEqual(len(p.validate_priority(self.seed,self.mapping,1,2)),1)
    def test_missing_member_refused(self):
        self.mapping.pop()
        with self.assertRaises(p.AuditError):p.validate_priority(self.seed,self.mapping,1,2)
    def test_wrong_proposal_id_refused(self):
        self.seed[0]['proposal_id_NOT_APPROVED']='wrong'
        with self.assertRaises(p.AuditError):p.validate_priority(self.seed,self.mapping,1,2)
    def test_duplicate_seed_refused(self):
        with self.assertRaises(p.AuditError):p.validate_priority(self.seed*2,self.mapping,2,4)
    def test_duplicate_predicate_refused(self):
        with self.assertRaises(p.AuditError):p.validate_priority(self.seed,self.mapping+self.mapping[:1],1,2)
    def test_preapproved_merge_refused(self):
        self.mapping[0]['human_merge_approved']='YES'
        with self.assertRaises(p.AuditError):p.validate_priority(self.seed,self.mapping,1,2)
    def test_review_outputs_pending_and_escaped(self):
        selected=p.validate_priority(self.seed,self.mapping,1,2)
        ctx,cov,decision=p.prepare_rows(selected,self.samples,self.bridge,require_full_bridge=False)
        self.assertEqual(len(ctx),2);self.assertEqual(len(cov),2);self.assertEqual(len(decision),1)
        self.assertEqual(decision[0]['review_decision'],'PENDING')
        self.assertEqual(decision[0]['human_signoff'],'NO')
        self.assertEqual(ctx[0]['assertion_id'],'a1')
        brief=p.review_brief(selected,ctx)
        self.assertIn('nessuna fusione approvata',brief)
    def test_bridge_mismatch_refused(self):
        self.bridge[0]['predicate_raw']='different'
        with self.assertRaises(p.AuditError):p.prepare_rows(p.validate_priority(self.seed,self.mapping,1,2),self.samples,self.bridge,require_full_bridge=False)
    def test_missing_evidence_refused(self):
        with self.assertRaises(KeyError):p.prepare_rows(p.validate_priority(self.seed,self.mapping,1,2),{},self.bridge,require_full_bridge=False)
    def test_evidence_jsonl_picks_only_required(self):
        records=[dict(universe=k[0],member_id=k[1],samples=v) for k,v in self.samples.items()]
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'member_evidence.jsonl'
            f.write_text('\n'.join(json.dumps(r) for r in records)+'\n',encoding='utf-8')
            got=p.read_evidence(f,set(self.samples),expected_count=2,expected_samples=2)
            self.assertEqual(set(got),set(self.samples))
    def test_evidence_duplicate_report_refused(self):
        samples=self.samples[('entity_relations','ERQ-1')]
        records=[dict(universe='entity_relations',member_id='ERQ-1',samples=samples+samples)]
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'member_evidence.jsonl';f.write_text(json.dumps(records[0])+'\n',encoding='utf-8')
            with self.assertRaises(p.AuditError):p.read_evidence(f,{('entity_relations','ERQ-1')},1,2)
    def test_evidence_duplicate_member_refused(self):
        r=dict(universe='entity_relations',member_id='ERQ-1',samples=self.samples[('entity_relations','ERQ-1')])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'member_evidence.jsonl';f.write_text(json.dumps(r)+'\n'+json.dumps(r)+'\n',encoding='utf-8')
            with self.assertRaises(p.AuditError):p.read_evidence(f,{('entity_relations','ERQ-1')},2,2)
    def test_missing_assertion_field_refused(self):
        r=dict(universe='entity_relations',member_id='ERQ-1',samples=[dict(self.samples[('entity_relations','ERQ-1')][0])])
        del r['samples'][0]['assertion_id']
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'member_evidence.jsonl';f.write_text(json.dumps(r)+'\n',encoding='utf-8')
            with self.assertRaises(p.AuditError):p.read_evidence(f,{('entity_relations','ERQ-1')},1,1)
    def test_one_time_export_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'x.txt'
            p.write_once(f,b'hello')
            with self.assertRaises(p.AuditError):p.write_once(f,b'override')
            self.assertEqual(f.read_bytes(),b'hello')
    def test_csv_unicode_and_escape(self):
        buf=p.emit_csv(None,[dict(p='ターゲット',x='A\nB')])
        self.assertTrue(buf.startswith(b'\xef\xbb\xbf'))
        self.assertIn('ターゲット',buf.decode('utf-8-sig'))

class RealInputTests(unittest.TestCase):
    def test_frozen_priority_source_digest(self):
        root=Path(__file__).resolve().parents[1]
        f=root/p.SEEDREL
        if not f.exists():self.skipTest('Seed solo dopo estrazione ZIP nella root')
        self.assertEqual(p.sha(f),p.SEED_SHA)
    def test_real_map_11_110(self):
        root=Path(__file__).resolve().parents[1]
        paths=(root/p.SEEDREL,root/p.MAPREL)
        if not all(f.exists() for f in paths):self.skipTest('Full mapping solo nel progetto utente')
        seed,mapping=[p.load_csv(f) for f in paths]
        self.assertEqual(len(p.validate_priority(seed,mapping)),11)

if __name__=='__main__':unittest.main(verbosity=2)
