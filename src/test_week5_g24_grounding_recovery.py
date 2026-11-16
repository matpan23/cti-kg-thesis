"""Offline Week5 G24 recovery regression tests. Does NOT write frozen artifacts."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml
import week5_g24_grounding_recovery as exp


class G24RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.chunks=exp.check_inputs()
        cls.rows,cls.summary=exp.generate_results(cls.raw,cls.chunks)
        cls.byid={c['chunk_id']:c for c in cls.chunks}

    def test_01_raw_seven(self):
        self.assertEqual(len(self.raw),7)

    def test_02_sha_and_immutable_offsets(self):
        for c,r in zip(self.chunks,self.raw):
            self.assertEqual(c['text'].encode('utf8').hex()!='',True)
            self.assertEqual(exp.digest(c['text'].encode('utf8')),r['chunk_sha256'])
            self.assertEqual(len(c['text']),int(r['chunk_end_absolute'])-int(r['chunk_start_absolute']))

    def test_03_original_rejection_counts(self):
        refs=exp.read_csv(exp.INPUTS/'g24_grounding_rejections_reference.csv')
        self.assertEqual(len(refs),83)
        self.assertEqual(Counter(x['item_kind'] for x in refs),
                         Counter({'entity':27,'event':2,'entity_relation':30,'event_argument':24}))

    def test_04_proposed_relations(self):
        self.assertEqual(len(self.rows),30)
        self.assertEqual(len({(r['chunk_id'],r['local_id']) for r in self.rows}),30)

    def test_05_expected_deterministic_diagnostic_counts(self):
        self.assertEqual(Counter(r['decision'] for r in self.rows),
                         Counter({'STRUCTURAL_CANDIDATE_REVIEW_REQUIRED':14,
                                  'UNRESOLVED':10,'AMBIGUOUS':6}))

    def test_06_no_semantic_auto_approval(self):
        self.assertTrue(all(r['semantic_review']=='PENDING' for r in self.rows))
        self.assertTrue(self.summary['f1_not_evaluated'])
        self.assertTrue(self.summary['no_azure'] and self.summary['no_neo4j'])

    def test_07_grounded_spans_subset_text(self):
        report=(exp.INPUTS/'g24_report_original.txt').read_text(encoding='utf8')
        for r in self.rows:
            if r['decision']!='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED':continue
            for start,end in [('subject_start','subject_end'),('object_start','object_end'),
                              ('evidence_start','evidence_end')]:
                self.assertLessEqual(0,int(r[start]))
                self.assertLess(int(r[start]),int(r[end]))
                self.assertLessEqual(int(r[end]),len(report))
            self.assertEqual(report[int(r['evidence_start']):int(r['evidence_end'])],r['evidence_text'])
            self.assertIn(report[int(r['subject_start']):int(r['subject_end'])],r['evidence_text'])
            self.assertIn(report[int(r['object_start']):int(r['object_end'])],r['evidence_text'])

    def test_08_bounded_evidence_closure(self):
        for r in self.rows:
            if r['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED':
                self.assertLessEqual(int(r['evidence_extra_units']),exp.MAX_CLOSURE_EXTRA)

    def test_09_endpoint_unique(self):
        for r in self.rows:
            if r['decision']=='STRUCTURAL_CANDIDATE_REVIEW_REQUIRED':
                self.assertEqual(int(r['subject_candidate_count']),1)
                self.assertEqual(int(r['object_candidate_count']),1)

    def test_10_noncontiguous_model_window_never_bypasses_original_checks(self):
        c=self.chunks[0]
        units=exp.grounding.make_units(c['text'])
        by={u['unit_id']:u for u in units}
        sel,err=exp.grounding.units_from_ids(['U003','U013'],by,'mention_unit_ids',True)
        self.assertIsNone(sel)
        self.assertIn('not contiguous',err)

    def test_11_no_cross_scope_search(self):
        c=self.chunks[0];units=exp.grounding.make_units(c['text']);by={u['unit_id']:u for u in units}
        # surface exists elsewhere, but U001 and U005 do not cite the occurrence
        item={'surface_form':'APT3','mention_unit_ids':['U001'], 'evidence_unit_ids':['U001']}
        found,err=exp.candidates_for_endpoint(item,'surface_form',['U005'],units,by,c['text'])
        self.assertEqual(found,[])

    def test_12_unknown_cited_ids_fail_closed(self):
        c=self.chunks[0];units=exp.grounding.make_units(c['text']);by={u['unit_id']:u for u in units}
        item={'surface_form':'APT3','mention_unit_ids':['U999'], 'evidence_unit_ids':['U999']}
        found,err=exp.candidates_for_endpoint(item,'surface_form',['U013'],units,by,c['text'])
        self.assertEqual(found,[])
        self.assertEqual(err,'INVALID_OR_UNSORTED_IDS')

    def test_13_original_replay_matches_frozen_rejections(self):
        # Use official unmodified baseline implementation, but write only temp files.
        with tempfile.TemporaryDirectory() as td:
            tmp=Path(td);chunk_file=tmp/'chunks.jsonl';out=tmp/'baseline'
            chunk_file.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in self.chunks),encoding='utf8')
            cfg={'experiment':{'id':'test_replay','source_run':'full_v5_2'},
                 'paths':{'raw_extractions':str(exp.INPUTS/'g24_raw_extractions.jsonl'),
                          'challenge_chunks':str(chunk_file),'output_dir':str(out)},
                 'grounding':{'max_adjacent_mention_expansion_units':2,
                              'max_assertion_endpoint_closure_extra_units':2}}
            config=tmp/'config.yaml';config.write_text(yaml.safe_dump(cfg),encoding='utf8')
            # Reproduce the original baseline under a UTF-8 child process.
            # Windows may otherwise use cp1252 for the captured stdout and
            # crash while printing the PDF-ligature policy summary.
            proc=subprocess.run([sys.executable,str(exp.ROOT/'src/week2_revalidate_v5_2_grounding_r1_generic.py'),
                                 '--config',str(config)],cwd=tmp,capture_output=True,
                                encoding='utf-8',errors='replace',env=exp.utf8_child_environment())
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(exp.read_csv(out/'chunk_validation.csv'),
                             exp.read_csv(exp.INPUTS/'g24_chunk_validation_reference.csv'))
            self.assertEqual(exp.read_csv(out/'item_rejections.csv'),
                             exp.read_csv(exp.INPUTS/'g24_grounding_rejections_reference.csv'))
            self.assertEqual(len(exp.read_csv(out/'entity_relations.csv')),0)
            self.assertEqual(len(exp.read_csv(out/'event_arguments.csv')),4)

    def test_14_strict_no_azure_code(self):
        source=(exp.ROOT/'src/week5_g24_grounding_recovery.py').read_text(encoding='utf8')
        self.assertNotIn('OpenAI(',source)
        self.assertNotIn('neo4j.GraphDatabase(',source)

    def test_15_check_only_zero_writes(self):
        p=exp.ROOT/'src/week5_g24_grounding_recovery.py'
        before={q:str((q.stat().st_mtime_ns,q.stat().st_size)) for q in exp.WORK.rglob('*') if q.is_file()}
        proc=subprocess.run([sys.executable,str(p),'--check-only'],cwd=exp.ROOT,capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn('CHECK-ONLY PASS',proc.stdout)
        after={q:str((q.stat().st_mtime_ns,q.stat().st_size)) for q in exp.WORK.rglob('*') if q.is_file()}
        self.assertEqual(before,after)

    def test_16_config_only_yaml(self):
        # Validate the configuration OWNED by this Week5 package, not unrelated
        # preexisting files in the user's configs/ (e.g. .gitkeep or README).
        config_dir = exp.ROOT/'configs'
        week5_configs = [p for p in config_dir.iterdir()
                         if p.is_file() and p.name.startswith('week5_g24_')]
        self.assertEqual([p.name for p in week5_configs], ['week5_g24_baseline_r1.yaml'])
        self.assertTrue(all(p.suffix.lower() in {'.yaml','.yml'} for p in week5_configs))
        config = yaml.safe_load(week5_configs[0].read_text(encoding='utf-8-sig'))
        self.assertEqual(config['grounding']['max_adjacent_mention_expansion_units'], 2)
        self.assertEqual(config['grounding']['max_assertion_endpoint_closure_extra_units'], 2)
        self.assertTrue(config['paths']['output_dir'].startswith('outputs/week5/'))

    def test_17_only_g24_report(self):
        self.assertTrue(all(r['report_id']==exp.G24_ID for r in self.rows))

    def test_18_model_event_arguments_not_mixed_with_entity_relations(self):
        self.assertEqual(sum(len(r['parsed']['event_arguments']) for r in self.raw),28)
        self.assertEqual(len(self.rows),sum(len(r['parsed']['entity_relations']) for r in self.raw))


if __name__=='__main__':
    unittest.main(verbosity=2)
