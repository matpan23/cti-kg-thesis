"""Unit tests for STEP9. Run from project root: python src/test_week4b_step09_llm_definitions.py"""
import copy
import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import week4b_step09_llm_definitions as s


def row(universe='entity_relations', gid='P000001', members='3', rep='uses'):
    return {'universe':universe,'candidate_group_id':gid,'assertion_kind':
            'ENTITY_RELATION' if universe=='entity_relations' else 'EVENT_ARGUMENT',
            'members':members,'sample_representative':rep,'sample_outliers':'targets || used by',
            'member_cosine_min':'0.8','member_cosine_median':'0.9',
            'hdbscan_subclusters':'1','definition_status':'PENDING',
            'canonical_name_proposal':'','definition_proposal':'',
            'semantic_split_required':'','notes':''}


def payload():
    return {'universe':'entity_relations','candidate_group_id':'P000001',
            'assertion_kind':'ENTITY_RELATION','representative':'uses',
            'items':[{'embedding_request_id':'a','predicate':'uses'},
                     {'embedding_request_id':'b','predicate':'utilizes'},
                     {'embedding_request_id':'c','predicate':'targets'}]}


def answer(labels=None,flag=None):
    labs=labels or ['EQUIVALENT','EQUIVALENT','DIFFERENT']
    flag=flag or ('SPLIT_REQUIRED' if 'DIFFERENT' in labs or 'INVERSE' in labs else
                  'UNCERTAIN' if 'UNCERTAIN' in labs else 'COHESIVE')
    return {'canonical_name_proposal': s.NO_NAME if flag!='COHESIVE' else 'uses',
            'definition_proposal':'Relazione di utilizzo e altre relazioni distinte.',
            'cluster_flag':flag,'rationale':'Un confronto fra le etichette.',
            'items':[{'embedding_request_id':mid,'judgement':l,'reason':'Motivazione specifica',
                      'proposed_subgroup':''} for mid,l in zip(['a','b','c'],labs)]}


