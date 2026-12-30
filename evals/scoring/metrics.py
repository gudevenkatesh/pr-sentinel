"""Location-based matching only; semantic adjudication is a separate concern."""
from dataclasses import dataclass

from evals.datasets.schema import ExpectedFinding
from pr_sentinel.domain.models import Finding


@dataclass(frozen=True)
class Counts:
    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    # correct ÷ everything AI reported. How much is right of everything reported.
    def precision(self) -> float | None:
        """Share of reported findings that were right; None if nothing was reported."""
        reported = self.true_positives + self.false_positives
        return self.true_positives / reported if reported else None

    @property
    #Recall: correct ÷ all expected bugs. - based on the answer keys
    def recall(self) -> float | None:
        """Share of expected bugs that were found; None if none were expected."""
        expected = self.true_positives + self.false_negatives
        return self.true_positives / expected if expected else None


def score_locations(findings: tuple[Finding, ...],
                    labels: tuple[ExpectedFinding, ...]) -> Counts:
    """Count matches: same file, and a line inside the label's inclusive range.

    Each label can be matched once, so a duplicate report of the same bug counts
    as a false positive instead of raising the score.
    """
    unmatched = list(labels)
    true_positives = 0
    for finding in sorted(findings, key=lambda item: item.line):
        matches = [label for label in unmatched
                   if finding.file == label.file
                   and label.start_line <= finding.line <= label.end_line]
        if matches:
            # With overlapping labels, use the one that ends first and keep the
            # longer one available for later findings.
            unmatched.remove(min(matches, key=lambda label: label.end_line))
            true_positives += 1
    return Counts(
        true_positives=true_positives,
        false_positives=len(findings) - true_positives,
        false_negatives=len(unmatched),
    )
