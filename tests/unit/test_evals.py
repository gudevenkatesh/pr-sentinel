"""Evaluation loading, pairing, and reporting with a synthetic case and fake agents."""
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from evals.datasets.loader import SnapshotSource, load_cases
from evals.run_evals import evaluate, format_report
from evals.runners.paired import PairedRunner
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.domain.errors import ModelProviderError
from pr_sentinel.domain.models import Finding, Severity, Verification

URL = "https://github.com/o/r/pull/1"
REAL = Finding("a.py", 1, Severity.HIGH, "Real", "Reason")
FALSE = Finding("a.py", 2, Severity.LOW, "False", "Reason")


def write_case(root: Path, claim: bool = False) -> Path:
    directory = root / "01-case"
    directory.mkdir()
    with tarfile.open(directory / "head.tar.gz", "w:gz") as archive:
        for name, data in (("r-abc/a.py", b"value = 1\n"), ("r-abc/.gitignore", b"*.py\n")):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    (directory / "change.diff").write_text(
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-value = 0\n+value = 1\n",
        encoding="utf-8")
    (directory / "metadata.json").write_text(json.dumps(
        {"url": URL, "repo": "o/r", "pr": 1, "base": "b", "head": "h"}), encoding="utf-8")
    (directory / "labels.json").write_text(json.dumps({
        "label_status": "provisional",
        "expected": [{"file": "a.py", "start_line": 1, "end_line": 1, "category": "logic",
                      "title": "SECRET ANSWER"}],
    }), encoding="utf-8")
    (directory / "checksums.json").write_text(json.dumps({
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.iterdir()}), encoding="utf-8")
    if claim:
        (directory / "false_claim.json").write_text(json.dumps({
            "file": "a.py", "line": 1, "severity": "low", "title": "Claim",
            "reasoning": "Wrong"}), encoding="utf-8")
    return directory


class EvalTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def runner(self) -> PairedRunner:
        self.reviewer, self.verifier = Mock(), Mock()
        self.reviewer.review.return_value = (REAL, FALSE)
        self.verifier.verify.side_effect = (
            lambda finding, tools: Verification(finding, finding == REAL, "Checked"))
        return PairedRunner(ReviewService(SnapshotSource(self.root), self.reviewer,
                                          self.verifier, Mock(), Mock()))

    def test_snapshot_is_readable_and_hides_the_answer(self) -> None:
        write_case(self.root)
        runner = self.runner()

        def review(change, tools):
            self.assertEqual(change.changed_files, ("a.py",))
            self.assertNotIn("SECRET", repr(change))
            self.assertIn("value = 1", tools.execute("read_file", {"path": "a.py"}))
            self.assertEqual(tools.execute("search_repo", {"query": "SECRET"}), "No matches")
            return ()

        self.reviewer.review.side_effect = review
        runner.run(load_cases(self.root)[0])
        self.reviewer.review.assert_called_once()

    def test_changed_dataset_file_is_rejected(self) -> None:
        directory = write_case(self.root)
        (directory / "change.diff").write_text("edited", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "checksum"):
            load_cases(self.root)

    def test_both_results_share_one_review(self) -> None:
        write_case(self.root)
        pair = self.runner().run(load_cases(self.root)[0])
        self.reviewer.review.assert_called_once()
        self.assertEqual(pair.single.candidates, (REAL, FALSE))
        self.assertEqual(pair.verified.verified_findings, (REAL,))

    def test_false_claim_skips_the_reviewer(self) -> None:
        write_case(self.root, claim=True)
        row = evaluate(load_cases(self.root)[0], self.runner())
        self.reviewer.review.assert_not_called()
        self.assertTrue(row["claim_rejected"])
        self.assertIn("PASS", format_report([row]))

    def test_failure_is_recorded(self) -> None:
        write_case(self.root)
        runner = self.runner()
        self.reviewer.review.side_effect = ModelProviderError("limit")
        row = evaluate(load_cases(self.root)[0], runner)
        self.assertIn("FAILED: ModelProviderError: limit", format_report([row]))

    def test_report_scores_before_and_after_the_verifier(self) -> None:
        write_case(self.root)
        report = format_report([evaluate(load_cases(self.root)[0], self.runner())])
        self.assertIn("1 correct, 1 false, 0 missed | precision 0.50, recall 1.00", report)
        self.assertIn("1 correct, 0 false, 0 missed | precision 1.00, recall 1.00", report)
        self.assertIn("Provisional labels", report)

    def test_repeated_reviewer_only_runs(self) -> None:
        write_case(self.root)
        case, runner = load_cases(self.root)[0], self.runner()
        self.reviewer.review.side_effect = [(REAL,), ()]
        report = format_report([evaluate(case, runner, False, n) for n in (1, 2)])
        self.verifier.verify.assert_not_called()
        self.assertIn("01-case: 1 of 2 completed runs", report)
        self.assertNotIn("After: ", report)


if __name__ == "__main__":
    unittest.main()
