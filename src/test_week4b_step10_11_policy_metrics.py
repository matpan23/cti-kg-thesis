#!/usr/bin/env python3
"""Regression tests on frozen full-corpus data. Run in project root."""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

MOD=Path(__file__).with_name('week4b_step10_11_policy_metrics.py')
spec=importlib.util.spec_from_file_location('week4b_step10_11_policy_metrics',MOD)
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)

class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path.cwd()
        cls.staging_path=root/m.STAGING_REL
        cls.bridge_path=root/m.BRIDGE_REL
        cls.evidence_path=root/m.EVIDENCE_REL
        cls.decisions_path=root/m.DECISIONS_REL
        cls.gate2_path=root/m.GATE_REL
        for path in (cls.staging_path,cls.bridge_path,cls.evidence_path,cls.decisions_path,cls.gate2_path):
            if not path.exists():
                raise RuntimeError('Prerequisito test assente: '+str(path)+'; estrai pacchetti precedenti nella root')
        cls.staging=m.csv_read(cls.staging_path);cls.bridge=m.csv_read(cls.bridge_path)
        cls.evidence=m.csv_read(cls.evidence_path);cls.decisions=m.csv_read(cls.decisions_path)
        cls.gate2=json.loads(cls.gate2_path.read_text(encoding='utf-8'))
        cls.raw_by_id={r['predicate_id']:r for r in cls.staging}
        cls.bridge_by_id={b['predicate_id']:b for b in cls.bridge}
        cls.metrics,cls.mapping,cls.ledger,cls.nfkc=m.evaluate(cls.staging,cls.bridge,cls.decisions,cls.evidence,cls.gate2)

    def check(self, decisions=None, bridge=None, evidence=None, staging=None, gate2=None):
        return m.evaluate(staging if staging is not None else self.staging,
                          bridge if bridge is not None else self.bridge,
                          decisions if decisions is not None else self.decisions,
                          evidence if evidence is not None else self.evidence,
                          gate2 if gate2 is not None else self.gate2)

    def test_raw_count(self):self.assertEqual(self.metrics['raw_predicates'],33046)
    def test_neo4j_assertion_total(self):self.assertEqual(self.metrics['neo4j_assertions'],87850)
    def test_nfc(self):self.assertEqual((self.metrics['NFKC_distinct_typed_surfaces'],len(self.nfkc)),(33044,2))
    def test_full_registry(self):self.assertEqual(len(self.mapping),33046)
    def test_default_pending(self):self.assertEqual(self.metrics['human_decision_counts'],{'PENDING':7})
    def test_no_canonical_without_signoff(self):self.assertFalse(any(r['canonical_predicate_id'] for r in self.mapping))
    def test_no_semantic_merges(self):self.assertEqual(self.metrics['semantic_merges_approved_groups'],0)
    def test_final_ratio_null(self):self.assertIsNone(self.metrics['canonical_semantic_compression_ratio_FINAL'])
    def test_hdbscan_candidates_not_canonical(self):self.assertEqual((self.metrics['hdbscan_candidate_groups'],self.metrics['hdbscan_assigned_embedding_requests'],self.metrics['hdbscan_noise_embedding_requests']),(1843,9622,23422))
    def test_evidence_coverage(self):self.assertEqual((self.metrics['evidence_review_sampled_assertions'],self.metrics['evidence_review_occurrences_of_covered_labels']),(41,4384))
    def test_no_gold_automation(self):self.assertTrue(self.metrics['gold_evaluation_status'].startswith('NOT_VERIFIED'))
    def test_casefold_cannot_be_unsigned(self):
        ds=copy.deepcopy(self.decisions)
        next(d for d in ds if d['assistant_recommendation_NOT_APPROVAL']=='ORTHOGRAPHIC_CASE_ONLY')['human_decision']='ORTHOGRAPHIC_CASE_ONLY'
        with self.assertRaises(m.ValidationError):self.check(decisions=ds)
    def test_authorized_casefold_only_changes_lexical_layer(self):
        ds=copy.deepcopy(self.decisions)
        d=next(d for d in ds if d['assistant_recommendation_NOT_APPROVAL']=='ORTHOGRAPHIC_CASE_ONLY')
        d.update(human_decision='ORTHOGRAPHIC_CASE_ONLY',reviewer='Reviewer test',review_date='2026-11-12',decision_rationale='Case difference only',human_signoff='YES')
        metrics,rows,_,_=self.check(decisions=ds)
        self.assertEqual(metrics['lexical_distinct_with_signed_case_policy'],33043)
        self.assertEqual(metrics['semantic_merges_approved_groups'],0)
        self.assertFalse(any(r['canonical_predicate_id'] for r in rows))
    def test_rejected_nucleus_not_promotable(self):
        ds=copy.deepcopy(self.decisions)
        d=next(d for d in ds if d['assistant_recommendation_NOT_APPROVAL']=='REJECT_AS_PROPOSED')
        d.update(human_decision='APPROVE_SEMANTIC_MERGE',reviewer='Reviewer test',review_date='2026-11-12',decision_rationale='Test',human_signoff='YES',approved_canonical_name='bad',evidence_checked='YES',endpoint_roles_checked='YES',counterexamples_checked='YES',review_scope_description='Test')
        with self.assertRaises(m.ValidationError):self.check(decisions=ds)
    def test_approval_without_flags_not_valid(self):
        ds=copy.deepcopy(self.decisions)
        d=next(d for d in ds if d['assistant_recommendation_NOT_APPROVAL']=='HOLD_TYPED_REVIEW')
        d.update(human_decision='APPROVE_SEMANTIC_MERGE',reviewer='Reviewer test',review_date='2026-11-12',decision_rationale='Test',human_signoff='YES',approved_canonical_name='located in')
        with self.assertRaises(m.ValidationError):self.check(decisions=ds)
    def test_approval_with_explicit_signoff_is_partial_not_final(self):
        ds=copy.deepcopy(self.decisions)
        d=next(d for d in ds if d['assistant_recommendation_NOT_APPROVAL']=='HOLD_TYPED_REVIEW')
        d.update(human_decision='APPROVE_SEMANTIC_MERGE',reviewer='Reviewer test',review_date='2026-11-12',decision_rationale='Test only, not a scientific review',human_signoff='YES',approved_canonical_name='located in',evidence_checked='YES',endpoint_roles_checked='YES',counterexamples_checked='YES',review_scope_description='Test scope only')
        met,rows,_,_=self.check(decisions=ds)
        self.assertEqual(met['semantic_merges_approved_groups'],1)
        self.assertEqual(sum(bool(r['canonical_predicate_id']) for r in rows),4)
        self.assertIsNone(met['canonical_semantic_compression_ratio_FINAL'])
    def test_wrong_bridge_type_fails(self):
        bridge=copy.deepcopy(self.bridge);bridge[0]['assertion_kind']='EVENT_ARGUMENT'
        with self.assertRaises(m.ValidationError):self.check(bridge=bridge)
    def test_wrong_offset_flag_fails(self):
        evidence=copy.deepcopy(self.evidence);evidence[0]['offsets_match_assertion']='False'
        with self.assertRaises(m.ValidationError):self.check(evidence=evidence)
    def test_unmatched_member_fails(self):
        ds=copy.deepcopy(self.decisions);ds[0]['member_ids']+=' | ER-UNKNOWN'
        with self.assertRaises(m.ValidationError):self.check(decisions=ds)
    def test_gate2_fail_fails(self):
        gate=copy.deepcopy(self.gate2);gate['status']='FAIL'
        with self.assertRaises(m.ValidationError):self.check(gate2=gate)
    def test_checksum_required(self):
        self.assertEqual(m.sha256_file(self.staging_path),m.STAGING_SHA)
        self.assertEqual(m.sha256_file(self.bridge_path),m.BRIDGE_SHA)
        self.assertEqual(m.sha256_file(self.evidence_path),m.EVIDENCE_SHA)

if __name__=='__main__':unittest.main(verbosity=2)
