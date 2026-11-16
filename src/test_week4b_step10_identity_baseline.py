"""Offline tests for STEP10 identity baseline. No Azure, writes only to temp dirs."""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import week4b_step10_identity_baseline as m


def row(u, pid, name, req, group, status, subgroup='', proposal=''):
    return {
        'universe': u,
        'predicate_id': pid,
        'predicate_raw': name,
        'embedding_request_id': req,
        'embedding_text': name,
        'candidate_group_id': group,
        'proposed_subgroup_id': subgroup,
        'proposed_name': proposal,
        'mapping_status': status,
        'canonical_predicate_id': '',
        'canonical_predicate_name': '',
        'provenance_certified': 'NO',
        'merge_authorized': 'NO',
        'decision_version': 'week4b_step10_staging_v1',
    }


def fixture():
    r = [
        row('entity_relations', 'ER-1', 'defines', 'ERQ-1', 'P0001', 'GROUP_PENDING_SEMANTIC_VALIDATION'),
        row('entity_relations', 'ER-2', 'deﬁnes', 'ERQ-1', 'P0001', 'GROUP_PENDING_SEMANTIC_VALIDATION'),
        row('entity_relations', 'ER-3', 'located in', 'ERQ-2', 'P0001', 'PLAUSIBLE_NOT_VALIDATED_NO_MERGE', 'SG001', 'located in'),
        row('entity_relations', 'ER-4', 'could contain', 'ERQ-3', '', 'NOISE_OR_UNASSIGNED'),
        row('event_arguments', 'EA-1', 'exfiltrated file', 'EAQ-1', 'P0001', 'REJECTED_AS_PROPOSED_NO_MERGE', 'SG001', 'file'),
        row('event_arguments', 'EA-2', 'exﬁltrated file', 'EAQ-1', 'P0001', 'REJECTED_AS_PROPOSED_NO_MERGE', 'SG001', 'file'),
        row('event_arguments', 'EA-3', 'actor', 'EAQ-2', 'P0001', 'UNRESOLVED_NO_MERGE'),
    ]
    config = {
        'version': m.VERSION,
        'normalization': 'NFKC_ONLY',
        'semantic_merges_authorized': False,
        'expected_raw_rows': 7,
        'expected_embedding_requests': 5,
        'expected_candidate_groups': 2,
        'expected_shared_embedding_requests': 2,
        'expected_nfkc_duplicate_classes': 2,
        'expected_universe_rows': {'entity_relations': 4, 'event_arguments': 3},
        'expected_statuses': {
            'GROUP_PENDING_SEMANTIC_VALIDATION': 2,
            'NOISE_OR_UNASSIGNED': 1,
            'PLAUSIBLE_NOT_VALIDATED_NO_MERGE': 1,
            'REJECTED_AS_PROPOSED_NO_MERGE': 2,
            'UNRESOLVED_NO_MERGE': 1,
        },
    }
    csv_data = m.csv_bytes(tuple(m.REQUIRED), r)
    # Frozen header order for test does not matter; both parser and build are stable.
    config['source_sha256'] = m.sha_bytes(csv_data)
    return r, config, csv_data


