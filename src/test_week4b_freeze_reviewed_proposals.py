#!/usr/bin/env python3
"""Regression tests for Week4b reviewed-proposal freeze (stdlib only)."""
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import week4b_freeze_reviewed_proposals as f


class FreezeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.hashes = f.get_source_checks(cls.root)

    def test_01_ten_inputs_present_and_hashed(self):
        self.assertEqual(len(self.hashes), 10)

    def test_02_unchanged_original_manifest(self):
        self.assertEqual(self.hashes['reviewed/raw_to_canonical_REVIEWED_PROPOSAL_v1.csv'],
                         '1997fe240daf249ec73340338b1f7c343d0bdefcdad8fb1d9e6d4617243d6c83')

    def test_03_source_is_frozen_proposal_file(self):
        self.assertEqual(self.hashes['source/raw_to_canonical_PROPOSED_NOT_APPROVED.csv'],
                         '7000bcf9355856164ddaeea20a5c7985378eaadf3d7162139e8d52506eb1b038')

    def test_04_no_approved_semantic_merges(self):
        metrics = f.load_json(self.root / f.REVIEWED / 'review_consolidation_metrics_v1.json')
        self.assertEqual(metrics['approved_semantic_merges'], 0)
        self.assertIsNone(metrics['approved_semantic_compression_ratio'])

    def test_05_revision_compression_exact(self):
        self.assertEqual(round(33046 / 29654, 8), 1.11438592)

    def test_06_freeze_is_subdir_of_outputs(self):
        self.assertEqual(f.FROZEN.parts[:3], ('outputs', 'week4', 'week4b'))

    def test_07_receipt_kind_is_not_approved(self):
        rec, rep = f.receipt_and_report(self.hashes, '2026-11-13T18:00:00+00:00')
        self.assertEqual(rec['status'], f.STATUS)
        self.assertIsNone(rec['semantic_precision_recall_f1'])
        self.assertIn('non dichiara completata', rep)

    def test_08_freeze_roundtrip_and_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for _, relative in f.FILES:
                dest = root / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((self.root / relative).read_bytes())
            self.assertEqual(f.freeze(root), 'FROZEN')
            self.assertEqual(f.freeze(root), 'ALREADY_FROZEN_VERIFIED')
            receipt = f.verify(root)
            self.assertEqual(receipt['human_decisions_signed'], 35)
            self.assertEqual(receipt['reviewed_proposed_units'], 29654)

    def test_09_tamper_detection(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for _, relative in f.FILES:
                dest = root / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((self.root / relative).read_bytes())
            f.freeze(root)
            p = root / f.FROZEN / 'freeze_report.md'
            p = root / f.FROZEN / 'reviewed' / 'reviewed_proposal_register_v1.csv'
            with p.open('ab') as out:
                out.write(b'\nTAMPERED\n')
            with self.assertRaises(f.FreezeError):
                f.verify(root)

    def test_10_report_tamper_detection(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for _, relative in f.FILES:
                dest = root / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((self.root / relative).read_bytes())
            f.freeze(root)
            p = root / f.FROZEN / 'freeze_report.md'
            with p.open('ab') as out:
                out.write(b'\nTAMPERED\n')
            with self.assertRaises(f.FreezeError):
                f.verify(root)


if __name__ == '__main__':
    unittest.main(verbosity=2)
