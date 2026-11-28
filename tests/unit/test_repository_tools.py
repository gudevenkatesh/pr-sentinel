"""Repository tool behavior and boundaries against a temporary Git checkout."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from pr_sentinel.domain.models import ChangeSet, TestResult
from pr_sentinel.tools.registry import ReviewTools
from pr_sentinel.tools.repository import RepositoryReader


@unittest.skipUnless(shutil.which("git"), "Git is required for repository tools")
class RepositoryToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "checkout"
        self.root.mkdir()
        (self.root.parent / "outside.py").write_text("outside", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "src").mkdir()
        (self.root / "src" / "example.py").write_text(
            "def useful():\n    return 'needle'\n", encoding="utf-8"
        )
        (self.root / "untracked-secret.txt").write_text("private", encoding="utf-8")
        subprocess.run(
            ["git", "add", "--", "src/example.py"], cwd=self.root, check=True
        )
        self.reader = RepositoryReader(self.root)
        self.runner = Mock()
        change = ChangeSet("url", "title", "base", "head", "first\nsecond\nthird\n",
                           ("src/example.py",))
        self.tools = ReviewTools(self.root, change, self.runner, None)

    def test_reads_numbered_tracked_file_lines(self) -> None:
        self.assertEqual(
            self.reader.read_file("src/example.py", 2, 2),
            "2:     return 'needle'",
        )
        self.assertEqual(
            self.tools.execute("read_file", {"path": "src/example.py"}),
            "1: def useful():\n2:     return 'needle'",
        )

    def test_rejects_paths_outside_tracked_source(self) -> None:
        for path in ("../outside.py", str(self.root / "src/example.py"),
                     ".git/config", "untracked-secret.txt", "."):
            with self.subTest(path=path), self.assertRaises((ValueError, FileNotFoundError)):
                self.reader.resolve(path)

    def test_rejects_invalid_ranges_and_large_files(self) -> None:
        for start, end in ((0, 2), (3, 2), (1, 401), (True, 2)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.reader.read_file("src/example.py", start, end)
        (self.root / "src" / "large.py").write_text("x" * 1_000_001, encoding="utf-8")
        subprocess.run(["git", "add", "--", "src/large.py"], cwd=self.root, check=True)
        with self.assertRaises(ValueError):
            self.reader.read_file("src/large.py")

    def test_diff_paging_and_tool_argument_validation(self) -> None:
        self.assertEqual(self.tools.execute("get_diff", {}),
                         "1: first\n2: second\n3: third")
        self.assertEqual(self.tools.execute("get_diff", {"start_line": 2, "end_line": 3}),
                         "2: second\n3: third")
        self.assertEqual(set(self.tools.definitions),
                         {"get_diff", "read_file", "search_repo"})
        for name, arguments in (
            ("unknown", {}), ("get_diff", {"start_line": True}),
            ("get_diff", {"start_line": 3, "end_line": 2}),
            ("get_diff", {"extra": 1}), ("read_file", {}),
            ("search_repo", {"query": ""}), ("run_tests", {}),
        ):
            with self.subTest(name=name, arguments=arguments), self.assertRaises(ValueError):
                self.tools.execute(name, arguments)

    def test_search_is_literal_and_only_uses_tracked_files(self) -> None:
        self.assertIn("src/example.py:2:",
                      self.tools.execute("search_repo", {"query": "needle"}))
        self.assertEqual(self.tools.execute("search_repo", {"query": "private"}),
                         "No matches")
        self.assertEqual(self.tools.execute("search_repo", {"query": "["}),
                         "No matches")

    def test_tests_are_only_exposed_when_configured(self) -> None:
        change = self.tools.change
        configured = ReviewTools(self.root, change, self.runner, "pytest -q")
        self.assertIn("run_tests", configured.definitions)
        self.runner.run.return_value = TestResult("passed", 0, "ok")
        self.assertEqual(json.loads(configured.execute("run_tests", {})),
                         {"status": "passed", "exit_code": 0, "output": "ok"})
        self.runner.run.assert_called_once_with(configured.reader.root, "pytest -q")


if __name__ == "__main__":
    unittest.main()
