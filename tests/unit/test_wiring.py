"""Verify orchestration boundaries without network calls or Docker."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, nullcontext
from pathlib import Path
from unittest.mock import Mock

from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.domain.errors import InvalidAgentOutputError
from pr_sentinel.domain.models import ChangeSet, Checkout, ReviewRequest
from pr_sentinel.storage.sqlite import SQLiteReviewStore

URL = "https://github.com/o/r/pull/1"


def finding(title: str) -> dict:
    return {"file": "a.py", "line": 1, "severity": "high", "title": title,
            "reasoning": "Reason"}


class ApplicationWiringTests(unittest.TestCase):
    """Real service, agents, and store; only the model and GitHub are fakes."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        change = ChangeSet(URL, "Title", "base", "head", "diff", ("a.py",))
        self.source, self.provider, self.runner = Mock(), Mock(), Mock()
        self.source.fetch.return_value = change
        self.source.checkout.return_value = nullcontext(Checkout(root, change))
        self.database = root / "reviews.sqlite3"
        self.service = ReviewService(
            self.source, ReviewerAgent(self.provider), VerifierAgent(self.provider),
            self.runner, SQLiteReviewStore(self.database),
        )

    def replies(self, *payloads: dict) -> None:
        self.provider.generate.side_effect = [json.dumps(item) for item in payloads]

    def test_only_verified_findings_reach_publisher_and_trace(self) -> None:
        self.replies(
            {"findings": [finding("Real"), finding("Wrong")]},
            {"verified": True, "reasoning": "Confirmed"},
            {"verified": False, "reasoning": "Refuted"},
        )
        result = self.service.review(ReviewRequest(URL, post=True))

        self.source.post.assert_called_once()
        posted = self.source.post.call_args.args[1]
        self.assertEqual([item.title for item in posted], ["Real"])
        self.assertEqual(result.verified_findings, posted)
        # The trace keeps rejected findings, marked with their verdicts.
        with closing(sqlite3.connect(self.database)) as connection:
            (payload,), = connection.execute("SELECT payload FROM reviews")
        self.assertEqual(
            [(item["finding"]["title"], item["verified"])
             for item in json.loads(payload)["verifications"]],
            [("Real", True), ("Wrong", False)],
        )

    def test_baseline_cannot_post_before_any_external_call(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires verification"):
            self.service.review(ReviewRequest(URL, verify=False, post=True))
        self.assertEqual(self.source.mock_calls, [])
        self.assertEqual(self.provider.mock_calls, [])
        self.assertEqual(self.runner.mock_calls, [])
        self.assertFalse(self.database.exists())

    def test_string_false_is_not_accepted_as_a_verdict(self) -> None:
        self.replies({"findings": [finding("Claim")]},
                     {"verified": "false", "reasoning": "Refuted"})
        with self.assertRaisesRegex(InvalidAgentOutputError, "JSON boolean"):
            self.service.review(ReviewRequest(URL, post=True))
        self.source.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
