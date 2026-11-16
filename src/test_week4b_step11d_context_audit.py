"""Test autosufficienti STEP11D; nessuna cartella tests/ e zero chiamate Azure.

Eseguire: python src/test_week4b_step11d_context_audit.py
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np

import week4b_step11d_context_audit as mod


class TestStep11D(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.prev=Path.cwd(); os.chdir(self.root)
        self.expected=mod.EXPECTED.copy()
        mod.EXPECTED={'entity_relations':6,'event_arguments':5}
        self.prepare('entity_relations',6,'ERQ','ENTITY_RELATION')
        self.prepare('event_arguments',5,'EAQ','EVENT_ARGUMENT')
        members=[
            {'universe':'entity_relations','candidate_group_id':'P000001','embedding_request_id':'ERQ-00001',
             'source_embedding_index':'0','assertion_kind':'ENTITY_RELATION','embedding_text':'renamed to','group_representative':'renamed to'},
            {'universe':'entity_relations','candidate_group_id':'P000001','embedding_request_id':'ERQ-00002',
             'source_embedding_index':'1','assertion_kind':'ENTITY_RELATION','embedding_text':'renamed from','group_representative':'renamed to'},
            {'universe':'entity_relations','candidate_group_id':'P000001','embedding_request_id':'ERQ-00003',
             'source_embedding_index':'2','assertion_kind':'ENTITY_RELATION','embedding_text':'not renamed to','group_representative':'renamed to'},
            {'universe':'event_arguments','candidate_group_id':'P000004','embedding_request_id':'EAQ-00001',
             'source_embedding_index':'0','assertion_kind':'EVENT_ARGUMENT','embedding_text':'malware used','group_representative':'malware used'},
            {'universe':'event_arguments','candidate_group_id':'P000004','embedding_request_id':'EAQ-00002',
             'source_embedding_index':'1','assertion_kind':'EVENT_ARGUMENT','embedding_text':'malware behavior','group_representative':'malware used'},
        ]
        mod.save_csv(self.root/mod.REVIEW, list(members[0]),members)
        ce=[{'universe':'entity_relations','group':'P000001','id_a':'ERQ-00001','id_b':'ERQ-00002',
             'issue':'renaming reverse direction'}]
        mod.save_csv(self.root/mod.COUNTER,list(ce[0]),ce)

    def tearDown(self):
        mod.EXPECTED=self.expected
        os.chdir(self.prev)
        self.tmp.cleanup()

    def prepare(self,universe,n,prefix,kind):
        directory=self.root/mod.FULL
        directory.mkdir(parents=True,exist_ok=True)
        input_directory=self.root/mod.INPUTS
        input_directory.mkdir(parents=True,exist_ok=True)
        mat=np.zeros((n,3072),dtype=np.float32)
        mat[:,0]=1
        for i in range(n):
            mat[i,1]=i*0.2
        p_mat=directory/f'embeddings_{universe}_v1.npz'
        np.savez_compressed(p_mat,embeddings=mat)
        examples=(['renamed to','renamed from','not renamed to'] if universe=='entity_relations'
                  else ['malware used','malware behavior'])
        while len(examples)<n:
            examples.append('other phrase '+str(len(examples)))
        meta=[{'embedding_index':i,'embedding_request_id':f'{prefix}-{i+1:05d}',
              'assertion_kind':kind,'embedding_text':examples[i]} for i in range(n)]
        req=[{'embedding_request_id':f'{prefix}-{i+1:05d}','assertion_kind':kind,
              'embedding_text':examples[i],'predicate_ids':json.dumps([f'P-{prefix}-{i+1}'])} for i in range(n)]
        p_meta=directory/f'embedding_metadata_{universe}_v1.csv'
        p_req=input_directory/f'embedding_requests_{universe}_v1.csv'
        mod.save_csv(p_meta,list(meta[0]),meta)
        mod.save_csv(p_req,list(req[0]),req)
        mani={'stage':'week4b_embedding_full_v1','shape':[n,3072],
              'matrix_sha256':mod.hash_file(p_mat),'metadata_sha256':mod.hash_file(p_meta),
              'input_frozen_csv_sha256':mod.hash_file(p_req)}
        (directory/f'manifest_{universe}_v1.json').write_text(json.dumps(mani),encoding='utf-8')

    def call(self,args):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            mod.main(args)
        return buf.getvalue()

    def test_check_only_does_not_write(self):
        output=self.call(['--check-only'])
        self.assertIn('CHECK-ONLY PASS',output)
        self.assertFalse((self.root/mod.OUTPUT).exists())

    def test_export_counts_and_known_counterexamples(self):
        output=self.call(['--export'])
        self.assertIn('EXPORT PASS: 5 predicati',output)
        _,rows=mod.load_csv(self.root/mod.OUTPUT/'semantic_pair_review_queue.csv')
        self.assertTrue(any('AUDIT_COUNTEREXAMPLE' in r['pair_origin'] for r in rows))
        self.assertTrue(any('INVERSE_DIRECTION_RENAME' in r['lexical_risk_flags'] for r in rows))
        self.assertTrue(all(not r['human_pair_decision'] for r in rows))
        _,context=mod.load_csv(self.root/mod.OUTPUT/'predicate_context_register.csv')
        self.assertEqual(len(context),5)
        self.assertTrue(all(r['context_status']=='MISSING_PROVENANCE' for r in context))
        self.assertEqual(self.call(['--export']).strip(),
                         'CHECK entity_relations: 3 review members / 6 vettori originali, ID e SHA256 OK\n'
                         'CHECK event_arguments: 2 review members / 5 vettori originali, ID e SHA256 OK\n'
                         'CHECK: 5 predicati / 2 gruppi candidati / nessun merge eseguito\n'
                         'ALREADY PASS: STEP11D già esportato e hash verificati; nessun file sovrascritto.')

    def test_provenance_join_verifies_span_not_semantics(self):
        directory=self.root/'reports-Panza'
        directory.mkdir()
        (directory/'report.txt').write_text('APT28 was renamed to ExampleActor in this report.',encoding='utf-8')
        prove=[{'predicate_id':'P-ERQ-1','report_path':'report.txt',
                'evidence_text':'APT28 was renamed to ExampleActor','subject':'APT28','object':'ExampleActor',
                'report_id':'REPORT-1'}]
        p=self.root/'evidence.csv'
        mod.save_csv(p,list(prove[0]),prove)
        self.call(['--export','--provenance-csv','evidence.csv','--reports-root',str(directory)])
        _,rows=mod.load_csv(self.root/mod.OUTPUT/'predicate_context_register.csv')
        selected=next(x for x in rows if x['embedding_request_id']=='ERQ-00001')
        self.assertEqual(selected['context_status'],'SPAN_FOUND_NOT_SEMANTICALLY_VALIDATED')
        self.assertFalse(selected['human_semantic_decision'])

    def test_never_fuzzy_join_by_text(self):
        prove=[{'embedding_text':'renamed to','evidence_text':'example'}]
        p=self.root/'evidence.csv'
        mod.save_csv(p,list(prove[0]),prove)
        with self.assertRaisesRegex(ValueError,'nessun fuzzy join'):
            self.call(['--export','--provenance-csv','evidence.csv'])

    def test_sha256_tampering_detected(self):
        p=self.root/mod.INPUTS/'embedding_requests_event_arguments_v1.csv'
        with p.open('a',encoding='utf-8') as f:
            f.write('CHANGE')
        with self.assertRaisesRegex(ValueError,'SHA256'):
            self.call(['--check-only'])

    def test_discovery_does_not_write(self):
        p=self.root/'data/ground.csv'
        p.parent.mkdir(parents=True)
        mod.save_csv(p,['predicate_id','evidence_text'],[{'predicate_id':'P1','evidence_text':'abc'}])
        output=self.call(['--discover-provenance'])
        self.assertIn('data/ground.csv',output.replace('\\','/'))
        self.assertFalse((self.root/mod.OUTPUT).exists())

    def test_does_not_overwrite_annotations(self):
        self.call(['--export'])
        p=self.root/mod.OUTPUT/'semantic_pair_review_queue.csv'
        with p.open('a',encoding='utf-8') as f:
            f.write('MANUAL ANNOTATION')
        with self.assertRaisesRegex(ValueError,'non sovrascrivere'):
            self.call(['--export'])

    def test_parse_ids_and_negation(self):
        self.assertEqual(mod.parse_predicate_ids('["P-1", "P-2"]'),['P-1','P-2'])
        self.assertEqual(mod.parse_predicate_ids('P-2; P-1|P-2'),['P-1','P-2'])
        self.assertIn('POLARITY_OR_NEGATION_DIFFERS',mod.risk_flags('not related to','related to'))


if __name__=='__main__':
    unittest.main(verbosity=2)
