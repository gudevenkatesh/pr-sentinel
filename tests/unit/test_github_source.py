"""GitHub PR retrieval and temporary checkout without external requests."""

import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pr_sentinel.domain.models import ChangeSet
from pr_sentinel.integrations.github.client import GitHubSource


class GitHubSourceTests(unittest.TestCase):
    def test_fetch_builds_change_set_from_pr_api(self) -> None:
        metadata = {
            "title": "Fix bug", "base": {"sha": "base"},
            "head": {"sha": "head"}, "changed_files": 2,
        }
        responses = [
            json.dumps(metadata).encode(),
            b"diff --git a/a.py b/a.py\n",
            json.dumps([{"filename": "a.py"}, {"filename": "b.py"}]).encode(),
        ]
        with patch("pr_sentinel.integrations.github.client.urlopen") as urlopen:
            urlopen.side_effect = [io.BytesIO(value) for value in responses]
            change = GitHubSource().fetch("https://github.com/owner/repo/pull/42")

        self.assertEqual(change.title, "Fix bug")
        self.assertEqual(change.base_sha, "base")
        self.assertEqual(change.head_sha, "head")
        self.assertEqual(change.changed_files, ("a.py", "b.py"))
        self.assertTrue(change.diff.startswith("diff --git"))
        self.assertEqual(urlopen.call_count, 3)

    def test_fetch_rejects_non_github_url_before_network_access(self) -> None:
        with patch("pr_sentinel.integrations.github.client.urlopen") as urlopen:
            for url in ("https://evil.example/x/y/pull/1", "not-a-url"):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    GitHubSource().fetch(url)
            urlopen.assert_not_called()

    def test_checkout_pins_head_and_cleans_temporary_directory(self) -> None:
        change = ChangeSet(
            "https://github.com/owner/repo/pull/42", "Fix bug",
            "base", "expected-head", "diff", ("a.py",),
        )
        commands = []

        def run(command, **kwargs):
            commands.append(command)
            if command[1] == "clone":
                Path(command[-1]).mkdir()
            if command[1] == "rev-parse":
                return SimpleNamespace(stdout="expected-head\n")
            return SimpleNamespace(stdout="")

        with patch("pr_sentinel.integrations.github.client.subprocess.run", side_effect=run):
            with GitHubSource().checkout(change) as checkout:
                root = checkout.root
                self.assertTrue(root.is_dir())
                self.assertEqual(checkout.change, change)

        self.assertFalse(root.exists())
        self.assertEqual([command[1] for command in commands],
                         ["clone", "fetch", "rev-parse", "checkout"])
        self.assertEqual(commands[-1][-1], "expected-head")

    def test_checkout_rejects_a_moved_head_before_checkout(self) -> None:
        change = ChangeSet(
            "https://github.com/owner/repo/pull/42", "Fix bug",
            "base", "expected-head", "diff", ("a.py",),
        )
        commands = []

        def run(command, **kwargs):
            commands.append(command)
            if command[1] == "clone":
                Path(command[-1]).mkdir()
            if command[1] == "rev-parse":
                return SimpleNamespace(stdout="new-head\n")
            return SimpleNamespace(stdout="")

        with patch("pr_sentinel.integrations.github.client.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(RuntimeError, "PR head changed"):
                with GitHubSource().checkout(change):
                    self.fail("A changed PR head must not be reviewed")

        self.assertEqual([command[1] for command in commands],
                         ["clone", "fetch", "rev-parse"])


if __name__ == "__main__":
    unittest.main()
