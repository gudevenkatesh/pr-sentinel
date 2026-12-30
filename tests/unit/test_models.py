"""Domain result filtering contracts."""
import unittest

from pr_sentinel.domain.models import (
    ChangeSet, Finding, ReviewResult, Severity, TestResult, Verification,
)


class VerifiedFindingsTests(unittest.TestCase):
    def result(self, verifications):
        return ReviewResult(
            "run", ChangeSet("url", "title", "base", "head", "diff", ("a.py",)),
            (), tuple(verifications), TestResult("not_run", None, ""), 0.0,
        )

    def test_empty_verifications(self):
        self.assertEqual(self.result([]).verified_findings, ())

    def test_only_literal_true_preserves_order_and_identity(self):
        first = Finding("a.py", 1, Severity.HIGH, "First", "Evidence")
        second = Finding("a.py", 2, Severity.LOW, "Second", "Evidence")
        verifications = [Verification(first, True, "Confirmed")]
        for value in (False, "false", "true", 1, None):
            verifications.append(Verification(second, value, "Unconfirmed"))
        verifications.append(Verification(second, True, "Confirmed"))
        findings = self.result(verifications).verified_findings
        self.assertEqual(findings, (first, second))
        self.assertIs(findings[0], first)
        self.assertIs(findings[1], second)
