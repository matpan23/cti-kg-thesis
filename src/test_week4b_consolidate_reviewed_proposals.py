#!/usr/bin/env python3
"""Offline regression checks for the signed review consolidation, without writes."""
import sys
import unittest
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import week4b_consolidate_reviewed_proposals as mod

class ReviewedWeek4bTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(__file__).resolve().parents[1]
        cls.rows,cls.decisions,cls.members,cls.inventory=mod.validate(cls.root)
        cls.by_id={r['predicate_id']:r for r in cls.rows}
    def test_01_33046_raw_unique(self):
        self.assertEqual(len(self.rows),33046)
        self.assertEqual(len(self.by_id),33046)
    def test_02_original_proposal_units(self):
        self.assertEqual(len({r['proposed_canonical_id_NOT_APPROVED'] for r in self.rows}),29522)
    def test_03_signed_lexical_baseline(self):
        self.assertEqual(len({r['signed_lexical_baseline_id'] for r in self.rows}),33043)
    def test_04_inventory_full(self):
        self.assertEqual(len(self.inventory),1814)
    def test_05_review_counts(self):
        self.assertEqual(Counter(r['review_decision'] for r in self.decisions),
                         {'REJECT_AS_PROPOSED':20,'HOLD_TYPED_REVIEW':6,'CANDIDATE_FOR_MERGE':9})
    def test_06_all_signed(self):
        self.assertTrue(all(r['human_signoff']=='YES' for r in self.decisions))
    def test_07_reviewed_members_unique(self):
        self.assertEqual(len(self.members),186)
    def test_08_all_reviews_exact_members(self):
        for pid,(r,_) in self.members.items():
            m=self.by_id[pid]
            self.assertEqual(m['proposed_canonical_id_NOT_APPROVED'],r['proposal_id_NOT_APPROVED'])
            self.assertEqual(m['universe'],r['universe'])
            self.assertEqual(m['candidate_group_id'],r['candidate_group_id'])
    def test_09_vetoed_members_are_not_approved(self):
        ids=[pid for pid,(r,_) in self.members.items() if r['review_decision']!='CANDIDATE_FOR_MERGE']
        self.assertEqual(len(ids),158)
        self.assertTrue(all(self.by_id[x]['human_merge_approved']=='NO' for x in ids))
    def test_10_candidate_not_semantic_approval(self):
        ids=[pid for pid,(r,_) in self.members.items() if r['review_decision']=='CANDIDATE_FOR_MERGE']
        self.assertEqual(len(ids),28)
        self.assertTrue(all(not self.by_id[x]['canonical_predicate_id'] for x in ids))
    def test_11_no_existing_canonical_claims(self):
        self.assertTrue(all(not r['canonical_predicate_id'] and not r['canonical_predicate_name'] for r in self.rows))
    def test_12_exact_new_units_after_review(self):
        effective={self.by_id[pid]['signed_lexical_baseline_id'] if pid in self.members and self.members[pid][0]['review_decision']!='CANDIDATE_FOR_MERGE' else self.by_id[pid]['proposed_canonical_id_NOT_APPROVED'] for pid in self.by_id}
        self.assertEqual(len(effective),29654)
    def test_13_no_new_root_folders(self):
        # Controllo dei componenti Path, indipendente dai separatori Windows/Linux.
        self.assertFalse(mod.OUT.is_absolute())
        self.assertEqual(mod.OUT.parts[:3], ('outputs', 'week4', 'week4b'))
    def test_14_freeze_checksums(self):
        self.assertEqual(mod.sha(self.root/mod.SOURCE),mod.SOURCE_SHA)
        for n, expected in mod.SIGNED.items():
            self.assertEqual(mod.sha(self.root/mod.INPUTS/n),expected)
    def test_15_missing_rationale_not_fabricated(self):
        self.assertEqual(sum(not x['review_rationale'].strip() for x in self.decisions),33)
    def test_16_no_evidence_refs_not_fabricated(self):
        self.assertEqual(sum(not x['counterexample_assertion_ids'].strip() and not x['supporting_assertion_ids'].strip() for x in self.decisions),35)

if __name__=='__main__':unittest.main(verbosity=2)
