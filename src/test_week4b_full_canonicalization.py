"""Offline unit tests for the Week 4b full canonicalization pipeline."""
import unittest
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import week4b_full_canonicalization as m

class TestValidation(unittest.TestCase):
    def setUp(self):
        self.ids=['ERQ-00001','ERQ-00002','ERQ-00003']
        self.valid={'cluster_name_proposal':'NO_UNIFIED_CANONICAL_PREDICATE',
              'cluster_definition_proposal':'Mixed use and deployment relations.',
              'cluster_flag':'SPLIT_REQUIRED',
              'cluster_rationale':'These labels express different actions.',
              'groups':[
            {'member_ids':['ERQ-00001','ERQ-00002'], 'canonical_name':'uses',
             'definition':'A subject uses an object as an instrument in an observed event.',
             'decision':'MERGE_CANDIDATE','confidence':'MEDIUM','rationale':'Same usage role in samples.'},
            {'member_ids':['ERQ-00003'],'canonical_name':'deploys',
             'definition':'A subject deploys a tool, distinct from using it.',
             'decision':'KEEP_SEPARATE','confidence':'HIGH','rationale':'Different temporal action.'}
        ]}
        self.evidence={('entity_relations', x):[{'evidence_text':'example'}] for x in self.ids}
    def test_valid_partition(self):
        self.assertEqual(len(m.validate_answer(self.valid,self.ids,self.evidence,'entity_relations')),2)
    def test_omitted_member_rejected(self):
        d=json.loads(json.dumps(self.valid));d['groups'][1]['member_ids']=[]
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_duplicate_member_rejected(self):
        d=json.loads(json.dumps(self.valid));d['groups'][1]['member_ids']=['ERQ-00001']
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_invented_member_rejected(self):
        d=json.loads(json.dumps(self.valid));d['groups'][1]['member_ids']=['ERQ-X']
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_merge_one_rejected(self):
        d=json.loads(json.dumps(self.valid));d['groups'][0]['member_ids']=['ERQ-00001'];d['groups'][1]['member_ids']=['ERQ-00002','ERQ-00003'];d['groups'][1]['decision']='UNRESOLVED'
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_keep_separate_multiple_rejected(self):
        d=json.loads(json.dumps(self.valid));d['groups'][0]['decision']='KEEP_SEPARATE'
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_missing_evidence_rejects_merge(self):
        short={('entity_relations','ERQ-00001'):[{'evidence_text':'example'}]}
        with self.assertRaises(m.AuditError):m.validate_answer(self.valid,self.ids,short,'entity_relations')
    def test_invalid_confidence(self):
        d=json.loads(json.dumps(self.valid));d['groups'][0]['confidence']='CERTIFIED'
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_missing_name(self):
        d=json.loads(json.dumps(self.valid));d['groups'][0]['canonical_name']=''
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_extra_field(self):
        d=json.loads(json.dumps(self.valid));d['groups'][0]['canonical_id']='invented'
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_sample_distinct_reports(self):
        fixture={'all_members':{('entity_relations','ERQ-1'):{'candidate_group_id':'P1',
             'raw_labels':['uses']}}}
        base={'kind':'ENTITY_RELATION','label':'uses','path_offsets_valid':True,
              'assertion_id':'A1','report_id':'R1','chunk_id':'C1','evidence_text':'text',
              'report_title':'title','subject_surface':'S','object_surface':'O',
              'span_id':'SPAN1','start_char':0,'end_char_exclusive':4}
        rows=[base,{**base,'assertion_id':'A2'},
              {**base,'report_id':'R2','assertion_id':'A3'}]
        sample,stats=m.sample_from_rows(rows,fixture,per_member=2,expected_total=3)
        self.assertEqual(stats['sample_count'],2)
        self.assertEqual(len(sample),1)
    def test_sample_bad_provenance_rejected(self):
        fixture={'all_members':{('entity_relations','ERQ-1'):{'candidate_group_id':'P1',
             'raw_labels':['uses']}}}
        with self.assertRaises(m.AuditError):
            m.sample_from_rows([{'kind':'ENTITY_RELATION','label':'uses','path_offsets_valid':False,
               'assertion_id':'A','report_id':'R'}],fixture,expected_total=1)
    def test_split_must_not_have_unified_name(self):
        d=json.loads(json.dumps(self.valid));d['cluster_name_proposal']='uses'
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_cohesive_must_be_single_merge(self):
        d=json.loads(json.dumps(self.valid));d['cluster_flag']='COHESIVE'
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_missing_cluster_metadata_rejected(self):
        d=json.loads(json.dumps(self.valid));d.pop('cluster_rationale')
        with self.assertRaises(m.AuditError):m.validate_answer(d,self.ids)
    def test_unresolved_all_members_allowed(self):
        d={'cluster_name_proposal':'Unresolved use/deploy verbs',
           'cluster_definition_proposal':'Evidence not sufficient to join these terms.',
           'cluster_flag':'UNRESOLVED','cluster_rationale':'Ambiguous contexts',
           'groups':[{'member_ids':self.ids,'canonical_name':'Unresolved',
              'definition':'No single canonical predicate can be confirmed.',
              'decision':'UNRESOLVED','confidence':'LOW','rationale':'Insufficient evidence'}]}
        self.assertEqual(len(m.validate_answer(d,self.ids,self.evidence,'entity_relations')),1)
    def test_digest_stable(self):
        self.assertEqual(m.digest({'a':1,'b':2}),m.digest({'b':2,'a':1}))
    def test_version_has_no_path_escape(self):
        self.assertEqual(Path(m.OUTREL).parts[:3],('outputs','week4','week4b'))
    def test_schema_fields(self):
        self.assertEqual(set(m.SCHEMA['required']),{'groups','cluster_name_proposal',
            'cluster_definition_proposal','cluster_flag','cluster_rationale'})


