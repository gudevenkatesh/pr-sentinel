"""Service orchestration with in-memory dependencies."""

import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.domain.models import (
    ChangeSet, Checkout, Finding, ReviewRequest, Severity, TestResult, Verification,
)


class ReviewServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.change = ChangeSet("url", "title", "base", "head", "diff", ("a.py",))
        self.finding = Finding("a.py", 1, Severity.HIGH, "Bug", "Reason")
        self.source = Mock()
        self.source.fetch.return_value = self.change
        self.checkout_root: Path | None = None

        @contextmanager
        def checkout(change):
            with tempfile.TemporaryDirectory() as directory:
                self.checkout_root = Path(directory)
                yield Checkout(self.checkout_root, change)

        self.source.checkout.side_effect = checkout
        self.reviewer = Mock()
        self.reviewer.review.return_value = (self.finding,)
        self.verifier = Mock()
        self.verifier.verify.return_value = Verification(self.finding, True, "Confirmed")
        self.runner = Mock()
        self.runner.run.return_value = TestResult("passed", 0, "ok")
        self.store = Mock()
        self.service = ReviewService(self.source, self.reviewer, self.verifier,
                                     self.runner, self.store)

    def test_review_uses_checkout_and_publishes_confirmed_findings(self) -> None:
        result = self.service.review(ReviewRequest("url", "test", verify=True, post=True))

        self.source.fetch.assert_called_once_with("url")
        self.source.checkout.assert_called_once_with(self.change)
        self.reviewer.review.assert_called_once()
        self.verifier.verify.assert_called_once()
        self.runner.run.assert_called_once_with(self.checkout_root, "test")
        self.store.save.assert_called_once_with(result)
        self.source.post.assert_called_once_with(self.change, (self.finding,))
        self.assertFalse(self.checkout_root.exists())
        self.assertEqual(result.tests.status, "passed")

    def test_post_without_verification_fails_before_fetch(self) -> None:
        with self.assertRaises(ValueError):
            self.service.review(ReviewRequest("url", verify=False, post=True))
        self.source.fetch.assert_not_called()

    def test_string_false_verdict_is_not_published(self) -> None:
        self.verifier.verify.return_value = Verification(
            self.finding, "false", "Not confirmed"  # type: ignore[arg-type]
        )
        self.service.review(ReviewRequest("url", verify=True, post=True))
        self.source.post.assert_not_called()

    def test_review_without_tests_or_verification(self) -> None:
        result = self.service.review(ReviewRequest("url", verify=False))
        self.assertEqual(result.tests.status, "not_run")
        self.assertEqual(result.verifications, ())
        self.runner.run.assert_not_called()
        self.verifier.verify.assert_not_called()
        self.source.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
