"""Test offline del QA gate. Nessuna connessione o libreria esterna."""
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import week4b_step09_semantic_qa_gate as s


def write_csv(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)

class GateTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)
        self.groups=[
            dict(universe='entity_relations',candidate_group_id='P000004',proposed_subgroup_id='SG001',proposed_name='contains',proposed_definition='contains relationship',member_count='2',member_ids='ERQ-001 | ERQ-002',rationale='llm',status='LLM_PROPOSAL_NOT_VALIDATED',automatic_merge_authorized='NO',provenance_certified='NO'),
            dict(universe='event_arguments',candidate_group_id='P000001',proposed_subgroup_id='SG001',proposed_name='actor',proposed_definition='actor role',member_count='2',member_ids='EAQ-001 | EAQ-002',rationale='llm',status='LLM_PROPOSAL_NOT_VALIDATED',automatic_merge_authorized='NO',provenance_certified='NO')]
        self.members=[]
        for u,g,sid,items in [('entity_relations','P000004','SG001',[('ERQ-001','contains'),('ERQ-002','can contain')]),('event_arguments','P000001','SG001',[('EAQ-001','actor'),('EAQ-002','Actor')]),('event_arguments','P000001','',[('EAQ-003','victim')])]:
            for rid,label in items:
                self.members.append(dict(universe=u,candidate_group_id=g,embedding_request_id=rid,embedding_text=label,proposed_subgroup_id=sid,proposed_name='contains' if sid and u=='entity_relations' else ('actor' if sid else ''),decision_status='LLM_SYNONYM_PROPOSAL_NOT_VALIDATED' if sid else 'UNRESOLVED_NO_MERGE',reason='llm',automatic_merge_authorized='NO',provenance_certified='NO'))
        self.qa=[
            dict(universe='entity_relations',candidate_group_id='P000004',proposed_subgroup_id='SG001',proposed_name='contains',member_count='2',member_labels='contains | can contain',qa_status='REJECT_AS_PROPOSED',qa_explanation='modalita diversa',followup_proposal='',validation_scope='LABEL_ONLY_ASSISTANT_REVIEW',canonical_approved='NO',merge_authorized='NO'),
            dict(universe='event_arguments',candidate_group_id='P000001',proposed_subgroup_id='SG001',proposed_name='actor',member_count='2',member_labels='actor | Actor',qa_status='PLAUSIBLE_NOT_VALIDATED',qa_explanation='varianti ortografiche',followup_proposal='',validation_scope='LABEL_ONLY_ASSISTANT_REVIEW',canonical_approved='NO',merge_authorized='NO')]
        self.rewrite()
    def rewrite(self):
        folder=self.root/s.ROOT_PROPOSALS
        write_csv(folder/s.PROPOSALS,self.groups)
        write_csv(folder/s.MEMBERS,self.members)
        write_csv(self.root/s.QA_CSV,self.qa)
        (folder/s.SOURCE_MANIFEST).write_text(json.dumps({'automatic_merge_authorized':False,'provenance_certified':False,'outputs_sha256':{s.PROPOSALS:s.sha(folder/s.PROPOSALS),s.MEMBERS:s.sha(folder/s.MEMBERS)}}),encoding='utf-8')
    def validation(self):
        return s.validate_and_build(self.root)
    def test_valid(self):
        groups,members,cnt,summary=self.validation()
        self.assertEqual((len(groups),len(members)),(2,5))
        self.assertEqual(cnt['REJECTED_AS_PROPOSED_NO_MERGE'],2)
        self.assertEqual(cnt['PLAUSIBLE_NOT_VALIDATED_NO_MERGE'],2)
        self.assertEqual(cnt['UNRESOLVED_NO_MERGE'],1)
        self.assertEqual(summary['guard_affected_groups'],1)
    def test_check_only_no_write(self):
        self.validation()
        self.assertFalse((self.root/s.OUT).exists())
    def test_audit_and_idempotence(self):
        a,b,c,d=self.validation();s.audit(self.root,a,b,c,d)
        manifest=json.loads((self.root/s.OUT/'qa_manifest.json').read_text(encoding='utf-8'))
        self.assertIs(manifest['automatic_merge_authorized'],False)
        s.audit(self.root,a,b,c,d)
        self.assertEqual(len(s.read_csv(self.root/s.OUT/'qa_member_dispositions.csv')),5)
    def test_manifest_tamper(self):
        folder=self.root/s.ROOT_PROPOSALS
        with (folder/s.PROPOSALS).open('a',encoding='utf-8') as f: f.write('\n')
        with self.assertRaisesRegex(ValueError,'SHA256'): self.validation()
    def test_duplicate_member_id(self):
        self.members[1]['embedding_request_id']='ERQ-001';self.rewrite()
        with self.assertRaisesRegex(ValueError,'duplicato'): self.validation()
    def test_membership_id_mismatch(self):
        self.groups[0]['member_ids']='ERQ-001 | ERQ-003';self.rewrite()
        with self.assertRaisesRegex(ValueError,'Incoerenza'): self.validation()
    def test_invalid_qa_label(self):
        self.qa[0]['member_labels']='contains | contains';self.rewrite()
        with self.assertRaisesRegex(ValueError,'etichette'): self.validation()
    def test_unapproved_source_flag(self):
        self.groups[0]['automatic_merge_authorized']='YES';self.rewrite()
        with self.assertRaisesRegex(ValueError,'flag'): self.validation()
    def test_invalid_qa_status(self):
        self.qa[0]['qa_status']='APPROVED';self.rewrite()
        with self.assertRaisesRegex(ValueError,'qa_status'): self.validation()
    def test_unknown_qa_subgroup(self):
        self.qa[1]['proposed_subgroup_id']='SG404';self.rewrite()
        with self.assertRaisesRegex(ValueError,'nucleo non presente'): self.validation()
    def test_qa_without_entry_not_approved(self):
        self.qa=self.qa[:1];self.rewrite()
        a,b,c,d=self.validation()
        self.assertEqual(d['qa_status_counts']['SEMANTIC_REVIEW_REQUIRED'],1)
        self.assertEqual(c['SEMANTIC_REVIEW_REQUIRED_NO_MERGE'],2)
    def test_negation_guard(self):
        self.assertIn('NEGATION_MISMATCH_POSSIBLE',s.heuristic_flags(['contains','does not contain']))
    def test_location_guard(self):
        self.assertIn('IN_ON_DIRECTION_MISMATCH_POSSIBLE',s.heuristic_flags(['situated in','located on']))
    def test_modality_guard(self):
        self.assertIn('MODALITY_MISMATCH_POSSIBLE',s.heuristic_flags(['contains','can contain']))
    def test_action_guard(self):
        self.assertIn('EVENT_STATE_OR_ACTION_MISMATCH_POSSIBLE',s.heuristic_flags(['campaign','launched campaign']))
    def test_no_qa_manifest_overwrite_if_source_changed(self):
        a,b,c,d=self.validation();s.audit(self.root,a,b,c,d)
        self.qa[0]['qa_explanation']='test modified';self.rewrite()
        a,b,c,d=self.validation()
        with self.assertRaisesRegex(ValueError,'Esiste gia'):s.audit(self.root,a,b,c,d)
    def test_no_output_change_without_manifest(self):
        out=self.root/s.OUT
        out.mkdir(parents=True)
        (out/'qa_member_dispositions.csv').write_text('do not overwrite',encoding='utf-8')
        a,b,c,d=self.validation()
        with self.assertRaisesRegex(ValueError,'senza manifest'):s.audit(self.root,a,b,c,d)

if __name__=='__main__':
    unittest.main(verbosity=2)
