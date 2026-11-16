from __future__ import annotations
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode=True
import week5_g09g11_pair_extension as m

class PairExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=m.validate_all_inputs()
        cls.expected=m.build_review(cls.d)

    def test_01_real_source_count(self):
        self.assertEqual(len(self.d['reviewer']),12)
    def test_02_signed_source_11_yes_one_no(self):
        self.assertEqual(sum(r['reviewer_decision']=='YES' for r in self.d['reviewer']),11)
        self.assertEqual(sum(r['reviewer_decision']=='NO' for r in self.d['reviewer']),1)
    def test_03_no_kerberos_in_pairs(self):
        self.assertNotIn('Kerberos golden tickets',[x['object_surface'] for x in self.expected])
    def test_04_immutable_original_12(self):
        self.assertEqual(len(m.read_csv(m.SOURCE)),12)
        for a,b in zip(self.d['reviewer'],m.read_csv(m.SOURCE)):
            for k in a:
                if not k.startswith('reviewer_'):self.assertEqual(a[k],b[k])
    def test_05_gold_169(self):
        self.assertEqual(len(self.d['gold']),169)
        self.assertEqual(len(self.d['entities']),448)
    def test_06_20_previous_pairs_verified(self):
        self.assertEqual(len(self.d['claimed']),20)
        self.assertEqual(self.d['old_score']['scores']['improved_29']['f1'],.20202020202020202)
    def test_07_11_unique_prediction_ids(self):
        self.assertEqual(len(self.expected),11)
        self.assertEqual(len(set(r['prediction_id'] for r in self.expected)),11)
    def test_08_no_pairs_approved_automatically(self):
        self.assertEqual({x['pair_decision'] for x in self.expected},{'PENDING'})
    def test_09_alias_grouped_gold_not_two_pairs(self):
        candidates=[x for x in self.expected if x['object_surface'] in ('Vixen Panda','GREF')]
        self.assertEqual(len(candidates),2)
        self.assertEqual({x['suggested_gold_relation_candidate_id'] for x in candidates},{'G11-RC0003'})
        self.assertTrue(all(x['suggestion_type_NOT_APPROVAL']=='CHECK_GROUPED_ALIAS' for x in candidates))
    def test_10_no_crossreport_gold(self):
        f=copy.deepcopy(self.expected);f[0].update(pair_decision='MATCH',gold_relation_candidate_id='G11-RC0001',gold_assertion_index='1',reviewer_identifier='Matteo',reviewer_reason='test')
        with self.assertRaises(ValueError):m.validate_pair_review(self.d,f)
    def test_11_no_duplicates_with_old_20(self):
        f=copy.deepcopy(self.expected)
        target=next(r for r in f if r['object_surface']=='DNS based backdoor')
        target.update(pair_decision='MATCH',gold_relation_candidate_id='G11-RC0112',gold_assertion_index='1',reviewer_identifier='Matteo',reviewer_reason='test')
        with self.assertRaisesRegex(ValueError,'reused'):m.validate_pair_review(self.d,f)
    def test_12_no_new_duplicate_gold(self):
        f=copy.deepcopy(self.expected)
        for r in f:
            if r['object_surface'] in ('Vixen Panda','GREF'):
                r.update(pair_decision='MATCH',gold_relation_candidate_id='G11-RC0003',gold_assertion_index='1',reviewer_identifier='Matteo',reviewer_reason='test')
        with self.assertRaisesRegex(ValueError,'reused'):m.validate_pair_review(self.d,f)
    def test_13_hedged_requires_review(self):
        f=copy.deepcopy(self.expected)
        target=next(r for r in f if r['subject_surface']=='RoyalCli')
        target.update(pair_decision='MATCH',gold_relation_candidate_id='G11-RC0017',gold_assertion_index='1',reviewer_identifier='Matteo',reviewer_reason='test')
        with self.assertRaisesRegex(ValueError,'HEDGED'):m.validate_pair_review(self.d,f)
    def test_14_hedged_with_modality_passes(self):
        f=copy.deepcopy(self.expected)
        target=next(r for r in f if r['subject_surface']=='RoyalCli')
        target.update(pair_decision='MATCH',gold_relation_candidate_id='G11-RC0017',gold_assertion_index='1',modality_review='MODALITY_NOT_REPRESENTED',reviewer_identifier='Matteo',reviewer_reason='test')
        self.assertEqual(len(m.validate_pair_review(self.d,f)['matches']),1)
    def test_15_no_match_needs_empty_gold(self):
        f=copy.deepcopy(self.expected);f[0].update(pair_decision='NO_MATCH',gold_relation_candidate_id='G09-RC0070',gold_assertion_index='1',reviewer_identifier='Matteo',reviewer_reason='test')
        with self.assertRaisesRegex(ValueError,'NO_MATCH'):m.validate_pair_review(self.d,f)
    def test_16_immutable_fields_cannot_edit(self):
        f=copy.deepcopy(self.expected);f[0]['object_surface']='foo'
        with self.assertRaisesRegex(ValueError,'IMMUTABLE'):m.validate_pair_review(self.d,f)
    def test_17_pending_does_not_score(self):
        r=m.validate_pair_review(self.d,self.expected)
        self.assertFalse(r['complete'])
        with self.assertRaises(ValueError):m.score_final(self.d,r)
    def test_18_all_no_matches_counts(self):
        f=copy.deepcopy(self.expected)
        for r in f:
            r.update(pair_decision='NO_MATCH',reviewer_identifier='Matteo',reviewer_reason='verified no Gold match')
        res=m.validate_pair_review(self.d,f)
        self.assertTrue(res['complete'])
        out=m.score_counts(169,40,20)
        self.assertEqual(m.score_final(self.d,res)['scores']['improved_g24_g09_g11_40'],out)
    def test_19_counterfactual_six_distinct(self):
        f=copy.deepcopy(self.expected)
        names={'Ke3chang','Mirage','Playful Dragon','BS2005','Mimikatz','DNS based backdoor'}
        for r in f:
            if r['object_surface'] in names:
                r.update(pair_decision='MATCH',gold_relation_candidate_id=r['suggested_gold_relation_candidate_id'],gold_assertion_index='1',reviewer_identifier='Matteo',reviewer_reason='test')
                if r['object_surface']=='BS2005':r['modality_review']='MODALITY_NOT_REPRESENTED'
            else:r.update(pair_decision='NO_MATCH',reviewer_identifier='Matteo',reviewer_reason='test')
        res=m.validate_pair_review(self.d,f)
        self.assertEqual(len(res['matches']),6)
        val=m.score_final(self.d,res)['scores']['improved_g24_g09_g11_40']
        self.assertEqual((val['tp'],val['fp'],val['fn']),(26,14,143))
    def test_20_no_mutation_on_checkonly(self):
        pre={p:p.read_bytes() for p in [m.INPUT,m.SOURCE,m.OLD_LEDGER,m.OLD_SCORE,m.GOLD]}
        proc=subprocess.run([sys.executable,str(m.ROOT/'src/week5_g09g11_pair_extension.py'),'--check-only'],cwd=str(m.ROOT),capture_output=True,text=True,encoding='utf-8',env={**__import__('os').environ,'PYTHONIOENCODING':'utf-8'})
        self.assertEqual(proc.returncode,0,proc.stdout+'\n'+proc.stderr)
        self.assertTrue(all(p.read_bytes()==b for p,b in pre.items()))
    def test_21_only_whitelisted_relative_root(self):
        self.assertEqual(m.BASE.parts[-3:],('outputs','week5','pilot3-g09g11-pair-extension-v1'))
        self.assertTrue(all(x.endswith('.csv') for x in ['human_review_template_12_signed.csv','pair_decisions_11.csv']))
    def test_22_score_gate4_never_passing(self):
        f=copy.deepcopy(self.expected)
        for r in f:r.update(pair_decision='NO_MATCH',reviewer_identifier='Matteo',reviewer_reason='test')
        o=m.score_final(self.d,m.validate_pair_review(self.d,f))
        self.assertEqual(o['gate4'],'NOT_ASSESSED')
        self.assertIsNone(o['strict_typed'])
        self.assertIsNone(o['partial_EDC_full'])

if __name__=='__main__':unittest.main(verbosity=2)
