"""Unit tests for Week4b STEP9 within-group semantic subgroup proposals."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import week4b_step09_semantic_subgroups as s


def payload():
    return {
        'universe':'entity_relations','assertion_kind':'ENTITY_RELATION',
        'candidate_group_id':'P000001',
        'members':[
            {'embedding_request_id':'ERQ-001','label':'disguises as'},
            {'embedding_request_id':'ERQ-002','label':'masquerades as'},
            {'embedding_request_id':'ERQ-003','label':'disguised by'},
            {'embedding_request_id':'ERQ-004','label':'owns'},
        ],
    }


def answer():
    return {'subgroups':[{'member_ids':['ERQ-001','ERQ-002'],
                          'proposed_name':'disguises as',
                          'proposed_definition':'Impersona un soggetto',
                          'rationale':'Sinonimi proposti con stessa direzione'}],
            'unresolved_ids':['ERQ-003','ERQ-004'],'notes':'Nessun merge autorizzato'}


class SubgroupTests(unittest.TestCase):
    def test_valid_partition(self):
        self.assertEqual(s.validate_answer(answer(),payload()),
                         {'subgroups':1,'members_in_subgroups':2,'unresolved':2})

    def test_all_unresolved(self):
        a={'subgroups':[],'unresolved_ids':['ERQ-001','ERQ-002','ERQ-003','ERQ-004'],'notes':''}
        self.assertEqual(s.validate_answer(a,payload())['unresolved'],4)

    def test_missing_id(self):
        a=answer();a['unresolved_ids'].pop()
        with self.assertRaisesRegex(ValueError,'Partizione'): s.validate_answer(a,payload())

    def test_duplicate_id(self):
        a=answer();a['unresolved_ids'].append('ERQ-001')
        with self.assertRaisesRegex(ValueError,'Partizione'): s.validate_answer(a,payload())

    def test_unknown_id(self):
        a=answer();a['unresolved_ids'][-1]='ERQ-999'
        with self.assertRaisesRegex(ValueError,'Partizione'): s.validate_answer(a,payload())

    def test_no_singleton_subgroup(self):
        a=answer();a['subgroups'][0]['member_ids']=['ERQ-001'];a['unresolved_ids'].append('ERQ-002')
        with self.assertRaisesRegex(ValueError,'almeno 2'): s.validate_answer(a,payload())

    def test_duplicate_subgroup_name(self):
        a=answer(); a['subgroups']=[a['subgroups'][0],
            {'member_ids':['ERQ-003','ERQ-004'],
             'proposed_name':'Disguises As','proposed_definition':'test', 'rationale':'test'}]
        a['unresolved_ids']=[]
        with self.assertRaisesRegex(ValueError,'Nomi'): s.validate_answer(a,payload())

    def test_invalid_field(self):
        a=answer();a['automatic_merge_authorized']=True
        with self.assertRaisesRegex(ValueError,'schema'): s.validate_answer(a,payload())

    def test_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/s.CONFIG;p.parent.mkdir(parents=True)
            config={'protocol_version':s.PROTOCOL,'deployment_env':'AZURE_OPENAI_DEPLOYMENT',
                    'temperature':0,'max_completion_tokens':8000,'max_calls_per_run':30,
                    'pilot_groups_per_universe':2,
                    'pilot_group_keys':[list(x) for x in s.PILOT_GROUPS]}
            p.write_text(json.dumps(config))
            self.assertEqual(s.load_config(root)['max_completion_tokens'],8000)
            config['temperature']=1;p.write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError,'Parametri'): s.load_config(root)

    def test_pilot_fixed_and_avoids_already_reviewed(self):
        queue=[{'universe':u,'candidate_group_id':gid,'members':'3'}
               for u,gid in s.PILOT_GROUPS]
        keys=s.pilot_keys(queue,set())
        self.assertEqual(keys,list(s.PILOT_GROUPS))
        with self.assertRaisesRegex(ValueError,'gia stato valutato'):
            s.pilot_keys(queue,{s.PILOT_GROUPS[0]})

    def test_read_checkpoint_and_reject_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);key=('entity_relations','P000001')
            cp={'universe':key[0],'candidate_group_id':key[1],
                'protocol_version':s.PROTOCOL,'payload_sha256':s.digest(payload()),
                'prompt_sha256':s.digest(s.make_messages(payload())),
                'source_digest':s.digest({'a':1}),'config_sha256':'abc',
                'deployment':'fake','answer':answer()}
            s.atomic_json(s.cp_path(root,key),cp)
            self.assertIsNotNone(s.read_cp(root,key,payload(),{'a':1},'abc'))
            cp['payload_sha256']='invalid';s.atomic_json(s.cp_path(root,key),cp)
            with self.assertRaisesRegex(ValueError,'Checkpoint incompatibile'):
                s.read_cp(root,key,payload(),{'a':1},'abc')

    def test_report_is_noncanonical(self):
        row={'universe':'entity_relations','candidate_group_id':'P000001'}
        members=[{'embedding_request_id':m['embedding_request_id'],'predicate':m['label']}
                 for m in payload()['members']]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cp={'answer':answer()}
            s.create_report(root,[row],{('entity_relations','P000001'):members},
                            {('entity_relations','P000001'):cp},{'a':1},'abc')
            data=s.source_stage.csv_rows(root/s.OUT/'member_subgroup_proposals.csv')
            self.assertEqual(len(data),4)
            self.assertEqual(sum(r['decision_status']=='UNRESOLVED_NO_MERGE' for r in data),2)
            self.assertTrue(all(r['automatic_merge_authorized']=='NO' for r in data))
            mani=json.loads((root/s.OUT/'subgroups_manifest.json').read_text())
            self.assertIs(mani['mapping_raw_canonical_created'],False)

    def test_fake_azure_checkpoint_resume_no_second_call(self):
        key=('entity_relations','P000001')
        row={'universe':key[0],'candidate_group_id':key[1],
             'assertion_kind':'ENTITY_RELATION'}
        members=[{'embedding_request_id':m['embedding_request_id'],'predicate':m['label']}
                 for m in payload()['members']]
        reply=SimpleNamespace(choices=[SimpleNamespace(
            finish_reason='stop', message=SimpleNamespace(content=json.dumps(answer())))],
            usage=None)
        class FakeEndpoint:
            def __init__(self): self.calls=0
            def create(self,**kwargs):
                self.calls+=1;return reply
        endpoint=FakeEndpoint()
        fake=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict('sys.modules',{'openai':SimpleNamespace(OpenAI=lambda **kw: fake)}), \
             patch.object(s.source_stage,'base_url_from_env',return_value=(
                 'https://unit-test.openai.azure.com/openai/v1/','fake-deployment','fake-key')):
            root=Path(tmp)
            cfg={'max_completion_tokens':8000}
            s.call_llm(root,[row],{key:members},{'abc':1},'cfg',[key],cfg)
            self.assertEqual(endpoint.calls,1)
            s.call_llm(root,[row],{key:members},{'abc':1},'cfg',[key],cfg)
            self.assertEqual(endpoint.calls,1)
            self.assertTrue(s.cp_path(root,key).is_file())

    def test_only_client_writes_checkpoints_after_full_validation(self):
        a=answer();a['unresolved_ids'].append('ERQ-001')
        with self.assertRaises(ValueError): s.validate_answer(a,payload())


class PartitionRecoveryTests(unittest.TestCase):
    @staticmethod
    def fixture():
        k=('entity_relations','P000001')
        row={'universe':k[0],'candidate_group_id':k[1],
             'assertion_kind':'ENTITY_RELATION'}
        members=[{'embedding_request_id':m['embedding_request_id'],
                  'predicate':m['label']} for m in payload()['members']]
        return k,row,members

    @staticmethod
    def mock_response(a):
        return SimpleNamespace(choices=[SimpleNamespace(
            finish_reason='stop',message=SimpleNamespace(content=json.dumps(a)))],
            usage=None)

    def test_checkpoint_prompt_unchanged_from_original_protocol(self):
        self.assertEqual(s.PROTOCOL,'week4b-step09-within-group-synonym-partition-v1')
        self.assertEqual(s.digest(s.make_messages(payload())),
                         '892918804ba800daf197bc37922040a958f0571372b78b736db59d22d8772ca0')

    def test_incomplete_diagnostic_lists_missing_unknown_and_duplicates(self):
        a=answer()
        a['unresolved_ids']=['ERQ-001','ERQ-999']
        with self.assertRaises(ValueError) as context:
            s.validate_answer(a,payload())
        msg=str(context.exception)
        self.assertIn('mancanti=',msg)
        self.assertIn('ERQ-004',msg)
        self.assertIn('duplicati=',msg)
        self.assertIn('ERQ-001',msg)
        self.assertIn('sconosciuti=',msg)
        self.assertIn('ERQ-999',msg)

    def test_corrective_message_preserves_original_input_and_full_id_list(self):
        msgs=s.corrective_messages(payload(),'{}','ID mancante')
        self.assertEqual(msgs[:2],s.make_messages(payload()))
        self.assertIn('ERQ-004',msgs[-1]['content'])
        self.assertIn('ID mancante',msgs[-1]['content'])
        self.assertEqual(len(msgs),4)

    def test_invalid_then_valid_retried_and_checkpoint_safe(self):
        k,row,members=self.fixture()
        bad=answer()
        bad['unresolved_ids']=['ERQ-003']  # ERQ-004 missing
        class Responses:
            def __init__(self):self.calls=[]
            def create(self,**kwargs):
                self.calls.append(kwargs)
                return PartitionRecoveryTests.mock_response(
                    bad if len(self.calls)==1 else answer())
        endpoint=Responses()
        fake=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict('sys.modules',{'openai':SimpleNamespace(OpenAI=lambda **kw:fake)}), \
             patch.object(s.source_stage,'base_url_from_env',return_value=(
                 'https://unit-test.openai.azure.com/openai/v1/','fake-deployment','fake-key')):
            root=Path(tmp)
            s.call_llm(root,[row],{k:members},{'abc':1},'cfg',[k],
                       {'max_completion_tokens':8000})
            self.assertEqual(len(endpoint.calls),2)
            self.assertEqual(endpoint.calls[0]['messages'],s.make_messages(payload()))
            self.assertEqual(len(endpoint.calls[1]['messages']),4)
            cp=s.read_cp(root,k,payload(),{'abc':1},'cfg')
            self.assertEqual(cp['response_attempts'],2)
            self.assertEqual(cp['invalid_response_count'],1)
            self.assertEqual(cp['prompt_sha256'],s.digest(s.make_messages(payload())))
            self.assertEqual(cp['answer'],answer())
            rejected=list((root/s.OUT/'rejected_responses').glob('*.json'))
            self.assertEqual(len(rejected),1)
            self.assertIs(json.loads(rejected[0].read_text())['checkpoint_accepted'],False)
            # Idempotent resume: do not re-call Azure.
            s.call_llm(root,[row],{k:members},{'abc':1},'cfg',[k],
                       {'max_completion_tokens':8000})
            self.assertEqual(len(endpoint.calls),2)

    def test_three_invalid_replies_never_create_checkpoint(self):
        k,row,members=self.fixture()
        bad=answer()
        bad['unresolved_ids'].append('ERQ-001')  # duplicated across group
        class Responses:
            def __init__(self):self.calls=0
            def create(self,**kwargs):
                self.calls+=1
                return PartitionRecoveryTests.mock_response(bad)
        endpoint=Responses()
        fake=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict('sys.modules',{'openai':SimpleNamespace(OpenAI=lambda **kw:fake)}), \
             patch.object(s.source_stage,'base_url_from_env',return_value=(
                 'https://unit-test.openai.azure.com/openai/v1/','fake-deployment','fake-key')):
            root=Path(tmp)
            with self.assertRaisesRegex(ValueError,'nessun checkpoint valido|checkpoint valido'):
                s.call_llm(root,[row],{k:members},{'abc':1},'cfg',[k],
                           {'max_completion_tokens':8000})
            self.assertEqual(endpoint.calls,s.MAX_RESPONSE_ATTEMPTS)
            self.assertFalse(s.cp_path(root,k).exists())
            rejected=list((root/s.OUT/'rejected_responses').glob('*.json'))
            self.assertEqual(len(rejected),s.MAX_RESPONSE_ATTEMPTS)
            # Reporting remains possible on 0 accepted groups, no fabricated member rows.
            s.create_report(root,[row],{k:members},{},{'abc':1},'cfg')
            with (root/s.OUT/'member_subgroup_proposals.csv').open(newline='',encoding='utf-8-sig') as f:
                self.assertEqual(len(list(__import__('csv').DictReader(f))),0)

    def test_unknown_id_is_retried_not_silently_removed(self):
        k,row,members=self.fixture()
        bad=answer()
        bad['unresolved_ids']=['ERQ-003','ERQ-UNKNOWN']
        class Responses:
            def __init__(self):self.calls=0
            def create(self,**kwargs):
                self.calls+=1
                return PartitionRecoveryTests.mock_response(
                    bad if self.calls==1 else answer())
        endpoint=Responses()
        fake=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict('sys.modules',{'openai':SimpleNamespace(OpenAI=lambda **kw:fake)}), \
             patch.object(s.source_stage,'base_url_from_env',return_value=(
                 'https://unit-test.openai.azure.com/openai/v1/','fake-deployment','fake-key')):
            root=Path(tmp)
            s.call_llm(root,[row],{k:members},{'abc':1},'cfg',[k],
                       {'max_completion_tokens':8000})
            self.assertEqual(endpoint.calls,2)
            rejected=list((root/s.OUT/'rejected_responses').glob('*.json'))
            self.assertEqual(len(rejected),1)
            self.assertIn('ERQ-UNKNOWN',json.loads(rejected[0].read_text())['error'])
            self.assertEqual(s.read_cp(root,k,payload(),{'abc':1},'cfg')['answer'],answer())


if __name__=='__main__':
    unittest.main(verbosity=2)
