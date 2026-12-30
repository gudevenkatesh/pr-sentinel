"""Location matching and the precision and recall edge cases."""
import unittest

from evals.datasets.schema import ExpectedFinding
from evals.scoring.metrics import Counts, score_locations
from pr_sentinel.domain.models import Finding, Severity


def found(line: int, file: str = "a.py") -> Finding:
    return Finding(file, line, Severity.LOW, "Title", "Reason")


LABEL = ExpectedFinding("a.py", 10, 20, "logic")


class MetricsTests(unittest.TestCase):
    def test_range_is_inclusive_and_file_must_match(self) -> None:
        for finding, expected in (
            (found(10), Counts(1, 0, 0)), (found(20), Counts(1, 0, 0)),
            (found(9), Counts(0, 1, 1)), (found(21), Counts(0, 1, 1)),
            (found(15, "b.py"), Counts(0, 1, 1)),
        ):
            with self.subTest(finding=finding):
                self.assertEqual(score_locations((finding,), (LABEL,)), expected)

    def test_duplicate_report_is_a_false_positive(self) -> None:
        self.assertEqual(score_locations((found(12), found(13)), (LABEL,)), Counts(1, 1, 0))

    def test_overlapping_labels_are_both_matched(self) -> None:
        labels = (ExpectedFinding("a.py", 1, 30, "x"), ExpectedFinding("a.py", 1, 12, "y"))
        self.assertEqual(score_locations((found(25), found(11)), labels), Counts(2, 0, 0))

    def test_missed_bug_and_clean_change(self) -> None:
        self.assertEqual(score_locations((), (LABEL,)), Counts(0, 0, 1))
        self.assertEqual(score_locations((), ()), Counts(0, 0, 0))
        self.assertEqual(score_locations((found(1),), ()), Counts(0, 1, 0))

    def test_precision_and_recall(self) -> None:
        counts = Counts(2, 2, 1)
        self.assertEqual(counts.precision, 0.5)
        self.assertAlmostEqual(counts.recall, 2 / 3)
        self.assertIsNone(Counts(0, 0, 1).precision)
        self.assertIsNone(Counts(0, 1, 0).recall)


if __name__ == "__main__":
    unittest.main()
