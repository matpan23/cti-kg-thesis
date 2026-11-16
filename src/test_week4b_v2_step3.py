from __future__ import annotations

import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("week4b_v2_step3.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step3", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Week4bV2Step3Tests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step3-v3-20261116")
        self.assertEqual(m.PROMPT_VERSION, "week4b-v2-step3-define-v1")
        self.assertEqual(len(m.prompt_sha256()), 64)

    def test_build_examples_round_robin(self):
        head = [{
            "rank": "1",
            "norm_key": "use",
            "n_assertions": "15",
            "n_raw_predicates": "2",
        }]
        normalized = [
            {"predicate_raw": "uses", "norm_key": "use", "n_assertions": "10"},
            {"predicate_raw": "used", "norm_key": "use", "n_assertions": "5"},
        ]
        counts = [
            {
                "predicate_raw": "uses",
                "example_1_assertion_id": "a1",
                "example_1_evidence_text": "Actor uses Tool.",
                "example_2_assertion_id": "a2",
                "example_2_evidence_text": "Malware uses API.",
                "example_3_assertion_id": "a3",
                "example_3_evidence_text": "Group uses service.",
            },
            {
                "predicate_raw": "used",
                "example_1_assertion_id": "b1",
                "example_1_evidence_text": "The actor used malware.",
                "example_2_assertion_id": "b2",
                "example_2_evidence_text": "The sample used a library.",
                "example_3_assertion_id": "b3",
                "example_3_evidence_text": "Campaign used tooling.",
            },
        ]
        prepared, diag = m.prepare_definition_inputs(head, normalized, counts)
        self.assertEqual(diag["keys_with_exactly_3_examples"], 1)
        self.assertEqual(len(prepared[0]["examples"]), 3)
        self.assertEqual(prepared[0]["examples"][0]["assertion_id"], "a1")
        self.assertEqual(prepared[0]["examples"][1]["assertion_id"], "b1")
        self.assertEqual(prepared[0]["examples"][2]["assertion_id"], "a2")

    def test_count_mismatch_detected(self):
        head = [{
            "rank": "1",
            "norm_key": "target",
            "n_assertions": "99",
            "n_raw_predicates": "1",
        }]
        normalized = [
            {"predicate_raw": "targets", "norm_key": "target", "n_assertions": "5"},
        ]
        counts = [{
            "predicate_raw": "targets",
            "example_1_assertion_id": "a1",
            "example_1_evidence_text": "A targets B.",
            "example_2_assertion_id": "a2",
            "example_2_evidence_text": "C targets D.",
            "example_3_assertion_id": "a3",
            "example_3_evidence_text": "E targets F.",
        }]
        _, diag = m.prepare_definition_inputs(head, normalized, counts)
        self.assertEqual(len(diag["count_mismatches"]), 1)

    def test_user_prompt_has_exactly_three_numbered_examples(self):
        item = {
            "norm_key": "target",
            "examples": [
                {"evidence_text": "A targets B."},
                {"evidence_text": "C targets D."},
                {"evidence_text": "E targets F."},
            ],
        }
        prompt = m.build_user_prompt(item)
        self.assertIn("Normalized relation key: target", prompt)
        self.assertEqual(sum(prompt.count(f"{i}.") for i in range(1, 4)), 3)

    def test_vague_detection(self):
        self.assertTrue(
            m.is_vague(
                "A relationship between two entities.",
                "source entity",
                "target entity",
            )
        )
        self.assertFalse(
            m.is_vague(
                "Indicates that a threat actor employs a software tool during malicious activity.",
                "threat actor or malware",
                "tool, malware, or software",
            )
        )

    def test_backfill_prefers_distinct_sentences_then_assertions(self):
        prepared = [{
            "rank": 1,
            "norm_key": "have executable",
            "n_assertions": 4,
            "n_raw_predicates": 1,
            "raw_variants": ["has executable"],
            "examples": [
                {
                    "raw_variant": "has executable",
                    "assertion_id": "a1",
                    "evidence_text": "Same sentence.",
                }
            ],
            "example_selection_mode": "needs_backfill",
        }]
        rows = [
            {
                "assertion_id": "a1",
                "report_id": "r1",
                "predicate_raw": "has executable",
                "evidence_text": "Same sentence.",
            },
            {
                "assertion_id": "a2",
                "report_id": "r1",
                "predicate_raw": "has executable",
                "evidence_text": "Different sentence.",
            },
            {
                "assertion_id": "a3",
                "report_id": "r1",
                "predicate_raw": "has executable",
                "evidence_text": "Same sentence.",
            },
        ]
        metrics = m.supplement_examples_from_backfill(prepared, rows, 3)
        self.assertEqual(len(prepared[0]["examples"]), 3)
        self.assertEqual(metrics["distinct_sentence_examples_added"], 1)
        self.assertEqual(metrics["repeat_sentence_assertion_examples_added"], 1)
        self.assertEqual(metrics["still_short"], [])


    def test_chat_completions_structured_transport(self):
        class Usage:
            prompt_tokens = 10
            completion_tokens = 5
            total_tokens = 15

        class Message:
            refusal = None
            parsed = m.PredicateDefinition(
                definition="Indicates that a subject employs an object for an activity.",
                subject_role="active entity",
                object_role="resource or tool",
            )

        class Choice:
            message = Message()

        class Completion:
            id = "resp-test"
            choices = [Choice()]
            usage = Usage()

        class Parser:
            def __init__(self):
                self.kwargs = None

            def parse(self, **kwargs):
                self.kwargs = kwargs
                return Completion()

        class Completions:
            def __init__(self):
                self.parse = Parser().parse

        class Chat:
            def __init__(self):
                self.completions = type("C", (), {})()
                self.completions.parse = Parser().parse

        parser = Parser()

        class FakeClient:
            pass

        client = FakeClient()
        client.beta = type("Beta", (), {})()
        client.beta.chat = type("Chat", (), {})()
        client.beta.chat.completions = type("Completions", (), {})()
        client.beta.chat.completions.parse = parser.parse

        item = {
            "rank": 1,
            "norm_key": "use",
            "examples": [
                {"evidence_text": "A uses B."},
                {"evidence_text": "C uses D."},
                {"evidence_text": "E uses F."},
            ],
        }

        parsed, meta = m.call_definition(
            client=client,
            deployment="cti-gpt41mini-standard",
            item=item,
            temperature=0.0,
            max_retries=1,
            retry_base_seconds=0.0,
        )
        self.assertEqual(parsed.subject_role, "active entity")
        self.assertEqual(meta["api_transport"], "chat.completions.parse")
        self.assertEqual(meta["usage"]["input_tokens"], 10)
        self.assertEqual(
            parser.kwargs["response_format"],
            m.PredicateDefinition,
        )
        self.assertEqual(len(parser.kwargs["messages"]), 2)

    def test_retryability(self):
        class E400(Exception):
            status_code = 400

        class E429(Exception):
            status_code = 429

        class E500(Exception):
            status_code = 500

        self.assertFalse(m._is_retryable_api_error(E400()))
        self.assertTrue(m._is_retryable_api_error(E429()))
        self.assertTrue(m._is_retryable_api_error(E500()))


    def test_checkpoint_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "definitions.jsonl"
            row = {
                "norm_key": "use",
                "prompt_sha256": "x" * 64,
                "deployment": "gpt-4.1-mini",
                "definition": "d",
                "subject_role": "s",
                "object_role": "o",
            }
            m.append_checkpoint(path, row)
            loaded = m.load_checkpoint(path, "x" * 64, "gpt-4.1-mini")
            self.assertEqual(loaded["use"]["definition"], "d")


if __name__ == "__main__":
    unittest.main(verbosity=2)
