"""Verifier verdict validation and provider boundary tests."""
import json
import unittest
from unittest.mock import Mock

from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.domain.errors import InvalidAgentOutputError, ModelProviderError
from pr_sentinel.domain.models import Finding, Severity


class VerifierAgentTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.tools = Mock()
        self.finding = Finding("a.py", 10, Severity.HIGH, "Missing guard", "Null input crashes")
        self.agent = VerifierAgent(self.provider)

    def test_preserves_candidate_and_boolean_verdict(self):
        for verdict in (True, False):
            with self.subTest(verdict=verdict):
                self.provider.generate.return_value = json.dumps(
                    {"verified": verdict, "reasoning": "Evidence at a.py:10"})
                result = self.agent.verify(self.finding, self.tools)
                self.assertIs(result.finding, self.finding)
                self.assertIs(result.verified, verdict)
                self.assertEqual(result.reasoning, "Evidence at a.py:10")
                args = self.provider.generate.call_args.kwargs
                self.assertIs(args["tools"], self.tools)
                self.assertEqual(json.loads(args["prompt"])["finding"]["severity"], "high")

    def test_rejects_invalid_output(self):
        values = ["invalid", "[]", "null", "{}",
                  '{"verified": true}',
                  '{"verified": true, "reasoning": "ok", "extra": 1}']
        values += [json.dumps({"verified": v, "reasoning": "ok"})
                   for v in ("false", "true", 0, 1, None, [])]
        values += [json.dumps({"verified": True, "reasoning": v})
                   for v in ("", "  ", None, 1, [])]
        values += [json.dumps({"error": v}) for v in ("", " ", 1, "x" * 501)]
        for raw in values:
            with self.subTest(raw=raw):
                self.provider.generate.return_value = raw
                with self.assertRaises(InvalidAgentOutputError):
                    self.agent.verify(self.finding, self.tools)

    def test_blocked_verification_raises(self):
        self.provider.generate.return_value = '{"error": "Cannot read required source"}'
        with self.assertRaisesRegex(InvalidAgentOutputError, "Cannot read required source"):
            self.agent.verify(self.finding, self.tools)

    def test_provider_failure_propagates(self):
        self.provider.generate.side_effect = ModelProviderError("Provider failed")
        with self.assertRaises(ModelProviderError):
            self.agent.verify(self.finding, self.tools)
