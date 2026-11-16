"""Offline safety/regression tests for Week5 pilot3 one-to-one review harness.
Run: python src/test_week5_pilot3_pair_adjudication.py
"""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import week5_pilot3_pair_adjudication as w


class PairAdjudicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=w.load()
        cls.q,cls.s=w.queue_rows(cls.d)

    def test_01_gold169(self):
        self.assertEqual(len(self.d['gold']),169)

    def test_02_neo4j_original17(self):
        self.assertEqual(len(self.d['baseline']),17)

    def test_03_events57_not_mixed(self):
        self.assertEqual(len(self.d['event_arguments']),57)
        self.assertTrue(all(x['assertion_kind']=='EVENT_ARGUMENT' for x in self.d['event_arguments']))

    def test_04_recovered_only12(self):
        self.assertEqual(len(self.d['recovered']),12)
        self.assertTrue(all(x['report']=='G24' for x in self.d['recovered']))

    def test_05_improved29_and_unique(self):
        self.assertEqual(len(self.d['improved']),29)
        self.assertEqual(len({x['assertion_id'] for x in self.d['improved']}),29)

    def test_06_gold_10_suggestions_unique(self):
        suggested=[(x['suggested_gold_relation_candidate_id'],x['suggested_gold_assertion_index'])
                   for x in self.d['recovered'] if x['suggested_gold_relation_candidate_id']]
        self.assertEqual(len(suggested),10)
        self.assertEqual(len(set(suggested)),10)

    def test_07_source_yes_is_not_pair_match(self):
        self.assertTrue(all(x['pair_decision']=='PENDING' for x in self.q))

    def test_08_test_reviewer_no_not_in_prediction(self):
        self.assertFalse(any('00005' in x['assertion_id'] and x['assertion_id'].endswith(('R3','R4')) for x in self.d['recovered']))

    def test_09_immutable_absolute_evidence(self):
        texts={rid:(w.PILOT/f'{name}.txt').read_text(encoding='utf-8-sig') for rid,name in w.REPORTS.items()}
        self.assertTrue(all(texts[x['report_id']][int(x['evidence_start_char']):int(x['evidence_end_char_exclusive'])]==x['evidence_text'] for x in self.d['improved']))

    def test_10_shortlist17_top3(self):
        self.assertEqual(len(self.s),51)
        self.assertEqual(set(x['model_assertion_id'] for x in self.s),{x['assertion_id'] for x in self.d['baseline']})

    def test_11_gold_suggestions_same_report(self):
        self.assertTrue(all(x['report'] in {'G09','G11'} for x in self.s))
        self.assertTrue(all(x['rank_not_semantic'] in (1,2,3) for x in self.s))

    def test_12_exact_lexical_not_semantic(self):
        result=w.preview(self.d)
        self.assertEqual(result['lexical_exact_baseline_entity_only']['tp'],0)
        self.assertEqual(result['lexical_exact_improved_entity_only']['tp'],2)
        self.assertIsNone(result['partial_semantic']['f1'])

    def test_13_strict_absent(self):
        self.assertIsNone(w.preview(self.d)['strict_typed']['f1'])

    def test_14_gate4_absent(self):
        self.assertEqual(w.preview(self.d)['gate4'],'NOT_ASSESSED')

    def test_15_unreviewed_no_partial_score(self):
        result=w.score_one_to_one(self.d,self.q)
        self.assertFalse(result['complete'])
        self.assertIsNone(result['metrics'])
        self.assertEqual(len(result['unresolved_predictions']),29)

    def test_16_duplicate_gold_pair_rejected(self):
        rows=self._hypothetical()
        matches=[r for r in rows if r['pair_decision']=='MATCH']
        self.assertEqual(len(matches),10)
        matches[1]['gold_relation_candidate_id']=matches[0]['gold_relation_candidate_id']
        matches[1]['gold_assertion_index']=matches[0]['gold_assertion_index']
        with self.assertRaisesRegex(ValueError,'Duplicate Gold claim'):
            w.score_one_to_one(self.d,rows)

    def test_17_cross_report_gold_rejected(self):
        rows=self._hypothetical()
        one=next(r for r in rows if r['pair_decision']=='MATCH')
        one['gold_relation_candidate_id']='G11-RC0001'
        with self.assertRaisesRegex(ValueError,'unknown/out-of-report'):
            w.score_one_to_one(self.d,rows)

    def test_18_conditional_not_reported_as_measured(self):
        info=w.preview(self.d)
        self.assertFalse(info['counterfactual_if_10_suggestions_accepted_and_all_other_19_no_match']['is_experimental_result'])
        self.assertEqual(info['counterfactual_if_10_suggestions_accepted_and_all_other_19_no_match']['tp'],10)

    def test_19_hypothetical_10_pairs_sensitivity_only(self):
        rows=self._hypothetical()
        result=w.score_one_to_one(self.d,rows)
        self.assertTrue(result['complete'])
        self.assertEqual(result['metrics']['improved_29']['tp'],10)
        self.assertEqual(result['metrics']['improved_29']['fn'],159)
        self.assertEqual(result['metrics']['improved_29']['fp'],19)
        self.assertEqual(result['metrics']['per_report_improved']['G24']['tp'],10)
        self.assertEqual(result['metrics']['baseline_original_17']['tp'],0)

    def test_20_missing_review_reason_rejected(self):
        rows=self._hypothetical()
        rows[0]['reviewer_reason']=''
        with self.assertRaisesRegex(ValueError,'Missing reviewer'):
            w.score_one_to_one(self.d,rows)

    def test_21_check_only_zero_writes(self):
        touched={str(p):p.stat().st_mtime_ns for p in w.BASE.rglob('*') if p.is_file()} if w.BASE.exists() else {}
        x=subprocess.run([sys.executable,str(w.ROOT/'src/week5_pilot3_pair_adjudication.py'),'--check-only'],
                          capture_output=True,text=True,encoding='utf-8',errors='replace')
        self.assertEqual(x.returncode,0,x.stderr+x.stdout)
        after={str(p):p.stat().st_mtime_ns for p in w.BASE.rglob('*') if p.is_file()} if w.BASE.exists() else {}
        self.assertEqual(touched,after)

    def test_22_stdlib_only(self):
        s=(w.ROOT/'src/week5_pilot3_pair_adjudication.py').read_text(encoding='utf-8')
        self.assertNotIn('from openai import',s)
        self.assertNotIn('import neo4j',s)
        self.assertNotIn('requests.',s)

    def test_23_29_model_rows_review_ledger(self):
        self.assertEqual(len(self.q),29)
        self.assertEqual(sum(x['model_source']=='OFFLINE_G24_RECOVERY_REVIEW_YES' for x in self.q),12)
        self.assertEqual(sum(bool(x['suggested_gold_relation_candidate_id']) and x['report']=='G24' for x in self.q),10)
        self.assertEqual(len(w.ORIGINAL_PAIR_SUGGESTIONS),17)

    def test_24_review_ledger_metadata_immutable(self):
        rows=self._hypothetical()
        rows[0]['subject_surface']='tamper'
        with self.assertRaisesRegex(ValueError,'Prediction changed'):
            w.score_one_to_one(self.d,rows)

    def _hypothetical(self):
        # ONLY a synthetic test fixture, not an approval or reportable F1.
        rows=deepcopy(self.q)
        for row in rows:
            row['reviewer_identifier']='SYNTHETIC_TEST_ONLY'
            row['reviewer_reason']='Synthetic scenario - never report as human adjudication'
            if row['report']=='G24' and row['suggested_gold_relation_candidate_id']:
                row['pair_decision']='MATCH'
                row['gold_relation_candidate_id']=row['suggested_gold_relation_candidate_id']
                row['gold_assertion_index']=row['suggested_gold_assertion_index']
                gid=(w.G24,row['gold_relation_candidate_id'],row['gold_assertion_index'])
                if self.d['gold_by'][gid]['assertion_status']=='HEDGED':
                    row['modality_review']='SOURCE_HEDGE_PRESERVED'
            else:
                row['pair_decision']='NO_MATCH'
        return rows


if __name__=='__main__':unittest.main(verbosity=2)
