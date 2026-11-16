"""Test locali per Week4b STEP10 staging. Nessuna rete o librerie extra."""
from __future__ import annotations
import csv
import hashlib
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import week4b_step10_staging_mapping as s


def write_csv(path,columns,records):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns)
        w.writeheader();w.writerows(records)


def json_file(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8')


class StagingTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.expected={'entity_relations':(3,4,1,2), 'event_arguments':(2,2,1,2)}
        json_file(self.root/s.CONFIG, {'version':s.VERSION,'decision_policy':'NO_AUTOMATIC_CANONICALIZATION',
                  'noise_policy':'KEEP_AS_UNRESOLVED','merge_authorized':False})
        summary={'universe_statistics':{}}
        for u, (req_n,raw_n,group_n,assigned_n) in self.expected.items():
            raw=[{'predicate_id':f'{u[:2]}-raw{i}','predicate_raw':f'raw text {i}'} for i in range(raw_n)]
            if u=='entity_relations':
                req=[{'embedding_request_id':'r0','embedding_text':'first','predicate_ids':json.dumps([raw[0]['predicate_id'],raw[1]['predicate_id']])},
                     {'embedding_request_id':'r1','embedding_text':'second','predicate_ids':raw[2]['predicate_id']},
                     {'embedding_request_id':'r2','embedding_text':'third','predicate_ids':raw[3]['predicate_id']}]
            else:
                req=[{'embedding_request_id':'r0','embedding_text':'event first','predicate_ids':raw[0]['predicate_id']},
                     {'embedding_request_id':'r1','embedding_text':'event second','predicate_ids':raw[1]['predicate_id']}]
            request_path=self.root/s.INPUT/f'embedding_requests_{u}_v1.csv'
            raw_path=self.root/s.INPUT/f'embedding_input_{u}_v1.csv'
            write_csv(request_path,['embedding_request_id','embedding_text','predicate_ids'],req)
            write_csv(raw_path,['predicate_id','predicate_raw'],raw)
            json_file(self.root/s.FROZEN/f'manifest_{u}_v1.json',{'input_frozen_csv_sha256':s.digest(request_path)})
            assignments=[{'universe':u,'source_embedding_index':str(i),'embedding_request_id':r['embedding_request_id'],
                          'embedding_text':r['embedding_text'],'candidate_group_id':('P000001' if i<assigned_n else '')}
                          for i,r in enumerate(req)]
            cp=self.root/s.FULL/u/'candidate_assignments.csv'
            write_csv(cp,['universe','source_embedding_index','embedding_request_id','embedding_text','candidate_group_id'],assignments)
            st={'candidate_groups_for_review':group_n,'rows_in_candidate_groups':assigned_n,'noise_or_unassigned_rows':req_n-assigned_n}
            statp=self.root/s.FULL/u/'statistics.json'
            json_file(statp,st)
            json_file(self.root/s.FULL/u/'manifest.json',{'output_sha256':{'candidate_assignments.csv':s.digest(cp),'statistics.json':s.digest(statp)}})
            summary['universe_statistics'][u]={'total':req_n,'groups':group_n,'assigned':assigned_n,'noise':req_n-assigned_n}
        json_file(self.root/s.SUMMARY,summary)
        qa_rows=[{'universe':'entity_relations','candidate_group_id':'P000001',
                  'embedding_request_id':'r0','embedding_text':'first',
                  'proposed_subgroup_id':'SG001','proposed_name':'first',
                  'qa_disposition':'PLAUSIBLE_NOT_VALIDATED_NO_MERGE',
                  'automatic_merge_authorized':'NO','canonical_approved':'NO','provenance_certified':'NO'},
                 {'universe':'event_arguments','candidate_group_id':'P000001',
                  'embedding_request_id':'r0','embedding_text':'event first',
                  'proposed_subgroup_id':'','proposed_name':'',
                  'qa_disposition':'UNRESOLVED_NO_MERGE',
                  'automatic_merge_authorized':'NO','canonical_approved':'NO','provenance_certified':'NO'}]
        self.qap=self.root/s.QA/'qa_member_dispositions.csv'
        write_csv(self.qap,list(qa_rows[0]),qa_rows)
        json_file(self.root/s.QA/'qa_manifest.json',{'output_sha256':{'qa_member_dispositions.csv':s.digest(self.qap)},
                  'automatic_merge_authorized':False,'canonical_mapping_created':False,'provenance_certified':False})

    def _run(self):return s.build(self.root,self.expected)

    def test_valid_lossless_register(self):
        rows,stats,src=self._run()
        self.assertEqual(len(rows),6)
        self.assertEqual(len({(r['universe'],r['predicate_id']) for r in rows}),6)
        self.assertEqual(sum(x['embedding_requests'] for x in stats.values()),5)
        self.assertTrue(all(not r['canonical_predicate_id'] and r['merge_authorized']=='NO' for r in rows))

    def test_one_embedding_for_two_raw(self):
        rows,*_=self._run()
        er=[r for r in rows if r['universe']=='entity_relations']
        self.assertEqual([r['embedding_request_id'] for r in er].count('r0'),2)
        self.assertEqual([r['mapping_status'] for r in er].count('PLAUSIBLE_NOT_VALIDATED_NO_MERGE'),2)

    def test_pipe_separated_two_raw_ids_in_frozen_requests(self):
        """Regression: a request with ER-1|ER-2 must map to TWO raw rows."""
        path=self.root/s.INPUT/'embedding_requests_entity_relations_v1.csv'
        reqs=s.csv_rows(path,{'embedding_request_id','embedding_text','predicate_ids'})
        # Synthetic IDs in the fixture use the first two letters of the universe.
        reqs[0]['predicate_ids']='en-raw0|en-raw1'
        write_csv(path,list(reqs[0]),reqs)
        json_file(self.root/s.FROZEN/'manifest_entity_relations_v1.json',
                  {'input_frozen_csv_sha256':s.digest(path)})
        rows,stats,_=self._run()
        er=[r for r in rows if r['universe']=='entity_relations']
        self.assertEqual(len(er),4)
        self.assertEqual([r['embedding_request_id'] for r in er].count('r0'),2)
        self.assertEqual(stats['entity_relations']['mapped_raw_ids'],4)
        self.assertEqual(stats['entity_relations']['raw_rows_not_embedded'],0)

    def test_pipe_separated_realistic_ids(self):
        self.assertEqual(s.parse_ids('ER-9a60f21432eec2e6|ER-426088bd96b275a0'),
                         ['ER-9a60f21432eec2e6','ER-426088bd96b275a0'])
        self.assertEqual(s.parse_ids('EA-a1 | EA-b2 | EA-c3'),
                         ['EA-a1','EA-b2','EA-c3'])

    def test_mixed_delimiters_without_loss(self):
        self.assertEqual(s.parse_ids('ER-a; ER-b | ER-c'), ['ER-a','ER-b','ER-c'])
        self.assertEqual(s.parse_ids('["ER-a", "ER-b"]'), ['ER-a','ER-b'])
        self.assertEqual(s.parse_ids('["ER-a|ER-b"]'), ['ER-a|ER-b'])

    def test_invalid_pipe_delimiters_rejected(self):
        for data in ['ER-a||ER-b','|ER-a','ER-a|','ER-a|ER-a','["ER-a", ""]',
                     '["ER-a", 12]', '["ER-a",']:
            with self.subTest(value=data), self.assertRaises(ValueError):
                s.parse_ids(data)

    def test_pipe_unknown_raw_id_still_rejected(self):
        path=self.root/s.INPUT/'embedding_requests_entity_relations_v1.csv'
        reqs=s.csv_rows(path,{'embedding_request_id','embedding_text','predicate_ids'})
        reqs[0]['predicate_ids']='en-raw0|ER-not-present'
        write_csv(path,list(reqs[0]),reqs)
        json_file(self.root/s.FROZEN/'manifest_entity_relations_v1.json',
                  {'input_frozen_csv_sha256':s.digest(path)})
        with self.assertRaisesRegex(ValueError,'assenti nel raw'):
            self._run()

    def test_noise_tracked(self):
        rows,*_=self._run()
        self.assertEqual(sum(r['mapping_status']=='NOISE_OR_UNASSIGNED' for r in rows),1)

    def test_qa_unresolved(self):
        rows,*_=self._run()
        self.assertEqual(sum(r['mapping_status']=='UNRESOLVED_NO_MERGE' for r in rows),1)

    def test_no_write_check_only(self):
        rows,stats,src=self._run()
        s.outputs(self.root,rows,stats,src,False)
        self.assertFalse((self.root/s.OUT).exists())

    def test_export_and_idempotence(self):
        rows,stats,src=self._run()
        s.outputs(self.root,rows,stats,src,True)
        output=self.root/s.OUT/'raw_to_candidate_qa_staging.csv'
        sha=s.digest(output)
        s.outputs(self.root,rows,stats,src,True)
        self.assertEqual(s.digest(output),sha)

    def test_integrity_gate(self):
        self.qap.write_text('bad',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'SHA256'):
            self._run()

    def test_reject_qa_merge(self):
        path=self.root/s.QA/'qa_manifest.json'
        data=json.loads(path.read_text())
        data['automatic_merge_authorized']=True
        json_file(path,data)
        with self.assertRaisesRegex(ValueError,'non e conservativo'):
            self._run()

    def test_reject_unknown_raw_ref(self):
        p=self.root/s.INPUT/'embedding_requests_entity_relations_v1.csv'
        rows=s.csv_rows(p,{'embedding_request_id','embedding_text','predicate_ids'})
        rows[0]['predicate_ids']='["ghost"]'
        write_csv(p,list(rows[0]),rows)
        # update input frozen checksum to isolate reference validation
        json_file(self.root/s.FROZEN/'manifest_entity_relations_v1.json',{'input_frozen_csv_sha256':s.digest(p)})
        with self.assertRaisesRegex(ValueError,'assenti nel raw'):
            self._run()

    def test_reject_duplicate_request_ids(self):
        p=self.root/s.INPUT/'embedding_requests_entity_relations_v1.csv'
        rows=s.csv_rows(p,{'embedding_request_id','embedding_text','predicate_ids'})
        rows[1]['embedding_request_id']='r0'
        write_csv(p,list(rows[0]),rows)
        json_file(self.root/s.FROZEN/'manifest_entity_relations_v1.json',{'input_frozen_csv_sha256':s.digest(p)})
        with self.assertRaisesRegex(ValueError,'duplicato'):
            self._run()

    def test_parse_ids(self):
        self.assertEqual(s.parse_ids('["A", "B"]'),['A','B'])
        self.assertEqual(s.parse_ids('A; B'),['A','B'])
        with self.assertRaises(ValueError):s.parse_ids('A;A')

    def test_prevent_overwrite_on_changed_inputs(self):
        rows,stats,src=self._run()
        s.outputs(self.root,rows,stats,src,True)
        changed=dict(src); changed['fake']='changed'
        with self.assertRaisesRegex(ValueError,'non sovrascrivo'):
            s.outputs(self.root,rows,stats,changed,True)


if __name__=='__main__':
    unittest.main(verbosity=2)
