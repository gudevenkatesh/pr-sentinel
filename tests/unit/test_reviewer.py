"""Focused tests for the reviewer JSON boundary."""

import json
import unittest
from importlib.resources import files
from unittest.mock import Mock

from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.domain.errors import InvalidAgentOutputError
from pr_sentinel.domain.models import ChangeSet, Finding, Severity


class ReviewerAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.change = ChangeSet(
            "https://github.com/o/r/pull/1", "Fix reader", "base", "head",
            "diff content", ("src/reader.py",),
        )
        self.provider = Mock()
        self.tools = Mock()
        self.reviewer = ReviewerAgent(self.provider)

    def test_returns_typed_findings_from_json(self) -> None:
        self.provider.generate.return_value = json.dumps({"findings": [{
            "file": "src/reader.py", "line": 12, "severity": "high",
            "title": "Missing guard", "reasoning": "The path permits unauthorized reads.",
        }]})

        findings = self.reviewer.review(self.change, self.tools)

        self.assertEqual(findings, (Finding(
            "src/reader.py", 12, Severity.HIGH, "Missing guard",
            "The path permits unauthorized reads.",
        ),))
        call = self.provider.generate.call_args
        self.assertIs(call.kwargs["tools"], self.tools)
        self.assertEqual(json.loads(call.kwargs["prompt"])["changed_files"], ["src/reader.py"])
        self.assertIn("JSON object", call.kwargs["system"])
        self.assertEqual(
            call.kwargs["system"],
            files("pr_sentinel.agents.reviewer").joinpath("prompt.md").read_text(encoding="utf-8"),
        )

    def test_empty_json_findings_returns_empty_tuple(self) -> None:
        self.provider.generate.return_value = '{"findings": []}'
        self.assertEqual(self.reviewer.review(self.change, self.tools), ())

    def test_blocked_review_reports_error(self) -> None:
        self.provider.generate.return_value = '{"error": "Could not inspect the diff"}'
        with self.assertRaisesRegex(InvalidAgentOutputError, "Could not inspect the diff"):
            self.reviewer.review(self.change, self.tools)

    def test_rejects_invalid_json_shapes_and_values(self) -> None:
        valid = {
            "file": "src/reader.py", "line": 12, "severity": "high",
            "title": "Missing guard", "reasoning": "Unauthorized reads are possible.",
        }
        invalid_responses = [
            "not JSON",
            "[]",
            '{"findings": {}}',
            json.dumps({"findings": [valid], "extra": True}),
            json.dumps({"findings": [dict(valid, line=True)]}),
            json.dumps({"findings": [dict(valid, severity="urgent")]}),
            json.dumps({"findings": [dict(valid, title=" ")]}),
            json.dumps({"findings": [dict(valid, file="other.py")]}),
            json.dumps({"findings": [dict(valid, extra="field")]}),
            json.dumps({"findings": [valid] * 51}),
        ]
        for response in invalid_responses:
            with self.subTest(response=response):
                self.provider.generate.return_value = response
                with self.assertRaises(InvalidAgentOutputError):
                    self.reviewer.review(self.change, self.tools)


if __name__ == "__main__":
    unittest.main()