# Hotfix regression tests; included in the same test module rather than a new root file.
class TestMalformedLLMRecovery(unittest.TestCase):
    def setUp(self):
        self.group={'universe':'entity_relations','candidate_group_id':'P000001',
                    'members':[{'universe':'entity_relations','member_id':k,
                                'label':'label '+k,'occurrences':1}
                               for k in ('ERQ-00001','ERQ-00002','ERQ-00003')]}
        self.ev={('entity_relations',x['member_id']):[{'report_id':'R1','evidence_text':'original context'}]
                 for x in self.group['members']}
        self.good={
            'cluster_name_proposal':'NO_UNIFIED_CANONICAL_PREDICATE',
            'cluster_definition_proposal':'Different semantic roles; proposals only.',
            'cluster_flag':'SPLIT_REQUIRED',
            'cluster_rationale':'Cannot merge across different semantic actions.',
            'groups':[
                {'member_ids':['ERQ-00001','ERQ-00002'],'canonical_name':'uses',
                 'definition':'Use of a tool','decision':'MERGE_CANDIDATE',
                 'confidence':'MEDIUM','rationale':'Same observed role in examples.'},
                {'member_ids':['ERQ-00003'],'canonical_name':'deploys',
                 'definition':'Deployment of a tool','decision':'KEEP_SEPARATE',
                 'confidence':'HIGH','rationale':'Deployment is different.'}
            ]}
        self.invalid=json.loads(json.dumps(self.good))
        self.invalid['groups']=[{'member_ids':[m['member_id'] for m in self.group['members']],
                                'canonical_name':'uses','definition':'Uncertain mixed meaning',
                                'decision':'MERGE_CANDIDATE','confidence':'LOW',
                                'rationale':'Insufficient separation'}]
    class FakeClient:
        def __init__(self,replies):
            from types import SimpleNamespace
            self.replies=list(replies)
            self.calls=[]
            self.chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))
        def create(self,**kwargs):
            from types import SimpleNamespace
            self.calls.append(kwargs)
            v=self.replies.pop(0)
            if v is None:
                return SimpleNamespace(choices=[SimpleNamespace(finish_reason='length',
                                            message=SimpleNamespace(content=None))],usage=None)
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
                             message=SimpleNamespace(content=json.dumps(v)))],
                             usage=SimpleNamespace(model_dump=lambda:{'total_tokens':13}))
    def test_invalid_split_repaired_by_one_retry(self):
        client=self.FakeClient([self.invalid,self.good])
        out,mode,attempts,pl=m.request_validated_proposal(client,'mock',self.group,self.ev)
        self.assertEqual(mode,'LLM_VALIDATED')
        self.assertEqual(len(client.calls),2)
        self.assertEqual([a['validation_status'] for a in attempts],['INVALID','VALID'])
        self.assertEqual(out['groups'],self.good['groups'])
        self.assertEqual(client.calls[0]['messages'][0]['content'],m.SYSTEM_PROMPT)
    def test_repeated_invalid_split_fallback_does_not_merge(self):
        client=self.FakeClient([self.invalid,self.invalid])
        out,mode,attempts,_=m.request_validated_proposal(client,'mock',self.group,self.ev)
        self.assertEqual(mode,'FALLBACK_UNRESOLVED_AFTER_2_INVALID')
        self.assertEqual(len(client.calls),2)
        self.assertEqual(out['cluster_flag'],'UNRESOLVED')
        self.assertEqual(len(out['groups']),1)
        self.assertEqual(out['groups'][0]['decision'],'UNRESOLVED')
        self.assertEqual(set(out['groups'][0]['member_ids']),
                         {x['member_id'] for x in self.group['members']})
        m.validate_answer(out,[x['member_id'] for x in self.group['members']],self.ev,'entity_relations')
    def test_split_title_only_safe_metadata_repair(self):
        bad=json.loads(json.dumps(self.good))
        bad['cluster_name_proposal']='misleading name'
        client=self.FakeClient([bad])
        out,mode,attempts,_=m.request_validated_proposal(client,'mock',self.group,self.ev)
        self.assertEqual(mode,'METADATA_SPLIT_TITLE_ONLY')
        self.assertEqual(len(client.calls),1)
        self.assertEqual(out['cluster_name_proposal'],'NO_UNIFIED_CANONICAL_PREDICATE')
        self.assertEqual(out['groups'],bad['groups'])
    def test_valid_one_call(self):
        client=self.FakeClient([self.good])
        out,mode,attempts,_=m.request_validated_proposal(client,'mock',self.group,self.ev)
        self.assertEqual(mode,'LLM_VALIDATED')
        self.assertEqual(len(client.calls),1)
        self.assertEqual(attempts[0]['validation_status'],'VALID')
    def test_invented_member_id_never_promoted(self):
        bad=json.loads(json.dumps(self.good))
        bad['groups'][0]['member_ids']=['ERQ-FAKE','ERQ-00002']
        client=self.FakeClient([bad,bad])
        out,mode,attempts,_=m.request_validated_proposal(client,'mock',self.group,self.ev)
        self.assertEqual(mode,'FALLBACK_UNRESOLVED_AFTER_2_INVALID')
        self.assertNotIn('ERQ-FAKE',out['groups'][0]['member_ids'])
    def test_incomplete_azure_response_remains_fatal(self):
        client=self.FakeClient([None])
        with self.assertRaises(m.AuditError):
            m.request_validated_proposal(client,'mock',self.group,self.ev)
        self.assertEqual(len(client.calls),1)
    def test_prompt_hash_backwards_compatible(self):
        self.assertEqual(m.digest(m.SYSTEM_PROMPT),
                         'a97b549577f36e50e13e03fd9319434942985892979672d767955f1fb08a3b71')

