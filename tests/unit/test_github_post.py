"""Publishing contract tests; all network calls are mocked."""
import io
import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from pr_sentinel.domain.errors import SentinelError
from pr_sentinel.domain.models import ChangeSet, Finding, Severity
from pr_sentinel.integrations.github.client import GitHubSource, _right_side_lines


class GitHubPostTests(unittest.TestCase):
    def setUp(self):
        self.change = ChangeSet("https://github.com/o/r/pull/1", "Title", "base", "head",
            "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
            "@@ -1,2 +1,2 @@\n context\n-old\n+new\n"
            "@@ -10 +10 @@\n-before\n+after\n", ("a.py",))
        self.finding = Finding("a.py", 2, Severity.HIGH, "Bug", "Evidence")
        self.metadata = {"state": "open", "head": {"sha": "head"}, "base": {"sha": "base"}}
        self.env = patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.network = patch("pr_sentinel.integrations.github.client.urlopen")
        self.urlopen = self.network.start()
        self.addCleanup(self.network.stop)
        self.urlopen.side_effect = [io.BytesIO(json.dumps(self.metadata).encode()), io.BytesIO(b"{}")]

    def test_submits_one_comment_review_at_captured_head(self):
        GitHubSource().post(self.change, (self.finding,))
        request = self.urlopen.call_args.args[0]
        self.assertEqual(self.urlopen.call_count, 2)
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.full_url, "https://api.github.com/repos/o/r/pulls/1/reviews")
        payload = json.loads(request.data)
        self.assertEqual(payload["event"], "COMMENT")
        self.assertEqual(payload["commit_id"], "head")
        self.assertEqual(payload["comments"][0], {"path": "a.py", "line": 2,
                         "side": "RIGHT", "body": "[high] Bug\n\nEvidence"})

    def test_empty_findings_do_not_access_network(self):
        GitHubSource().post(self.change, ())
        self.urlopen.assert_not_called()

    def test_invalid_findings_and_url_fail_before_network(self):
        for change, finding in [(self.change, replace(self.finding, line=3)),
                                (self.change, replace(self.finding, file="other.py")),
                                (replace(self.change, pr_url="https://evil.example/o/r/pull/1"), self.finding)]:
            with self.assertRaises(ValueError):
                GitHubSource().post(change, (finding,))
        self.urlopen.assert_not_called()

    def test_missing_token(self):
        with patch.dict("os.environ", {"GITHUB_TOKEN": ""}), self.assertRaises(ValueError):
            GitHubSource().post(self.change, (self.finding,))
        self.urlopen.assert_not_called()

    def test_stale_or_closed_pr_does_not_post(self):
        for update in ({"state": "closed"}, {"head": {"sha": "new"}}, {"base": {"sha": "new"}}):
            self.urlopen.reset_mock()
            self.urlopen.side_effect = [io.BytesIO(json.dumps(self.metadata | update).encode())]
            with self.assertRaises(ValueError):
                GitHubSource().post(self.change, (self.finding,))
            self.assertEqual(self.urlopen.call_count, 1)

    def test_post_failure_is_reported_without_retry(self):
        for error in (HTTPError("url", 403, "Forbidden", {}, None), URLError("timeout")):
            self.urlopen.reset_mock()
            self.urlopen.side_effect = [io.BytesIO(json.dumps(self.metadata).encode()), error]
            with self.assertRaises(SentinelError):
                GitHubSource().post(self.change, (self.finding,))
            self.assertEqual(self.urlopen.call_count, 2)

    def test_diff_anchors_cover_context_and_multiple_hunks(self):
        self.assertEqual(_right_side_lines(self.change.diff), {("a.py", 1), ("a.py", 2), ("a.py", 10)})
        self.assertEqual(_right_side_lines("diff --git a/a b/a\n+++ /dev/null\n@@ -1 +0,0 @@\n-old\n"), set())
        self.assertEqual(_right_side_lines('diff --git a/a b/a\n+++ "b/a b.py"\n@@ -0,0 +1 @@\n+++ text\n'), {("a b.py", 1)})