class BaselineTests(unittest.TestCase):
    def test_fixture_counts(self):
        rows, cfg, _ = fixture()
        outputs, summary = m.build(rows, cfg)
        self.assertEqual(summary['raw_predicates'], 7)
        self.assertEqual(summary['embedding_requests'], 5)
        self.assertEqual(summary['nfkc_duplicate_classes'], 2)
        self.assertEqual(summary['canonical_predicates_approved'], 0)
        self.assertIn('raw_to_identity_baseline.csv', outputs)

    def test_every_raw_has_distinct_identity(self):
        rows, cfg, _ = fixture()
        out, _ = m.build(rows, cfg)
        rd = list(csv.DictReader(io.StringIO(out['raw_to_identity_baseline.csv'].decode('utf-8-sig'))))
        self.assertEqual(len(rd), 7)
        self.assertEqual(len({r['identity_effective_id'] for r in rd}), 7)
        self.assertTrue(all(r['canonical_predicate_id'] == '' and r['semantic_merge_authorized'] == 'NO' for r in rd))

    def test_nfkc_exactly_two_classes(self):
        rows, cfg, _ = fixture()
        out, _ = m.build(rows, cfg)
        rd = list(csv.DictReader(io.StringIO(out['orthographic_equivalence_candidates.csv'].decode('utf-8-sig'))))
        self.assertEqual(len(rd), 2)
        self.assertEqual({r['normalized_surface'] for r in rd}, {'defines', 'exfiltrated file'})
        self.assertTrue(all(r['semantic_equivalence_approved'] == 'NO' for r in rd))

    def test_template_pending(self):
        rows, cfg, _ = fixture()
        out, _ = m.build(rows, cfg)
        rd = list(csv.DictReader(io.StringIO(out['orthographic_decision_template.csv'].decode('utf-8-sig'))))
        self.assertEqual(len(rd), 2)
        self.assertTrue(all(r['decision'] == 'PENDING' and not r['reviewer'] for r in rd))

    def test_preserves_all_statuses(self):
        rows, cfg, _ = fixture()
        out, _ = m.build(rows, cfg)
        rd = list(csv.DictReader(io.StringIO(out['raw_to_identity_baseline.csv'].decode('utf-8-sig'))))
        self.assertEqual({r['mapping_status'] for r in rd}, set(cfg['expected_statuses']))

    def test_bad_duplicated_predicate_id(self):
        rows, cfg, _ = fixture()
        rows[1]['predicate_id'] = rows[0]['predicate_id']
        with self.assertRaisesRegex(ValueError, 'duplicato'):
            m.build(rows, cfg)

    def test_refuse_semantic_merge_in_staging(self):
        rows, cfg, _ = fixture()
        rows[0]['merge_authorized'] = 'YES'
        with self.assertRaisesRegex(ValueError, 'fusione'):
            m.build(rows, cfg)

    def test_refuse_canonical_id_in_staging(self):
        rows, cfg, _ = fixture()
        rows[0]['canonical_predicate_id'] = 'CAN-X'
        with self.assertRaises(ValueError):
            m.build(rows, cfg)

    def test_refuse_provenance_claim(self):
        rows, cfg, _ = fixture()
        rows[0]['provenance_certified'] = 'YES'
        with self.assertRaises(ValueError):
            m.build(rows, cfg)

    def test_shared_request_requires_nfkc_equality(self):
        rows, cfg, _ = fixture()
        rows[1]['predicate_raw'] = 'possibly defines'
        with self.assertRaisesRegex(ValueError, 'ortografiche|NFKC'):
            m.build(rows, cfg)

    def test_group_membership_coherent(self):
        rows, cfg, _ = fixture()
        rows[0]['candidate_group_id'] = ''
        with self.assertRaisesRegex(ValueError, 'Stato/gruppo'):
            m.build(rows, cfg)

    def test_status_counts_pinned(self):
        rows, cfg, _ = fixture()
        cfg['expected_statuses']['UNRESOLVED_NO_MERGE'] += 1
        with self.assertRaisesRegex(ValueError, 'stati'):
            m.build(rows, cfg)

    def test_config_sha_guard(self):
        _, cfg, csv_data = fixture()
        m.validate_config(cfg, m.sha_bytes(csv_data))
        with self.assertRaisesRegex(ValueError, 'SHA256'):
            m.validate_config(cfg, '000')

    def test_config_no_merges(self):
        _, cfg, csv_data = fixture()
        cfg['semantic_merges_authorized'] = True
        with self.assertRaisesRegex(ValueError, 'merge'):
            m.validate_config(cfg, m.sha_bytes(csv_data))

    def test_duplicate_csv_headers(self):
        data = b'universe,universe,predicate_id\nentity_relations,entity_relations,ER-1\n'
        with self.assertRaisesRegex(ValueError, 'Schema'):
            m.checked_csv(data)

    def test_check_only_no_output_writes(self):
        rows, cfg, csv_data = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inp, c = root / m.STAGING, root / m.CONFIG
            inp.parent.mkdir(parents=True)
            c.parent.mkdir(parents=True)
            inp.write_bytes(csv_data)
            c.write_bytes(m.json_bytes(cfg))
            m.run(root, 'check-only')
            self.assertFalse((root / m.OUT).exists())

    def test_export_idempotent(self):
        rows, cfg, csv_data = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inp, c = root / m.STAGING, root / m.CONFIG
            inp.parent.mkdir(parents=True)
            c.parent.mkdir(parents=True)
            inp.write_bytes(csv_data)
            c.write_bytes(m.json_bytes(cfg))
            m.run(root, 'export')
            first = (root / m.OUT / 'manifest.json').read_bytes()
            m.run(root, 'export')
            self.assertEqual((root / m.OUT / 'manifest.json').read_bytes(), first)

    def test_refuse_tampered_export(self):
        rows, cfg, csv_data = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inp, c = root / m.STAGING, root / m.CONFIG
            inp.parent.mkdir(parents=True)
            c.parent.mkdir(parents=True)
            inp.write_bytes(csv_data)
            c.write_bytes(m.json_bytes(cfg))
            m.run(root, 'export')
            (root / m.OUT / 'step10_identity_results.md').write_text('altered')
            with self.assertRaisesRegex(ValueError, 'preesistente'):
                m.run(root, 'export')


if __name__ == '__main__':
    unittest.main(verbosity=2)
