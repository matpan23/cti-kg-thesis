#!/usr/bin/env python3
from __future__ import annotations
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
import week5_pilot3_event_coverage as m


class Week5EventCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=m.load_data()
        cls.output,cls.summary=m.generate(cls.data)

    def test_01_input_counts(self):
        self.assertEqual((len(self.data['model']),len(self.data['gold']),len(self.data['pairs'])),(74,169,29))

    def test_02_hash_manifest(self):
        self.assertEqual(set(self.data['hashes']), set(m.FILES.values()))

    def test_03_gold_and_model_evidence_rechecked(self):
        self.assertEqual(sum(1 for r in self.data['model'] if r['evidence_text']),74)
        self.assertEqual(sum(1 for r in self.data['gold'] if r['evidence_text']),169)

    def test_04_reviewer_sha_matches_scores(self):
        self.assertEqual(self.data['hashes'][m.FILES['pairs']],self.data['scores']['review_file_sha256'])

    def test_05_signed_pairs_and_unmatched_gold(self):
        self.assertEqual(self.summary['reviewed_entity_relation_matches'],20)
        self.assertEqual(self.summary['unmatched_gold_assertions'],149)

    def test_06_frozen_f1_preserved(self):
        self.assertAlmostEqual(self.summary['frozen_baseline_entity_relation_f1'],0.10752688172043011)
        self.assertAlmostEqual(self.summary['frozen_improved_entity_relation_f1'],0.20202020202020202)

    def test_07_57_arguments(self):
        self.assertEqual(self.summary['frozen_neo4j_event_arguments'],57)
        self.assertEqual(self.summary['event_arguments_by_report'],{'G09':21,'G11':32,'G24':4})

    def test_08_41_frames(self):
        self.assertEqual(self.summary['candidate_event_frames'],41)

    def test_09_frame_identity_not_overstated(self):
        self.assertEqual(self.summary['frame_identity_verified_g24'],2)
        self.assertEqual(self.summary['frame_identity_heuristic_other_reports'],39)

    def test_10_g24_raw_relations_30(self):
        self.assertEqual(self.summary['raw_g24_entity_relation_proposals'],30)

    def test_11_no_auto_semantic_score(self):
        self.assertEqual(self.summary['partial_event_frame'],'NOT_EVALUATED')
        self.assertEqual(self.summary['strict_typed'],'NOT_EVALUATED')
        self.assertEqual(self.summary['gate4'],'NOT_ASSESSED')

    def test_12_csv_headers_and_counts(self):
        for name,count in [('event_arguments_57.csv',57),('event_frames_41.csv',41),('event_frame_review_41.csv',41),('unmatched_gold_149.csv',149)]:
            rows=m.parse_csv(self.output[name]); self.assertEqual(len(rows),count)

    def test_13_event_review_is_unreviewed(self):
        rows=m.parse_csv(self.output['event_frame_review_41.csv'])
        self.assertTrue(all(x['frame_review_decision']=='UNREVIEWED' and not x['reviewed_gold_relation_candidate_id'] for x in rows))

    def test_14_unmatched_root_cause_unreviewed(self):
        rows=m.parse_csv(self.output['unmatched_gold_149.csv'])
        self.assertTrue(all(x['root_cause_decision']=='UNREVIEWED' for x in rows))

    def test_15_avoid_cross_report_candidates(self):
        rows=m.parse_csv(self.output['event_frame_gold_hints_top3.csv'])
        for x in rows:
            self.assertTrue(x['gold_relation_candidate_id'].startswith(x['report']+'-'))

    def test_16_hint_already_matched_flag(self):
        rows=m.parse_csv(self.output['event_frame_gold_hints_top3.csv'])
        matched={(p['gold_relation_candidate_id'],p['gold_assertion_index']) for p in self.data['pairs'] if p['pair_decision']=='MATCH'}
        for x in rows:
            self.assertEqual(x['gold_already_matched_in_20_pairs']=='YES',(x['gold_relation_candidate_id'],x['gold_assertion_index']) in matched)

    def test_17_gold_keys_all_unique(self):
        rows=m.parse_csv(self.output['unmatched_gold_149.csv'])
        keys={(x['report'],x['gold_relation_candidate_id'],x['gold_assertion_index']) for x in rows}
        self.assertEqual(len(keys),149)

    def test_18_g24_raw_not_mistaken_for_semantic(self):
        rows=m.parse_csv(self.output['unmatched_gold_149.csv'])
        self.assertTrue(all('EVIDENCE' in x['mechanical_evidence_signal_NOT_CAUSE'] or 'NOT_INCLUDED' in x['mechanical_evidence_signal_NOT_CAUSE'] for x in rows))

    def test_19_checkonly_zero_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_out=m.OUT
            m.OUT=Path(tmp)/'must_not_exist'
            try:
                self.assertEqual(m.main(['--check-only']),0)
                self.assertFalse(m.OUT.exists())
            finally:
                m.OUT=old_out

    def test_20_idempotent_export_and_refuse_overwrite_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_out=m.OUT
            m.OUT=Path(tmp)/'results'
            try:
                m.export_safe(self.output)
                m.export_safe(self.output)
                (m.OUT/'event_frame_review_41.csv').write_text('USER EDIT\n',encoding='utf-8')
                with self.assertRaisesRegex(RuntimeError,'Refusing to overwrite'):
                    m.export_safe(self.output)
            finally:
                m.OUT=old_out

    def test_21_manifest_validates_results(self):
        manifest=json.loads(self.output['results_sha256.json'].decode())
        self.assertEqual(set(manifest),set(self.output)-{'results_sha256.json'})
        for name,hashv in manifest.items():
            self.assertEqual(hashv,m.digest(self.output[name]))

    def test_22_no_baseline_mutation(self):
        self.assertTrue(self.summary['no_azure_no_neo4j'])
        self.assertIn('NOT_NEW_F1',self.summary['evaluation_scope'])


if __name__=='__main__':
    unittest.main(verbosity=2)
