from __future__ import annotations
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

# permette di importare lo script anche quando eseguito dal progetto root
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import week4b_step11f2_priority_qa as s


def r(id_,label,text='uses',rep='uses'):
    return {'universe':'entity_relations','candidate_group_id':'P000001',
            'embedding_request_id':id_,'embedding_text':text,
            'group_representative':rep,'judgement':label,'reason':'test',
            'proposed_subgroup':'','provenance_certified':'NO',
            'evaluation_scope':'PREDICATE_ONLY'}

class Step11F2Tests(unittest.TestCase):
    def test_identity_baseline(self):
        self.assertEqual(s.flag_risk(r('1','EQUIVALENT'))[0],'IDENTITY_CONTROL')
    def test_nontrivial_equivalent_is_high_risk(self):
        self.assertEqual(s.flag_risk(r('1','EQUIVALENT','leverages'))[1:3],('HIGH','HUMAN_REVIEW'))
    def test_inverse_is_high_risk(self):
        self.assertEqual(s.flag_risk(r('1','INVERSE','used by'))[0],'DIRECTION_NOT_VERIFIED')
    def test_uncertain_is_deferred(self):
        self.assertEqual(s.flag_risk(r('1','UNCERTAIN','employs'))[2],'DEFER')
    def test_different_never_merges(self):
        self.assertEqual(s.flag_risk(r('1','DIFFERENT','causes'))[2],'NO_MERGE')
    def test_identity_inconsistent(self):
        self.assertEqual(s.flag_risk(r('1','DIFFERENT'))[0],'IDENTITY_INCONSISTENCY')
    def test_change_counts(self):
        a=[r('1','INVERSE','accessed network'),r('2','DIFFERENT','open')]
        b=[r('1','UNCERTAIN','accessed network'),r('2','DIFFERENT','open')]
        q,d,ch=s.evaluate(a,b)
        self.assertEqual(ch,1);self.assertEqual(len(q),2);self.assertEqual(len(d),2)
    def test_detect_text_change(self):
        a=[r('1','EQUIVALENT','abc')];b=[r('1','DIFFERENT','def')]
        with self.assertRaises(ValueError):s.evaluate(a,b)
    def test_row_id(self):
        self.assertEqual(s.row_id(r('X','DIFFERENT')),('entity_relations','P000001','X'))
    def test_policy_rejects_auto_merge(self):
        with TemporaryDirectory() as td:
            p=Path(td)/'configs';p.mkdir()
            (p/'week4b_step11f2_priority_gate_v1.yaml').write_text('protocol_version: week4b-step11f2-priority-gate-v1\nmax_new_groups_per_batch: 4\nautomatic_merge: true\nprovenance_certified: false\n',encoding='utf-8')
            with self.assertRaises(ValueError): s.policy(Path(td))
    def test_read_csv_duplicate_ids(self):
        with TemporaryDirectory() as td:
            p=Path(td)/'example.csv'
            x=r('1','EQUIVALENT')
            s.core.write_csv(p,list(x),[x,x])
            with self.assertRaises(ValueError):s.load_csv(p)
    def test_validate_against_pilot_members(self):
        key=('entity_relations','P000001')
        group={key:[{'embedding_request_id':'1','embedding_text':'uses','group_representative':'uses'}]}
        s.validate_against_pilot_members([r('1','EQUIVALENT')],group)
        with self.assertRaises(ValueError):
            s.validate_against_pilot_members([r('MISSING','EQUIVALENT')],group)

    def test_priority_state_checks_input_hash(self):
        with TemporaryDirectory() as td:
            root=Path(td);key=('entity_relations','P000001')
            groups={key:[{'group_representative':'uses','embedding_request_id':'X','embedding_text':'uses'}]}
            cp=s.core.checkpoint_path(root,key);cp.parent.mkdir(parents=True)
            cp.write_text('{"input_sha256":"BAD","prompt_version":"'+s.core.PROMPT_VERSION+'"}',encoding='utf-8')
            with self.assertRaises(ValueError): s.priority_state(root,groups,[key])

if __name__=='__main__':unittest.main(verbosity=2)
