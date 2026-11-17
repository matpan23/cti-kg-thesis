from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("week4b_v2_step4_qa.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step4_qa", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Step4QATests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step4-qa-v1-20261117")

    def test_snake(self):
        self.assertEqual(m.snake("Member Of"), "member_of")
        self.assertEqual(m.snake("replace-with"), "replace_with")

    def test_unique_name(self):
        self.assertEqual(m.unique_name("reports", {"reports"}), "reports_2")

    def test_member_parser(self):
        self.assertEqual(
            m.parse_member_keys("include || contain || store in"),
            ["include", "contain", "store in"],
        )

    def test_next_canonical_number(self):
        rows = [
            {"canonical_id": "C0001"},
            {"canonical_id": "C0235"},
            {"canonical_id": "T_abc"},
        ]
        self.assertEqual(m.next_head_canonical_number(rows), 236)


if __name__ == "__main__":
    unittest.main(verbosity=2)