class Step9Tests(unittest.TestCase):
    def test_valid_split(self):
        self.assertEqual(s.validate_answer(answer(),payload())['DIFFERENT'],1)

    def test_valid_cohesive_is_not_merge(self):
        a=answer(['EQUIVALENT']*3)
        self.assertTrue(s.validate_answer(a,payload()))

    def test_flag_inconsistent(self):
        a=answer(); a['cluster_flag']='COHESIVE'; a['canonical_name_proposal']='uses'
        with self.assertRaisesRegex(ValueError,'Contraddizione'):
            s.validate_answer(a,payload())

    def test_split_cannot_have_canonical_name(self):
        a=answer(); a['canonical_name_proposal']='technology activities'
        with self.assertRaisesRegex(ValueError,'deve usare'):
            s.validate_answer(a,payload())

    def test_uncertain_needs_no_name(self):
        a=answer(['EQUIVALENT','UNCERTAIN','EQUIVALENT'])
        self.assertTrue(s.validate_answer(a,payload()))

    def test_missing_or_duplicate_id(self):
        a=answer(); a['items'][2]['embedding_request_id']='a'
        with self.assertRaisesRegex(ValueError,'ID'):
            s.validate_answer(a,payload())

    def test_extra_field_rejected(self):
        a=answer();a['safe_to_merge']=True
        with self.assertRaisesRegex(ValueError,'Schema'):
            s.validate_answer(a,payload())

    def test_blank_reason_rejected(self):
        a=answer();a['items'][1]['reason']=''
        with self.assertRaisesRegex(ValueError,'reason'):
            s.validate_answer(a,payload())

    def test_noncohesive_split_name_guard_preserves_judgements(self):
        raw=answer(); raw['canonical_name_proposal']='ownership and leadership'
        before=copy.deepcopy(raw)
        fixed, log=s.normalize_noncohesive_name(raw,payload())
        self.assertEqual(raw,before)   # non mutate model output
        self.assertEqual(fixed['canonical_name_proposal'],s.NO_NAME)
        self.assertEqual(fixed['cluster_flag'],'SPLIT_REQUIRED')
        self.assertEqual(fixed['items'],raw['items'])
        self.assertEqual(log['original_llm_proposal'],'ownership and leadership')
        s.validate_answer(fixed,payload())

    def test_uncertain_name_guard(self):
        raw=answer(['EQUIVALENT','UNCERTAIN','EQUIVALENT'])
        raw['canonical_name_proposal']='partially known label'
        fixed, log=s.normalize_noncohesive_name(raw,payload())
        self.assertEqual(fixed['canonical_name_proposal'],s.NO_NAME)
        self.assertEqual(fixed['cluster_flag'],'UNCERTAIN')
        self.assertTrue(log)

    def test_name_guard_does_not_relax_other_checks(self):
        raw=answer();raw['canonical_name_proposal']='invented canonical'
        raw['items'][1]['embedding_request_id']='a'
        with self.assertRaisesRegex(ValueError,'ID'):
            s.normalize_noncohesive_name(raw,payload())
        raw=answer();raw['cluster_flag']='COHESIVE'
        raw['canonical_name_proposal']='uses'
        with self.assertRaisesRegex(ValueError,'Contraddizione'):
            s.normalize_noncohesive_name(raw,payload())
        raw=answer(['EQUIVALENT']*3)
        clean,log=s.normalize_noncohesive_name(raw,payload())
        self.assertIsNone(log)
        self.assertEqual(raw,clean)

    def test_run_calls_saves_repaired_checkpoint_and_resumes_without_azure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            k=('entity_relations','P000001')
            p=payload()
            q=[row()]
            g={k:p['items']}
            src={'workspace_manifest':'wm','full_manifests':{'entity_relations':'m'},'config':'cfg'}
            raw=answer();raw['canonical_name_proposal']='unacceptable merged name'
            fake_response=SimpleNamespace(
                choices=[SimpleNamespace(finish_reason='stop',message=SimpleNamespace(
                    content=json.dumps(raw)))],
                usage=SimpleNamespace(model_dump=lambda:{'prompt_tokens':123,'completion_tokens':456}),
            )
            fake_client=mock.Mock()
            fake_client.chat.completions.create.return_value=fake_response
            with mock.patch.object(s,'base_url_from_env',return_value=(
                    'https://fake.services.ai.azure.com/openai/v1/','test-model','fake-key')), \
                 mock.patch.dict(sys.modules, {'openai':SimpleNamespace(OpenAI=lambda **kw:fake_client)}):
                s.run_calls(root,q,g,src,{'temperature':0,'max_completion_tokens':8000},[k])
                cp=s.read_checkpoint(root,k,p,src,'test-model')
                self.assertEqual(cp['answer']['canonical_name_proposal'],s.NO_NAME)
                self.assertEqual(cp['name_guard_correction']['original_llm_proposal'],
                                 'unacceptable merged name')
                self.assertEqual(cp['answer']['items'],raw['items'])
                s.run_calls(root,q,g,src,{'temperature':0,'max_completion_tokens':8000},[k])
                self.assertEqual(fake_client.chat.completions.create.call_count,1)
            s.save_report(root,q,g,src,{k:cp})
            output=root/s.OUTPUT
            self.assertEqual(len(s.csv_rows(output/'llm_member_assessments.csv')),3)
            defs=s.csv_rows(output/'llm_cluster_definitions.csv')
            self.assertIn('NOME_LLM_NON_COHESIVE_SCARTATO',defs[0]['notes'])
            self.assertEqual(s.load_json(output/'report_manifest.json')
                             ['noncohesive_names_discarded'],1)

    def test_pilot_balanced_and_deterministic(self):
        q=[row(gid='P000001',members='10'),row(gid='P000002',members='8'),
           row(gid='P000003',members='3'),row('event_arguments','P000001','12','foo'),
           row('event_arguments','P000002','6','bar'),row('event_arguments','P000003','3','baz')]
        self.assertEqual(s.select_pilot(q),[('entity_relations','P000001'),
                    ('entity_relations','P000002'),('event_arguments','P000001'),
                    ('event_arguments','P000002')])

    def test_group_payload_full_members(self):
        p=s.group_payload(row(),payload()['items'])
        self.assertEqual(len(p['items']),3)
        self.assertEqual(p['representative'],'uses')

    def test_stable_hash_order_independent(self):
        self.assertEqual(s.digest({'b':2,'a':1}),s.digest({'a':1,'b':2}))

    def test_input_prompt_hash_changes(self):
        p=payload(); a=s.digest(s.messages(p))
        p['items'][1]['predicate']='changed'
        self.assertNotEqual(a,s.digest(s.messages(p)))

    def test_atomic_json_and_no_mutate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'checkpoints'/'entity_relations__P000001.json'
            v={'abc':'é','b':3}
            s.atomic_json(p,v)
            self.assertEqual(s.load_json(p),v)
            self.assertFalse(p.with_name(p.name+'.writing').exists())

    def test_read_checkpoint_reject_tampered_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=payload();key=('entity_relations','P000001')
            source={'workspace_manifest':'a','full_manifests':{'entity_relations':'b'},'config':'c'}
            cp={'universe':key[0], 'candidate_group_id':key[1],
                'input_sha256':s.digest(p),'prompt_sha256':s.digest(s.messages(p)),
                'source_workspace_sha256':'a','source_full_manifests':{'entity_relations':'b'},
                'step09_config_sha256':'c',
                'protocol_version':s.PROTOCOL,'deployment':'test-model','answer':answer()}
            path=s.checkpoint(Path(tmp),key)
            s.atomic_json(path,cp)
            self.assertEqual(s.read_checkpoint(Path(tmp),key,p,source,'test-model')['deployment'],'test-model')
            cp['answer']['items'][1]['embedding_request_id']='a'
            s.atomic_json(path,cp)
            with self.assertRaises(ValueError): s.read_checkpoint(Path(tmp),key,p,source,'test-model')

    def test_read_checkpoint_reject_changed_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=payload();key=('entity_relations','P000001')
            source={'workspace_manifest':'a','full_manifests':{'entity_relations':'b'}}
            cp={'universe':key[0],'candidate_group_id':key[1],
                'input_sha256':'tampered','prompt_sha256':'no',
                'source_workspace_sha256':'a','source_full_manifests':source['full_manifests'],
                'step09_config_sha256':'missing',
                'protocol_version':s.PROTOCOL,'deployment':'test','answer':answer()}
            s.atomic_json(s.checkpoint(Path(tmp),key),cp)
            with self.assertRaisesRegex(ValueError,'incompatibile'):
                s.read_checkpoint(Path(tmp),key,p,source)

    def test_save_report_not_mapping_or_gold(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=row();key=('entity_relations','P000001');grp={key:payload()['items']}
            cp={'answer':answer(),'deployment':'test','usage':{'prompt_tokens':10,'completion_tokens':12}}
            s.save_report(Path(tmp),[r],grp,{'queue':'q'}, {key:cp})
            out=Path(tmp)/s.OUTPUT
            definitions=s.csv_rows(out/'llm_cluster_definitions.csv')
            self.assertEqual(definitions[0]['definition_status'],'LLM_PROPOSED_NOT_VALIDATED')
            self.assertEqual(definitions[0]['automatic_merge_authorized'],'NO')
            members=s.csv_rows(out/'llm_member_assessments.csv')
            self.assertEqual(len(members),3)
            self.assertEqual(len(s.csv_rows(out/'llm_review_queue.csv')),2)
            self.assertEqual(s.load_json(out/'report_manifest.json')['canonical_mapping_created'],False)

    def test_save_report_keeps_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=row();key=('entity_relations','P000001')
            s.save_report(Path(tmp),[r],{key:payload()['items']},{'queue':'q'}, {})
            out=s.csv_rows(Path(tmp)/s.OUTPUT/'llm_cluster_definitions.csv')
            self.assertEqual(out[0]['definition_status'],'PENDING')
            self.assertEqual(out[0]['canonical_name_proposal'],'')

    def test_checkonly_no_azure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'src').mkdir()
            (root/'src/week4b_full_candidates_v1.py').touch()
            with mock.patch.object(s,'read_config',return_value={}), \
                 mock.patch.object(s,'load_inputs',return_value=([],{},{})), \
                 mock.patch.object(s,'all_done',return_value={}), \
                 mock.patch.object(s,'select_pilot',return_value=[]), \
                 mock.patch.object(s,'run_calls') as azure, \
                 mock.patch.object(s,'save_report') as save, \
                 mock.patch.object(s.Path,'cwd',return_value=root):
                s.main(['--check-only'])
                azure.assert_not_called();save.assert_not_called()


if __name__=='__main__':
    unittest.main(verbosity=2)
