from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
import sys

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import week4_build_iaa_candidate_universe_v1_1 as u
import week4_build_relation_universe_r1_v1_2 as r1v12
import week4_build_remaining22_l1_r1_packages_v1_2 as b


class TestR1Core(unittest.TestCase):
    def test_sentence_units_abbreviation_and_paragraph(self):
        text = "APT Alpha used ToolOne. Dr. Smith observed it.\n\nAPT Beta targeted OrgY!"
        units = u.sentence_units(text, "GX")
        self.assertEqual(len(units), 3)
        self.assertEqual(units[0]["text"], "APT Alpha used ToolOne.")
        self.assertIn("Dr. Smith observed it.", units[1]["text"])
        self.assertIn("APT Beta targeted OrgY!", units[2]["text"])
        for unit in units:
            self.assertEqual(text[unit["start_char"]:unit["end_char_exclusive"]], unit["text"])

    def test_relation_universe_unordered_and_overlap_excluded(self):
        text = "APT28 uses ToolX and ToolY."
        s1 = text.index("APT28"); e1 = s1 + len("APT28")
        s2 = text.index("ToolX"); e2 = s2 + len("ToolX")
        s3 = text.index("ToolY"); e3 = s3 + len("ToolY")
        s4 = s2; e4 = s2 + 4
        inv = {
            "mentions": [
                {"candidate_id":"GX-MC0001","start_char":s1,"end_char_exclusive":e1,"surface":"APT28","decision":"PRESENT"},
                {"candidate_id":"GX-MC0002","start_char":s2,"end_char_exclusive":e2,"surface":"ToolX","decision":"PRESENT"},
                {"candidate_id":"GX-MC0003","start_char":s3,"end_char_exclusive":e3,"surface":"ToolY","decision":"PRESENT"},
                {"candidate_id":"GX-MC0004","start_char":s4,"end_char_exclusive":e4,"surface":"Tool","decision":"PRESENT"},
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tp = td/"t.txt"; mp = td/"m.json"; op = td/"u.json"
            tp.write_text(text, encoding="utf-8")
            mp.write_text(json.dumps(inv), encoding="utf-8")
            obj = u.build_relation_universe("GX","R:1",tp,mp,op)
        pairs = {(x["endpoint_1_candidate_id"], x["endpoint_2_candidate_id"]) for x in obj["candidates"]}
        self.assertNotIn(("GX-MC0002","GX-MC0004"), pairs)
        self.assertEqual(len(pairs), 5)
        self.assertEqual([x["relation_candidate_id"] for x in obj["candidates"]], [f"GX-RC{i:04d}" for i in range(1,6)])

    def test_gold_span_guard(self):
        text = "ToolX calls https://example.test/?\nid=12345."
        s = text.index("https://")
        e = len(text) - 1
        mention = {
            "candidate_id":"GX-MC0001",
            "start_char":s,
            "end_char_exclusive":e,
            "surface":text[s:e],
            "decision":"PRESENT",
        }
        base = u.sentence_units(text, "GX")
        # The v1.1 heuristic may split technical strings at punctuation; the v1.2 guard must contain the mention.
        units, events = r1v12.sentence_units_with_gold_span_guard(text, "GX", [mention])
        containing = [x for x in units if x["start_char"] <= s and e <= x["end_char_exclusive"]]
        self.assertEqual(len(containing), 1)
        self.assertGreaterEqual(len(base), len(units))

    def test_annotation_template_matches_pilot_schema(self):
        inp = {
            "manifest":{"report_id":"R:1","document_sha256":"a"*64},
            "entity_candidate_universe_sha256":"b"*64,
            "mention_obj":{"mentions":[
                {"candidate_id":"GX-MC0001","surface":"APT28","start_char":0,"end_char_exclusive":5},
                {"candidate_id":"GX-MC0002","surface":"ToolX","start_char":10,"end_char_exclusive":15},
            ]}
        }
        universe = {
            "relation_candidate_universe_sha256":"c"*64,
            "candidates":[{
                "relation_candidate_id":"GX-RC0001",
                "evidence_unit_id":"GX-EU0001",
                "endpoint_1_candidate_id":"GX-MC0001",
                "endpoint_2_candidate_id":"GX-MC0002",
                "evidence_unit_start_char":0,
                "evidence_unit_end_char_exclusive":16,
                "evidence_unit_text":"APT28 uses ToolX",
            }]
        }
        obj = b.annotation_template("A","GX",inp,universe,"d"*64)
        self.assertEqual(obj["protocol_id"], "week4-schemafree-annotation-v1.2")
        self.assertEqual(obj["guideline_version"], "week4-relation-annotation-r1-v1.2")
        self.assertEqual(obj["candidate_universe_version"], "week4-iaa-candidate-universe-v1.2")
        self.assertEqual(obj["relations"][0]["decision"], "UNREVIEWED")
        self.assertEqual(obj["relations"][0]["assertions"], [])
        self.assertFalse(obj["relation_review_complete"])
        self.assertFalse(obj["report_complete"])


class TestPilotRegression(unittest.TestCase):
    EXPECTED = {
        "G09": (108, "9d2fa709c8593bf5eb7475a602424f65fea5e565a80b7b720972ae94ef369846"),
        "G11": (230, "087158d763d062aa4698259413e9800d1938d45c2c4e16a80ba81ce376d6114f"),
        "G24": (153, "e483fdfe81908a02e27041139072062c2d7212dc701862c0ff606e06039e317d"),
    }

    def test_optional_pilot_regression(self):
        root = Path(__file__).resolve().parents[1]
        common = root / "outputs/week4/week4a/week4-v1_2-relation-r1-coordinator/common"
        required = []
        for gid in self.EXPECTED:
            required += [
                common/f"{gid}.txt",
                common/f"{gid}_gold_present_mentions.json",
                common/f"{gid}_relation_candidate_universe_r1.json",
            ]
        if not all(p.exists() for p in required):
            self.skipTest("pilot R1 coordinator artifacts not present in this checkout")

        for gid, (expected_n, expected_sha) in self.EXPECTED.items():
            old = json.loads((common/f"{gid}_relation_candidate_universe_r1.json").read_text(encoding="utf-8"))
            self.assertEqual(len(old["candidates"]), expected_n)
            self.assertEqual(old["relation_candidate_universe_sha256"], expected_sha)
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)/"rebuilt.json"
                rebuilt, stats = r1v12.build_relation_universe_r1_v1_2(
                    gid,
                    old["report_id"],
                    common/f"{gid}.txt",
                    common/f"{gid}_gold_present_mentions.json",
                    old["entity_candidate_universe_sha256"],
                    out,
                )
            self.assertEqual(len(rebuilt["candidates"]), expected_n)
            self.assertEqual(rebuilt["relation_candidate_universe_sha256"], expected_sha)


if __name__ == "__main__":
    unittest.main(verbosity=2)