class TestDeterministicQAGuard(unittest.TestCase):
    def test_subject_role_index_is_held(self):
        flags=m.qa_merge_risks(['subject 1','subject 2'],'event_arguments')
        self.assertIn('INDEXED_ARGUMENT_ROLE',flags)
    def test_indexed_and_unindexed_role_is_held(self):
        flags=m.qa_merge_risks(['opinion subject','opinion subject 1'],'event_arguments')
        self.assertIn('INDEXED_ARGUMENT_ROLE',flags)
    def test_location_qualifier_is_held(self):
        flags=m.qa_merge_risks(['location','state location','about location'],'event_arguments')
        self.assertIn('GENERAL_VS_QUALIFIED_LOCATION',flags)
    def test_modal_or_polarity_mismatch_is_held(self):
        self.assertIn('MODALITY_OR_POLARITY_MISMATCH',
            m.qa_merge_risks(['contains','can contain'],'entity_relations'))
        self.assertIn('MODALITY_OR_POLARITY_MISMATCH',
            m.qa_merge_risks(['executor','non-executor'],'event_arguments'))
    def test_safe_alias_does_not_get_automatic_hold(self):
        self.assertEqual(m.qa_merge_risks(['known as','also known as','is also known as'],
                                        'entity_relations'),[])
    def test_plain_case_is_not_flagged(self):
        self.assertEqual(m.qa_merge_risks(['target','Target'],'event_arguments'),[])
    def test_no_auto_promotion_from_guard(self):
        self.assertEqual(m.qa_merge_risks(['uses','utilizes'],'entity_relations'),[])
        # No flag is NEVER an approval. Existing pipeline remains PROPOSED_UNVALIDATED.
    def test_prompt_hash_unchanged_for_checkpoint_reuse(self):
        self.assertEqual(m.digest(m.SYSTEM_PROMPT),
          'a97b549577f36e50e13e03fd9319434942985892979672d767955f1fb08a3b71')

if __name__=='__main__':unittest.main(verbosity=2)
