"""Offline tests for Week5 G09/G11 grounding root-cause + verified event grouping."""
from __future__ import annotations
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode = True
import week5_pilot3_raw_rootcause as r

class RawRootcauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=r.load_inputs()
        cls.summary,cls.rows=r.analyze()

    def test_01_source_sha_receipt(self):
        self.assertEqual(len(self.data['raw']),10)
        self.assertEqual(len(self.data['chunks']),10)
        self.assertEqual(len(self.summary['source_zip_sha256']),64)

    def test_02_exact_two_reports(self):
        self.assertEqual(Counter(r.BY_REPORT[x['report_id']] for x in self.data['raw']),Counter(G09=5,G11=5))

    def test_03_chunk_offsets_sha_and_text(self):
        for x in self.data['chunks']:
            self.assertEqual(hashlib.sha256(x['text'].encode('utf8')).hexdigest(),x['chunk_sha256'])
            self.assertEqual(len(x['text']),int(x['end_char_exclusive'])-int(x['start_char']))

    def test_04_original_and_grounding_rejections(self):
        self.assertEqual(len(self.data['tables']['original_extraction_rejections.csv']),109)
        self.assertEqual(len(self.data['tables']['grounding_r1_rejections.csv']),64)

    def test_05_proposed_and_accepted_relation_counts(self):
        self.assertEqual(len(self.rows['raw_entity_relations_45.csv']),45)
        self.assertEqual(len([x for x in self.rows['raw_entity_relations_45.csv'] if x['grounding_status']=='ACCEPTED_ORIGINAL']),17)

    def test_06_rejected_reason_distribution(self):
        rej=self.rows['rejected_entity_relations_28.csv']
        self.assertEqual(len(rej),28)
        self.assertEqual(Counter(x['grounding_status'] for x in rej),Counter(REJECTED_ENDPOINT=20,REJECTED_EVIDENCE_CLOSURE=8))

    def test_07_report_counts(self):
        self.assertEqual(self.summary['by_report']['G09']['proposed'],10)
        self.assertEqual(self.summary['by_report']['G09']['accepted'],2)
        self.assertEqual(self.summary['by_report']['G11']['proposed'],35)
        self.assertEqual(self.summary['by_report']['G11']['accepted'],15)

    def test_08_recovery_12_vs_16(self):
        self.assertEqual(len(self.rows['recovered_structural_candidates_12.csv']),12)
        self.assertEqual(len(self.rows['unresolved_relations_16.csv']),16)
        self.assertEqual(Counter(x['report'] for x in self.rows['recovered_structural_candidates_12.csv']),Counter(G09=2,G11=10))

    def test_09_recovery_was_originally_rejected(self):
        for x in self.rows['human_review_template_12.csv']:
            self.assertIn(x['grounding_status'],('REJECTED_ENDPOINT','REJECTED_EVIDENCE_CLOSURE'))
            self.assertTrue(x['grounding_rejection_reason'])
            self.assertEqual(x['recovery_status'],'STRUCTURAL_CANDIDATE_REVIEW_REQUIRED')

    def test_10_no_auto_reviewer_decisions(self):
        for x in self.rows['human_review_template_12.csv']:
            self.assertEqual(x['reviewer_decision'],'PENDING')
            self.assertEqual(x['reviewer_reason'],'')
            self.assertEqual(x['reviewer_identifier'],'')
        self.assertEqual(self.summary['semantic_true_positives_automatically_added'],0)

    def test_11_grounded_offsets_and_endpoints(self):
        for x in self.rows['human_review_template_12.csv']:
            c=self.data['chunkmap'][x['chunk_id']]
            a=int(x['recovered_evidence_start'])-int(c['start_char'])
            b=int(x['recovered_evidence_end'])-int(c['start_char'])
            self.assertEqual(c['text'][a:b],x['recovered_evidence_text'])
            self.assertTrue(a<=int(x['recovered_subject_start'])-int(c['start_char'])<b)
            self.assertTrue(a<=int(x['recovered_object_start'])-int(c['start_char'])<b)
            self.assertLessEqual(int(x['evidence_extra_units']),2)

    def test_12_exact_neo4j_event_parity(self):
        a=self.data['tables']['grounding_r1_event_arguments.csv']
        self.assertEqual(len(a),53)
        self.assertEqual(len({x['chunk_id']+'::EVENT_ARGUMENT::'+x['local_id'] for x in a}),53)

    def test_13_verified_event_frames_count(self):
        frames=self.rows['verified_event_frames_42.csv']
        self.assertEqual(len(frames),42)
        self.assertEqual(Counter(x['report'] for x in frames),Counter(G09=19,G11=21,G24=2))
        self.assertEqual(sum(int(x['number_of_arguments']) for x in frames),57)

    def test_14_shared_trigger_is_two_events(self):
        frames=[x for x in self.rows['verified_event_frames_42.csv'] if x['report']=='G11' and x['chunk_id'].endswith('chunk-00004') and 'were able to recover' in x['event_trigger_model']]
        self.assertEqual({x['event_local_id_verified'] for x in frames},{'EV1','EV4'})
        self.assertEqual(len(frames),2)

    def test_15_old_frame_mapping_exactly_one_split(self):
        old=self.rows['old_to_verified_event_frames_41.csv']
        self.assertEqual(len(old),41)
        split=[x for x in old if x['CHANGE']=='SPLIT_REQUIRED']
        self.assertEqual(len(split),1)
        self.assertEqual(split[0]['report'],'G11')
        self.assertEqual(split[0]['verified_group_count'],2)

    def test_16_g09_g11_unmatched_gold_72(self):
        g=self.rows['unmatched_gold_g09_g11_72.csv']
        self.assertEqual(len(g),72)
        self.assertEqual(Counter(x['report'] for x in g),Counter(G09=24,G11=48))
        self.assertTrue(all(x['root_cause_decision']=='UNREVIEWED' for x in g))

    def test_17_overlap_not_automatic_cause(self):
        for g in self.rows['unmatched_gold_g09_g11_72.csv']:
            self.assertIn('NOT proof',g['WARNING'])

    def test_18_scores_not_modified_and_gate4_unassessed(self):
        self.assertEqual(self.summary['gate4'],'NOT_ASSESSED')
        self.assertAlmostEqual(self.summary['frozen_scores_unchanged']['baseline_17_f1'],0.10752688172043011)
        self.assertAlmostEqual(self.summary['frozen_scores_unchanged']['improved_29_f1'],0.20202020202020202)

    def test_19_checkonly_does_not_write(self):
        before={p.relative_to(r.WORK).as_posix():(p.stat().st_size,p.stat().st_mtime_ns) for p in r.WORK.rglob('*') if p.is_file()}
        proc=subprocess.run([sys.executable,str(Path(r.__file__)),'--check-only'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(proc.returncode,0,proc.stderr)
        after={p.relative_to(r.WORK).as_posix():(p.stat().st_size,p.stat().st_mtime_ns) for p in r.WORK.rglob('*') if p.is_file()}
        self.assertEqual(before,after)

    def test_20_output_idempotent_and_fail_closed_on_edit(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(r,'RESULTS',Path(td)):
                a=r.export(self.summary,self.rows)
                b=r.export(self.summary,self.rows)
                self.assertEqual(a,b)
                p=Path(td)/'human_review_template_12.csv'
                p.write_text(p.read_text(encoding='utf-8-sig')+'\n',encoding='utf-8-sig')
                with self.assertRaisesRegex(ValueError,'edited result'):
                    r.export(self.summary,self.rows)

    def test_21_no_hardcoded_auto_semantic_score(self):
        txt=Path(r.__file__).read_text(encoding='utf-8')
        self.assertNotIn('OpenAI(',txt)
        self.assertNotIn('neo4j.GraphDatabase',txt)
        self.assertNotIn('CREATE (',txt)

    def test_22_export_headers(self):
        for name,rows in self.rows.items():
            self.assertTrue(rows,name)
            self.assertEqual(list(rows[0]),list(rows[-1]),name)
            data=r.csv_content(rows)
            self.assertTrue(data.startswith(b'\xef\xbb\xbf'))
            self.assertEqual(len(r.csv_bytes(data)),len(rows))

if __name__=='__main__':unittest.main(verbosity=2)
