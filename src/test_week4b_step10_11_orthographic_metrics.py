"""Offline tests for a deterministic, non-semantic NFKC view."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import week4b_step10_11_orthographic_metrics as m


def fixture():
    rows = [
        {'universe':'entity_relations','predicate_id':'ER-1','predicate_raw':'defines', 'embedding_request_id':'Q1',
         'candidate_group_id':'P0001', 'mapping_status':'GROUP_PENDING_SEMANTIC_VALIDATION',
         'identity_effective_id':'entity_relations::ER-1', 'orthographic_normalized_surface':'defines',
         'orthographic_candidate_id':'ORTHO-1', 'canonical_predicate_id':'', 'canonical_predicate_name':'',
         'semantic_merge_authorized':'NO', 'provenance_certified':'NO','decision_version':'week4b_step10_identity_baseline_v1'},
        {'universe':'entity_relations','predicate_id':'ER-2','predicate_raw':'deﬁnes', 'embedding_request_id':'Q1',
         'candidate_group_id':'P0001', 'mapping_status':'GROUP_PENDING_SEMANTIC_VALIDATION',
         'identity_effective_id':'entity_relations::ER-2', 'orthographic_normalized_surface':'defines',
         'orthographic_candidate_id':'ORTHO-1', 'canonical_predicate_id':'', 'canonical_predicate_name':'',
         'semantic_merge_authorized':'NO', 'provenance_certified':'NO','decision_version':'week4b_step10_identity_baseline_v1'},
        {'universe':'event_arguments','predicate_id':'EA-3','predicate_raw':'actor', 'embedding_request_id':'Q2',
         'candidate_group_id':'', 'mapping_status':'NOISE_OR_UNASSIGNED',
         'identity_effective_id':'event_arguments::EA-3', 'orthographic_normalized_surface':'actor',
         'orthographic_candidate_id':'', 'canonical_predicate_id':'', 'canonical_predicate_name':'',
         'semantic_merge_authorized':'NO', 'provenance_certified':'NO','decision_version':'week4b_step10_identity_baseline_v1'},
    ]
    orthos = [{
        'orthographic_candidate_id':'ORTHO-1', 'universe':'entity_relations', 'embedding_request_id':'Q1',
        'raw_predicate_ids_json':json.dumps(['ER-1','ER-2']),
        'raw_surfaces_json':json.dumps(['defines','deﬁnes'],ensure_ascii=False),
        'normalized_surface':'defines', 'normalization_rule':'NFKC_ONLY',
        'semantic_equivalence_approved':'NO','disposition':'ORTHOGRAPHIC_CANDIDATE_ONLY',
    }]
    summary = {'raw_predicates':3,'identity_effective_predicates':3, 'identity_baseline_ratio':1.0,
               'semantic_merges_approved':0,'canonical_predicates_approved':0,
               'universe_rows':{'entity_relations':2, 'event_arguments':1},
               'status_counts':{'GROUP_PENDING_SEMANTIC_VALIDATION':2,'NOISE_OR_UNASSIGNED':1}}
    cfg = {'version':m.VERSION,'normalization':'NFKC_ONLY','allow_semantic_merges':False,
           'expected':{'raw_predicates':3,'embedding_requests':2,'candidate_groups':1,
                       'orthographic_distinct':2,'duplicate_classes':1}}
    return rows, orthos, summary, cfg


def setup_root(root: Path):
    rows, orthos, summary, cfg = fixture()
    base = root / m.BASE
    base.mkdir(parents=True)
    st = root / m.STAGING
    st.parent.mkdir(parents=True,exist_ok=True)
    st.write_bytes(b'example staging')
    old_cfg = root / 'configs/week4b_step10_identity_baseline_v1.json'
    old_cfg.parent.mkdir(parents=True,exist_ok=True)
    old_cfg.write_bytes(b'{"example": true}\n')
    (root / m.CONFIG).write_bytes(m.as_json(cfg))
    csvs = {
        m.RAW_CSV:m.as_csv(tuple(rows[0].keys()),rows),
        m.ORTHO_CSV:m.as_csv(tuple(orthos[0].keys()),orthos),
        m.SUMMARY_JSON:m.as_json(summary),
        'step10_identity_results.md':b'baseline\n',
        'orthographic_decision_template.csv':b'orthographic_candidate_id,decision\nORTHO-1,PENDING\n',
    }
    for name,data in csvs.items():
        (base / name).write_bytes(data)
    manifest = {'version':'week4b_step10_identity_baseline_v1',
        'automatic_semantic_merges':False,'canonical_mapping_approved':False,
        'source_sha256':m.sha(st.read_bytes()),
        'config_path':'configs/week4b_step10_identity_baseline_v1.json',
        'config_sha256':m.sha(old_cfg.read_bytes()),
        'outputs_sha256':{name:m.sha(data) for name,data in csvs.items()}}
    (base / 'manifest.json').write_bytes(m.as_json(manifest))


class OrthographicTests(unittest.TestCase):
    def test_counts_and_ratio(self):
        out, stats = m.build(*fixture())
        self.assertEqual(stats['orthographic_effective_predicates'], 2)
        self.assertEqual(stats['raw_predicates'],3)
        self.assertAlmostEqual(stats['orthographic_only_compression_ratio'],1.5)
        self.assertIsNone(stats['canonical_compression_ratio_final'])
        self.assertEqual(stats['semantic_merges_approved'],0)
        self.assertEqual(len(out),5)

    def test_normalized_identity_shared_for_pair(self):
        out, _ = m.build(*fixture())
        parsed = m.read_csv_bytes(out['raw_to_orthographic_view.csv'],set(m.OUTPUT_COLUMNS))
        self.assertEqual(parsed[0]['orthographic_effective_id'],parsed[1]['orthographic_effective_id'])
        self.assertNotEqual(parsed[0]['identity_effective_id'],parsed[1]['identity_effective_id'])
        self.assertNotEqual(parsed[0]['orthographic_effective_id'],parsed[2]['orthographic_effective_id'])

    def test_no_semantic_canonical_fields(self):
        out, _ = m.build(*fixture())
        parsed = m.read_csv_bytes(out['raw_to_orthographic_view.csv'],set(m.OUTPUT_COLUMNS))
        self.assertTrue(all(not r['canonical_predicate_id'] and r['semantic_merge_authorized']=='NO' for r in parsed))

    def test_exact_orthographic_decision(self):
        out, _ = m.build(*fixture())
        parsed = m.read_csv_bytes(out['orthographic_normalization_decisions.csv'],set(m.DECISION_COLUMNS))
        self.assertEqual(len(parsed),1)
        self.assertEqual(parsed[0]['decision'],'APPLY_ORTHOGRAPHIC_NFKC')
        self.assertEqual(parsed[0]['semantic_merge_authorized'],'NO')

    def test_bad_normalized_surface(self):
        rows, orthos, summary, cfg = fixture()
        rows[0]['orthographic_normalized_surface']='wrong'
        with self.assertRaisesRegex(ValueError,'Normalizzazione'):
            m.build(rows,orthos,summary,cfg)

    def test_dup_predicate_id(self):
        rows, orthos, summary, cfg = fixture()
        rows[1]['predicate_id']='ER-1'
        with self.assertRaisesRegex(ValueError,'duplicato'):
            m.build(rows,orthos,summary,cfg)

    def test_no_semantic_merges_allowed(self):
        rows, orthos, summary, cfg = fixture()
        rows[0]['canonical_predicate_id']='P001'
        with self.assertRaisesRegex(ValueError,'canonicalizzazione'):
            m.build(rows,orthos,summary,cfg)

    def test_candidate_corruption(self):
        rows, orthos, summary, cfg = fixture()
        orthos[0]['raw_predicate_ids_json']=json.dumps(['ER-1','ER-3'])
        with self.assertRaisesRegex(ValueError,'incoerente'):
            m.build(rows,orthos,summary,cfg)

    def test_provenance_cannot_be_claimed(self):
        rows, orthos, summary, cfg = fixture()
        rows[0]['provenance_certified']='YES'
        with self.assertRaisesRegex(ValueError,'provenance YES'):
            m.build(rows,orthos,summary,cfg)

    def test_group_count_guard(self):
        rows, orthos, summary, cfg = fixture()
        cfg['expected']['candidate_groups']=2
        with self.assertRaisesRegex(ValueError,'gruppi candidati'):
            m.build(rows,orthos,summary,cfg)

    def test_check_only_does_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            setup_root(root)
            m.run(root,False)
            self.assertFalse((root / m.OUT).exists())

    def test_export_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            setup_root(root)
            m.run(root,True)
            manifest = (root/m.OUT/'manifest.json').read_bytes()
            m.run(root,True)
            self.assertEqual(manifest,(root/m.OUT/'manifest.json').read_bytes())

    def test_refuse_tampered_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            setup_root(root)
            m.run(root,True)
            (root / m.OUT / 'provenance_gap_report.md').write_text('altered',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'sovrascrittura'):
                m.run(root,True)

    def test_detect_modified_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            setup_root(root)
            (root/m.BASE/m.RAW_CSV).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'SHA256'):
                m.run(root,False)

    def test_reject_unauthorized_config(self):
        rows, orthos, summary, cfg = fixture()
        cfg['allow_semantic_merges']=True
        with self.assertRaisesRegex(ValueError,'Fusioni'):
            m.build(rows,orthos,summary,cfg)


if __name__ == '__main__':
    unittest.main(verbosity=2)
